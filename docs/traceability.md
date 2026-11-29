# Traceability

Maps plan tasks to spec sections and to the files and tests that implement them. Update
it in the same pull request as the change (gate G8).

Status: **Implemented** = code and tests merged or in review; **Pending** = not started.

## S0 — Engineering foundation

| Task | Spec | Status | Implementation | Verification |
|---|---|---|---|---|
| FND-01 Scaffold and toolchain | S3.2, S17.1, S17.2 | Implemented | `pyproject.toml`, `uv.lock`, `.python-version`, `insuredocs/` packages, `Makefile`, `.pre-commit-config.yaml`, `.editorconfig`, `.gitignore` | `make check`; `tests/unit/test_packages.py` |
| FND-02 CI pipeline | S16.3, S17.2 | Implemented | `.github/workflows/ci.yml`, `nightly.yml`, `scripts/check_licences.py`, `docs/licences/reviews.yaml`, `scripts/run_integration_tests.py`, `.gitleaks.toml` | `make workflow-lint`; `tests/unit/test_check_licences.py`; each job's `make` target run locally |
| FND-03 Docker Compose stack | S3.1, S3.2, S16.3 | Implemented | `Dockerfile`, `.dockerignore`, `deploy/compose*.yaml`, `deploy/otel/`, `deploy/prometheus/`, `insuredocs/worker.py`, `insuredocs/api/main.py`, `scripts/create_secrets.py`, `scripts/wait_for_stack.py` | `make up`; `tests/stack/test_stack.py`; `tests/integration/test_services.py`; `tests/unit/test_api.py`, `test_worker.py` |
| FND-04 Configuration and secrets | S3.2, S16.2, S16.3 | Implemented | `insuredocs/config.py`, `config/*.yaml`, `config/schemas/`, `.env.example`, `scripts/generate_config_schemas.py` | `tests/unit/test_config.py` |
| FND-05 Data model and migrations | S4, S6.2, S12.5, S17.2 | Implemented | `insuredocs/db/` (incl. `roles.py`, `bootstrap.py`, `errors.py`, `engine.py`), migrations `0001_core_data_model.py`, `0002_chunk_block.py`, `0003_app_role_privileges.py`, `0004_block_ordinal_immutable.py`, `docs/data-model.md`, ADR-0002 | `tests/integration/test_migrations.py`, `test_constraints.py`, `test_roles.py`, `test_driver.py`; `tests/unit/test_models.py`, `test_data_model_doc.py`, `test_roles.py`, `test_db_errors.py`; stack role checks in `tests/stack/test_stack.py` |
| FND-06 Observability baseline | S16.1, S3.2 | Implemented | `insuredocs/telemetry/`, request middleware in `insuredocs/api/main.py` | `tests/unit/test_logging_guard.py`, `test_api.py`; `tests/stack/test_stack.py` |
| FND-08 Documentation and ADRs | S0, S18 | Implemented | `CONTRIBUTING.md`, `CLAUDE.md`, `docs/adr/`, `docs/traceability.md`, `docs/data-model.md`, `deploy/README.md` | Review |
| FND-07 Synthetic fixture corpus | S17.2, S12.4 | Pending (S1) | — | — |

## Spec sections touched by S0

| Spec | Where |
|---|---|
| S3.1 Components | Compose services: postgres, migrate, api, worker, otel-collector, jaeger, prometheus. Search store absent until ADR-1. |
| S3.2 Platform | ADR-0001 (incl. pg8000 driver and licence check, interpretations 18–21) |
| S4 Data model | `insuredocs/db/models.py`, migrations 0001–0004, `docs/data-model.md`. `chunk.block_ids` stored as `chunk_block` rows (ADR-0001 interpretation 9) |
| S5.2 Source rules | `config/sources.yaml` schema only (approval pair rule) |
| S11.3 Authority order | `config/authority.yaml` (provisional, OQ3) |
| S12.5 Audit append-only | App role limited to `SELECT, INSERT` (migration 0003, `insuredocs/db/roles.py`), startup role check; triggers in migration 0001 as a second layer. ADR-0002 |
| S13.1 API | `GET /healthz` only; interpretations 1–2 in ADR-0001 |
| S16.1 Telemetry | `insuredocs/telemetry/`; collector, Jaeger, Prometheus |
| S16.2 Prices | `config/prices.yaml` (empty, schema only) |
| S16.3 Security hygiene | Docker secrets, non-root containers, localhost ports, licence and vulnerability checks |
| S17.1 Layout | Package layout plus the plan's `db/`, `telemetry/`, `config.py` (ADR-0001, interpretation 13) |
| S17.2 Testing and CI | Test markers, `deploy/compose.test.yaml`, CI workflows |

## Pipeline rules the database does not enforce

| Rule | Spec | Enforced by | Test obligation |
|---|---|---|---|
| Chunks contain contiguous blocks | S7.5 | Chunking pipeline (plan EXT-04) | EXT-04 property tests |
| Chunks do not cross section boundaries | S7.5 | Chunking pipeline (plan EXT-04) | EXT-04 property tests |
| Chunk size limits | S7.5 | Chunking pipeline (plan EXT-04) | EXT-04 property tests |

`tests/integration/test_constraints.py::test_database_does_not_enforce_contiguity_or_section_boundaries`
records that the database accepts chunks that break these rules.

## Proposed spec revisions (not applied; need product-owner approval)

| Spec | Proposal | Reason |
|---|---|---|
| S4 `chunk` | Note that `block_ids` is stored as `chunk_block` rows, ordered by `block.ordinal`, and that `ordinal` is immutable | Integrity (ADR-0001, interpretations 9 and 19) |
| S12.5 | State the guarantee as "the application role cannot modify or delete audit events; administrators can", and that Auditor-only read access is enforced by the application | Accuracy (ADR-0002) |
| S13.1 | `/healthz` unauthenticated; `/metrics` not served by the API until AUZ-01 | ADR-0001, interpretations 1–2 |
