"""Run schema migrations: ``insuredocs-migrate upgrade head`` (plan FND-05).

Wraps Alembic so that the database URL always comes from validated settings and is
never written to a config file.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from insuredocs.config import ConfigError, load_settings
from insuredocs.telemetry import configure_logging

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

logger = logging.getLogger(__name__)


def alembic_config(database_url: str) -> Config:
    """Alembic configuration pointing at this package's migrations."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    # Stored as an attribute, not a main option, so it is never interpolated or printed.
    config.attributes["database_url"] = database_url
    return config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="insuredocs-migrate", description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    up = sub.add_parser("upgrade", help="apply migrations up to a revision")
    up.add_argument("revision", nargs="?", default="head")
    down = sub.add_parser("downgrade", help="revert migrations down to a revision")
    down.add_argument("revision")
    sub.add_parser("current", help="show the current revision")
    sub.add_parser("check", help="fail if the database is not at the latest revision")
    args = parser.parse_args(argv)

    configure_logging()
    try:
        settings = load_settings()
    except ConfigError as exc:
        logger.error("invalid configuration", extra={"event": "startup", "outcome": "failed"})
        sys.stderr.write(f"{exc}\n")
        return 2

    config = alembic_config(settings.database_url())
    if args.action == "upgrade":
        command.upgrade(config, args.revision)
    elif args.action == "downgrade":
        command.downgrade(config, args.revision)
    elif args.action == "current":
        command.current(config)
    else:
        command.check(config)
    logger.info("migration finished", extra={"event": "migrate", "outcome": "succeeded"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
