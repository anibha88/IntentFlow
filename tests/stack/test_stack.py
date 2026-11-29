"""End-to-end checks of the local stack (plan FND-03, FND-06; spec S16.1, S16.3)."""

from __future__ import annotations

import json
import subprocess
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.stack.conftest import (
    API_URL,
    COMPOSE_FILES,
    JAEGER_URL,
    eventually,
    http_get,
    prometheus_query,
)

pytestmark = pytest.mark.stack

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES = ["postgres", "migrate", "api", "worker", "otel-collector", "jaeger", "prometheus"]
OPT_IN_PUBLISHED = {"jaeger", "prometheus"}  # deploy/compose.observe.yaml only


def _compose(*args: str) -> str:
    command = ["docker", "compose"]
    for path in COMPOSE_FILES:
        command += ["-f", path]
    return subprocess.run(  # noqa: S603 - fixed docker command
        [*command, *args], check=True, capture_output=True, text=True, cwd=REPO_ROOT
    ).stdout


def _inspect(service: str) -> dict[str, Any]:
    container_id = _compose("ps", "--all", "-q", service).strip()
    assert container_id, f"no container for {service}"
    output = subprocess.run(  # noqa: S603 - fixed docker command
        ["docker", "inspect", container_id],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    inspected: dict[str, Any] = json.loads(output)[0]
    return inspected


def test_api_health() -> None:
    status, body = http_get(f"{API_URL}/healthz")
    assert (status, body) == (200, {"status": "ok"})


def test_request_trace_reaches_jaeger() -> None:
    http_get(f"{API_URL}/healthz")
    now = datetime.now(UTC)
    query = urllib.parse.urlencode(
        {
            "query.service_name": "insuredocs-api",
            "query.start_time_min": (now - timedelta(hours=1)).isoformat(),
            "query.start_time_max": (now + timedelta(minutes=5)).isoformat(),
            "query.num_traces": 50,
        }
    )

    def find() -> dict[str, Any] | None:
        # Jaeger v2 query API: traces are returned as OTLP JSON.
        status, body = http_get(f"{JAEGER_URL}/api/v3/traces?{query}")
        if status != 200 or not isinstance(body, dict):
            return None
        for resource in body["result"]["resourceSpans"]:
            for scope in resource["scopeSpans"]:
                for span in scope["spans"]:
                    if span["name"] == "GET /healthz":
                        return dict(span)
        return None

    span = eventually(find)
    attributes = {item["key"]: item["value"] for item in span["attributes"]}
    assert attributes["http.route"] == {"stringValue": "/healthz"}


def test_api_request_metric_reaches_prometheus() -> None:
    http_get(f"{API_URL}/healthz")
    series = eventually(
        lambda: (
            prometheus_query('http_server_request_duration_seconds_count{http_route="/healthz"}')
            or None
        )
    )
    assert float(series[0]["value"][1]) >= 1


def test_worker_metric_reaches_prometheus() -> None:
    series = eventually(
        lambda: prometheus_query('insuredocs_worker_db_checks_total{outcome="succeeded"}') or None
    )
    assert float(series[0]["value"][1]) >= 1


def test_collector_is_scraped() -> None:
    series = eventually(lambda: prometheus_query('up{job="otel-collector"} == 1') or None)
    assert series


@pytest.mark.parametrize("service", SERVICES)
def test_containers_run_as_non_root(service: str) -> None:
    user = _inspect(service)["Config"]["User"]
    assert user, f"{service} runs as the image default (root)"
    assert user.split(":")[0] not in {"root", "0"}, f"{service} runs as {user}"


@pytest.mark.parametrize("service", SERVICES)
def test_only_api_published_by_default_and_only_on_loopback(service: str) -> None:
    bindings = _inspect(service)["HostConfig"]["PortBindings"] or {}
    if service not in {"api", *OPT_IN_PUBLISHED}:
        assert bindings == {}, f"{service} must not publish ports"
    for host_ports in bindings.values():
        for binding in host_ports:
            assert binding["HostIp"] == "127.0.0.1", f"{service} publishes on {binding}"


def test_application_logs_are_json_and_free_of_secrets() -> None:
    password = (REPO_ROOT / "deploy" / "secrets" / "insuredocs_database_password").read_text(
        encoding="utf-8"
    )
    logs = _compose("logs", "--no-color", "--no-log-prefix", "api", "worker", "migrate")
    lines = [line for line in logs.splitlines() if line.strip()]
    assert lines, "services wrote logs"
    for line in lines:
        entry = json.loads(line)  # every line is one JSON object
        assert {"timestamp", "level", "logger", "message"} <= entry.keys()
    assert password not in logs
