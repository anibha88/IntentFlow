"""Classify database errors by SQLSTATE, independently of the driver (ADR-0001).

The pg8000 driver reports every server error as one DB-API exception class (through
SQLAlchemy, ``ProgrammingError``), so the exception class cannot tell a constraint
violation from a syntax error. The SQLSTATE code sent by PostgreSQL can, and it is more
precise. Use :func:`server_error` instead of catching ``IntegrityError``.

Only the code and the constraint name are extracted. The server's message and detail
are never returned: the detail of a constraint violation contains the failing row,
which can include document text.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

#: SQLSTATE class 23: integrity constraint violation (unique, foreign key, check, not null).
INTEGRITY_CONSTRAINT_VIOLATION: Final = "23"
INSUFFICIENT_PRIVILEGE: Final = "42501"
INVALID_PASSWORD: Final = "28P01"  # noqa: S105 - SQLSTATE code name, not a password


@dataclass(frozen=True)
class ServerError:
    """The parts of a PostgreSQL error that are safe to log and to branch on."""

    sqlstate: str | None
    constraint: str | None

    @property
    def is_integrity_violation(self) -> bool:
        return self.sqlstate is not None and self.sqlstate.startswith(
            INTEGRITY_CONSTRAINT_VIOLATION
        )


def _fields(exc: BaseException) -> dict[str, Any]:
    original = getattr(exc, "orig", None) or exc
    args = getattr(original, "args", ())
    # pg8000 passes the server's error fields as a dict keyed by protocol field codes
    # ("C" SQLSTATE, "n" constraint name).
    if args and isinstance(args[0], dict):
        return args[0]
    return {}


def server_error(exc: BaseException) -> ServerError:
    """SQLSTATE and constraint name of a database error; ``None`` fields if unavailable."""
    fields = _fields(exc)
    sqlstate = fields.get("C")
    constraint = fields.get("n")
    return ServerError(
        sqlstate=sqlstate if isinstance(sqlstate, str) else None,
        constraint=constraint if isinstance(constraint, str) else None,
    )
