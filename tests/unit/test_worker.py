"""Worker heartbeat freshness, used as the container health check (FND-03)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from pydantic import SecretStr

from insuredocs.config import Settings
from insuredocs.worker import STALE_AFTER_INTERVALS, heartbeat_is_fresh

pytestmark = pytest.mark.unit


def _settings(heartbeat: Path) -> Settings:
    return Settings(
        database_host="localhost",
        database_name="db",
        database_user="user",
        database_password=SecretStr("password"),
        worker_heartbeat_file=heartbeat,
        worker_heartbeat_seconds=10,
    )


def test_missing_heartbeat_is_unhealthy(tmp_path: Path) -> None:
    assert not heartbeat_is_fresh(_settings(tmp_path / "heartbeat"))


def test_recent_heartbeat_is_healthy(tmp_path: Path) -> None:
    heartbeat = tmp_path / "heartbeat"
    heartbeat.touch()
    os.utime(heartbeat, (1000, 1000))
    assert heartbeat_is_fresh(_settings(heartbeat), now=1000 + 10 * STALE_AFTER_INTERVALS)


def test_stale_heartbeat_is_unhealthy(tmp_path: Path) -> None:
    heartbeat = tmp_path / "heartbeat"
    heartbeat.touch()
    os.utime(heartbeat, (1000, 1000))
    assert not heartbeat_is_fresh(_settings(heartbeat), now=1000 + 10 * STALE_AFTER_INTERVALS + 1)
