"""Fixtures for tests against the running stack (``make up-observe`` then ``make test-stack``).

Skipped when the API is not reachable, unless ``INSUREDOCS_REQUIRE_STACK=1`` (set by
``make test-stack`` and CI), in which case they fail.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

import pytest

API_URL = os.environ.get("INSUREDOCS_STACK_API_URL", "http://127.0.0.1:8000")
JAEGER_URL = os.environ.get("INSUREDOCS_STACK_JAEGER_URL", "http://127.0.0.1:16686")
PROMETHEUS_URL = os.environ.get("INSUREDOCS_STACK_PROMETHEUS_URL", "http://127.0.0.1:9090")
COMPOSE_FILES = ["deploy/compose.yaml", "deploy/compose.observe.yaml"]


def http_get(url: str, timeout: float = 5) -> tuple[int, Any]:
    if not url.startswith("http://127.0.0.1:"):
        msg = f"stack tests only call the local stack, not {url}"
        raise ValueError(msg)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - loopback only
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            return exc.code, json.loads(body or b"null")
        except json.JSONDecodeError:
            return exc.code, body.decode("utf-8", "replace")


def eventually[T](probe: Callable[[], T | None], timeout: float = 90, interval: float = 2) -> T:
    """Poll ``probe`` until it returns a value that is not None."""
    deadline = time.monotonic() + timeout
    while True:
        result = probe()
        if result is not None:
            return result
        if time.monotonic() > deadline:
            pytest.fail(f"condition not met within {timeout}s")
        time.sleep(interval)


@pytest.fixture(scope="session", autouse=True)
def require_stack() -> None:
    try:
        http_get(f"{API_URL}/healthz", timeout=3)
    except (urllib.error.URLError, OSError) as exc:
        if os.environ.get("INSUREDOCS_REQUIRE_STACK") == "1":
            pytest.fail(f"stack not reachable at {API_URL}: {exc}")
        pytest.skip("stack not running; run `make up-observe` first")


def prometheus_query(query: str) -> list[dict[str, Any]]:
    url = f"{PROMETHEUS_URL}/api/v1/query?" + urllib.parse.urlencode({"query": query})
    status, body = http_get(url)
    assert status == 200, body
    result: list[dict[str, Any]] = body["data"]["result"]
    return result
