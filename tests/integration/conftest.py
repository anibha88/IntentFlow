"""Fixtures for tests against the ephemeral PostgreSQL in deploy/compose.test.yaml.

``make test-integration`` starts the database and exports ``INSUREDOCS_DATABASE_*``.
Without those variables the tests are skipped, unless ``INSUREDOCS_REQUIRE_INTEGRATION=1``
(set in CI), in which case they fail. The schema is migrated once per session and
reverted at the end; each test runs inside a transaction that is rolled back.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import Connection, Engine

from insuredocs.config import ConfigError, Settings, load_settings
from insuredocs.db.engine import create_db_engine
from insuredocs.db.migrate import alembic_config


@pytest.fixture(scope="session")
def settings() -> Settings:
    try:
        return load_settings(secrets_dir=None)
    except ConfigError as exc:
        if os.environ.get("INSUREDOCS_REQUIRE_INTEGRATION") == "1":
            pytest.fail(f"integration database not configured: {exc}")
        pytest.skip("integration database not configured; run `make test-integration`")


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(settings)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def migrated(settings: Settings, engine: Engine) -> Iterator[Engine]:
    config = alembic_config(settings.database_url())
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield engine
    command.downgrade(config, "base")


@pytest.fixture
def connection(migrated: Engine) -> Iterator[Connection]:
    with migrated.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
