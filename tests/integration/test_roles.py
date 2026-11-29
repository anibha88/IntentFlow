"""Audit security model: privilege separation, not triggers alone (spec S12.5, S16.3).

A superuser bypasses permission checks and can skip ordinary triggers with
``session_replication_role = replica``; a table owner can ``DISABLE TRIGGER``. These
tests show that the application role can do neither, that its table privileges match
migration 0003 exactly, and that role bootstrap is idempotent and self-correcting. They
also pin down the residual risk: the owner and the superuser can still alter audit rows.
"""

from __future__ import annotations

import secrets
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from insuredocs.config import Settings
from insuredocs.db.engine import create_db_engine
from insuredocs.db.errors import INSUFFICIENT_PRIVILEGE, INVALID_PASSWORD, server_error
from insuredocs.db.migrate import alembic_config
from insuredocs.db.roles import (
    APP_ROLE,
    MIGRATOR_ROLE,
    BootstrapError,
    UnsafeDatabaseRoleError,
    bootstrap_roles,
    find_application_role_violations,
    require_safe_application_role,
)
from insuredocs.worker import run_worker
from tests.integration.conftest import ROLE_PASSWORDS

pytestmark = [pytest.mark.integration, pytest.mark.security]

MIGRATION_HEAD = ScriptDirectory.from_config(alembic_config("unused")).get_current_head()

READ_WRITE = frozenset({"DELETE", "INSERT", "SELECT", "UPDATE"})
READ_WRITE_TABLES = (
    "block",
    "chunk",
    "chunk_block",
    "collection",
    "document",
    "document_version",
    "ingestion_event",
    "principal",
    "relation",
    "role_assignment",
    "source",
    "tenant",
)
EXPECTED_APP_GRANTS = {
    "audit_event": frozenset({"INSERT", "SELECT"}),
    **dict.fromkeys(READ_WRITE_TABLES, READ_WRITE),
}


def _audit_row(connection: Connection) -> uuid.UUID:
    tenant = connection.execute(
        text("INSERT INTO tenant (name, synthetic) VALUES (:n, true) RETURNING id"),
        {"n": f"t-{uuid.uuid4()}"},
    ).scalar_one()
    principal = connection.execute(
        text(
            "INSERT INTO principal (tenant_id, subject, display_name) "
            "VALUES (:t, :s, 'p') RETURNING id"
        ),
        {"t": tenant, "s": f"s-{uuid.uuid4()}"},
    ).scalar_one()
    audit_id = connection.execute(
        text(
            "INSERT INTO audit_event (tenant_id, principal_id, action) "
            "VALUES (:t, :p, 'search') RETURNING id"
        ),
        {"t": tenant, "p": principal},
    ).scalar_one()
    return uuid.UUID(str(audit_id))


@pytest.fixture
def savepoint(connection: Connection) -> Iterator[None]:
    nested = connection.begin_nested()
    yield
    if nested.is_active:
        nested.rollback()


# --- The application role cannot alter audit history ----------------------------------


def test_app_role_passes_the_runtime_check(app_engine: Engine) -> None:
    with app_engine.connect() as connection:
        assert find_application_role_violations(connection) == []
    require_safe_application_role(app_engine)


@pytest.mark.usefixtures("savepoint")
@pytest.mark.parametrize(
    ("statement", "message"),
    [
        ("UPDATE audit_event SET action = 'tampered'", "permission denied for table audit_event"),
        ("DELETE FROM audit_event", "permission denied for table audit_event"),
        ("TRUNCATE audit_event", "permission denied for table audit_event"),
        (
            "ALTER TABLE audit_event DISABLE TRIGGER audit_event_append_only_row",
            "must be owner of table audit_event",
        ),
        ("ALTER TABLE audit_event DISABLE TRIGGER ALL", "must be owner of table audit_event"),
        ("DROP TABLE audit_event", "must be owner of table audit_event"),
        ("SET session_replication_role = replica", "permission denied to set parameter"),
        (f"SET ROLE {MIGRATOR_ROLE}", "permission denied to set role"),
        ("CREATE TABLE public.shadow (id int)", "permission denied for schema public"),
        (
            "CREATE FUNCTION public.f() RETURNS int LANGUAGE sql AS 'SELECT 1'",
            "permission denied for schema public",
        ),
        (
            "CREATE TRIGGER t BEFORE INSERT ON audit_event "
            "FOR EACH ROW EXECUTE FUNCTION audit_event_reject_change()",
            "permission denied for table audit_event",
        ),
        ("ALTER ROLE insuredocs_app SUPERUSER", "permission denied to alter role"),
        # Audit structures: trigger, trigger function, table definition and ownership.
        ("DROP TRIGGER audit_event_append_only_row ON audit_event", "must be owner of"),
        (
            "CREATE OR REPLACE FUNCTION audit_event_reject_change() RETURNS trigger "
            "LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'",
            "permission denied for schema public|must be owner of function",
        ),
        ("DROP FUNCTION audit_event_reject_change()", "must be owner of function"),
        (
            f"ALTER FUNCTION audit_event_reject_change() OWNER TO {APP_ROLE}",
            "must be owner of function",
        ),
        ("ALTER TABLE audit_event ADD COLUMN note text", "must be owner of table audit_event"),
        ("ALTER TABLE audit_event RENAME TO audit_event_old", "must be owner of table"),
        (f"ALTER TABLE audit_event OWNER TO {APP_ROLE}", "must be owner of table audit_event"),
        (
            "CREATE RULE skip AS ON INSERT TO audit_event DO INSTEAD NOTHING",
            "must be owner of",
        ),
        ("COMMENT ON TABLE audit_event IS 'x'", "must be owner of"),
        # Other routes to skipping triggers or gaining a privileged identity.
        (
            "SELECT set_config('session_replication_role', 'replica', false)",
            "permission denied to set parameter",
        ),
        (
            f"SET SESSION AUTHORIZATION {MIGRATOR_ROLE}",
            "permission denied to set session authorization",
        ),
        (f"GRANT {MIGRATOR_ROLE} TO {APP_ROLE}", "permission denied to grant role"),
        ("CREATE ROLE intruder", "permission denied to create role"),
        # Creating objects anywhere.
        ("CREATE SCHEMA shadow", "permission denied for database"),
        ("CREATE TEMP TABLE shadow (id int)", "permission denied to create temporary tables"),
    ],
)
def test_app_role_cannot_tamper(connection: Connection, statement: str, message: str) -> None:
    _audit_row(connection)
    with pytest.raises(DBAPIError, match=message) as info:
        connection.execute(text(statement))
    assert server_error(info.value).sqlstate == INSUFFICIENT_PRIVILEGE


def test_app_role_cannot_become_the_superuser(
    connection: Connection, superuser_settings: Settings
) -> None:
    superuser = superuser_settings.database_user
    with pytest.raises(DBAPIError, match="permission denied to set role") as info:
        connection.execute(text(f'SET ROLE "{superuser}"'))
    assert server_error(info.value).sqlstate == INSUFFICIENT_PRIVILEGE


def test_app_role_cannot_create_a_database(app_engine: Engine) -> None:
    # CREATE DATABASE cannot run inside a transaction block, so use an autocommit engine.
    autocommit = app_engine.execution_options(isolation_level="AUTOCOMMIT")
    with (
        autocommit.connect() as connection,
        pytest.raises(DBAPIError, match="permission denied to create database") as info,
    ):
        connection.execute(text("CREATE DATABASE intruder"))
    assert server_error(info.value).sqlstate == INSUFFICIENT_PRIVILEGE


def test_audit_rows_unchanged_after_tampering_attempts(app_engine: Engine) -> None:
    """End to end: commit an audit row, attempt every write path, row is unchanged."""
    with app_engine.begin() as connection:
        audit_id = _audit_row(connection)
    for statement in (
        "UPDATE audit_event SET action = 'tampered' WHERE id = :id",
        "DELETE FROM audit_event WHERE id = :id",
        "TRUNCATE audit_event",
    ):
        # pytest.raises outermost, so the failed transaction is rolled back, not committed.
        with pytest.raises(DBAPIError) as info, app_engine.begin() as connection:
            connection.execute(text(statement), {"id": audit_id})
        assert server_error(info.value).sqlstate == INSUFFICIENT_PRIVILEGE
    with app_engine.connect() as connection:
        action = connection.execute(
            text("SELECT action FROM audit_event WHERE id = :id"), {"id": audit_id}
        ).scalar_one()
    assert action == "search"


@pytest.mark.usefixtures("savepoint")
def test_app_role_cannot_grant_itself_more(connection: Connection) -> None:
    # A non-owner GRANT only warns ("no privileges were granted"); check it had no effect.
    connection.execute(text(f"GRANT UPDATE, DELETE ON audit_event TO {APP_ROLE}"))
    can_update = connection.execute(
        text("SELECT has_table_privilege('audit_event', 'UPDATE')")
    ).scalar_one()
    assert can_update is False


def test_app_table_privileges_are_exactly_migration_0003(migrated: Engine) -> None:
    with migrated.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
                "WHERE grantee = :app AND table_schema = 'public'"
            ),
            {"app": APP_ROLE},
        ).all()
        public_grants = connection.execute(
            text(
                "SELECT table_name FROM information_schema.role_table_grants "
                "WHERE grantee = 'PUBLIC' AND table_schema = 'public'"
            )
        ).all()
    actual: dict[str, set[str]] = {}
    for table, privilege in rows:
        actual.setdefault(table, set()).add(privilege)
    assert actual == EXPECTED_APP_GRANTS
    assert public_grants == []


def test_every_table_has_an_explicit_app_grant_decision(migrated: Engine) -> None:
    """A new table must be added to migration grants and to EXPECTED_APP_GRANTS."""
    with migrated.connect() as connection:
        tables = set(
            connection.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename <> 'alembic_version'"
                )
            ).scalars()
        )
    assert tables == set(EXPECTED_APP_GRANTS)


# --- Roles that must not run the application are detected -----------------------------


def test_owner_role_is_rejected_by_runtime_check(migrated: Engine) -> None:
    with migrated.connect() as connection:
        violations = find_application_role_violations(connection)
    assert "role is (a member of) the audit_event owner" in violations
    assert "role is (a member of) the schema owner" in violations
    assert "role can UPDATE audit_event" in violations
    with pytest.raises(UnsafeDatabaseRoleError):
        require_safe_application_role(migrated)


def test_superuser_is_rejected_by_runtime_check(migrated: Engine, superuser_engine: Engine) -> None:
    with superuser_engine.connect() as connection:
        violations = find_application_role_violations(connection)
    assert violations[0] == "role is a superuser"


def test_worker_refuses_to_start_as_owner(migrator_settings: Settings, tmp_path: Path) -> None:
    heartbeat = tmp_path / "heartbeat"
    settings = migrator_settings.model_copy(update={"worker_heartbeat_file": heartbeat})
    with pytest.raises(UnsafeDatabaseRoleError):
        run_worker(settings, threading.Event())
    assert not heartbeat.exists(), "no work is done before the role check"


def test_migrations_refuse_to_run_as_superuser(
    migrated: Engine, superuser_settings: Settings
) -> None:
    with pytest.raises(RuntimeError, match="refusing to run migrations as a superuser"):
        command.upgrade(alembic_config(superuser_settings.database_url()), "head")


def test_0003_downgrade_revokes_app_privileges(
    migrated: Engine, migrator_settings: Settings, app_engine: Engine
) -> None:
    config = alembic_config(migrator_settings.database_url())
    command.downgrade(config, "0002")
    try:
        with app_engine.connect() as connection:
            assert "role cannot INSERT into audit_event (grants missing)" in (
                find_application_role_violations(connection)
            )
    finally:
        command.upgrade(config, "head")
    require_safe_application_role(app_engine)


# --- Second layer: triggers stop the owner unless it disables them ---------------------


@pytest.fixture
def owner_savepoint(owner_connection: Connection) -> Iterator[None]:
    nested = owner_connection.begin_nested()
    yield
    if nested.is_active:
        nested.rollback()


@pytest.mark.usefixtures("owner_savepoint")
@pytest.mark.parametrize(
    ("statement", "message"),
    [
        ("UPDATE audit_event SET action = 'tampered'", "append-only: UPDATE"),
        ("DELETE FROM audit_event", "append-only: DELETE"),
        ("TRUNCATE audit_event", "append-only: TRUNCATE"),
    ],
)
def test_triggers_stop_the_owner(
    owner_connection: Connection, statement: str, message: str
) -> None:
    _audit_row(owner_connection)
    with pytest.raises(DBAPIError, match=message):
        owner_connection.execute(text(statement))


def test_residual_risk_owner_can_disable_triggers(owner_connection: Connection) -> None:
    """Documents ADR-0002's residual risk: the owner role can still rewrite audit rows.

    This is why the owner's credentials are given only to the one-shot migration job.
    If this test starts failing, stronger protection was added: update ADR-0002.
    """
    audit_id = _audit_row(owner_connection)
    owner_connection.execute(
        text("ALTER TABLE audit_event DISABLE TRIGGER audit_event_append_only_row")
    )
    owner_connection.execute(
        text("UPDATE audit_event SET action = 'tampered' WHERE id = :id"), {"id": audit_id}
    )
    action = owner_connection.execute(
        text("SELECT action FROM audit_event WHERE id = :id"), {"id": audit_id}
    ).scalar_one()
    assert action == "tampered"  # rolled back by the fixture


def test_residual_risk_superuser_can_skip_triggers(
    migrated: Engine, superuser_engine: Engine
) -> None:
    """Documents ADR-0002's residual risk: a superuser can skip ordinary triggers."""
    with superuser_engine.connect() as connection:
        transaction = connection.begin()
        try:
            _audit_row(connection)
            connection.execute(text("SET LOCAL session_replication_role = replica"))
            deleted = connection.execute(text("DELETE FROM audit_event")).rowcount
            assert deleted >= 1
        finally:
            transaction.rollback()


# --- Bootstrap -------------------------------------------------------------------------


def _login(settings: Settings, role: str, password: str) -> None:
    probe = create_engine(
        settings.model_copy(
            update={"database_user": role, "database_password": SecretStr(password)}
        ).database_url(),
        connect_args={"timeout": 5},
    )
    try:
        with probe.connect() as connection:
            connection.execute(text("SELECT 1"))
    finally:
        probe.dispose()


def test_passwords_are_stored_as_scram_verifiers(
    superuser_engine: Engine, migrated: Engine
) -> None:
    with superuser_engine.connect() as connection:
        stored = connection.execute(
            text("SELECT rolname, rolpassword FROM pg_authid WHERE rolname IN (:m, :a)"),
            {"m": MIGRATOR_ROLE, "a": APP_ROLE},
        ).all()
    assert len(stored) == 2
    for role, verifier in stored:
        assert verifier.startswith("SCRAM-SHA-256$4096:")
        assert ROLE_PASSWORDS[role] not in verifier


def test_bootstrap_is_idempotent_and_rotates_passwords(
    superuser_settings: Settings, superuser_engine: Engine, app_engine: Engine
) -> None:
    rotated = secrets.token_urlsafe(24)
    try:
        bootstrap_roles(
            superuser_engine,
            database=superuser_settings.database_name,
            migrator_password=ROLE_PASSWORDS[MIGRATOR_ROLE],
            app_password=rotated,
        )
        _login(superuser_settings, APP_ROLE, rotated)
        with pytest.raises(DBAPIError) as info:
            _login(superuser_settings, APP_ROLE, ROLE_PASSWORDS[APP_ROLE])
        assert server_error(info.value).sqlstate == INVALID_PASSWORD
    finally:
        bootstrap_roles(
            superuser_engine,
            database=superuser_settings.database_name,
            migrator_password=ROLE_PASSWORDS[MIGRATOR_ROLE],
            app_password=ROLE_PASSWORDS[APP_ROLE],
        )
    app_engine.dispose()  # drop pooled connections made with the rotated password
    require_safe_application_role(app_engine)


def test_bootstrap_corrects_a_tampered_app_role(
    superuser_settings: Settings, superuser_engine: Engine, app_engine: Engine
) -> None:
    with superuser_engine.begin() as connection:
        connection.execute(text(f"ALTER ROLE {APP_ROLE} SUPERUSER BYPASSRLS CREATEROLE"))
        connection.execute(text(f"GRANT {MIGRATOR_ROLE} TO {APP_ROLE}"))
    app_engine.dispose()
    with pytest.raises(UnsafeDatabaseRoleError):
        require_safe_application_role(app_engine)

    bootstrap_roles(
        superuser_engine,
        database=superuser_settings.database_name,
        migrator_password=ROLE_PASSWORDS[MIGRATOR_ROLE],
        app_password=ROLE_PASSWORDS[APP_ROLE],
    )
    app_engine.dispose()
    require_safe_application_role(app_engine)


@pytest.mark.parametrize(
    ("grant", "expected"),
    [
        (f"GRANT pg_write_all_data TO {APP_ROLE}", "role is a member of other roles"),
        (f"GRANT {MIGRATOR_ROLE} TO {APP_ROLE}", "role is a member of other roles"),
        ("GRANT CREATE ON DATABASE {db} TO " + APP_ROLE, "role can create schemas"),
        ("GRANT TEMP ON DATABASE {db} TO " + APP_ROLE, "role can create temporary objects"),
        (f"GRANT CREATE ON SCHEMA public TO {APP_ROLE}", "role can create objects in the schema"),
        (f"GRANT UPDATE ON audit_event TO {APP_ROLE}", "role can UPDATE audit_event"),
    ],
)
def test_runtime_check_rejects_widened_app_role(
    superuser_settings: Settings,
    superuser_engine: Engine,
    app_engine: Engine,
    grant: str,
    expected: str,
) -> None:
    with superuser_engine.begin() as connection:
        connection.execute(text(grant.format(db=superuser_settings.database_name)))
    try:
        app_engine.dispose()
        with pytest.raises(UnsafeDatabaseRoleError) as info:
            require_safe_application_role(app_engine)
        assert any(reason.startswith(expected) for reason in info.value.violations)
    finally:
        with superuser_engine.begin() as connection:
            connection.execute(text(f"REVOKE UPDATE ON audit_event FROM {APP_ROLE}"))
        bootstrap_roles(
            superuser_engine,
            database=superuser_settings.database_name,
            migrator_password=ROLE_PASSWORDS[MIGRATOR_ROLE],
            app_password=ROLE_PASSWORDS[APP_ROLE],
        )
        app_engine.dispose()
    require_safe_application_role(app_engine)


def test_migrations_refuse_to_run_as_app_role(migrated: Engine, app_settings: Settings) -> None:
    config = alembic_config(app_settings.database_url())
    with pytest.raises(RuntimeError, match="must run as the owner of schema public"):
        command.downgrade(config, "base")
    with migrated.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == MIGRATION_HEAD


def test_bootstrap_requires_a_superuser(migrated: Engine, migrator_settings: Settings) -> None:
    with pytest.raises(BootstrapError, match="must run as a PostgreSQL superuser"):
        bootstrap_roles(
            migrated,
            database=migrator_settings.database_name,
            migrator_password=ROLE_PASSWORDS[MIGRATOR_ROLE],
            app_password=ROLE_PASSWORDS[APP_ROLE],
        )


def test_app_role_cannot_bootstrap(app_engine: Engine, app_settings: Settings) -> None:
    with pytest.raises(BootstrapError):
        bootstrap_roles(
            app_engine,
            database=app_settings.database_name,
            migrator_password=ROLE_PASSWORDS[MIGRATOR_ROLE],
            app_password=ROLE_PASSWORDS[APP_ROLE],
        )


def test_engine_reports_application_name(app_settings: Settings, migrated: Engine) -> None:
    engine = create_db_engine(app_settings, application_name="tests-name-probe")
    try:
        with engine.connect() as connection:
            name = connection.execute(text("SHOW application_name")).scalar_one()
    finally:
        engine.dispose()
    assert name == "tests-name-probe"


def test_bootstrap_enforces_minimum_password_length(
    superuser_engine: Engine, superuser_settings: Settings
) -> None:
    with pytest.raises(BootstrapError, match="at least 16 characters"):
        bootstrap_roles(
            superuser_engine,
            database=superuser_settings.database_name,
            migrator_password="short",  # noqa: S106 - test value
            app_password=ROLE_PASSWORDS[APP_ROLE],
        )
