"""FastAPI application (spec S3.2, S13.1).

S0 provides only ``GET /healthz``. Every request gets one server span, a duration metric
and one structured log line. These record the route *template* (for example
``/v1/documents/{id}``), never the raw path or query string, so identifiers and query
text never reach telemetry.

``GET /metrics`` (spec S13.1) is not served by the API in S0. The spec restricts it to
the Platform Operator role, and authorization does not exist until plan AUZ-01. Metrics
are exported over OTLP to the collector and are available in Prometheus instead.
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Awaitable, Callable
from typing import Literal

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry.trace import SpanKind, Status, StatusCode
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.routing import Match

from insuredocs.config import ConfigError, load_runtime_config
from insuredocs.db.engine import create_db_engine, database_is_reachable
from insuredocs.db.roles import UnsafeDatabaseRoleError, require_safe_application_role
from insuredocs.telemetry import Telemetry, configure_logging, create_telemetry

logger = logging.getLogger(__name__)

ReadinessCheck = Callable[[], bool]
UNMATCHED_ROUTE = "<unmatched>"


class HealthResponse(BaseModel):
    status: Literal["ok", "unavailable"]


def _route_template(request: Request) -> str:
    for route in request.app.router.routes:
        match, _ = route.matches(request.scope)
        if match is Match.FULL:
            return str(getattr(route, "path", UNMATCHED_ROUTE))
    return UNMATCHED_ROUTE


def create_app(telemetry: Telemetry, readiness_check: ReadinessCheck) -> FastAPI:
    """Build the application. Dependencies are passed in so tests can replace them."""
    app = FastAPI(
        title="InsureDocs API",
        version="0.0.0",
        # The interactive docs pages load scripts from a CDN; keep the stack local-only.
        docs_url=None,
        redoc_url=None,
    )

    duration = telemetry.meter.create_histogram(
        "http.server.request.duration",
        unit="s",
        description="Duration of HTTP server requests.",
    )

    @app.middleware("http")
    async def observe_request(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        route = _route_template(request)
        attributes: dict[str, str | int] = {
            "http.request.method": request.method,
            "http.route": route,
        }
        started = time.perf_counter()
        with telemetry.tracer.start_as_current_span(
            f"{request.method} {route}", kind=SpanKind.SERVER, attributes=attributes
        ) as span:
            try:
                response = await call_next(request)
            except Exception as exc:
                elapsed = time.perf_counter() - started
                span.set_status(Status(StatusCode.ERROR))
                span.set_attribute("error.type", type(exc).__name__)
                duration.record(elapsed, {**attributes, "http.response.status_code": 500})
                logger.exception(
                    "request failed",
                    extra={
                        "event": "http.request",
                        "http_method": request.method,
                        "http_route": route,
                        "http_status_code": 500,
                        "duration_ms": round(elapsed * 1000, 2),
                    },
                )
                raise
            elapsed = time.perf_counter() - started
            span.set_attribute("http.response.status_code", response.status_code)
            if response.status_code >= 500:
                span.set_status(Status(StatusCode.ERROR))
            duration.record(
                elapsed, {**attributes, "http.response.status_code": response.status_code}
            )
            logger.info(
                "request completed",
                extra={
                    "event": "http.request",
                    "http_method": request.method,
                    "http_route": route,
                    "http_status_code": response.status_code,
                    "duration_ms": round(elapsed * 1000, 2),
                },
            )
            return response

    @app.get(
        "/healthz",
        response_model=HealthResponse,
        responses={503: {"model": HealthResponse}},
        summary="Liveness and database readiness",
    )
    def healthz() -> JSONResponse:
        """Return 200 when the API can reach PostgreSQL, otherwise 503.

        Unauthenticated so that container health checks work. It returns no data beyond
        the status (spec S13.1 lists it under the Platform Operator; see ADR-0001).
        """
        if readiness_check():
            return JSONResponse({"status": "ok"})
        return JSONResponse({"status": "unavailable"}, status_code=503)

    return app


def run() -> None:
    """Entry point ``insuredocs-api``: validate configuration, then serve."""
    configure_logging()
    try:
        settings, _config_files = load_runtime_config()
    except ConfigError as exc:
        logger.error("invalid configuration", extra={"event": "startup", "outcome": "failed"})
        sys.stderr.write(f"{exc}\n")
        raise SystemExit(2) from None

    configure_logging(settings.log_level)
    telemetry = create_telemetry(
        f"{settings.otel_service_name}-api",
        str(settings.otel_exporter_otlp_endpoint) if settings.otel_exporter_otlp_endpoint else None,
    )
    engine = create_db_engine(settings, application_name=f"{settings.otel_service_name}-api")
    try:
        require_safe_application_role(engine)
    except UnsafeDatabaseRoleError as exc:
        logger.error("unsafe database role", extra={"event": "startup", "outcome": "failed"})
        sys.stderr.write(f"{exc}\n")
        telemetry.shutdown()
        engine.dispose()
        raise SystemExit(2) from None
    except SQLAlchemyError as exc:
        logger.error(
            "database role check failed",
            extra={"event": "startup", "outcome": "failed", "error_type": type(exc).__name__},
        )
        telemetry.shutdown()
        engine.dispose()
        raise SystemExit(1) from None
    app = create_app(telemetry, lambda: database_is_reachable(engine))
    logger.info("api starting", extra={"event": "startup", "component": "api"})
    try:
        uvicorn.run(
            app,
            host=settings.api_host,
            port=settings.api_port,
            access_log=False,
            log_config=None,
            server_header=False,
        )
    finally:
        telemetry.shutdown()
        engine.dispose()
