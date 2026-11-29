"""Migrations apply and revert cleanly and match the models (plan FND-05)."""

from __future__ import annotations

import uuid

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, Engine, inspect, text
from sqlalchemy.exc import DBAPIError

from insuredocs.config import Settings
from insuredocs.db.errors import server_error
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
    "chunk_block",
    "relation",
    "ingestion_event",
    "audit_event",
}


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def _functions(engine: Engine) -> set[str]:
    with engine.connect() as connection:
        names = connection.execute(
            text(
                "SELECT p.proname FROM pg_proc AS p "
                "JOIN pg_namespace AS n ON n.oid = p.pronamespace WHERE n.nspname = 'public'"
            )
        ).scalars()
        return set(names)


MIGRATION_FUNCTIONS = {
    "audit_event_reject_change",
    "chunk_require_blocks",
    "block_ordinal_immutable",
}


def test_upgrade_downgrade_upgrade(migrator_settings: Settings, migrated: Engine) -> None:
    config = alembic_config(migrator_settings.database_url())
    assert _tables(migrated) == EXPECTED_TABLES
    assert _functions(migrated) == MIGRATION_FUNCTIONS

    command.downgrade(config, "base")
    assert _tables(migrated) == {"alembic_version"}
    assert _functions(migrated) == set()

    command.upgrade(config, "head")
    assert _tables(migrated) == EXPECTED_TABLES
    assert _functions(migrated) == MIGRATION_FUNCTIONS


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
    migrated: Engine, migrator_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("insuredocs.db.migrate.load_settings", lambda: migrator_settings)
    assert main(["check"]) == 0


def test_0002_moves_block_arrays_into_chunk_block_and_back(
    migrator_settings: Settings, migrated: Engine
) -> None:
    """Data written under 0001 survives the upgrade and the downgrade, in block order."""
    config = alembic_config(migrator_settings.database_url())
    command.downgrade(config, "0001")
    try:
        with migrated.begin() as connection:
            ids = connection.execute(
                text(
                    """
                    WITH t AS (INSERT INTO tenant (name, synthetic) VALUES ('m', true)
                               RETURNING id),
                         c AS (INSERT INTO collection (tenant_id, name, visibility)
                               SELECT id, 'c', 'private' FROM t RETURNING id, tenant_id),
                         d AS (INSERT INTO document (tenant_id, collection_id, doc_type, title)
                               SELECT tenant_id, id, 'circular', 'd' FROM c
                               RETURNING id, tenant_id),
                         v AS (INSERT INTO document_version (tenant_id, document_id, content_hash)
                               SELECT tenant_id, id, repeat('f', 64) FROM d
                               RETURNING id, tenant_id)
                    SELECT v.id, v.tenant_id FROM v
                    """
                )
            ).one()
            version_id, tenant_id = ids
            blocks = [
                connection.execute(
                    text(
                        "INSERT INTO block (tenant_id, version_id, kind, ordinal, page_start, "
                        "page_end, text) VALUES (:t, :v, 'paragraph', :o, 1, 1, 'x') "
                        "RETURNING id"
                    ),
                    {"t": tenant_id, "v": version_id, "o": ordinal},
                ).scalar_one()
                for ordinal in (0, 1, 2)
            ]
            # Array out of reading order, with a duplicate: both must be normalised.
            stored = [blocks[2], blocks[0], blocks[2]]
            chunk_id = connection.execute(
                text(
                    "INSERT INTO chunk (tenant_id, version_id, block_ids, text, "
                    "context_prefix, token_count) VALUES (:t, :v, :b, 'x', 'p', 1) "
                    "RETURNING id"
                ),
                {"t": tenant_id, "v": version_id, "b": stored},
            ).scalar_one()

        command.upgrade(config, "0002")
        with migrated.connect() as connection:
            members = connection.execute(
                text("SELECT block_id FROM chunk_block WHERE chunk_id = :c"), {"c": chunk_id}
            ).scalars()
            assert set(members) == {blocks[0], blocks[2]}

        command.downgrade(config, "0001")
        with migrated.connect() as connection:
            restored = connection.execute(
                text("SELECT block_ids FROM chunk WHERE id = :c"), {"c": chunk_id}
            ).scalar_one()
        assert restored == [blocks[0], blocks[2]]  # ordered by block.ordinal
    finally:
        command.downgrade(config, "base")
        command.upgrade(config, "head")


def _seed_0001_chunk(connection: Connection, members: str) -> tuple[uuid.UUID, list[uuid.UUID]]:
    """Under schema 0001, create two versions with one block each and a chunk of version A.

    ``members`` picks the chunk's ``block_ids`` array: ``"missing"`` (a block that does
    not exist) or ``"other_version"`` (version B's block).
    """
    tenant = connection.execute(
        text("INSERT INTO tenant (name, synthetic) VALUES ('bad', true) RETURNING id")
    ).scalar_one()
    collection = connection.execute(
        text(
            "INSERT INTO collection (tenant_id, name, visibility) "
            "VALUES (:t, 'c', 'private') RETURNING id"
        ),
        {"t": tenant},
    ).scalar_one()
    document = connection.execute(
        text(
            "INSERT INTO document (tenant_id, collection_id, doc_type, title) "
            "VALUES (:t, :c, 'circular', 'd') RETURNING id"
        ),
        {"t": tenant, "c": collection},
    ).scalar_one()
    versions = [
        connection.execute(
            text(
                "INSERT INTO document_version (tenant_id, document_id, content_hash) "
                "VALUES (:t, :d, :h) RETURNING id"
            ),
            {"t": tenant, "d": document, "h": letter * 64},
        ).scalar_one()
        for letter in ("a", "b")
    ]
    blocks = [
        connection.execute(
            text(
                "INSERT INTO block (tenant_id, version_id, kind, ordinal, page_start, "
                "page_end, text) VALUES (:t, :v, 'paragraph', 0, 1, 1, 'x') RETURNING id"
            ),
            {"t": tenant, "v": version},
        ).scalar_one()
        for version in versions
    ]
    bad_member = uuid.uuid4() if members == "missing" else blocks[1]
    stored = [blocks[0], bad_member]
    chunk = connection.execute(
        text(
            "INSERT INTO chunk (tenant_id, version_id, block_ids, text, context_prefix, "
            "token_count) VALUES (:t, :v, :b, 'x', 'p', 1) RETURNING id"
        ),
        {"t": tenant, "v": versions[0], "b": stored},
    ).scalar_one()
    return chunk, stored


@pytest.mark.parametrize("members", ["missing", "other_version"])
def test_0002_refuses_invalid_block_arrays_and_loses_nothing(
    migrator_settings: Settings, migrated: Engine, members: str
) -> None:
    """Invalid array data stops the upgrade; schema and data stay exactly at 0001."""
    config = alembic_config(migrator_settings.database_url())
    command.downgrade(config, "0001")
    try:
        with migrated.begin() as connection:
            chunk, stored = _seed_0001_chunk(connection, members)

        with pytest.raises(DBAPIError) as info:
            command.upgrade(config, "0002")
        error = server_error(info.value)
        assert error.is_integrity_violation
        assert error.constraint == "fk_chunk_block_block_version_tenant"

        with migrated.connect() as connection:
            version = connection.execute(text("SELECT version_num FROM alembic_version"))
            assert version.scalar_one() == "0001"
            kept = connection.execute(
                text("SELECT block_ids FROM chunk WHERE id = :c"), {"c": chunk}
            ).scalar_one()
        assert kept == stored
    finally:
        with migrated.begin() as connection:
            connection.execute(text("DELETE FROM chunk"))
            for table in ("block", "document_version", "document", "collection", "tenant"):
                connection.execute(text(f"DELETE FROM {table}"))  # noqa: S608 - fixed names
        command.downgrade(config, "base")
        command.upgrade(config, "head")
