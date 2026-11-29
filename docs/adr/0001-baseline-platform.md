# ADR-0001: Baseline platform and S0 toolchain

- **Status:** Proposed. The technical lead must record acceptance; see "Decisions awaiting
  approval" below.
- **Date:** 2026-11-29
- **Deciders:** Technical lead (acceptance pending)
- **Spec references:** S3.2, S4, S13.1, S16, S17
- **Plan references:** FND-01 to FND-06, FND-08; decisions D-07, D-08, D-09, D-10, D-13.
  Plan references to "ADR-0" mean this document.

## Context

Spec S3.2 fixes the baseline platform. The approved plan (signed 29 November 2026) lists
proposed defaults for the toolchain (plan §12.2) and leaves supporting tools to be chosen
in FND-01 and FND-05 (D-13). This ADR records those choices and every interpretation
made while implementing S0 where the spec or plan was silent or inconsistent.

It does **not** choose any component reserved for measured selection (spec S18): no
search store, vector database, embedding model, reranker, LLM provider, extractor or OCR
engine is included or assumed.

## Decisions

### Fixed by spec S3.2 (recorded, not reopened)

| Area | Implementation |
|---|---|
| Language | Python, typed, `mypy --strict` |
| API framework | FastAPI |
| Metadata store, queue, audit | PostgreSQL 17 (spec: 16 or later) |
| Orchestration | Docker Compose, images pinned by digest, one command to start |
| Observability | OpenTelemetry, local Prometheus-compatible metrics, local trace viewer |
| Licensing | Shipped components need commercial-use-compatible licences; copyleft needs review |

### Toolchain (plan §12.2 defaults, approved with the plan)

| ID | Decision | Choice |
|---|---|---|
| D-07 | CI platform | GitHub Actions. Actions pinned to commit SHAs. |
| D-08 | Package and environment manager | `uv` 0.11.14, committed `uv.lock`, `--frozen` everywhere |
| D-09 | Python version | 3.12 (`requires-python >=3.12,<3.13`; image `python:3.12.16-slim-trixie`) |
| D-10 | Naming | Repository keeps its name; package `insuredocs`; README retitled InsureDocs |

### Supporting tools (D-13, chosen here)

| Tool | Choice | Reason | Licence |
|---|---|---|---|
| ORM and migrations | SQLAlchemy 2 (typed models), Alembic | Standard for PostgreSQL in Python; versioned migrations; autogenerate used only as a draft and reviewed | MIT |
| PostgreSQL driver | psycopg 3 (binary) | Recommended SQLAlchemy driver; COPY and server-side cursors for later ingestion | **LGPL-3.0: needs licence review** |
| Settings | pydantic-settings | Typed validation; Docker secrets support | MIT |
| Format and lint | Ruff (includes the `G` rules that ban formatted log messages) | One fast tool | MIT |
| Types | mypy (strict) with the Pydantic plugin | Spec S3.2 | MIT |
| Tests | pytest, pytest-cov, `httpx2` for the FastAPI test client | Markers `unit`, `integration`, `stack`, `eval`, `security`, `benchmark` | MIT / BSD |
| Task runner | GNU Make | Available on developer machines and CI runners | — |
| Collector | OpenTelemetry Collector 0.166.0 | Single OTLP endpoint for the app; backends can change without code changes | Apache-2.0 |
| Trace viewer | Jaeger 2.23.0 (in-memory storage) | Accepts OTLP natively | Apache-2.0 |
| Metrics | Prometheus 3.16.0 | Spec S3.2 | Apache-2.0 |
| Security tooling (not shipped) | gitleaks, pip-audit, actionlint | Secret, vulnerability and workflow checks | MIT / Apache-2.0 |

Grafana was not chosen: it is AGPL-3.0 and would need licence review (spec S3.2) for no
S0 benefit.

## Interpretations made in S0

Each item is a place where the spec or plan was silent or inconsistent. They are open to
review; none changes intent.md, spec.md or plan.md.

1. **`/healthz` is unauthenticated.** Spec S13.1 lists it under the Platform Operator
   role, but container health checks cannot authenticate and authorization does not
   exist until AUZ-01. It returns only `{"status": ...}`.
2. **`/metrics` is not served by the API.** Spec S13.1 restricts it to the Platform
   Operator. Exposing it unauthenticated would contradict that, so metrics go to
   Prometheus through the collector until AUZ-01 provides the role.
3. **Telemetry UIs are opt-in.** Spec S16.3 publishes only the API and UI ports. Jaeger
   and Prometheus are published on 127.0.0.1 only with `make up-observe`.
4. **Distroless telemetry images have no Docker health check.** The collector and
   Jaeger images contain no shell or HTTP client. Their health is visible as Prometheus
   scrape targets and is verified by `make test-stack`.
5. **Enumerations are `text` with `CHECK` constraints**, not PostgreSQL enum types,
   because spec S4 calls them extendable.
6. **`extraction_confidence` is a number from 0 to 1.** Spec S4 lists the field and S7.3
   mentions a "low" label. The number keeps information; the label can be derived.
7. **`tenant_id` on `relation`, `ingestion_event` and `audit_event`.** Spec S4 does not
   list it for these tables, but they carry tenant-owned information. On `relation` it is
   the tenant that owns the `from` side. `source` stays global.
8. **Composite foreign keys enforce tenant consistency** between parents and children.
   Not required by the spec; added as defence in depth for spec S12.
9. **Chunk membership is a join table, `chunk_block`** (migration 0002), not the
   `chunk.block_ids uuid[]` column of migration 0001. Spec S4 lists `block_ids` as a key
   field of `chunk`; the field is kept as a relationship, stored as rows. Reason: array
   elements cannot be foreign keys, so the array allowed missing blocks, blocks of
   another version or tenant, and duplicates. Now:
   - composite foreign keys `(chunk_id, version_id, tenant_id)` and
     `(block_id, version_id, tenant_id)` guarantee each member exists and shares the
     chunk's version and tenant;
   - primary key `(chunk_id, block_id)` prevents duplicates;
   - deferred constraint triggers enforce "one or more blocks" (spec S4) at commit,
     replacing the 0001 check `cardinality(block_ids) >= 1`;
   - order within a chunk is `block.ordinal`; no position column, since a second
     ordering could contradict the first.
   Trade-off: reading a chunk's blocks is a join instead of one column read. The
   primary key covers chunk → blocks; `ix_chunk_block_block_id` covers block → chunks
   (citation mapping and the delete check).
10. **Ingestion outcomes** (`succeeded`, `failed`, `rejected`, `quarantined`) are not
    enumerated in the spec; they follow the terminal states in spec S4.
11. **Worker in S0** only checks the database and writes a heartbeat. The job queue is
    plan ING-01 (S1).
12. **Evaluation smoke job** exists in CI but has no tests until EVL-01 and the fake
    adapters of IDX-01 (both S1). It reports that explicitly instead of passing a
    placeholder test.
13. **Extra modules** not listed in spec S17.1 but named in the plan:
    `insuredocs/db/`, `insuredocs/telemetry/`, `insuredocs/config.py`; plus
    `insuredocs/worker.py` for the worker process.
14. **ADR numbering** (see `docs/adr/README.md`): this file is 0001 because plan FND-08
    names it so; plan IDX-03's `0001…0003` file names will move to the next free numbers.
15. **Strict typing applies to the whole package**, tests and scripts, which is stricter
    than plan FND-01 (five core packages).
16. **Audit events are protected by privilege separation; triggers are a second layer.**
    The earlier wording ("enforcement uses triggers, which also bind the table owner")
    was wrong as a security claim while the application connected as the superuser that
    owned the tables. A superuser bypasses permission checks and can set
    `session_replication_role = replica`, which skips ordinary triggers; a table owner
    can `ALTER TABLE ... DISABLE TRIGGER`. Both were reproduced on 2026-11-29. The model
    is now described in "Audit event security model" below. This also meets plan FND-05
    as written ("no update or delete for the application role"), which the trigger-only
    version did not.
17. **Price file schema** (`config/prices.yaml`): price per million units by provider,
    model and operation, with a source URL. Spec S16.2 does not define the format. The
    file has no entries.

## Audit event security model (spec S12.5, S16.3)

### Roles

| Role | Attributes | Owns | Credential given to |
|---|---|---|---|
| `postgres` | Superuser (bootstrap only) | The database | The one-shot `db-bootstrap` job only |
| `insuredocs_migrator` | `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS` | Schema `public` and every table, trigger and function | The one-shot `migrate` job only |
| `insuredocs_app` | Same as migrator | Nothing | The API and worker |

`insuredocs-db-bootstrap` (`insuredocs/db/roles.py`) creates or corrects both roles on
every stack start: it forces the attributes above, removes any role memberships of the
app role, sets passwords from SCRAM-SHA-256 verifiers computed client-side (the plain
password never reaches the server or its logs), revokes database and schema access from
`PUBLIC`, and gives the schema to the migrator. Migration 0003 grants the app role
schema `USAGE` and, per table, `SELECT, INSERT, UPDATE, DELETE` on content tables but
only `SELECT, INSERT` on `audit_event`; never `TRUNCATE`, `TRIGGER` or `REFERENCES`, and
nothing on `alembic_version`. Default privileges are not used, so a new table has no
application access until a migration grants it.

### Controls

1. **Privileges (primary).** The app role cannot `UPDATE`, `DELETE` or `TRUNCATE`
   `audit_event`, cannot disable its triggers (not the owner), cannot set
   `session_replication_role` (superuser-only), cannot `SET ROLE` to the migrator
   (not a member), and cannot create objects in the schema.
2. **Startup check (fail closed).** The API and worker run
   `find_application_role_violations` before serving and exit with code 2 if their role
   is a superuser, can bypass RLS, create roles or databases, has replication rights,
   is or belongs to the schema or `audit_event` owner, owns any object in the schema, can
   create objects there, or holds `UPDATE`, `DELETE`, `TRUNCATE` or `TRIGGER` on
   `audit_event`. Alembic refuses to run as a superuser, and bootstrap refuses to run as
   anything else.
3. **Triggers (secondary).** The 0001 triggers reject `UPDATE`, `DELETE` and `TRUNCATE`
   for any role that has the privilege but has not disabled them. Their value now is
   stopping accidental changes by the owner, for example in a migration; a deliberate
   change has to disable them visibly in reviewed migration code.

### Residual risk (accepted for Milestone 1, not mitigated)

Anyone holding the migrator or superuser credential can alter or delete audit rows: the
owner by disabling the triggers, the superuser by skipping them or bypassing every
check. Two integration tests (`test_residual_risk_*`) demonstrate this deliberately.
Mitigations in place: those credentials are given only to one-shot jobs that exit before
the API starts, and long-running services never receive them (checked by
`make test-stack`). On the local stack all three passwords sit together in
`deploy/secrets/`, so anyone with that directory has all of them.

Not implemented: tamper evidence against administrators, such as hash-chaining audit
rows or copying them to an external append-only store. Spec S12.5 asks for an
append-only log readable by the Auditor role; it does not ask for protection against
database administrators. Proposed as a follow-up under plan OPS-03, for a product-owner
decision.

## Decisions awaiting approval

- **Licence review (spec S3.2) of three runtime packages.** `make licences` fails until a
  named reviewer records a decision in `scripts/check_licences.py`:
  - `psycopg`, `psycopg-binary`: LGPL-3.0-only. Alternative without review: `pg8000`
    (BSD-3-Clause), at some cost in performance and features.
  - `certifi`: MPL-2.0, a CA certificate bundle required transitively by the
    OpenTelemetry OTLP/HTTP exporter (through `requests`).
- **Acceptance of this ADR** by the technical lead.
- **Audit residual risk** (section above): accept it for Milestone 1, or schedule tamper
  evidence (hash chaining or an external append-only store) under plan OPS-03.

## Consequences

- One command (`make up`) starts the stack from a fresh clone; `make check` is the local
  pre-push gate and matches CI.
- Backends for traces and metrics can change by editing `deploy/otel/collector.yaml`.
- The CI security job stays red until the licence review is recorded.

## Conditions to reopen

- A spec revision changes S3.2.
- The licence review rejects psycopg or certifi.
- Audit events must be protected against database administrators, not only the
  application (then add tamper evidence; see the audit security model).
- Python 3.12 blocks a component chosen by a later ADR.
