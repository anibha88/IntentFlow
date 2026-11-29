"""Create the database roles: ``insuredocs-db-bootstrap`` (spec S12.5, S16.3).

Runs once per stack start, as the PostgreSQL superuser, before migrations. It creates or
corrects ``insuredocs_migrator`` and ``insuredocs_app`` and sets their passwords from
Docker secrets (see :mod:`insuredocs.db.roles`). It is idempotent. The superuser password
is given only to this one-shot job, never to the API or worker.
"""

from __future__ import annotations

import logging
import sys

from sqlalchemy.exc import SQLAlchemyError

from insuredocs.config import ConfigError, load_bootstrap_secrets, load_settings
from insuredocs.db.engine import create_db_engine
from insuredocs.db.roles import BootstrapError, bootstrap_roles
from insuredocs.telemetry import configure_logging

logger = logging.getLogger(__name__)


def main() -> int:
    configure_logging()
    try:
        settings = load_settings()
        secrets = load_bootstrap_secrets()
    except ConfigError as exc:
        logger.error("invalid configuration", extra={"event": "db.bootstrap", "outcome": "failed"})
        sys.stderr.write(f"{exc}\n")
        return 2

    engine = create_db_engine(settings, application_name="insuredocs-db-bootstrap")
    try:
        bootstrap_roles(
            engine,
            database=settings.database_name,
            migrator_password=secrets.migrator_password.get_secret_value(),
            app_password=secrets.app_password.get_secret_value(),
        )
    except BootstrapError as exc:
        logger.error("bootstrap refused", extra={"event": "db.bootstrap", "outcome": "failed"})
        sys.stderr.write(f"{exc}\n")
        return 2
    except SQLAlchemyError as exc:
        logger.error(
            "bootstrap failed",
            extra={"event": "db.bootstrap", "outcome": "failed", "error_type": type(exc).__name__},
        )
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
