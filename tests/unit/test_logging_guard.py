"""The structured logging guard keeps content and secrets out of logs (plan FND-06)."""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from insuredocs.telemetry import (
    ALLOWED_FIELDS,
    JsonLogFormatter,
    configure_logging,
    create_telemetry,
)
from insuredocs.telemetry.logs import MAX_MESSAGE_LENGTH

pytestmark = pytest.mark.unit

DOCUMENT_TEXT = "Room rent is limited to 1% of the sum insured per day"
PROMPT = "SYSTEM: answer only from the provided blocks"
SECRET = "hunter2-database-password"  # noqa: S105 - test value


@pytest.fixture
def capture() -> Iterator[tuple[logging.Logger, io.StringIO]]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter())
    logger = logging.getLogger("tests.logging_guard")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    yield logger, stream
    logger.handlers = []


def _entries(stream: io.StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_interpolation_arguments_are_dropped(capture: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = capture
    logger.info("chunk embedded: %s %s", DOCUMENT_TEXT, SECRET)
    (entry,) = _entries(stream)
    assert entry["message"] == "chunk embedded: %s %s"
    assert entry["args_dropped"] is True
    assert DOCUMENT_TEXT not in stream.getvalue()
    assert SECRET not in stream.getvalue()


def test_non_allowlisted_extras_are_dropped(capture: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = capture
    logger.info(
        "answer generated",
        extra={"prompt": PROMPT, "chunk_text": DOCUMENT_TEXT, "password": SECRET, "stage": "embed"},
    )
    (entry,) = _entries(stream)
    assert entry["stage"] == "embed"
    assert entry["dropped_fields"] == ["chunk_text", "password", "prompt"]
    for value in (PROMPT, DOCUMENT_TEXT, SECRET):
        assert value not in stream.getvalue()


def test_allowlisted_field_with_non_scalar_value_is_dropped(
    capture: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = capture
    logger.info("x", extra={"outcome": {"text": DOCUMENT_TEXT}})
    (entry,) = _entries(stream)
    assert "outcome" not in entry
    assert entry["dropped_fields"] == ["outcome"]
    assert DOCUMENT_TEXT not in stream.getvalue()


def test_exception_message_is_not_logged(capture: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = capture
    try:
        raise ValueError(f"bad parameter {DOCUMENT_TEXT} {SECRET}")
    except ValueError:
        logger.exception("insert failed")
    (entry,) = _entries(stream)
    assert entry["error_type"] == "builtins.ValueError"
    assert entry["stack"], "stack frame locations are kept for debugging"
    assert DOCUMENT_TEXT not in stream.getvalue()
    assert SECRET not in stream.getvalue()


def test_long_messages_and_values_are_truncated(
    capture: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = capture
    logger.info("m" * 1000, extra={"stage": "s" * 1000})
    (entry,) = _entries(stream)
    assert len(entry["message"]) == MAX_MESSAGE_LENGTH
    assert len(entry["stage"]) < 1000


def test_trace_context_is_attached(capture: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = capture
    exporter = InMemorySpanExporter()
    telemetry = create_telemetry(
        "test", None, extra_span_processors=[SimpleSpanProcessor(exporter)]
    )
    with telemetry.tracer.start_as_current_span("work") as span:
        logger.info("inside span")
    (entry,) = _entries(stream)
    assert entry["trace_id"] == format(span.get_span_context().trace_id, "032x")
    telemetry.shutdown()


def test_allowlist_has_no_content_fields() -> None:
    forbidden = {"text", "chunk_text", "prompt", "query", "query_text", "password", "secret"}
    assert not ALLOWED_FIELDS & forbidden


@pytest.fixture
def restore_root_logging() -> Iterator[None]:
    root = logging.getLogger()
    saved_handlers, saved_level = list(root.handlers), root.level
    access = logging.getLogger("uvicorn.access")
    saved_access_disabled = access.disabled
    yield
    root.handlers = saved_handlers
    root.setLevel(saved_level)
    access.disabled = saved_access_disabled


@pytest.mark.usefixtures("restore_root_logging")
def test_configure_logging_routes_everything_through_the_guard() -> None:
    configure_logging("WARNING")
    root = logging.getLogger()
    assert len(root.handlers) == 1
    assert isinstance(root.handlers[0].formatter, JsonLogFormatter)
    assert root.level == logging.WARNING
    assert logging.getLogger("uvicorn.error").propagate
    assert logging.getLogger("uvicorn.access").disabled, "raw-path access log is disabled"
