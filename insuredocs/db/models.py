"""Core data model (plan FND-05; spec S4).

Conventions (documented in docs/data-model.md):

* Every content-bearing table has a non-null ``tenant_id``. Child rows reference their
  parent through a composite foreign key ``(parent_id, tenant_id)``, so a row can never
  point at a parent in another tenant.
* Enumerations are ``text`` columns with named ``CHECK`` constraints, so values can be
  extended by a migration without altering PostgreSQL enum types.
* Foreign keys use ``ON DELETE RESTRICT``: content is never removed by cascade, and
  versions are never overwritten (spec S6.2).
* ``audit_event`` is append-only. Triggers in the migration reject UPDATE, DELETE and
  TRUNCATE for every role.

The migration in ``insuredocs/db/migrations/versions`` is the source of truth for the
schema. These models must match it; ``tests/integration/test_migrations.py`` checks that.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Final

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION: Final = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# --- Enumerations (spec S4, S8.2, S9.1, S12.1) ----------------------------------------

DOC_TYPES: Final = (
    "regulation",
    "circular",
    "guideline",
    "master_circular",
    "product_wording",
    "prospectus",
    "endorsement",
    "customer_information_sheet",
    "other",
)
VERSION_STATUSES: Final = ("in_force", "superseded", "withdrawn", "amended_in_part", "unknown")
STATUS_PROVENANCES: Final = ("curated", "extracted_unreviewed", "unknown")
PROVISION_TYPES: Final = (
    "definition",
    "coverage_benefit",
    "exclusion",
    "waiting_period",
    "sub_limit",
    "co_payment",
    "deductible",
    "condition",
    "claims_procedure",
    "endorsement_change",
    "schedule_table",
    "regulatory_requirement",
    "other",
)
INGESTION_STATES: Final = (
    "discovered",
    "fetched",
    "validated",
    "extracted",
    "structured",
    "enriched",
    "indexed",
    "rejected",
    "failed",
    "quarantined",
)
INGESTION_STAGES: Final = (
    "fetch",
    "validate",
    "language",
    "extract",
    "structure",
    "enrich",
    "chunk",
    "embed",
    "index",
)
INGESTION_OUTCOMES: Final = ("succeeded", "failed", "rejected", "quarantined")
BLOCK_KINDS: Final = ("paragraph", "list_item", "heading", "table", "table_row_group")
COLLECTION_VISIBILITIES: Final = ("private", "shared")
ROLES: Final = ("analyst", "collection_admin", "platform_operator", "auditor")
RELATION_SCOPES: Final = ("document", "version", "block")
RELATION_PROVENANCES: Final = ("curated", "extracted", "inferred")
RELATION_TYPES: Final = (
    # Version and document relations (spec S8.2).
    "supersedes",
    "amends",
    "amended_by",
    "consolidates",
    "endorsement_of",
    "revision_of",
    "references",
    # Clause relations (spec S9.1).
    "uses_definition",
    "subject_to",
    "cross_reference",
    "excludes",
    "limits",
    "modified_by",
    "implements",
    "required_by",
)


def in_values(column: str, values: tuple[str, ...]) -> str:
    """SQL check expression restricting ``column`` to ``values``."""
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, server_default=sql_text("gen_random_uuid()"))


def _created_at() -> Mapped[dt.datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def _tenant_fk(table: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id"], ["tenant.id"], ondelete="RESTRICT", name=f"fk_{table}_tenant_id_tenant"
    )


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: dict[Any, Any] = {  # noqa: RUF012
        uuid.UUID: Uuid,
        str: Text,
        dt.datetime: DateTime(timezone=True),
        dt.date: Date,
        int: Integer,
        float: Float,
        bool: Boolean,
    }


# --- Tenancy and access ---------------------------------------------------------------


class Tenant(Base):
    __tablename__ = "tenant"
    __table_args__ = (UniqueConstraint("name"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str]
    synthetic: Mapped[bool]
    created_at: Mapped[dt.datetime] = _created_at()


class Collection(Base):
    __tablename__ = "collection"
    __table_args__ = (
        _tenant_fk("collection"),
        UniqueConstraint("tenant_id", "name"),
        UniqueConstraint("id", "tenant_id"),
        CheckConstraint(in_values("visibility", COLLECTION_VISIBILITIES), name="visibility"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    name: Mapped[str]
    visibility: Mapped[str]
    created_at: Mapped[dt.datetime] = _created_at()


class Principal(Base):
    __tablename__ = "principal"
    __table_args__ = (
        _tenant_fk("principal"),
        UniqueConstraint("subject"),
        UniqueConstraint("id", "tenant_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    # Stable identifier from the identity provider (spec S12.2).
    subject: Mapped[str]
    display_name: Mapped[str]
    created_at: Mapped[dt.datetime] = _created_at()


class RoleAssignment(Base):
    """A role for a principal, scoped to its whole tenant or to one collection."""

    __tablename__ = "role_assignment"
    __table_args__ = (
        _tenant_fk("role_assignment"),
        ForeignKeyConstraint(
            ["principal_id", "tenant_id"],
            ["principal.id", "principal.tenant_id"],
            ondelete="RESTRICT",
            name="fk_role_assignment_principal_tenant",
        ),
        ForeignKeyConstraint(
            ["collection_id", "tenant_id"],
            ["collection.id", "collection.tenant_id"],
            ondelete="RESTRICT",
            name="fk_role_assignment_collection_tenant",
        ),
        UniqueConstraint(
            "principal_id", "role", "collection_id", postgresql_nulls_not_distinct=True
        ),
        CheckConstraint(in_values("role", ROLES), name="role"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    principal_id: Mapped[uuid.UUID]
    role: Mapped[str]
    # NULL means the assignment covers the principal's whole tenant.
    collection_id: Mapped[uuid.UUID | None]
    created_at: Mapped[dt.datetime] = _created_at()


# --- Sources and documents ------------------------------------------------------------


class Source(Base):
    """Approved document source (spec S5). Global: not owned by a tenant."""

    __tablename__ = "source"
    __table_args__ = (
        CheckConstraint("(approved_by IS NULL) = (approved_on IS NULL)", name="approval_complete"),
        CheckConstraint("cardinality(base_urls) >= 1", name="base_urls_not_empty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    publisher: Mapped[str]
    base_urls: Mapped[list[str]] = mapped_column(ARRAY(Text))
    terms_url: Mapped[str]
    terms_summary: Mapped[str]
    permitted_uses: Mapped[list[str]] = mapped_column(ARRAY(Text))
    approved_by: Mapped[str | None]
    approved_on: Mapped[dt.date | None]
    created_at: Mapped[dt.datetime] = _created_at()


class Document(Base):
    """A work, across all its versions (spec S4)."""

    __tablename__ = "document"
    __table_args__ = (
        _tenant_fk("document"),
        ForeignKeyConstraint(
            ["collection_id", "tenant_id"],
            ["collection.id", "collection.tenant_id"],
            ondelete="RESTRICT",
            name="fk_document_collection_tenant",
        ),
        UniqueConstraint("id", "tenant_id"),
        CheckConstraint(in_values("doc_type", DOC_TYPES), name="doc_type"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    collection_id: Mapped[uuid.UUID]
    doc_type: Mapped[str]
    title: Mapped[str]
    issuer: Mapped[str | None]
    # Circular reference numbers, product identifiers and similar (spec S4).
    identifiers: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=sql_text("'{}'::jsonb")
    )
    created_at: Mapped[dt.datetime] = _created_at()


class DocumentVersion(Base):
    """One version of a document: the logical document (spec S4, OQ8 default)."""

    __tablename__ = "document_version"
    __table_args__ = (
        _tenant_fk("document_version"),
        ForeignKeyConstraint(
            ["document_id", "tenant_id"],
            ["document.id", "document.tenant_id"],
            ondelete="RESTRICT",
            name="fk_document_version_document_tenant",
        ),
        ForeignKeyConstraint(
            ["source_id"], ["source.id"], ondelete="RESTRICT", name="fk_document_version_source"
        ),
        UniqueConstraint("id", "tenant_id"),
        UniqueConstraint("document_id", "content_hash"),
        CheckConstraint(in_values("version_status", VERSION_STATUSES), name="version_status"),
        CheckConstraint(
            in_values("status_provenance", STATUS_PROVENANCES), name="status_provenance"
        ),
        CheckConstraint(in_values("ingestion_state", INGESTION_STATES), name="ingestion_state"),
        CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL OR effective_to > effective_from",
            name="effective_interval",
        ),
        CheckConstraint(
            "extraction_confidence IS NULL OR "
            "(extraction_confidence >= 0 AND extraction_confidence <= 1)",
            name="extraction_confidence_range",
        ),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="content_hash_sha256"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    document_id: Mapped[uuid.UUID]
    # Lower-case hex SHA-256 of the stored bytes.
    content_hash: Mapped[str]
    # NULL for synthetic documents, which have no external source (spec S15.1).
    source_id: Mapped[uuid.UUID | None]
    source_url: Mapped[str | None]
    retrieved_at: Mapped[dt.datetime | None]
    language: Mapped[str | None]
    issue_date: Mapped[dt.date | None]
    effective_from: Mapped[dt.date | None]
    effective_to: Mapped[dt.date | None]
    version_status: Mapped[str] = mapped_column(server_default=sql_text("'unknown'"))
    status_provenance: Mapped[str] = mapped_column(server_default=sql_text("'unknown'"))
    # 0..1; NULL until extraction has run (spec S7.3).
    extraction_confidence: Mapped[float | None]
    ingestion_state: Mapped[str] = mapped_column(server_default=sql_text("'discovered'"))
    pipeline_version: Mapped[str | None]
    created_at: Mapped[dt.datetime] = _created_at()


class Block(Base):
    """Smallest citable unit (spec S4, S7.1)."""

    __tablename__ = "block"
    __table_args__ = (
        _tenant_fk("block"),
        ForeignKeyConstraint(
            ["version_id", "tenant_id"],
            ["document_version.id", "document_version.tenant_id"],
            ondelete="RESTRICT",
            name="fk_block_version_tenant",
        ),
        UniqueConstraint("version_id", "ordinal"),
        # Target of chunk_block's composite foreign key (same version, same tenant).
        UniqueConstraint("id", "version_id", "tenant_id"),
        CheckConstraint(in_values("kind", BLOCK_KINDS), name="kind"),
        CheckConstraint(
            "provision_type IS NULL OR " + in_values("provision_type", PROVISION_TYPES),
            name="provision_type",
        ),
        CheckConstraint("ordinal >= 0", name="ordinal_non_negative"),
        CheckConstraint("page_start >= 1 AND page_end >= page_start", name="page_range"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    version_id: Mapped[uuid.UUID]
    kind: Mapped[str]
    section_path: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=sql_text("'{}'::text[]")
    )
    ordinal: Mapped[int]
    page_start: Mapped[int]
    page_end: Mapped[int]
    bbox: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    text: Mapped[str]
    table_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    provision_type: Mapped[str | None]
    defined_terms_used: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=sql_text("'{}'::text[]")
    )
    pipeline_version: Mapped[str | None]
    created_at: Mapped[dt.datetime] = _created_at()


class Chunk(Base):
    """Retrieval unit made of one or more whole blocks (spec S4, S7.5).

    The spec S4 field ``block_ids`` is stored as rows of :class:`ChunkBlock`, so every
    member block is a real foreign key (migration 0002). A deferred constraint trigger
    rejects, at commit, any chunk left without blocks.
    """

    __tablename__ = "chunk"
    __table_args__ = (
        _tenant_fk("chunk"),
        ForeignKeyConstraint(
            ["version_id", "tenant_id"],
            ["document_version.id", "document_version.tenant_id"],
            ondelete="RESTRICT",
            name="fk_chunk_version_tenant",
        ),
        # Target of chunk_block's composite foreign key (same version, same tenant).
        UniqueConstraint("id", "version_id", "tenant_id"),
        CheckConstraint("token_count >= 0", name="token_count_non_negative"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    version_id: Mapped[uuid.UUID]
    text: Mapped[str]
    context_prefix: Mapped[str]
    token_count: Mapped[int]
    embedding_model_version: Mapped[str | None]
    pipeline_version: Mapped[str | None]
    index_schema_version: Mapped[str | None]
    created_at: Mapped[dt.datetime] = _created_at()


class ChunkBlock(Base):
    """Membership of a block in a chunk: the spec S4 ``chunk.block_ids`` field.

    Both foreign keys include ``version_id`` and ``tenant_id``, so a chunk can only
    contain blocks of its own document version and tenant. A block appears at most once
    per chunk. Blocks are ordered within a chunk by ``block.ordinal``; no separate
    position is stored, because chunks are built from whole blocks of one version in
    reading order (spec S7.5) and a second ordering could contradict the first.
    """

    __tablename__ = "chunk_block"
    __table_args__ = (
        _tenant_fk("chunk_block"),
        ForeignKeyConstraint(
            ["chunk_id", "version_id", "tenant_id"],
            ["chunk.id", "chunk.version_id", "chunk.tenant_id"],
            ondelete="RESTRICT",
            name="fk_chunk_block_chunk_version_tenant",
        ),
        ForeignKeyConstraint(
            ["block_id", "version_id", "tenant_id"],
            ["block.id", "block.version_id", "block.tenant_id"],
            ondelete="RESTRICT",
            name="fk_chunk_block_block_version_tenant",
        ),
        # Finds the chunks that contain a block: citation mapping and the RESTRICT check
        # when a block is deleted.
        Index("ix_chunk_block_block_id", "block_id"),
    )

    chunk_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    block_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[uuid.UUID]
    version_id: Mapped[uuid.UUID]


class Relation(Base):
    """Link between documents, versions or blocks (spec S8.2, S9.1).

    ``from_id`` and ``to_id`` refer to rows of the table named by ``scope``, so they have
    no foreign keys. ``tenant_id`` is the tenant that owns the ``from`` side.
    """

    __tablename__ = "relation"
    __table_args__ = (
        _tenant_fk("relation"),
        UniqueConstraint("scope", "from_id", "to_id", "type"),
        CheckConstraint(in_values("scope", RELATION_SCOPES), name="scope"),
        CheckConstraint(in_values("type", RELATION_TYPES), name="type"),
        CheckConstraint(in_values("provenance", RELATION_PROVENANCES), name="provenance"),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="confidence_range"
        ),
        CheckConstraint("from_id <> to_id", name="not_self"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    scope: Mapped[str]
    from_id: Mapped[uuid.UUID]
    to_id: Mapped[uuid.UUID]
    type: Mapped[str]
    provenance: Mapped[str]
    confidence: Mapped[float | None]
    reviewed_by: Mapped[str | None]
    created_at: Mapped[dt.datetime] = _created_at()


# --- Ingestion and audit --------------------------------------------------------------


class IngestionEvent(Base):
    """One attempt of one pipeline stage for one version (spec S4, S6.1)."""

    __tablename__ = "ingestion_event"
    __table_args__ = (
        _tenant_fk("ingestion_event"),
        ForeignKeyConstraint(
            ["version_id", "tenant_id"],
            ["document_version.id", "document_version.tenant_id"],
            ondelete="RESTRICT",
            name="fk_ingestion_event_version_tenant",
        ),
        CheckConstraint(in_values("stage", INGESTION_STAGES), name="stage"),
        CheckConstraint(in_values("outcome", INGESTION_OUTCOMES), name="outcome"),
        CheckConstraint("attempt >= 1", name="attempt_positive"),
        CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at", name="finished_after_started"
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    version_id: Mapped[uuid.UUID]
    stage: Mapped[str]
    outcome: Mapped[str]
    reason: Mapped[str | None]
    attempt: Mapped[int]
    pipeline_version: Mapped[str | None]
    started_at: Mapped[dt.datetime]
    finished_at: Mapped[dt.datetime | None]


class AuditEvent(Base):
    """Append-only record of a request and the evidence returned (spec S12.5)."""

    __tablename__ = "audit_event"
    __table_args__ = (
        _tenant_fk("audit_event"),
        ForeignKeyConstraint(
            ["principal_id", "tenant_id"],
            ["principal.id", "principal.tenant_id"],
            ondelete="RESTRICT",
            name="fk_audit_event_principal_tenant",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    tenant_id: Mapped[uuid.UUID]
    principal_id: Mapped[uuid.UUID]
    action: Mapped[str]
    query_text: Mapped[str | None]
    as_of: Mapped[dt.date | None]
    returned_version_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid), server_default=sql_text("'{}'::uuid[]")
    )
    returned_block_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid), server_default=sql_text("'{}'::uuid[]")
    )
    response_status: Mapped[str | None]
    trace_id: Mapped[str | None]
    created_at: Mapped[dt.datetime] = _created_at()


#: Tables whose rows belong to a tenant (spec S4: "Every content-bearing table carries
#: tenant_id"). ``tenant`` itself and the global ``source`` registry are excluded.
TENANT_SCOPED_TABLES: Final = tuple(
    sorted(name for name, table in Base.metadata.tables.items() if "tenant_id" in table.columns)
)
