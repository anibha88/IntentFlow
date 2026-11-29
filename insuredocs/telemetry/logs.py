"""Structured JSON logging with a field allowlist (plan FND-06; spec S16.1).

Spec S16.1 forbids document text, chunk text and model prompts in logs, and S16.3 forbids
secrets. The guard below works in layers so that one mistake does not leak content:

1. **Constant messages.** Only the message *template* (``record.msg``) is written.
   Interpolation arguments (``record.args``) are dropped, so
   ``logger.info("text %s", document_text)`` never writes the text. Ruff rule set ``G``
   additionally rejects f-strings and ``str.format`` in log calls at lint time.
2. **Field allowlist.** Extra fields are written only if their name is in
   :data:`ALLOWED_FIELDS` and their value is a scalar. Everything else is dropped and only
   the dropped field *names* are reported.
3. **Exceptions without messages.** Exception messages can carry content (for example SQL
   parameters), so only the exception type and the stack frame locations are written.
4. **Length caps.** Messages and string values are truncated.
"""

from __future__ import annotations

import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from typing import Any, Final

from opentelemetry import trace

#: Extra fields that may appear in log records. Values must be scalars and must never be
#: document text, chunk text, prompts, queries or secrets. Add names here deliberately,
#: with review, never dynamically.
ALLOWED_FIELDS: Final = frozenset(
    {
        "event",
        "component",
        "outcome",
        "error_type",
        "http_method",
        "http_route",
        "http_status_code",
        "duration_ms",
        "attempt",
        "stage",
        "tenant_id",
        "collection_id",
        "document_id",
        "version_id",
        "job_id",
        "config_file",
    }
)

MAX_MESSAGE_LENGTH: Final = 200
MAX_VALUE_LENGTH: Final = 128

# Attributes every LogRecord has; anything else on a record came from ``extra=``.
_STANDARD_ATTRIBUTES: Final = frozenset(
    vars(logging.LogRecord("", logging.INFO, "", 0, "", None, None)).keys()
    | {"message", "asctime", "taskName"}
)


def _truncate(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _scalar(value: object) -> bool:
    return value is None or isinstance(value, bool | int | float | str)


class JsonLogFormatter(logging.Formatter):
    """Format records as one JSON object per line, applying the guard described above."""

    def format(self, record: logging.LogRecord) -> str:
        template = record.msg if isinstance(record.msg, str) else type(record.msg).__name__
        entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": _truncate(template, MAX_MESSAGE_LENGTH),
        }
        if record.args:
            entry["args_dropped"] = True

        span_context = trace.get_current_span().get_span_context()
        if span_context.is_valid:
            entry["trace_id"] = format(span_context.trace_id, "032x")
            entry["span_id"] = format(span_context.span_id, "016x")

        dropped: list[str] = []
        for name, value in vars(record).items():
            if name in _STANDARD_ATTRIBUTES:
                continue
            if name in ALLOWED_FIELDS and _scalar(value):
                entry[name] = (
                    _truncate(value, MAX_VALUE_LENGTH) if isinstance(value, str) else value
                )
            else:
                dropped.append(name)
        if dropped:
            entry["dropped_fields"] = sorted(dropped)

        if record.exc_info and record.exc_info[0] is not None:
            exc_type, _, exc_tb = record.exc_info
            entry["error_type"] = f"{exc_type.__module__}.{exc_type.__qualname__}"
            entry["stack"] = [
                f"{frame.filename}:{frame.lineno} in {frame.name}"
                for frame in traceback.extract_tb(exc_tb)
            ]
        if record.stack_info:
            entry["stack_info_dropped"] = True

        return json.dumps(entry, ensure_ascii=False, separators=(",", ":"))


def configure_logging(level: str = "INFO") -> None:
    """Send all logging, including uvicorn's, through the JSON formatter on stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)

    # Uvicorn installs its own handlers and formats; route them through the root logger.
    # Its access log interpolates the raw path into the message, so it is disabled and
    # requests are logged by the API middleware with route templates instead.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
