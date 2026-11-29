"""End-to-end checks of the local stack (plan FND-03, FND-06; spec S16.1, S16.3)."""

from __future__ import annotations

import json
import subprocess
import urllib.parse
import uuid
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
SERVICES = [
    "postgres",
    "db-bootstrap",
    "migrate",
    "api",
    "worker",
    "otel-collector",
    "jaeger",
    "prometheus",
]
SECRET_FILES = (
    "postgres_superuser_password",
    "insuredocs_migrator_password",
    "insuredocs_app_password",
)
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
    passwords = [
        (REPO_ROOT / "deploy" / "secrets" / name).read_text(encoding="utf-8")
        for name in SECRET_FILES
    ]
    logs = _compose(
        "logs", "--no-color", "--no-log-prefix", "api", "worker", "migrate", "db-bootstrap"
    )
    lines = [line for line in logs.splitlines() if line.strip()]
    assert lines, "services wrote logs"
    for line in lines:
        entry = json.loads(line)  # every line is one JSON object
        assert {"timestamp", "level", "logger", "message"} <= entry.keys()
    for password in passwords:
        assert password not in logs


def _psql(query: str) -> list[list[str]]:
    """Run a read-only query as the superuser inside the postgres container."""
    output = _compose(
        "exec", "-T", "postgres", "psql", "-U", "postgres", "-d", "insuredocs",
        "-tA", "-F", "|", "-c", query,
    )  # fmt: skip
    return [line.split("|") for line in output.splitlines() if line]


def test_api_and_worker_connect_as_least_privileged_app_role() -> None:
    """ADR-0002: long-running services never use the owner or superuser roles."""

    def sessions() -> list[list[str]] | None:
        rows = _psql(
            "SELECT DISTINCT a.application_name, a.usename, r.rolsuper "
            "FROM pg_stat_activity AS a JOIN pg_roles AS r ON r.rolname = a.usename "
            "WHERE a.datname = 'insuredocs' "
            "AND a.application_name IN ('insuredocs-api', 'insuredocs-worker') "
            "ORDER BY 1"
        )
        return rows if len(rows) == 2 else None

    http_get(f"{API_URL}/healthz")  # ensures the API has a pooled connection
    assert eventually(sessions) == [
        ["insuredocs-api", "insuredocs_app", "f"],
        ["insuredocs-worker", "insuredocs_app", "f"],
    ]


def test_role_layout_in_running_database() -> None:
    owner = _psql(
        "SELECT tableowner FROM pg_tables WHERE schemaname = 'public' AND tablename = 'audit_event'"
    )
    assert owner == [["insuredocs_migrator"]]
    roles = _psql(
        "SELECT rolname, rolsuper FROM pg_roles "
        "WHERE rolname IN ('insuredocs_migrator', 'insuredocs_app') ORDER BY 1"
    )
    assert roles == [["insuredocs_app", "f"], ["insuredocs_migrator", "f"]]
    privileges = _psql(
        "SELECT string_agg(privilege_type, ',' ORDER BY privilege_type) "
        "FROM information_schema.role_table_grants "
        "WHERE grantee = 'insuredocs_app' AND table_name = 'audit_event'"
    )
    assert privileges == [["INSERT,SELECT"]]


@pytest.mark.parametrize("service", ["api", "worker"])
def test_long_running_services_hold_only_the_app_credential(service: str) -> None:
    mounts = _compose("exec", "-T", service, "ls", "/run/secrets").split()
    assert mounts == ["insuredocs_database_password"]


def test_traces_hold_route_templates_not_raw_paths_or_queries() -> None:
    marker = f"private-{uuid.uuid4().hex}"
    http_get(f"{API_URL}/v1/documents/{marker}?q={marker}")
    now = datetime.now(UTC)
    query = urllib.parse.urlencode(
        {
            "query.service_name": "insuredocs-api",
            "query.start_time_min": (now - timedelta(minutes=10)).isoformat(),
            "query.start_time_max": (now + timedelta(minutes=5)).isoformat(),
            "query.num_traces": 100,
        }
    )

    def unmatched_trace() -> str | None:
        status, body = http_get(f"{JAEGER_URL}/api/v3/traces?{query}")
        if status != 200 or not isinstance(body, dict):
            return None
        raw = json.dumps(body)
        return raw if '"<unmatched>"' in raw else None

    exported = eventually(unmatched_trace)
    assert marker not in exported


def test_default_stack_publishes_only_the_api() -> None:
    """Without deploy/compose.observe.yaml, Jaeger and Prometheus are not published."""
    output = subprocess.run(
        ["docker", "compose", "-f", "deploy/compose.yaml", "config", "--format", "json"],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    ).stdout
    services = json.loads(output)["services"]
    published = {name for name, service in services.items() if service.get("ports")}
    assert published == {"api"}
    for binding in services["api"]["ports"]:
        assert binding["host_ip"] == "127.0.0.1"
