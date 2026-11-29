"""Core data model (plan FND-05; spec S4).

Creates the tenancy, source, document, version, block, chunk, relation, ingestion-event
and audit-event tables, and makes ``audit_event`` append-only with triggers that reject
UPDATE, DELETE and TRUNCATE for every role (spec S12.5).

The downgrade drops every table and therefore all data. It exists for development and
tests; never run it against data you need.

Revision ID: 0001
Revises: (none)
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Raises for any UPDATE, DELETE or TRUNCATE on audit_event, whichever role runs it.
AUDIT_APPEND_ONLY_FUNCTION = """
CREATE FUNCTION audit_event_reject_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_event is append-only: % is not allowed', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$
"""


def upgrade() -> None:
    op.create_table(
        "source",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("publisher", sa.Text(), nullable=False),
        sa.Column("base_urls", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("terms_url", sa.Text(), nullable=False),
        sa.Column("terms_summary", sa.Text(), nullable=False),
        sa.Column("permitted_uses", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("approved_by", sa.Text(), nullable=True),
        sa.Column("approved_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(approved_by IS NULL) = (approved_on IS NULL)",
            name=op.f("ck_source_approval_complete"),
        ),
        sa.CheckConstraint(
            "cardinality(base_urls) >= 1", name=op.f("ck_source_base_urls_not_empty")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source")),
    )
    op.create_table(
        "tenant",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("synthetic", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tenant")),
        sa.UniqueConstraint("name", name=op.f("uq_tenant_name")),
    )
    op.create_table(
        "collection",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("visibility", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "visibility IN ('private', 'shared')", name=op.f("ck_collection_visibility")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_collection_tenant_id_tenant", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_collection")),
        sa.UniqueConstraint("id", "tenant_id", name=op.f("uq_collection_id_tenant_id")),
        sa.UniqueConstraint("tenant_id", "name", name=op.f("uq_collection_tenant_id_name")),
    )
    op.create_table(
        "principal",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_principal_tenant_id_tenant", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_principal")),
        sa.UniqueConstraint("id", "tenant_id", name=op.f("uq_principal_id_tenant_id")),
        sa.UniqueConstraint("subject", name=op.f("uq_principal_subject")),
    )
    op.create_table(
        "relation",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("from_id", sa.Uuid(), nullable=False),
        sa.Column("to_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("provenance", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reviewed_by", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "provenance IN ('curated', 'extracted', 'inferred')",
            name=op.f("ck_relation_provenance"),
        ),
        sa.CheckConstraint(
            "scope IN ('document', 'version', 'block')", name=op.f("ck_relation_scope")
        ),
        sa.CheckConstraint(
            "type IN ('supersedes', 'amends', 'amended_by', 'consolidates', 'endorsement_of', 'revision_of', 'references', 'uses_definition', 'subject_to', 'cross_reference', 'excludes', 'limits', 'modified_by', 'implements', 'required_by')",
            name=op.f("ck_relation_type"),
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name=op.f("ck_relation_confidence_range"),
        ),
        sa.CheckConstraint("from_id <> to_id", name=op.f("ck_relation_not_self")),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_relation_tenant_id_tenant", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_relation")),
        sa.UniqueConstraint(
            "scope", "from_id", "to_id", "type", name=op.f("uq_relation_scope_from_id_to_id_type")
        ),
    )
    op.create_table(
        "audit_event",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=True),
        sa.Column("as_of", sa.Date(), nullable=True),
        sa.Column(
            "returned_version_ids",
            sa.ARRAY(sa.Uuid()),
            server_default=sa.text("'{}'::uuid[]"),
            nullable=False,
        ),
        sa.Column(
            "returned_block_ids",
            sa.ARRAY(sa.Uuid()),
            server_default=sa.text("'{}'::uuid[]"),
            nullable=False,
        ),
        sa.Column("response_status", sa.Text(), nullable=True),
        sa.Column("trace_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["principal_id", "tenant_id"],
            ["principal.id", "principal.tenant_id"],
            name="fk_audit_event_principal_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_audit_event_tenant_id_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_event")),
    )
    op.create_table(
        "document",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("issuer", sa.Text(), nullable=True),
        sa.Column(
            "identifiers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "doc_type IN ('regulation', 'circular', 'guideline', 'master_circular', 'product_wording', 'prospectus', 'endorsement', 'customer_information_sheet', 'other')",
            name=op.f("ck_document_doc_type"),
        ),
        sa.ForeignKeyConstraint(
            ["collection_id", "tenant_id"],
            ["collection.id", "collection.tenant_id"],
            name="fk_document_collection_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_document_tenant_id_tenant", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document")),
        sa.UniqueConstraint("id", "tenant_id", name=op.f("uq_document_id_tenant_id")),
    )
    op.create_table(
        "role_assignment",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("principal_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('analyst', 'collection_admin', 'platform_operator', 'auditor')",
            name=op.f("ck_role_assignment_role"),
        ),
        sa.ForeignKeyConstraint(
            ["collection_id", "tenant_id"],
            ["collection.id", "collection.tenant_id"],
            name="fk_role_assignment_collection_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["principal_id", "tenant_id"],
            ["principal.id", "principal.tenant_id"],
            name="fk_role_assignment_principal_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_role_assignment_tenant_id_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role_assignment")),
        sa.UniqueConstraint(
            "principal_id",
            "role",
            "collection_id",
            name=op.f("uq_role_assignment_principal_id_role_collection_id"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_table(
        "document_version",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("language", sa.Text(), nullable=True),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("version_status", sa.Text(), server_default=sa.text("'unknown'"), nullable=False),
        sa.Column(
            "status_provenance", sa.Text(), server_default=sa.text("'unknown'"), nullable=False
        ),
        sa.Column("extraction_confidence", sa.Float(), nullable=True),
        sa.Column(
            "ingestion_state", sa.Text(), server_default=sa.text("'discovered'"), nullable=False
        ),
        sa.Column("pipeline_version", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "content_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_document_version_content_hash_sha256")
        ),
        sa.CheckConstraint(
            "ingestion_state IN ('discovered', 'fetched', 'validated', 'extracted', 'structured', 'enriched', 'indexed', 'rejected', 'failed', 'quarantined')",
            name=op.f("ck_document_version_ingestion_state"),
        ),
        sa.CheckConstraint(
            "status_provenance IN ('curated', 'extracted_unreviewed', 'unknown')",
            name=op.f("ck_document_version_status_provenance"),
        ),
        sa.CheckConstraint(
            "version_status IN ('in_force', 'superseded', 'withdrawn', 'amended_in_part', 'unknown')",
            name=op.f("ck_document_version_version_status"),
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL OR effective_to > effective_from",
            name=op.f("ck_document_version_effective_interval"),
        ),
        sa.CheckConstraint(
            "extraction_confidence IS NULL OR (extraction_confidence >= 0 AND extraction_confidence <= 1)",
            name=op.f("ck_document_version_extraction_confidence_range"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id", "tenant_id"],
            ["document.id", "document.tenant_id"],
            name="fk_document_version_document_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["source.id"], name="fk_document_version_source", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_document_version_tenant_id_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_version")),
        sa.UniqueConstraint(
            "document_id", "content_hash", name=op.f("uq_document_version_document_id_content_hash")
        ),
        sa.UniqueConstraint("id", "tenant_id", name=op.f("uq_document_version_id_tenant_id")),
    )
    op.create_table(
        "block",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "section_path",
            sa.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("bbox", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("table_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("provision_type", sa.Text(), nullable=True),
        sa.Column(
            "defined_terms_used",
            sa.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("pipeline_version", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('paragraph', 'list_item', 'heading', 'table', 'table_row_group')",
            name=op.f("ck_block_kind"),
        ),
        sa.CheckConstraint(
            "provision_type IS NULL OR provision_type IN ('definition', 'coverage_benefit', 'exclusion', 'waiting_period', 'sub_limit', 'co_payment', 'deductible', 'condition', 'claims_procedure', 'endorsement_change', 'schedule_table', 'regulatory_requirement', 'other')",
            name=op.f("ck_block_provision_type"),
        ),
        sa.CheckConstraint("ordinal >= 0", name=op.f("ck_block_ordinal_non_negative")),
        sa.CheckConstraint(
            "page_start >= 1 AND page_end >= page_start", name=op.f("ck_block_page_range")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_block_tenant_id_tenant", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "tenant_id"],
            ["document_version.id", "document_version.tenant_id"],
            name="fk_block_version_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_block")),
        sa.UniqueConstraint("version_id", "ordinal", name=op.f("uq_block_version_id_ordinal")),
    )
    op.create_table(
        "chunk",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("block_ids", sa.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("context_prefix", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding_model_version", sa.Text(), nullable=True),
        sa.Column("pipeline_version", sa.Text(), nullable=True),
        sa.Column("index_schema_version", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("cardinality(block_ids) >= 1", name=op.f("ck_chunk_has_blocks")),
        sa.CheckConstraint("token_count >= 0", name=op.f("ck_chunk_token_count_non_negative")),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_chunk_tenant_id_tenant", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "tenant_id"],
            ["document_version.id", "document_version.tenant_id"],
            name="fk_chunk_version_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chunk")),
    )
    op.create_table(
        "ingestion_event",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("pipeline_version", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('succeeded', 'failed', 'rejected', 'quarantined')",
            name=op.f("ck_ingestion_event_outcome"),
        ),
        sa.CheckConstraint(
            "stage IN ('fetch', 'validate', 'language', 'extract', 'structure', 'enrich', 'chunk', 'embed', 'index')",
            name=op.f("ck_ingestion_event_stage"),
        ),
        sa.CheckConstraint("attempt >= 1", name=op.f("ck_ingestion_event_attempt_positive")),
        sa.CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at",
            name=op.f("ck_ingestion_event_finished_after_started"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_ingestion_event_tenant_id_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "tenant_id"],
            ["document_version.id", "document_version.tenant_id"],
            name="fk_ingestion_event_version_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingestion_event")),
    )
    op.execute(AUDIT_APPEND_ONLY_FUNCTION)
    op.execute(
        "CREATE TRIGGER audit_event_append_only_row BEFORE UPDATE OR DELETE ON audit_event "
        "FOR EACH ROW EXECUTE FUNCTION audit_event_reject_change()"
    )
    op.execute(
        "CREATE TRIGGER audit_event_append_only_truncate BEFORE TRUNCATE ON audit_event "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_event_reject_change()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_event_append_only_truncate ON audit_event")
    op.execute("DROP TRIGGER audit_event_append_only_row ON audit_event")
    op.execute("DROP FUNCTION audit_event_reject_change()")
    op.drop_table("ingestion_event")
    op.drop_table("chunk")
    op.drop_table("block")
    op.drop_table("document_version")
    op.drop_table("role_assignment")
    op.drop_table("document")
    op.drop_table("audit_event")
    op.drop_table("relation")
    op.drop_table("principal")
    op.drop_table("collection")
    op.drop_table("tenant")
    op.drop_table("source")
