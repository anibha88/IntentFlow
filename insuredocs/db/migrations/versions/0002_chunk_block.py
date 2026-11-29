"""Normalize chunk membership into chunk_block (spec S4, S7.5).

Replaces the ``chunk.block_ids uuid[]`` column from 0001, whose elements PostgreSQL
cannot check, with a ``chunk_block`` join table:

* Composite foreign keys ``(chunk_id, version_id, tenant_id)`` and
  ``(block_id, version_id, tenant_id)``, so every member block exists and belongs to the
  chunk's own version and tenant.
* Primary key ``(chunk_id, block_id)``, so a block appears at most once per chunk.
* Deferred constraint triggers that reject, at commit, a chunk without blocks. This
  replaces the 0001 check ``cardinality(block_ids) >= 1``. They are deferred so that a
  chunk and its memberships can be inserted in the same transaction in any order.

Upgrade copies existing arrays into the table (duplicate elements collapse to one row);
an array element that names a missing block, or a block of another version or tenant,
makes the upgrade fail instead of being dropped. Downgrade rebuilds the arrays ordered by
``block.ordinal``.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Raises if a chunk that still exists has no member blocks. Runs at commit (deferred).
CHUNK_REQUIRE_BLOCKS_FUNCTION = """
CREATE FUNCTION chunk_require_blocks() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    target uuid;
BEGIN
    IF TG_TABLE_NAME = 'chunk' THEN
        target := NEW.id;
    ELSE
        target := OLD.chunk_id;
    END IF;
    IF EXISTS (SELECT 1 FROM chunk WHERE id = target)
       AND NOT EXISTS (SELECT 1 FROM chunk_block WHERE chunk_id = target) THEN
        RAISE EXCEPTION 'chunk % must contain at least one block', target
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$$
"""


def upgrade() -> None:
    op.create_unique_constraint(
        op.f("uq_block_id_version_id_tenant_id"), "block", ["id", "version_id", "tenant_id"]
    )
    op.create_unique_constraint(
        op.f("uq_chunk_id_version_id_tenant_id"), "chunk", ["id", "version_id", "tenant_id"]
    )
    op.create_table(
        "chunk_block",
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("block_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_chunk_block_tenant_id_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["chunk_id", "version_id", "tenant_id"],
            ["chunk.id", "chunk.version_id", "chunk.tenant_id"],
            name="fk_chunk_block_chunk_version_tenant",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["block_id", "version_id", "tenant_id"],
            ["block.id", "block.version_id", "block.tenant_id"],
            name="fk_chunk_block_block_version_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("chunk_id", "block_id", name=op.f("pk_chunk_block")),
    )
    op.create_index("ix_chunk_block_block_id", "chunk_block", ["block_id"])

    op.execute(
        "INSERT INTO chunk_block (chunk_id, block_id, tenant_id, version_id) "
        "SELECT DISTINCT c.id, member.block_id, c.tenant_id, c.version_id "
        "FROM chunk AS c CROSS JOIN LATERAL unnest(c.block_ids) AS member(block_id)"
    )

    op.drop_constraint(op.f("ck_chunk_has_blocks"), "chunk", type_="check")
    op.drop_column("chunk", "block_ids")

    op.execute(CHUNK_REQUIRE_BLOCKS_FUNCTION)
    op.execute(
        "CREATE CONSTRAINT TRIGGER chunk_has_blocks AFTER INSERT ON chunk "
        "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION chunk_require_blocks()"
    )
    op.execute(
        "CREATE CONSTRAINT TRIGGER chunk_block_keeps_chunk_nonempty "
        "AFTER UPDATE OR DELETE ON chunk_block "
        "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION chunk_require_blocks()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER chunk_block_keeps_chunk_nonempty ON chunk_block")
    op.execute("DROP TRIGGER chunk_has_blocks ON chunk")
    op.execute("DROP FUNCTION chunk_require_blocks()")

    op.add_column("chunk", sa.Column("block_ids", sa.ARRAY(sa.Uuid()), nullable=True))
    op.execute(
        "UPDATE chunk AS c SET block_ids = members.ids "
        "FROM (SELECT cb.chunk_id, array_agg(cb.block_id ORDER BY b.ordinal) AS ids "
        "      FROM chunk_block AS cb JOIN block AS b ON b.id = cb.block_id "
        "      GROUP BY cb.chunk_id) AS members "
        "WHERE members.chunk_id = c.id"
    )
    op.alter_column("chunk", "block_ids", nullable=False)
    op.create_check_constraint(op.f("ck_chunk_has_blocks"), "chunk", "cardinality(block_ids) >= 1")

    op.drop_index("ix_chunk_block_block_id", table_name="chunk_block")
    op.drop_table("chunk_block")
    op.drop_constraint(op.f("uq_chunk_id_version_id_tenant_id"), "chunk", type_="unique")
    op.drop_constraint(op.f("uq_block_id_version_id_tenant_id"), "block", type_="unique")
