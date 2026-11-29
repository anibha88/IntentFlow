"""Least-privilege grants for the application role (spec S12.5, S16.3; plan FND-05).

Runs as ``insuredocs_migrator``, the schema owner. Grants ``insuredocs_app``:

* ``USAGE`` on the schema (no ``CREATE``);
* ``SELECT, INSERT`` on ``audit_event`` only, so the application cannot update, delete
  or truncate audit rows (the primary control; the 0001 triggers are a second layer
  that also stops the owner role unless it disables them);
* ``SELECT, INSERT, UPDATE, DELETE`` on the other content tables;
* nothing on ``alembic_version``, and never ``TRUNCATE``, ``REFERENCES`` or ``TRIGGER``.

Grants are explicit per table. Default privileges are deliberately not used: a future
table gets no application access until a migration grants it, so a forgotten grant
fails closed. The role must already exist (``insuredocs-db-bootstrap``).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "insuredocs_app"
APPEND_ONLY_TABLES = ("audit_event",)
READ_WRITE_TABLES = (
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
)
ALL_TABLES = APPEND_ONLY_TABLES + READ_WRITE_TABLES


# Fails the migration with a clear message if bootstrap has not created the role.
_REQUIRE_APP_ROLE = f"""
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
        RAISE EXCEPTION 'role {APP_ROLE} does not exist: run insuredocs-db-bootstrap first';
    END IF;
END
$$
"""  # noqa: S608 - fixed role-name constant, no external input


def upgrade() -> None:
    op.execute(_REQUIRE_APP_ROLE)
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    op.execute(f"REVOKE ALL ON {', '.join(ALL_TABLES)}, alembic_version FROM PUBLIC")
    op.execute(f"GRANT SELECT, INSERT ON {', '.join(APPEND_ONLY_TABLES)} TO {APP_ROLE}")
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON {', '.join(READ_WRITE_TABLES)} TO {APP_ROLE}"
    )


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON {', '.join(ALL_TABLES)} FROM {APP_ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {APP_ROLE}")
