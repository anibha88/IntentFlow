"""API shell: health endpoint, request spans, metrics and request logs (FND-03, FND-06)."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from insuredocs.api.main import create_app
from insuredocs.telemetry import JsonLogFormatter, Telemetry, create_telemetry

pytestmark = pytest.mark.unit


@dataclass
class Harness:
    client: TestClient
    spans: InMemorySpanExporter
    metrics: InMemoryMetricReader
    telemetry: Telemetry


def _harness(ready: bool) -> Harness:
    spans = InMemorySpanExporter()
    metrics = InMemoryMetricReader()
    telemetry = create_telemetry(
        "insuredocs-api-test",
        None,
        extra_span_processors=[SimpleSpanProcessor(spans)],
        extra_metric_readers=[metrics],
    )
    app = create_app(telemetry, lambda: ready)
    return Harness(TestClient(app, raise_server_exceptions=False), spans, metrics, telemetry)


@pytest.fixture
def ready() -> Iterator[Harness]:
    harness = _harness(ready=True)
    yield harness
    harness.telemetry.shutdown()


def test_healthz_ok(ready: Harness) -> None:
    response = ready.client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_unavailable_when_database_unreachable() -> None:
    harness = _harness(ready=False)
    response = harness.client.get("/healthz")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    harness.telemetry.shutdown()


def test_request_produces_server_span(ready: Harness) -> None:
    ready.client.get("/healthz")
    (span,) = ready.spans.get_finished_spans()
    assert span.name == "GET /healthz"
    assert span.attributes is not None
    assert span.attributes["http.route"] == "/healthz"
    assert span.attributes["http.response.status_code"] == 200


def test_request_produces_duration_metric(ready: Harness) -> None:
    ready.client.get("/healthz")
    data = ready.metrics.get_metrics_data()
    assert data is not None
    points = [
        point
        for resource in data.resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
        if metric.name == "http.server.request.duration"
        for point in metric.data.data_points
    ]
    assert len(points) == 1
    assert points[0].attributes is not None
    assert points[0].attributes["http.route"] == "/healthz"


def test_unknown_path_and_query_never_reach_telemetry(
    ready: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    private_path = "/v1/documents/sensitive-identifier"
    with caplog.at_level(logging.INFO, logger="insuredocs.api.main"):
        response = ready.client.get(private_path + "?q=what+is+my+room+rent+limit")
    assert response.status_code == 404
    (span,) = ready.spans.get_finished_spans()
    assert span.attributes is not None
    assert span.attributes["http.route"] == "<unmatched>"
    rendered = json.dumps(dict(span.attributes)) + span.name
    assert "sensitive-identifier" not in rendered
    assert "room" not in rendered
    formatted = [JsonLogFormatter().format(record) for record in caplog.records]
    assert formatted, "a request log line is written"
    assert all("sensitive-identifier" not in line and "room" not in line for line in formatted)


def test_openapi_schema_is_published(ready: Harness) -> None:
    schema = ready.client.get("/openapi.json").json()
    assert "/healthz" in schema["paths"]
    assert ready.client.get("/docs").status_code == 404


def test_unhandled_error_is_recorded_without_its_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def failing_check() -> bool:
        msg = "connection string with SECRET-VALUE and document text"
        raise RuntimeError(msg)

    spans = InMemorySpanExporter()
    telemetry = create_telemetry(
        "insuredocs-api-test", None, extra_span_processors=[SimpleSpanProcessor(spans)]
    )
    client = TestClient(create_app(telemetry, failing_check), raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="insuredocs.api.main"):
        response = client.get("/healthz")
    assert response.status_code == 500
    (span,) = spans.get_finished_spans()
    assert span.status.status_code.name == "ERROR"
    assert span.attributes is not None
    assert span.attributes["error.type"] == "RuntimeError"
    lines = [JsonLogFormatter().format(record) for record in caplog.records]
    assert any('"error_type":"builtins.RuntimeError"' in line for line in lines)
    assert all("SECRET-VALUE" not in line for line in lines)
    telemetry.shutdown()
