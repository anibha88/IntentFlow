"""Database roles and the privilege model that protects audit events (spec S12.5, S16.3).

Triggers alone cannot make ``audit_event`` append-only: a superuser bypasses permission
checks and can set ``session_replication_role = replica`` (which skips ordinary
triggers), and a table owner can ``ALTER TABLE ... DISABLE TRIGGER``. The protection
against the running application is therefore privilege separation:

``postgres`` (bootstrap superuser)
    Used only by the one-shot ``insuredocs-db-bootstrap`` job, to create the two roles
    below and give the schema to the migrator. No long-running service has it.
``insuredocs_migrator``
    Not a superuser. Owns the ``public`` schema and every object the migrations create.
    Used only by the one-shot migration job.
``insuredocs_app``
    Used by the API and worker. Not a superuser, owns nothing, is not a member of any
    owner role, and has only the table privileges granted by migration 0003: on
    ``audit_event`` just ``SELECT`` and ``INSERT``. It cannot update, delete or truncate
    audit rows, disable triggers, or change ``session_replication_role``.

:func:`find_application_role_violations` checks these properties on a live connection.
The API and worker refuse to start if any is violated.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
import secrets
from typing import Final

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

logger = logging.getLogger(__name__)

MIGRATOR_ROLE: Final = "insuredocs_migrator"
APP_ROLE: Final = "insuredocs_app"
SCHEMA: Final = "public"
AUDIT_TABLE: Final = "audit_event"

#: Attributes forced on both roles every time bootstrap runs, so a role that was changed
#: by hand (for example granted SUPERUSER) is corrected.
ROLE_ATTRIBUTES: Final = "LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS"

SCRAM_ITERATIONS: Final = 4096
_PRINTABLE_ASCII = re.compile(r"^[\x21-\x7e]+$")
MIN_PASSWORD_LENGTH: Final = 16
_SCRAM_VERIFIER = re.compile(
    r"^SCRAM-SHA-256\$\d+:[A-Za-z0-9+/=]+\$[A-Za-z0-9+/=]+:[A-Za-z0-9+/=]+$"
)


class UnsafeDatabaseRoleError(RuntimeError):
    """The connected role has privileges that would let it alter audit history."""

    def __init__(self, violations: list[str]) -> None:
        self.violations = violations
        super().__init__("unsafe database role: " + "; ".join(violations))


class BootstrapError(RuntimeError):
    """Role bootstrap cannot proceed."""


def scram_sha256_verifier(password: str, *, salt: bytes | None = None) -> str:
    """PostgreSQL SCRAM-SHA-256 verifier for ``password`` (RFC 5802, RFC 7677).

    Role passwords are set from a verifier computed here, the way ``psql \\password``
    does, so the plain password is never sent to the server and cannot appear in its
    logs. Passwords must be printable ASCII (generated passwords are), so the SASLprep
    normalisation PostgreSQL applies is the identity.
    """
    if not _PRINTABLE_ASCII.match(password):
        msg = "role passwords must be printable ASCII without spaces"
        raise BootstrapError(msg)
    salt = secrets.token_bytes(16) if salt is None else salt
    salted = hashlib.pbkdf2_hmac("sha256", password.encode("ascii"), salt, SCRAM_ITERATIONS)
    client_key = hmac.new(salted, b"Client Key", "sha256").digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", "sha256").digest()

    def b64(value: bytes) -> str:
        return base64.b64encode(value).decode("ascii")

    return f"SCRAM-SHA-256${SCRAM_ITERATIONS}:{b64(salt)}${b64(stored_key)}:{b64(server_key)}"


def _ident(connection: Connection, name: str) -> str:
    return connection.dialect.identifier_preparer.quote(name)


def bootstrap_roles(
    engine: Engine, *, database: str, migrator_password: str, app_password: str
) -> None:
    """Create or correct the migrator and application roles. Idempotent.

    Must run as a superuser. Sets both passwords on every run, which also rotates them.
    """
    for password in (migrator_password, app_password):
        if len(password) < MIN_PASSWORD_LENGTH:
            msg = f"role passwords must be at least {MIN_PASSWORD_LENGTH} characters"
            raise BootstrapError(msg)
    verifiers = {
        MIGRATOR_ROLE: scram_sha256_verifier(migrator_password),
        APP_ROLE: scram_sha256_verifier(app_password),
    }
    with engine.begin() as connection:
        is_superuser = connection.execute(
            text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
        ).scalar_one()
        if not is_superuser:
            msg = "role bootstrap must run as a PostgreSQL superuser"
            raise BootstrapError(msg)

        for role, verifier in verifiers.items():
            if not _SCRAM_VERIFIER.match(verifier):  # defensive: it is embedded in SQL
                msg = "unexpected SCRAM verifier format"
                raise BootstrapError(msg)
            exists = connection.execute(
                text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role}
            ).first()
            verb = "ALTER" if exists else "CREATE"
            statement = (
                f"{verb} ROLE {_ident(connection, role)} WITH {ROLE_ATTRIBUTES} "
                f"PASSWORD '{verifier}'"
            )
            # exec_driver_sql: the verifier contains ':' which text() would parse as bind
            # parameters. Errors are re-raised without the statement, which holds the
            # verifier (a leaked verifier allows offline password guessing).
            try:
                connection.exec_driver_sql(statement)
            except DBAPIError as exc:
                cause = type(exc.orig).__name__ if exc.orig is not None else type(exc).__name__
                msg = f"could not {verb.lower()} role {role}: {cause}"
                raise BootstrapError(msg) from None

        # The application must never be able to act as the owner.
        memberships = connection.execute(
            text(
                "SELECT parent.rolname FROM pg_auth_members AS m "
                "JOIN pg_roles AS parent ON parent.oid = m.roleid "
                "JOIN pg_roles AS member ON member.oid = m.member "
                "WHERE member.rolname = :app"
            ),
            {"app": APP_ROLE},
        ).scalars()
        for parent in memberships:
            connection.execute(
                text(f"REVOKE {_ident(connection, parent)} FROM {_ident(connection, APP_ROLE)}")
            )

        db = _ident(connection, database)
        migrator = _ident(connection, MIGRATOR_ROLE)
        app = _ident(connection, APP_ROLE)
        schema = _ident(connection, SCHEMA)
        # Database level: exactly CONNECT for both roles (no CREATE, no TEMP), every run.
        connection.execute(text(f"REVOKE ALL ON DATABASE {db} FROM PUBLIC, {migrator}, {app}"))
        connection.execute(text(f"GRANT CONNECT ON DATABASE {db} TO {migrator}, {app}"))
        connection.execute(text(f"ALTER SCHEMA {schema} OWNER TO {migrator}"))
        connection.execute(text(f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC"))
        connection.execute(text(f"REVOKE CREATE ON SCHEMA {schema} FROM {app}"))
        # Schema USAGE and table privileges for the app are granted by the migrations,
        # which run as the schema owner (migration 0003).
    logger.info(
        "database roles bootstrapped", extra={"event": "db.bootstrap", "outcome": "succeeded"}
    )


_ROLE_CHECK = text(
    """
    SELECT r.rolsuper, r.rolbypassrls, r.rolcreaterole, r.rolcreatedb, r.rolreplication,
           pg_has_role(current_user, n.nspowner, 'MEMBER') AS member_of_schema_owner,
           has_schema_privilege(current_user, n.oid, 'CREATE') AS can_create_in_schema,
           pg_has_role(current_user, c.relowner, 'MEMBER') AS member_of_audit_owner,
           has_table_privilege(current_user, c.oid, 'UPDATE') AS audit_update,
           has_table_privilege(current_user, c.oid, 'DELETE') AS audit_delete,
           has_table_privilege(current_user, c.oid, 'TRUNCATE') AS audit_truncate,
           has_table_privilege(current_user, c.oid, 'TRIGGER') AS audit_trigger,
           has_table_privilege(current_user, c.oid, 'INSERT') AS audit_insert,
           (SELECT count(*) FROM pg_class AS o
             WHERE o.relnamespace = n.oid
               AND pg_has_role(current_user, o.relowner, 'MEMBER')) AS owned_relations,
           has_database_privilege(current_user, current_database(), 'CREATE')
               AS can_create_in_database,
           has_database_privilege(current_user, current_database(), 'TEMP')
               AS can_create_temp,
           ARRAY(SELECT parent.rolname FROM pg_auth_members AS m
                   JOIN pg_roles AS parent ON parent.oid = m.roleid
                  WHERE m.member = r.oid ORDER BY 1) AS member_of
      FROM pg_roles AS r, pg_namespace AS n, pg_class AS c
     WHERE r.rolname = current_user
       AND n.nspname = :schema
       AND c.relnamespace = n.oid AND c.relname = :table
    """
)


def find_application_role_violations(connection: Connection) -> list[str]:
    """Reasons the connected role could alter audit history. Empty means safe."""
    row = connection.execute(_ROLE_CHECK, {"schema": SCHEMA, "table": AUDIT_TABLE}).first()
    if row is None:
        return [f"table {SCHEMA}.{AUDIT_TABLE} not found: run migrations first"]
    checks = {
        "role is a superuser": row.rolsuper,
        "role bypasses row-level security": row.rolbypassrls,
        "role can create roles": row.rolcreaterole,
        "role can create databases": row.rolcreatedb,
        "role has replication privileges": row.rolreplication,
        "role is (a member of) the schema owner": row.member_of_schema_owner,
        "role can create objects in the schema": row.can_create_in_schema,
        "role is (a member of) the audit_event owner": row.member_of_audit_owner,
        "role can UPDATE audit_event": row.audit_update,
        "role can DELETE from audit_event": row.audit_delete,
        "role can TRUNCATE audit_event": row.audit_truncate,
        "role can create triggers on audit_event": row.audit_trigger,
        "role owns objects in the schema": row.owned_relations > 0,
        "role can create schemas in the database": row.can_create_in_database,
        "role can create temporary objects": row.can_create_temp,
    }
    violations = [reason for reason, failed in checks.items() if failed]
    if row.member_of:
        # Any membership is refused: roles such as pg_write_all_data grant table
        # privileges, and membership in an owner role would allow SET ROLE.
        violations.append(f"role is a member of other roles: {', '.join(row.member_of)}")
    if not row.audit_insert:
        violations.append("role cannot INSERT into audit_event (grants missing)")
    return violations


def require_safe_application_role(engine: Engine) -> None:
    """Raise :class:`UnsafeDatabaseRoleError` unless the engine's role is least-privileged."""
    with engine.connect() as connection:
        violations = find_application_role_violations(connection)
    if violations:
        raise UnsafeDatabaseRoleError(violations)
