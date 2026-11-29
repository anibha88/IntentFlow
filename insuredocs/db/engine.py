"""Database engine and connectivity check (spec S3.2)."""

from __future__ import annotations

import logging

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import ExceptionContext
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from insuredocs.config import Settings

logger = logging.getLogger(__name__)


def create_db_engine(settings: Settings, *, application_name: str = "insuredocs") -> Engine:
    """Create the SQLAlchemy engine.

    ``hide_parameters`` keeps bound values (which may be document text) out of
    exception messages. ``application_name`` identifies the process in
    ``pg_stat_activity``. The pg8000 ``timeout`` is a socket timeout for the whole
    connection, not only for connecting (see ``Settings.database_socket_timeout_seconds``).
    """
    engine = create_engine(
        settings.database_url(),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "timeout": settings.database_socket_timeout_seconds,
            "application_name": application_name,
        },
    )
    event.listen(engine, "handle_error", _network_errors_as_disconnects)
    event.listen(engine, "checkout", _end_pre_ping_transaction)
    return engine


def _end_pre_ping_transaction(
    dbapi_connection: DBAPIConnection, _record: object, _proxy: object
) -> None:
    """Hand out pooled connections outside any transaction (ADR-0001).

    ``pool_pre_ping`` checks a reused connection with ``SELECT 1``. pg8000 opens a
    transaction implicitly for it and SQLAlchemy does not end it, so the connection
    would be handed out mid-transaction: work would silently join the ping's transaction
    and autocommit (needed for statements such as ``VACUUM`` or
    ``CREATE INDEX CONCURRENTLY``) would fail. Checkout runs after the ping. pg8000's
    ``rollback`` is a no-op without a round trip when no transaction is open.
    """
    dbapi_connection.rollback()


def _network_errors_as_disconnects(context: ExceptionContext) -> BaseException | None:
    """Report driver network failures as SQLAlchemy ``OperationalError`` (ADR-0001).

    pg8000 raises plain ``OSError`` (for example ``TimeoutError`` when the socket
    timeout expires mid-statement), which is not a SQLAlchemy exception. Callers would
    have to know about it, and the pool would keep the broken connection. This marks the
    connection invalidated and raises ``OperationalError`` instead, so every database
    failure is a ``SQLAlchemyError``. Parameters are hidden, as for all engine errors.
    """
    original = context.original_exception
    if not isinstance(original, OSError):
        return None
    context.is_disconnect = True
    return OperationalError(
        context.statement,
        context.parameters,
        original,
        hide_parameters=True,
        connection_invalidated=True,
    )


def database_is_reachable(engine: Engine) -> bool:
    """Return True if ``SELECT 1`` succeeds. Failures are logged by error type only."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.warning(
            "database check failed",
            extra={"event": "db.check", "outcome": "failed", "error_type": type(exc).__name__},
        )
        return False
    return True
