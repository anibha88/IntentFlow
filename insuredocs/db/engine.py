"""Database engine and connectivity check (spec S3.2)."""

from __future__ import annotations

import logging

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from insuredocs.config import Settings

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 5


def create_db_engine(settings: Settings, *, application_name: str = "insuredocs") -> Engine:
    """Create the SQLAlchemy engine.

    ``hide_parameters`` keeps bound values (which may be document text) out of
    exception messages. ``application_name`` identifies the process in
    ``pg_stat_activity``.
    """
    return create_engine(
        settings.database_url(),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "application_name": application_name,
        },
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
