"""API health and worker heartbeat against a real database (plan FND-03)."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from insuredocs.api.main import create_app
from insuredocs.config import Settings
from insuredocs.db.engine import create_db_engine, database_is_reachable
from insuredocs.telemetry import create_telemetry
from insuredocs.worker import heartbeat_is_fresh, run_worker

pytestmark = pytest.mark.integration


def test_healthz_reports_reachable_database(app_engine: Engine) -> None:
    telemetry = create_telemetry("test", None)
    client = TestClient(create_app(telemetry, lambda: database_is_reachable(app_engine)))
    assert client.get("/healthz").json() == {"status": "ok"}
    telemetry.shutdown()


def test_healthz_reports_unreachable_database(app_settings: Settings) -> None:
    # Port 1 on loopback refuses connections, so the check fails quickly.
    unreachable = create_db_engine(app_settings.model_copy(update={"database_port": 1}))
    telemetry = create_telemetry("test", None)
    client = TestClient(create_app(telemetry, lambda: database_is_reachable(unreachable)))
    response = client.get("/healthz")
    assert response.status_code == 503
    unreachable.dispose()
    telemetry.shutdown()


def test_worker_writes_heartbeat_then_cleans_up(
    app_settings: Settings, migrated: Engine, tmp_path: Path
) -> None:
    heartbeat = tmp_path / "heartbeat"
    worker_settings = app_settings.model_copy(
        update={"worker_heartbeat_file": heartbeat, "worker_heartbeat_seconds": 0.05}
    )
    stop = threading.Event()
    thread = threading.Thread(target=run_worker, args=(worker_settings, stop))
    thread.start()
    try:
        for _ in range(100):
            if heartbeat.exists():
                break
            stop.wait(0.05)
        assert heartbeat_is_fresh(worker_settings)
    finally:
        stop.set()
        thread.join(timeout=10)
    assert not thread.is_alive()
    assert not heartbeat.exists(), "heartbeat is removed on shutdown so health fails closed"
