# ADR-0001: Baseline platform and S0 toolchain

- **Status:** Proposed. The technical lead must record acceptance; see "Decisions awaiting
  approval" below.
- **Date:** 2026-11-29 (revised 2026-11-30: driver, licence check, interpretations 9,
  14, 16 and 18–21; audit model moved to ADR-0002)
- **Deciders:** Technical lead (acceptance pending)
- **Spec references:** S3.2, S4, S13.1, S16, S17
- **Plan references:** FND-01 to FND-06, FND-08; decisions D-07, D-08, D-09, D-10, D-13.
  Plan references to "ADR-0" mean this document.
- **Related:** ADR-0002 (database roles and audit-event integrity)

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
| PostgreSQL driver | pg8000 1.31 (pure Python), through SQLAlchemy's `postgresql+pg8000` dialect | Replaces psycopg 3, which is LGPL-3.0 and had no licence approval (spec S3.2). See "PostgreSQL driver" below for the trade-offs | BSD-3-Clause (dependencies: scramp MIT-0, python-dateutil BSD-3-Clause, asn1crypto MIT, tzdata Apache-2.0) |
| Settings | pydantic-settings | Typed validation; Docker secrets support | MIT |
| Format and lint | Ruff (includes the `G` rules that ban formatted log messages) | One fast tool | MIT |
| Types | mypy (strict) with the Pydantic plugin | Spec S3.2 | MIT |
| Tests | pytest, pytest-cov, `httpx2` for the FastAPI test client | Markers `unit`, `integration`, `stack`, `eval`, `security`, `benchmark` | MIT / BSD |
| Task runner | GNU Make | Available on developer machines and CI runners | — |
| Collector | OpenTelemetry Collector 0.166.0 | Single OTLP endpoint for the app; backends can change without code changes | Apache-2.0 |
| Trace viewer | Jaeger 2.23.0 (in-memory storage) | Accepts OTLP natively | Apache-2.0 |
| Metrics | Prometheus 3.16.0 | Spec S3.2 | Apache-2.0 |
| Security tooling (not shipped) | gitleaks, pip-audit, actionlint | Secret, vulnerability and workflow checks | MIT / Apache-2.0 |
| Licence check | `scripts/check_licences.py`, reviews in `docs/licences/reviews.yaml` | See interpretation 21 | — |
| Integration test database | One private PostgreSQL container per run (`scripts/run_integration_tests.py`): own Compose project, database name and password, Docker-chosen port | Tests reset the schema, so they must never reach another checkout's or session's database (this happened with a fixed port on 2026-11-30, and only a password mismatch prevented data loss) | — |

Grafana was not chosen: it is AGPL-3.0 and would need licence review (spec S3.2) for no
S0 benefit.

### PostgreSQL driver

psycopg 3 was replaced by pg8000 because psycopg is LGPL-3.0-only and no authorised
reviewer had approved it (spec S3.2). The full S0 test suite passes on pg8000. The
differences, and how each is handled:

| pg8000 behaviour | Handling | Verified by |
|---|---|---|
| Every server error is one exception class (`ProgrammingError` through SQLAlchemy); no `IntegrityError` | Classify by SQLSTATE and constraint name with `insuredocs.db.errors.server_error`, which never returns the server's message or detail (the detail of a violation contains the failing row) | `tests/unit/test_db_errors.py`, `tests/integration/test_driver.py`, every constraint test |
| `timeout` is a socket timeout for the whole connection, not only for connecting | Setting `database_socket_timeout_seconds` (default 30 s); it bounds every network wait, so it is also the longest a single statement may run. Raise it for jobs with long statements | `test_socket_timeout_bounds_every_statement` |
| A socket timeout raises Python's `TimeoutError`, not a database exception | The engine's `handle_error` hook converts `OSError` into SQLAlchemy `OperationalError` with `connection_invalidated=True`, so callers handle only `SQLAlchemyError` and the pool discards the connection | same test |
| `pool_pre_ping` (`SELECT 1`) leaves a reused connection inside a transaction it opened implicitly; autocommit (needed for `VACUUM`, `CREATE INDEX CONCURRENTLY`) then fails | A pool `checkout` hook rolls that transaction back; a no-op without a round trip when none is open | `test_reused_pooled_connection_is_outside_a_transaction` (fails without the hook) |
| After a socket timeout the connection's buffered stream is released only at the next garbage collection (with a `ResourceWarning`) | Accepted: affects only connections that already failed | collected explicitly in the timeout test |
| Committing a transaction that already failed raises `InterfaceError` (psycopg rolled back silently) | Accepted: stricter. Code must roll back after an error, as SQLAlchemy context managers do | `test_audit_rows_unchanged_after_tampering_attempts` |
| Pure Python | **Performance not measured.** Ingestion throughput with this driver is measured in Track B (plan SYN-04); reopen this choice if it is a bottleneck | — |

Authentication uses SCRAM-SHA-256 (through scramp). TLS is not used on the local stack's
private network; enabling it later needs an `ssl_context` in the engine's connect
arguments.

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

   Reading order is deterministic and stable: `(version_id, ordinal)` is unique, every
   block of a chunk is in the chunk's version (foreign keys), and migration 0004 makes
   `ordinal` immutable for every role, so a chunk's order cannot change during its
   lifetime. Migration 0002 copies existing arrays and fails, changing nothing, if an
   element names a missing block or one from another version or tenant (tested).
   **Not enforced by the database:** contiguity (no skipped blocks), section boundaries
   and size limits. Those are chunking-pipeline rules for plan EXT-04, which must test
   them; `test_database_does_not_enforce_contiguity_or_section_boundaries` records the
   limit.
10. **Ingestion outcomes** (`succeeded`, `failed`, `rejected`, `quarantined`) are not
    enumerated in the spec; they follow the terminal states in spec S4.
11. **Worker in S0** only checks the database and writes a heartbeat. The job queue is
    plan ING-01 (S1).
12. **Evaluation smoke job** exists in CI but has no tests until EVL-01 and the fake
    adapters of IDX-01 (both S1). It reports that explicitly instead of passing a
    placeholder test.
13. **Extra modules** not listed in spec S17.1 but named in the plan:
    `insuredocs/db/` (including `roles.py`, `bootstrap.py`, `errors.py`),
    `insuredocs/telemetry/`, `insuredocs/config.py`; plus `insuredocs/worker.py` for the
    worker process.
14. **ADR numbering** (see `docs/adr/README.md`): file numbers are sequential in order
    of creation, and component ADRs carry the spec name in their title. This file is
    0001 because plan FND-08 names it so; 0002 is the database-roles ADR. The spec's
    ADR-1 to ADR-6 take the next free numbers when written. The plan's file references
    were updated to match (plan.md revision note, 30 November 2026).
15. **Strict typing applies to the whole package**, tests and scripts, which is stricter
    than plan FND-01 (five core packages).
16. **Audit events are protected by privilege separation; triggers are a second layer.**
    The earlier wording ("enforcement uses triggers, which also bind the table owner")
    was wrong as a security claim while the application connected as the superuser that
    owned the tables. Recorded in full, with the exact guarantee and residual risks, in
    ADR-0002.
17. **Price file schema** (`config/prices.yaml`): price per million units by provider,
    model and operation, with a source URL. Spec S16.2 does not define the format. The
    file has no entries.
18. **PostgreSQL driver is pg8000**, not psycopg, for licence reasons; see "PostgreSQL
    driver" above. Database errors are classified by SQLSTATE, not exception class.
19. **`block.ordinal` is immutable** (migration 0004). Spec S4 lists `ordinal` but says
    nothing about changing it; immutability is what makes it usable as chunk reading
    order (interpretation 9). Re-processing a version writes new blocks.
20. **Integration tests run against a private database per run** (see the supporting
    tools table). The fixtures drop and recreate the schema and refuse any database
    other than the one the runner created for that run.
21. **Licence check scope and review records.** Spec S3.2 sets the policy but not the
    procedure. `make licences` checks the Python runtime distributions locked in
    `uv.lock`, at the installed (locked) versions. Not covered: development tools
    (exempt), base images and their OS packages, and third-party images
    (`postgres`, `otel/opentelemetry-collector`, `jaegertracing/jaeger`,
    `prom/prometheus`, all run locally and not shipped in S0). Unknown or unrecognised
    licences fail. Copyleft or unrecognised packages pass only with an *approved* review
    in `docs/licences/reviews.yaml` naming the reviewer, an ISO date, a decision and a
    conclusion, recorded for exactly the licence detected now; a licence change
    invalidates the review.

## Database roles and audit integrity

Moved to ADR-0002, which records the three-role model, the exact guarantee ("the
application role cannot modify or delete existing audit events"; administrators,
the schema owner, a superuser or the host still can) and the residual risks.

## Decisions awaiting approval

- **Licence review of `certifi` 2026.11.20 (spec S3.2).** Licence: Mozilla Public
  License 2.0 (MPL-2.0), a file-level copyleft licence. It is a bundle of CA
  certificates, used unmodified. Dependency path: `insuredocs` →
  `opentelemetry-exporter-otlp-proto-http` → `requests` → `certifi` (also through
  `opentelemetry-exporter-http-transport[requests]`). It cannot be removed without
  replacing the OTLP/HTTP exporter (an architecture change). `make licences` fails until a
  named reviewer records a decision in `docs/licences/reviews.yaml`. No conclusion is
  recorded here: the reviewer decides, including what notice or source-availability
  obligations the product must meet when shipping it.
- **psycopg:** resolved by replacing it with pg8000; no review needed unless psycopg is
  reintroduced.
- **Acceptance of this ADR** by the technical lead.

## Consequences

- One command (`make up`) starts the stack from a fresh clone; `make check` is the local
  pre-push gate and matches CI.
- Backends for traces and metrics can change by editing `deploy/otel/collector.yaml`.
- The CI security job stays red until the certifi review is recorded.

## Conditions to reopen

- A spec revision changes S3.2.
- The licence review rejects certifi (then the OTLP exporter must change).
- pg8000 is a measured bottleneck in Track B, or an authorised reviewer approves psycopg's
  LGPL-3.0 licence and its performance is needed.
- Python 3.12 blocks a component chosen by a later ADR.
