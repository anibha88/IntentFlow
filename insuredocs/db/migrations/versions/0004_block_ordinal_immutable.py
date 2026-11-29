"""Make block.ordinal immutable, so chunk reading order is stable (spec S4, S7.1, S7.5).

The order of blocks within a chunk is ``block.ordinal`` (no separate position is stored;
see 0002). ``(version_id, ordinal)`` is already unique, and ``chunk_block``'s foreign
keys keep every block of a chunk in the chunk's version. What remained was stability:
any role with ``UPDATE`` on ``block``, including the application role, could renumber
blocks and silently reorder existing chunks and citations.

This trigger rejects any change to ``ordinal`` for every role (the owner could disable
it, as with any trigger; see ADR-0002). Re-processing a version therefore means writing
new blocks, not renumbering old ones; blocks that belong to a chunk cannot be deleted
either (``ON DELETE RESTRICT``).

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BLOCK_ORDINAL_IMMUTABLE_FUNCTION = """
CREATE FUNCTION block_ordinal_immutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'block.ordinal is immutable: it defines reading order'
        USING ERRCODE = 'check_violation';
END;
$$
"""


def upgrade() -> None:
    op.execute(BLOCK_ORDINAL_IMMUTABLE_FUNCTION)
    op.execute(
        "CREATE TRIGGER block_ordinal_immutable BEFORE UPDATE OF ordinal ON block "
        "FOR EACH ROW WHEN (OLD.ordinal IS DISTINCT FROM NEW.ordinal) "
        "EXECUTE FUNCTION block_ordinal_immutable()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER block_ordinal_immutable ON block")
    op.execute("DROP FUNCTION block_ordinal_immutable()")
