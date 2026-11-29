"""Alembic environment. The database URL is supplied by insuredocs.db.migrate."""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine

from insuredocs.db.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_online() -> None:
    url = config.attributes.get("database_url")
    if not url:
        msg = "run migrations through `insuredocs-migrate`, which supplies the database URL"
        raise RuntimeError(msg)
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    msg = "offline (SQL script) migrations are not supported"
    raise RuntimeError(msg)
run_migrations_online()
