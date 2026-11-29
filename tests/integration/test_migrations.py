"""Migrations apply and revert cleanly and match the models (plan FND-05)."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from insuredocs.config import Settings, load_settings
from insuredocs.db.migrate import alembic_config, main
from insuredocs.db.models import TENANT_SCOPED_TABLES, Base

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "alembic_version",
    "tenant",
    "collection",
    "principal",
    "role_assignment",
    "source",
    "document",
    "document_version",
    "block",
    "chunk",
    "relation",
    "ingestion_event",
    "audit_event",
}


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def _audit_function_exists(engine: Engine) -> bool:
    with engine.connect() as connection:
        found = connection.execute(
            text("SELECT 1 FROM pg_proc WHERE proname = 'audit_event_reject_change'")
        ).first()
    return found is not None


def test_upgrade_downgrade_upgrade(settings: Settings, migrated: Engine) -> None:
    config = alembic_config(settings.database_url())
    assert _tables(migrated) == EXPECTED_TABLES
    assert _audit_function_exists(migrated)

    command.downgrade(config, "base")
    assert _tables(migrated) == {"alembic_version"}
    assert not _audit_function_exists(migrated)

    command.upgrade(config, "head")
    assert _tables(migrated) == EXPECTED_TABLES
    assert _audit_function_exists(migrated)


def test_models_match_migrated_schema(migrated: Engine) -> None:
    with migrated.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "compare_server_default": True}
        )
        differences = compare_metadata(context, Base.metadata)
    assert differences == []


def test_tenant_id_not_null_in_database(migrated: Engine) -> None:
    inspector = inspect(migrated)
    for table in TENANT_SCOPED_TABLES:
        columns = {column["name"]: column for column in inspector.get_columns(table)}
        assert "tenant_id" in columns, table
        assert columns["tenant_id"]["nullable"] is False, table


def test_migrate_cli_check_passes_at_head(
    migrated: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "insuredocs.db.migrate.load_settings", lambda: load_settings(secrets_dir=None)
    )
    assert main(["check"]) == 0
