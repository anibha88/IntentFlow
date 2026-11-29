"""Fixtures for tests against the ephemeral PostgreSQL in deploy/compose.test.yaml.

``make test-integration`` starts the database and exports ``INSUREDOCS_DATABASE_*`` for
its **superuser**. Without those variables the tests are skipped, unless
``INSUREDOCS_REQUIRE_INTEGRATION=1`` (set in CI), in which case they fail.

Each session sets up the database the way the stack does (spec S12.5, S16.3):

1. as the superuser, reset the ``public`` schema (test databases only) and run
   :func:`insuredocs.db.roles.bootstrap_roles`, the code used by
   ``insuredocs-db-bootstrap``;
2. as ``insuredocs_migrator``, run the migrations;
3. hand tests the ``insuredocs_app`` role by default (``connection``, ``app_engine``),
   so every test exercises the application's real privileges.

Each ``connection`` test runs inside a transaction that is rolled back.
"""

from __future__ import annotations

import os
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from alembic import command
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from insuredocs.config import ConfigError, Settings, load_settings
from insuredocs.db.engine import create_db_engine
from insuredocs.db.errors import server_error
from insuredocs.db.migrate import alembic_config
from insuredocs.db.roles import APP_ROLE, MIGRATOR_ROLE, bootstrap_roles

ROLE_PASSWORDS = {
    MIGRATOR_ROLE: secrets.token_urlsafe(24),
    APP_ROLE: secrets.token_urlsafe(24),
}


@contextmanager
def violates(pattern: str) -> Iterator[None]:
    """Expect an integrity violation (SQLSTATE class 23) whose message matches ``pattern``.

    Classifies by SQLSTATE rather than exception class (see insuredocs.db.errors).
    """
    with pytest.raises(DBAPIError) as info:
        yield
    error = server_error(info.value)
    assert error.is_integrity_violation, f"expected SQLSTATE class 23, got {error.sqlstate}"
    assert re.search(pattern, str(info.value)), f"{pattern!r} not in the error"


def role_settings(superuser: Settings, role: str, password: str) -> Settings:
    return superuser.model_copy(
        update={"database_user": role, "database_password": SecretStr(password)}
    )


@pytest.fixture(scope="session")
def superuser_settings() -> Settings:
    try:
        settings = load_settings(secrets_dir=None)
    except ConfigError as exc:
        if os.environ.get("INSUREDOCS_REQUIRE_INTEGRATION") == "1":
            pytest.fail(f"integration database not configured: {exc}")
        pytest.skip("integration database not configured; run `make test-integration`")
    # The session fixture drops the public schema. Refuse anything but the private
    # database created for this run by scripts/run_integration_tests.py.
    run_id = os.environ.get("INSUREDOCS_TEST_RUN_ID")
    expected = f"insuredocs_test_{run_id}" if run_id else None
    if expected is None or settings.database_name != expected:
        pytest.fail(
            "integration tests reset the database schema and only run against the private "
            "database created by `make test-integration`"
        )
    return settings


@pytest.fixture(scope="session")
def superuser_engine(superuser_settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(superuser_settings, application_name="tests-superuser")
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def bootstrapped(superuser_settings: Settings, superuser_engine: Engine) -> None:
    with superuser_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    bootstrap_roles(
        superuser_engine,
        database=superuser_settings.database_name,
        migrator_password=ROLE_PASSWORDS[MIGRATOR_ROLE],
        app_password=ROLE_PASSWORDS[APP_ROLE],
    )


@pytest.fixture(scope="session")
def migrator_settings(superuser_settings: Settings, bootstrapped: None) -> Settings:
    return role_settings(superuser_settings, MIGRATOR_ROLE, ROLE_PASSWORDS[MIGRATOR_ROLE])


@pytest.fixture(scope="session")
def app_settings(superuser_settings: Settings, bootstrapped: None) -> Settings:
    return role_settings(superuser_settings, APP_ROLE, ROLE_PASSWORDS[APP_ROLE])


@pytest.fixture(scope="session")
def migrated(migrator_settings: Settings) -> Iterator[Engine]:
    """Schema at head, migrated by the migrator. Yields the owner's engine."""
    engine = create_db_engine(migrator_settings, application_name="tests-migrator")
    config = alembic_config(migrator_settings.database_url())
    command.upgrade(config, "head")
    yield engine
    command.downgrade(config, "base")
    engine.dispose()


@pytest.fixture(scope="session")
def app_engine(migrated: Engine, app_settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(app_settings, application_name="tests-app")
    yield engine
    engine.dispose()


@pytest.fixture
def connection(app_engine: Engine) -> Iterator[Connection]:
    """A rolled-back connection as the application role."""
    with app_engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


@pytest.fixture
def owner_connection(migrated: Engine) -> Iterator[Connection]:
    """A rolled-back connection as the schema owner (migrator)."""
    with migrated.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
