"""Background worker process (plan FND-03).

In S0 the worker has no jobs: the job queue and pipeline stages arrive in plan ING-01.
It validates configuration, checks PostgreSQL on a fixed interval, and writes a
heartbeat file after each successful check. ``insuredocs-worker --check`` is the
container health check: it succeeds only if the heartbeat is recent, so the worker
reports unhealthy when it cannot reach the database.
"""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
import time
from types import FrameType

from sqlalchemy.exc import SQLAlchemyError

from insuredocs.config import ConfigError, Settings, load_runtime_config, load_settings
from insuredocs.db.engine import create_db_engine, database_is_reachable
from insuredocs.db.roles import UnsafeDatabaseRoleError, require_safe_application_role
from insuredocs.telemetry import configure_logging, create_telemetry

logger = logging.getLogger(__name__)

#: The heartbeat counts as stale after this many missed intervals.
STALE_AFTER_INTERVALS = 3


def heartbeat_is_fresh(settings: Settings, now: float | None = None) -> bool:
    """True if the heartbeat file was written within the allowed window."""
    try:
        modified = settings.worker_heartbeat_file.stat().st_mtime
    except FileNotFoundError:
        return False
    current = time.time() if now is None else now
    return current - modified <= STALE_AFTER_INTERVALS * settings.worker_heartbeat_seconds


def run_worker(settings: Settings, stop: threading.Event) -> None:
    """Check the database and write heartbeats until ``stop`` is set.

    Raises :class:`~insuredocs.db.roles.UnsafeDatabaseRoleError` before doing any work if the
    configured database role could alter audit history.
    """
    engine = create_db_engine(settings, application_name=f"{settings.otel_service_name}-worker")
    try:
        require_safe_application_role(engine)
    except BaseException:
        engine.dispose()
        raise
    telemetry = create_telemetry(
        f"{settings.otel_service_name}-worker",
        str(settings.otel_exporter_otlp_endpoint) if settings.otel_exporter_otlp_endpoint else None,
    )
    checks = telemetry.meter.create_counter(
        "insuredocs.worker.db_checks", description="Worker database checks by outcome."
    )
    logger.info("worker started", extra={"event": "startup", "component": "worker"})
    try:
        while not stop.is_set():
            with telemetry.tracer.start_as_current_span("worker.heartbeat"):
                reachable = database_is_reachable(engine)
            checks.add(1, {"outcome": "succeeded" if reachable else "failed"})
            if reachable:
                settings.worker_heartbeat_file.touch()
            stop.wait(settings.worker_heartbeat_seconds)
    finally:
        logger.info("worker stopping", extra={"event": "shutdown", "component": "worker"})
        settings.worker_heartbeat_file.unlink(missing_ok=True)
        engine.dispose()
        telemetry.shutdown()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="insuredocs-worker", description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="exit 0 if the heartbeat is fresh (health check)"
    )
    args = parser.parse_args(argv)

    configure_logging()
    try:
        if args.check:
            return 0 if heartbeat_is_fresh(load_settings()) else 1
        settings, _config_files = load_runtime_config()
    except ConfigError as exc:
        logger.error("invalid configuration", extra={"event": "startup", "outcome": "failed"})
        sys.stderr.write(f"{exc}\n")
        return 2

    configure_logging(settings.log_level)
    stop = threading.Event()

    def _request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    try:
        run_worker(settings, stop)
    except UnsafeDatabaseRoleError as exc:
        logger.error("unsafe database role", extra={"event": "startup", "outcome": "failed"})
        sys.stderr.write(f"{exc}\n")
        return 2
    except SQLAlchemyError as exc:
        logger.error(
            "database role check failed",
            extra={"event": "startup", "outcome": "failed", "error_type": type(exc).__name__},
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
