"""Database integrity rules from spec S4 and plan FND-05.

Acceptance (plan FND-05): constraints reject a version without a document, a block
without a version, and an update to an audit row.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError, IntegrityError

pytestmark = pytest.mark.integration

HASH = "a" * 64


def _insert(connection: Connection, table: str, **values: Any) -> uuid.UUID:
    columns = ", ".join(values)
    params = ", ".join(f":{name}" for name in values)
    row = connection.execute(
        text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING id"),  # noqa: S608 - test-only, fixed table names
        values,
    ).one()
    return uuid.UUID(str(row[0]))


class World:
    """Two tenants, each with a collection, document, version, block and principal."""

    def __init__(self, connection: Connection) -> None:
        self.connection = connection
        self.tenant_a = _insert(connection, "tenant", name="tenant_a", synthetic=True)
        self.tenant_b = _insert(connection, "tenant", name="tenant_b", synthetic=True)
        self.collection_a = _insert(
            connection, "collection", tenant_id=self.tenant_a, name="a", visibility="private"
        )
        self.collection_b = _insert(
            connection, "collection", tenant_id=self.tenant_b, name="b", visibility="private"
        )
        self.document_a = self.document(self.tenant_a, self.collection_a)
        self.version_a = self.version(self.tenant_a, self.document_a)
        self.principal_a = _insert(
            connection, "principal", tenant_id=self.tenant_a, subject="a-analyst", display_name="A"
        )

    def document(self, tenant: uuid.UUID, collection: uuid.UUID, **extra: Any) -> uuid.UUID:
        values = {"doc_type": "circular", "title": "Synthetic circular", **extra}
        return _insert(
            self.connection, "document", tenant_id=tenant, collection_id=collection, **values
        )

    def version(self, tenant: uuid.UUID, document: uuid.UUID, **extra: Any) -> uuid.UUID:
        values = {"content_hash": HASH, **extra}
        return _insert(
            self.connection, "document_version", tenant_id=tenant, document_id=document, **values
        )

    def block(self, tenant: uuid.UUID, version: uuid.UUID, **extra: Any) -> uuid.UUID:
        values = {
            "kind": "paragraph",
            "ordinal": 0,
            "page_start": 1,
            "page_end": 1,
            "text": "synthetic text",
            **extra,
        }
        return _insert(self.connection, "block", tenant_id=tenant, version_id=version, **values)

    def audit(self) -> uuid.UUID:
        return _insert(
            self.connection,
            "audit_event",
            tenant_id=self.tenant_a,
            principal_id=self.principal_a,
            action="search",
        )


@pytest.fixture
def world(connection: Connection) -> World:
    return World(connection)


@pytest.fixture
def savepoint(connection: Connection) -> Iterator[None]:
    """Run the failing statement inside a savepoint so the test transaction survives."""
    nested = connection.begin_nested()
    yield
    if nested.is_active:
        nested.rollback()


def test_valid_rows_are_accepted(world: World) -> None:
    block = world.block(world.tenant_a, world.version_a)
    defaults = world.connection.execute(
        text(
            "SELECT version_status, status_provenance, ingestion_state "
            "FROM document_version WHERE id = :id"
        ),
        {"id": world.version_a},
    ).one()
    assert tuple(defaults) == ("unknown", "unknown", "discovered")
    assert block is not None


# --- Plan FND-05 acceptance -----------------------------------------------------------


@pytest.mark.usefixtures("savepoint")
def test_version_without_document_rejected(world: World) -> None:
    with pytest.raises(IntegrityError, match="fk_document_version_document_tenant"):
        world.version(world.tenant_a, uuid.uuid4())


@pytest.mark.usefixtures("savepoint")
def test_block_without_version_rejected(world: World) -> None:
    with pytest.raises(IntegrityError, match="fk_block_version_tenant"):
        world.block(world.tenant_a, uuid.uuid4())


@pytest.mark.usefixtures("savepoint")
def test_audit_update_rejected(world: World) -> None:
    audit_id = world.audit()
    with pytest.raises(DBAPIError, match="append-only: UPDATE"):
        world.connection.execute(
            text("UPDATE audit_event SET action = 'tampered' WHERE id = :id"), {"id": audit_id}
        )


@pytest.mark.usefixtures("savepoint")
def test_audit_delete_rejected(world: World) -> None:
    audit_id = world.audit()
    with pytest.raises(DBAPIError, match="append-only: DELETE"):
        world.connection.execute(text("DELETE FROM audit_event WHERE id = :id"), {"id": audit_id})


@pytest.mark.usefixtures("savepoint")
def test_audit_truncate_rejected(world: World) -> None:
    world.audit()
    with pytest.raises(DBAPIError, match="append-only: TRUNCATE"):
        world.connection.execute(text("TRUNCATE audit_event"))


def test_audit_insert_allowed(world: World) -> None:
    world.audit()
    count = world.connection.execute(text("SELECT count(*) FROM audit_event")).scalar_one()
    assert count == 1


# --- Tenant consistency ---------------------------------------------------------------


@pytest.mark.usefixtures("savepoint")
def test_document_cannot_use_another_tenants_collection(world: World) -> None:
    with pytest.raises(IntegrityError, match="fk_document_collection_tenant"):
        world.document(world.tenant_a, world.collection_b)


@pytest.mark.usefixtures("savepoint")
def test_version_cannot_cross_tenants(world: World) -> None:
    with pytest.raises(IntegrityError, match="fk_document_version_document_tenant"):
        world.version(world.tenant_b, world.document_a, content_hash="b" * 64)


@pytest.mark.usefixtures("savepoint")
def test_block_cannot_cross_tenants(world: World) -> None:
    with pytest.raises(IntegrityError, match="fk_block_version_tenant"):
        world.block(world.tenant_b, world.version_a)


@pytest.mark.usefixtures("savepoint")
def test_role_scope_must_be_in_principals_tenant(world: World) -> None:
    with pytest.raises(IntegrityError, match="fk_role_assignment_collection_tenant"):
        _insert(
            world.connection,
            "role_assignment",
            tenant_id=world.tenant_a,
            principal_id=world.principal_a,
            role="analyst",
            collection_id=world.collection_b,
        )


@pytest.mark.usefixtures("savepoint")
def test_tenant_id_required(world: World) -> None:
    with pytest.raises(IntegrityError, match="tenant_id"):
        _insert(world.connection, "collection", name="orphan", visibility="private")


@pytest.mark.usefixtures("savepoint")
def test_content_cannot_be_cascade_deleted(world: World) -> None:
    with pytest.raises(IntegrityError, match="fk_document_version_document_tenant"):
        world.connection.execute(
            text("DELETE FROM document WHERE id = :id"), {"id": world.document_a}
        )


# --- Value constraints ----------------------------------------------------------------


@pytest.mark.usefixtures("savepoint")
@pytest.mark.parametrize(
    ("table", "values", "constraint"),
    [
        ("document", {"doc_type": "commentary"}, "ck_document_doc_type"),
        ("version", {"version_status": "active"}, "ck_document_version_version_status"),
        ("version", {"ingestion_state": "done"}, "ck_document_version_ingestion_state"),
        ("version", {"content_hash": "not-a-hash"}, "ck_document_version_content_hash_sha256"),
        (
            "version",
            {"effective_from": "2026-01-01", "effective_to": "2026-01-01"},
            "ck_document_version_effective_interval",
        ),
        ("version", {"extraction_confidence": 1.5}, "ck_document_version_extraction_confidence"),
        ("block", {"kind": "footnote"}, "ck_block_kind"),
        ("block", {"provision_type": "advice"}, "ck_block_provision_type"),
        ("block", {"page_start": 3, "page_end": 2}, "ck_block_page_range"),
    ],
)
def test_check_constraints(
    world: World, table: str, values: dict[str, Any], constraint: str
) -> None:
    if table == "document":
        with pytest.raises(IntegrityError, match=constraint):
            world.document(world.tenant_a, world.collection_a, **values)
    elif table == "version":
        with pytest.raises(IntegrityError, match=constraint):
            world.version(world.tenant_a, world.document_a, **{"content_hash": "c" * 64, **values})
    else:
        with pytest.raises(IntegrityError, match=constraint):
            world.block(world.tenant_a, world.version_a, **values)


@pytest.mark.usefixtures("savepoint")
def test_same_bytes_are_one_version(world: World) -> None:
    with pytest.raises(IntegrityError, match="uq_document_version_document_id_content_hash"):
        world.version(world.tenant_a, world.document_a)


@pytest.mark.usefixtures("savepoint")
def test_source_approval_must_be_complete(world: World) -> None:
    with pytest.raises(IntegrityError, match="ck_source_approval_complete"):
        world.connection.execute(
            text(
                "INSERT INTO source (id, publisher, base_urls, terms_url, terms_summary, "
                "permitted_uses, approved_by) VALUES (gen_random_uuid(), 'p', "
                "ARRAY['https://example.org/'], 'https://example.org/terms', 't', "
                "ARRAY['benchmarking'], 'reviewer')"
            )
        )


@pytest.mark.usefixtures("savepoint")
def test_relation_type_and_self_link_rejected(world: World) -> None:
    with pytest.raises(IntegrityError, match="ck_relation_not_self"):
        _insert(
            world.connection,
            "relation",
            tenant_id=world.tenant_a,
            scope="version",
            from_id=world.version_a,
            to_id=world.version_a,
            type="supersedes",
            provenance="curated",
        )
