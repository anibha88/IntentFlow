"""PostgreSQL driver behaviour the application relies on (pg8000; ADR-0001).

Covers what changed with the move from psycopg to pg8000: error classification by
SQLSTATE, the socket-timeout semantics, and connection-pool recovery. Transactions,
savepoints and deferred constraints are exercised by test_constraints.py.
"""

from __future__ import annotations

import gc
import uuid
import warnings

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, OperationalError

from insuredocs.config import Settings
from insuredocs.db.engine import create_db_engine, database_is_reachable
from insuredocs.db.errors import server_error
from insuredocs.db.roles import APP_ROLE

pytestmark = pytest.mark.integration


def test_constraint_violation_is_classified_without_row_content(app_engine: Engine) -> None:
    marker = f"row-content-{uuid.uuid4()}"
    with app_engine.connect() as connection, pytest.raises(DBAPIError) as info:
        connection.execute(
            text("INSERT INTO tenant (name, synthetic) VALUES (:n, true), (:n, true)"),
            {"n": marker},
        )
    error = server_error(info.value)
    assert error.sqlstate == "23505"
    assert error.constraint == "uq_tenant_name"
    assert error.is_integrity_violation
    assert marker not in repr(error), "the server's detail (failing row) is not extracted"


def test_non_server_errors_have_no_sqlstate() -> None:
    assert server_error(ValueError("x")).sqlstate is None


def test_pool_recovers_after_server_closes_connections(
    app_engine: Engine, superuser_engine: Engine
) -> None:
    with app_engine.connect() as connection:
        connection.execute(text("SELECT 1"))  # leaves a pooled connection behind
    with superuser_engine.begin() as connection:
        terminated = connection.execute(
            text(
                "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity "
                "WHERE usename = :app AND pid <> pg_backend_pid()"
            ),
            {"app": APP_ROLE},
        ).scalar_one()
    assert terminated >= 1
    # pool_pre_ping detects the dead pooled connection and replaces it.
    assert database_is_reachable(app_engine)
    with app_engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1


def test_socket_timeout_bounds_every_statement(app_settings: Settings) -> None:
    """pg8000's timeout is not connect-only: a longer statement fails (ADR-0001).

    The driver raises ``TimeoutError``; the engine reports it as an invalidated
    ``OperationalError`` so callers only handle SQLAlchemy exceptions.
    """
    engine = create_db_engine(
        app_settings.model_copy(update={"database_socket_timeout_seconds": 1.0}),
        application_name="tests-timeout",
    )
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar_one() == 1
        with engine.connect() as connection, pytest.raises(OperationalError) as info:
            connection.execute(text("SELECT pg_sleep(3)"))
        assert info.value.connection_invalidated
        assert isinstance(info.value.orig, TimeoutError)
        # The broken connection is discarded; the engine keeps working.
        assert database_is_reachable(engine)
    finally:
        engine.dispose()
        # Known pg8000 behaviour (ADR-0001): after a socket timeout its buffered stream
        # stays referenced by the exception's traceback, so the socket is released at
        # the next garbage collection with a ResourceWarning. Collect here, so the
        # warning cannot surface in whichever later test triggers the collection.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)
            gc.collect()


def test_reused_pooled_connection_is_outside_a_transaction(app_engine: Engine) -> None:
    """Regression: pg8000 pre-ping left reused connections inside a transaction.

    VACUUM refuses to run inside a transaction block, so it fails if the connection was
    handed out mid-transaction. (The app role does not own the table, so PostgreSQL only
    warns and skips it; the transaction-block check comes first.)
    """
    for _ in range(3):  # later iterations reuse the pooled, pre-pinged connection
        with app_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    autocommit = app_engine.execution_options(isolation_level="AUTOCOMMIT")
    with autocommit.connect() as connection:
        connection.execute(text("VACUUM chunk"))
