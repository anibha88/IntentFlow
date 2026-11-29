# ADR-0002: Database roles and audit-event integrity

- **Status:** Proposed. The technical lead must record acceptance.
- **Date:** 2026-11-30
- **Deciders:** Technical lead (acceptance pending)
- **Spec references:** S4, S12.5, S16.3
- **Plan references:** FND-03, FND-05; follow-ups AUZ-04, OPS-03
- **Implemented in:** commit `e0ccad0` (roles, migration 0003) and the S0 finalization
  commits (startup-check and bootstrap hardening, migration owner check, tests)

## Context

Spec S12.5 requires an append-only audit log; plan FND-05 asks for "no update or delete
for the application role", enforced in the database. The first S0 implementation used
triggers on `audit_event` while the API, worker and migrations all connected as the
PostgreSQL superuser that owned the tables. That gave no protection against the
application: a superuser bypasses permission checks and can set
`session_replication_role = replica` (which skips ordinary triggers), and a table owner
can `ALTER TABLE ... DISABLE TRIGGER`. Both bypasses were reproduced on 2026-11-29.

## Decision

Protect audit events by **privilege separation**, with the triggers kept as a second
layer. Three roles, each credential given only to the process that needs it:

| Role | Attributes | Owns | Used by |
|---|---|---|---|
| Bootstrap superuser (`postgres` in the stack) | Superuser | The database | One-shot `db-bootstrap` job only |
| `insuredocs_migrator` | `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS` | Schema `public` and every table, trigger and function | One-shot `migrate` job only |
| `insuredocs_app` | Same as migrator | Nothing | API and worker only |

### Role bootstrap (`insuredocs-db-bootstrap`, `insuredocs/db/roles.py`)

Runs as the superuser before every migration run and is idempotent. Each run:

- creates or corrects both roles and forces the attributes above, so a role widened by
  hand (for example made `SUPERUSER`) is reset;
- sets both passwords from SCRAM-SHA-256 verifiers computed client-side, so plain
  passwords never reach the server or its logs (this also rotates them);
- removes every role membership of `insuredocs_app` (so it cannot `SET ROLE` to an owner,
  nor inherit predefined roles such as `pg_write_all_data`);
- resets database privileges to exactly `CONNECT` for both roles (no `CREATE`, no
  `TEMP`) and revokes everything from `PUBLIC`;
- makes the migrator the owner of schema `public`, revokes `PUBLIC` access to it, and
  revokes `CREATE` on it from the app role.

It refuses to run as anything but a superuser.

### Privileges (migration 0003)

Run by the schema owner. The app role gets schema `USAGE` and, table by table:

- `audit_event`: `SELECT, INSERT` only;
- every other content table: `SELECT, INSERT, UPDATE, DELETE`;
- `alembic_version`: nothing. Never `TRUNCATE`, `TRIGGER` or `REFERENCES`.

Default privileges are not used: a new table has no application access until a
migration grants it. `tests/integration/test_roles.py` fails if a table has no recorded
grant decision.

### Fail-closed checks

- **API and worker startup** (`find_application_role_violations`): exit with code 2
  before serving if the connected role is a superuser; can bypass RLS, create roles or
  databases, or replicate; is a member of any role; is or belongs to the schema owner
  or the `audit_event` owner; owns any object in the schema; can create schemas,
  temporary objects or objects in the schema; holds `UPDATE`, `DELETE`, `TRUNCATE` or
  `TRIGGER` on `audit_event`; or lacks `INSERT` on it.
- **Migrations** (`insuredocs/db/migrations/env.py`) refuse to run as a superuser, and
  refuse to run as any role other than the owner of schema `public`.
- **Bootstrap** refuses to run as a non-superuser.

### Triggers (migration 0001, second layer)

They reject `UPDATE`, `DELETE` and `TRUNCATE` on `audit_event` for any role that has the
privilege and has not disabled them. Today that means the owner: they stop accidental
changes, for example in a migration, and make a deliberate change visible in reviewed
migration code. They are not a control against the owner or a superuser.

## Security guarantee (exact)

**The application role cannot modify or delete existing audit events.** A database
administrator, the schema owner (`insuredocs_migrator`, which can disable the triggers),
a PostgreSQL superuser, or anyone with administrative access to the host or the
database files can still modify the database, including audit events. The audit log is
**not tamper-proof**.

Verified by integration tests run with the real application credentials
(`tests/integration/test_roles.py`): `UPDATE`, `DELETE` and `TRUNCATE` on audit events;
disabling, dropping or replacing the trigger or its function; altering, renaming,
re-owning or dropping the table; rules and comments on it; setting
`session_replication_role` (directly or through `set_config`); `SET ROLE` or
`SET SESSION AUTHORIZATION` to privileged roles; granting itself a role; creating roles,
databases, schemas, temporary tables, functions or tables. Each is refused with SQLSTATE
`42501`. Granting itself table privileges is not refused by PostgreSQL (it only warns
that nothing was granted); the test checks that the grant has no effect. `make test-stack` checks that the running API and
worker are connected as `insuredocs_app` and hold only its credential.

## Limitations and residual risks

1. **Administrators and the host (accepted for Milestone 1).** As stated above. The
   product owner's S0 finalization instructions (30 November 2026) accept this residual
   risk for Milestone 1 and exclude hash chaining or an external append-only store unless
   separately approved. The `test_residual_risk_*` tests demonstrate it deliberately, so a
   future change in protection is noticed. On the local stack all three passwords sit
   together in `deploy/secrets/`, so anyone who can read that directory has all of them.
2. **The application can write false audit events.** It has `INSERT`, so it can add rows
   with any content, including a chosen `created_at` (the column has a default but
   accepts a supplied value). Audit timestamps are therefore asserted by the
   application, not by the database. Not changed here; a server-assigned timestamp
   (trigger or column-level grants) is a candidate for plan AUZ-04, needing approval.
3. **Database read access is broader than the planned API policy.** Spec S12.5 and plan
   AUZ-04 make the audit log readable only by the Auditor role. That is an *application*
   rule. At the database level the app role can `SELECT` all audit events of all
   tenants, including `query_text`, as it must in order to serve the Auditor API. The
   same holds for tenant isolation of content (spec S12): it is enforced by the
   application's authorization layer, not by database row-level security.
4. **`ingestion_event` is mutable by the application** (`SELECT, INSERT, UPDATE,
   DELETE`), unchanged from migration 0003. Making it append-only would change its
   semantics and needs a separate decision (plan ING-01/ING-04).
5. **The checks run at startup.** Privileges widened while a service runs are detected
   at its next start. `db-bootstrap` runs on every `make up` and resets the role
   attributes, memberships and database privileges, but not extra table grants; those are
   caught by the startup check, which then refuses to start.

## Consequences

- A stack created before 2026-11-29 (superuser named `insuredocs`) must be recreated with
  `make clean && make up`.
- Every migration that adds a table must grant the app role exactly what it needs and
  update `EXPECTED_APP_GRANTS` in `tests/integration/test_roles.py`.
- Migrations that need superuser rights cannot run through `insuredocs-migrate`; they
  would need a separate, reviewed bootstrap step.

## Conditions to reopen

- Audit events must be protected against administrators or the host (then add tamper
  evidence, such as hash chaining or an external append-only store, under plan OPS-03).
- Audit timestamps must be server-assigned (limitation 2).
- Spec S12 moves tenant isolation into the database (row-level security).
- A deployment target cannot provide a superuser for bootstrap (managed PostgreSQL).
