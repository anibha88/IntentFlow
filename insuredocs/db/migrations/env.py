"""Alembic environment. The database URL is supplied by insuredocs.db.migrate."""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, text

from insuredocs.db.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_online() -> None:
    url = config.attributes.get("database_url")
    if not url:
        msg = "run migrations through `insuredocs-migrate`, which supplies the database URL"
        raise RuntimeError(msg)
    engine = create_engine(url, hide_parameters=True)
    # Dispose in all cases: a refusal below must not leave a pooled connection open.
    try:
        with engine.connect() as connection:
            # Objects must be owned by the non-superuser migrator role (insuredocs.db.roles),
            # and migration 0003 grants privileges to the app role from that owner.
            is_superuser = connection.execute(
                text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
            ).scalar_one()
            if is_superuser:
                msg = (
                    "refusing to run migrations as a superuser: connect as "
                    "insuredocs_migrator (created by insuredocs-db-bootstrap)"
                )
                raise RuntimeError(msg)
            connection.commit()
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                compare_server_default=True,
                transaction_per_migration=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    msg = "offline (SQL script) migrations are not supported"
    raise RuntimeError(msg)
run_migrations_online()
