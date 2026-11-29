# Implementation Plan: InsureDocs — Milestone 1

**Status:** Draft — awaiting product-owner approval. No implementation has started.
**Version:** 0.1
**Date:** 29 November 2026
**Inputs:** `intent.md` v0.3 (committed in `0656509`), `spec.md` v0.1 (in the working tree, not yet committed)

---

## 0. Read this first

### 0.1 Repository baseline (inspected 29 November 2026)

| Item | Finding | Consequence for the plan |
|---|---|---|
| Files | `README.md` (one line: `# IntentFlow`), `intent.md`, `spec.md` | Nothing to reuse. Every foundation is new. |
| Code, dependencies, tooling | None: no `pyproject.toml`, lock file, tests, Dockerfiles, Compose file, CI workflows or migrations | Milestone M1 builds all of these |
| Engineering instructions | None: no `CLAUDE.md`, `CONTRIBUTING.md`, `.editorconfig` or ADRs | FND-08 creates them |
| Git | Branch `main`, 2 commits. Remote `origin` is a GitHub repository named `IntentFlow`. `spec.md` is untracked. | CI is planned on GitHub Actions (assumption, §12 D-07) |
| Approvals | Both `intent.md` and `spec.md` say "Draft", and their approval checkboxes are unsigned | The brief calls them approved. §12 D-01 asks for the sign-off to be recorded. |
| Local tools (developer machine only) | Python 3.13, `uv`, Docker present; Poetry absent | Not a decision. Only used to check that the proposed toolchain is plausible (§12 D-08, D-09). |

### 0.2 Conventions

- **Spec references:** the spec has no requirement IDs, so this plan cites its sections as `S§x.y` and the intent as `I§x.y`. The specification itself is not changed.
- **Priority:** P0 = essential foundation; P1 = required for Milestone 1; P2 = important improvement; P3 = future or North Star.
- **Size:** S / M / L describe **relative complexity only**. They are not durations; the timeline is open (OQ6).
- **Human gates:** 👤 marks a task or exit that needs a named person's approval or work.
- **No numbers are invented here.** Where the spec gives provisional values (for example a gold set of at least 200 items, or concurrency levels of 1/8/32) they are cited. Every other threshold is either measured during the work or listed as a decision.

### 0.3 Global definition of done (applies to every task)

A task is done only when all of the following hold. Each task lists only what it adds to this baseline.

1. Merged to `main` through a reviewed pull request whose description cites the `S§` sections it implements.
2. Every applicable quality gate in §8 passes in CI.
3. New behaviour has automated tests. Bug fixes include a regression test.
4. New pipeline stages and request paths emit traces and metrics (S§16.1).
5. No document text, chunk text, prompts or secrets appear in logs, fixtures or commits (S§16.1, S§16.3).
6. Docs, ADRs and config schemas are updated where behaviour or interfaces change.
7. Any deviation from the spec is raised as a proposed spec revision, not made silently.

---

## 1. Milestone summary

The 14 requested milestones are kept. Their order is adjusted where dependencies require it, and each maps onto a spec delivery phase (S§19).

| # | Milestone | Spec phase | Priority | Main output | Sequencing note |
|---|---|---|---|---|---|
| M1 | Repository foundation and development environment | 0 | P0 | Tooling, CI, Compose, core schema, fixture corpus, telemetry baseline | Core schema moved here from M5, because acquisition, authorization and indexing all write to it |
| M2 | Source registry and corpus survey | 0 | P0 | `config/sources.yaml`, `corpus/survey.md`, ADR-5 | Human approval gate on the critical path |
| M3 | Acquisition and ingestion | 1 | P0/P1 | Job queue, fetcher, blob store, validation, state machine, manifest | — |
| M4 | Extraction and structural preservation | 1 | P1 | Blocks, sections, tables, chunks, extraction quality report | Depends on the ADR-5 result |
| M5 | Metadata, versioning and temporal management | 1 | P1 | Dates, identifiers, version relations, curation, as-of logic | — |
| M6 | Embedding and indexing (with model gateway and search abstraction) | 2 | P0/P1 | Gateway, search interface, ADR-1/2/3, embed and index stages, reconciliation | Needs gold set dev v0 (EVL-03) and a minimal synthetic generator (SYN-02a) earlier than spec Phase 4 (§12 D-04) |
| M7 | Hybrid retrieval | 2 | P1 | Query parsing, fusion, rerank, `/v1/search` | — |
| M8 | Authorization and tenant isolation | 0→2 | P0 | Grants, pre-filter, post-check, audit log, adversarial suite | AUZ-01 to AUZ-03 and AUZ-05 start in slice S1, before retrieval, so that no search path ever exists without authorization |
| M9 | Clause relationship extraction and expansion | 3 | P1 | Provision types, definitions, cross-references, expansion | — |
| M10 | RAG generation and citation verification | 3 | P1 | Prompt registry, generator, verification, statuses, ADR-4 | — |
| M11 | Evaluation framework and gold set | 0→5 | P0/P1 | Harness, gold set, metrics, judge calibration, baseline study | Harness starts in S1. Gold set dev v0 is needed in Phase 2. |
| M12 | Synthetic data and scale benchmarking | 2→4 | P1 | Profiler, generator, benchmark harness, T1/T2 results | Minimal generator pulled forward for ADR-1 |
| M13 | Minimal analyst interface | 3 | P1 | Search, answer and citation views; version timeline | — |
| M14 | Observability, security and operational readiness | 0→5 | P1 | Telemetry, cost reporting, hardening, runbooks, Milestone 1 report | Baseline in M1, hardening at the end |

---

## 2. Dependency graph

### 2.1 Milestone level

```mermaid
graph TD
  M1[M1 Foundation]
  M2[M2 Sources and survey]
  M3[M3 Acquisition and ingestion]
  M4[M4 Extraction and structure]
  M5[M5 Versioning and temporal]
  M6[M6 Gateway, embedding, indexing]
  M7[M7 Hybrid retrieval]
  M8[M8 Authorization]
  M9[M9 Clause relations]
  M10[M10 Generation and verification]
  M11[M11 Evaluation and gold set]
  M12[M12 Synthetic and scale]
  M13[M13 Analyst UI]
  M14[M14 Observability and readiness]

  M1 --> M2
  M1 --> M3
  M1 --> M8
  M1 --> M11
  M1 --> M14
  M2 --> M3
  M2 --> M4
  M3 --> M4
  M4 --> M5
  M4 --> M6
  M4 --> M9
  M5 --> M7
  M6 --> M7
  M8 --> M7
  M11 --> M6
  M12 --> M6
  M4 --> M12
  M7 --> M9
  M7 --> M10
  M9 --> M10
  M10 --> M13
  M7 --> M13
  M10 --> M11
  M7 --> M12
  M11 --> M14
  M12 --> M14
  M13 --> M14
```

The edges `M11 --> M6` and `M12 --> M6` exist because the ADR-1/2/3 bake-offs need gold set dev v0 and a minimal synthetic corpus at tier T1 (§12 D-04).

### 2.2 Critical path (task level)

```mermaid
graph LR
  FND01[FND-01 Scaffold] --> FND03[FND-03 Compose]
  FND03 --> FND05[FND-05 Core schema]
  FND05 --> SRC01[SRC-01 Source registry]
  SRC01 --> SRC02[SRC-02 Survey tooling]
  SRC02 --> SRC03[SRC-03 Survey approval 👤]
  SRC03 --> SRC04[SRC-04 ADR-5 extraction 👤]
  SRC04 --> EXT01[EXT-01 Extractor adapter]
  EXT01 --> EXT02[EXT-02 Structure]
  EXT02 --> EXT04[EXT-04 Chunker]
  EXT04 --> EVL03[EVL-03 Gold dev v0 👤]
  EXT04 --> IDX03[IDX-03 ADR-1/2/3 bake-off 👤]
  EVL03 --> IDX03
  IDX03 --> IDX05[IDX-05 Embed and index]
  IDX05 --> RET03[RET-03 Rerank and post-check]
  RET03 --> REL05[REL-05 Relation expansion]
  REL05 --> GEN06[GEN-06 Statuses]
  GEN06 --> EVL05[EVL-05 Judge calibration 👤]
  EVL05 --> EVL07[EVL-07 Gold v1 and test run 👤]
  EVL07 --> OPS07[OPS-07 Milestone report 👤]
```

**Critical path:** foundation → **source approval** → **extraction ADR** → structure and chunking → **gold set dev v0** → **search, embedding and reranker ADRs** → indexing → retrieval → relation expansion → generation and statuses → **judge calibration** → **expert-validated gold set and test-split run** → Milestone 1 report.

Five of the critical-path steps (bold) are human gates. On present information, schedule risk sits more in sign-offs, source terms and expert availability (OQ1, OQ9) than in engineering.

### 2.3 Work that can proceed independently of the critical path

| Stream | Tasks | Can start after |
|---|---|---|
| Authorization and adversarial suite | AUZ-01 to AUZ-03, AUZ-05 | FND-05, FND-07 |
| Evaluation harness and metric code | EVL-01, EVL-02, EVL-04 | FND-01 |
| Model gateway and stub adapters | IDX-01 | FND-04 |
| Search interface and contract tests | IDX-02 | FND-04 |
| Temporal eligibility library | VER-04 | FND-05 |
| Prompt registry | GEN-01 | FND-04 |
| Observability and security baseline | FND-06, OPS-03 | FND-03 |
| Synthetic generator core | SYN-02a, then SYN-01/02 | Structure model fixed (EXT-02) |
| UI shell | UI-01 (against `/v1/search`) | RET-04 |

---

## 3. Execution slices

Each slice is a small vertical increment that ends in a demonstration and an evidence pack. A slice that fails its evidence check does not proceed.

| Slice | Expected outcome | Tasks | Automated tests | Evidence for acceptance | Human approval |
|---|---|---|---|---|---|
| **S0 Foundation** | Fresh clone → one command starts the stack; CI enforces formatting, lint, types and tests | FND-01 to FND-06, FND-08 | CI pipeline; schema migration up/down; health checks; a log no-content guard test | CI run link; fresh-clone bootstrap log; ADR-0001 merged | Tech lead approves toolchain decisions D-07 to D-09 |
| **S1 Walking skeleton** | Synthetic fixture documents for two tenants are ingested from a pre-extracted format; `/v1/search` returns only authorized passages with page and section citations; canary suite shows zero leakage | FND-07, ING-01 (minimal), AUZ-01 to AUZ-03, AUZ-05 (fixture scope), IDX-01 (stubs), IDX-02 (reference store), RET-04 (minimal), EVL-01 | Authorization unit tests; contract tests on the reference store; end-to-end canary suite; eval smoke run | Demo script output; canary report with zero hits; trace showing every stage | Product owner sees the demo |
| **S2 Sources and extraction ADR** (in parallel with S0/S1) | Approved sources, a survey with **observed** counts, ADR-5 decided | SRC-01 to SRC-04 | Registry validation tests; allowlist tests; extraction scoring scripts | `corpus/survey.md`; signed `sources.yaml`; ADR-5 with measurements | 👤 Product owner and licensing reviewer approve sources; tech lead approves ADR-5. OQ2 decided from survey data. |
| **S3 Real documents to structured blocks** | Approved corpus ingested; every version in a terminal state; blocks carry section paths, pages and tables | ING-02 to ING-05, EXT-01 to EXT-04, EXT-06 | Stage idempotency tests; quarantine paths; table round-trip tests; chunk boundary tests | Ingestion state report (zero non-terminal versions); extraction quality report | Tech lead reviews quality report |
| **S4 Versions and as-of** | Core regulatory documents have curated dates and relations; search can be run "as of" a date | VER-01 to VER-05 | Property-based temporal tests; never-overwrite tests; curation override tests | Curation coverage report; as-of demo on fixtures and curated documents | 👤 Curator signs off curated set (A4) |
| **S5 Gateway, indexing and component ADRs** | ADR-1, ADR-2 and ADR-3 decided by measurement | IDX-01 (full), IDX-03, EVL-02 to EVL-04 (retrieval metrics), SYN-01, SYN-02a | Gateway metering and cap tests; bake-off reproducibility checks | ADR documents with run records, costs and rejected candidates | 👤 Gold set dev v0 authored by curator; tech lead approves ADRs; OQ5 budget needed before paid runs |
| **S6 Hybrid retrieval with full authorization** | `/v1/search` on the real corpus with fusion, rerank, filters and post-check; audit log in place | IDX-04 to IDX-06, RET-01 to RET-05, AUZ-04, AUZ-06 | Retrieval regression on dev; full adversarial suite; reconciliation tests | First dev retrieval metrics (labelled "unvalidated"); zero-leak report; reconciliation report | Phase 2 exit review |
| **S7 Clause relationships** | Answers can draw on linked definitions, exclusions, limits and endorsements | REL-01 to REL-05 | Labelled-sample precision and recall for relations; expansion budget tests | Relation quality report; completeness metric on dev | Domain-expert review of provision taxonomy (if available) |
| **S8 Grounded answers** | `/v1/answer` returns verified, cited answers with correct statuses; ADR-4 decided | GEN-01 to GEN-08 | Verification unit tests; schema tests; injection suite; status tests | ADR-4; dev faithfulness, abstention and conflict metrics; injection report | 👤 Tech lead approves ADR-4; OQ4 must be answered |
| **S9 Evaluation and analyst UI** | Judge calibrated; gold set v1 complete; analyst can do baseline tasks in the UI | EVL-05 to EVL-07 (not test run), UI-01 to UI-03 | Judge agreement computation; UI end-to-end and no-leak tests | Calibration report; gold set v1 manifest; UI walkthrough | 👤 Expert validation started (Phase 3 exit) |
| **S10 Scale** | Track B report for T1 and, if feasible, T2 | SYN-02 to SYN-06 | Generator realism checks; benchmark harness self-tests | Track B report stating tier, data type, hardware, configuration and date | 👤 OQ7 for any tier above the reference machine |
| **S11 Hardening and Milestone 1 report** | Operational readiness; test-split run; user-value baseline; final report | OPS-01 to OPS-07, EVL-07 (test run), EVL-08 | Full gate suite; restore drill | Milestone 1 report with all runs reproducible from records | 👤 Product owner reviews report |

---

## 4. Task catalogue

### M1 — Repository foundation and development environment (Phase 0)

#### FND-01 · Repository scaffold and toolchain · P0 · S
- **Objective:** A typed Python project with the layout in S§17.1 and enforced formatting, linting, typing and tests.
- **Spec:** S§3.2, S§17.1, S§17.2
- **Depends on:** D-08, D-09 (toolchain decisions)
- **Files:** `pyproject.toml`, lock file, `insuredocs/` package skeleton (`api/`, `authz/`, `ingestion/`, `understanding/`, `retrieval/`, `answering/`, `gateway/`, `eval/`, `synth/`), `tests/`, `.pre-commit-config.yaml`, `.gitignore`, `.editorconfig`, `Makefile` or task runner
- **Implementation:** Pin the Python minor version. Configure formatter and linter. Apply `mypy --strict` to core packages (`authz`, `retrieval`, `answering`, `ingestion`, `gateway`) from day one. Add pytest with markers `unit`, `integration`, `eval`, `security`, `benchmark`. Rename the README title (D-10).
- **Acceptance:** `make check` runs format check, lint, types and unit tests locally and passes on an empty skeleton.
- **Tests:** A trivial unit test per package (import and type smoke).
- **Done when:** Baseline DoD; the toolchain decision is recorded in ADR-0001 (`docs/adr/0001-baseline-platform.md`).

#### FND-02 · CI pipeline · P0 · M
- **Objective:** Every pull request runs the gates in §8 automatically.
- **Spec:** S§17.2, S§16.3
- **Depends on:** FND-01, D-07
- **Files:** `.github/workflows/ci.yml`, `.github/workflows/nightly.yml`, branch protection settings (documented)
- **Implementation:** Jobs: format and lint, types, unit, integration (with Compose services), security (secret scan, dependency vulnerability scan, licence policy check), eval smoke (stub models). The nightly job runs the larger integration and adversarial suites. Dependency caching keyed on the lock file. Real model calls are never made in pull-request CI.
- **Acceptance:** A pull request that breaks any gate is blocked; `main` requires green CI and one review.
- **Tests:** Deliberately failing canary pull request to confirm each gate blocks (one-off verification, recorded).
- **Done when:** Baseline DoD; CI documented in `CONTRIBUTING.md`.

#### FND-03 · Docker Compose stack · P0 · M
- **Objective:** One command starts PostgreSQL, API, worker and telemetry services locally.
- **Spec:** S§3.1, S§3.2, S§16.3, I§5.2 (D5)
- **Depends on:** FND-01
- **Files:** `deploy/compose.yaml`, `deploy/compose.test.yaml`, `Dockerfile`, `deploy/README.md`
- **Implementation:** Image digests pinned. Containers run as non-root. Only API and UI ports are published, bound to localhost. Health checks on every service. Named volumes for PostgreSQL and the blob store. The search store service is added only after ADR-1.
- **Acceptance:** On a clean machine, `make up` reaches healthy state; `make down -v` removes all state.
- **Tests:** Integration test that waits for health and calls `/healthz`.
- **Done when:** Baseline DoD; fresh-clone bootstrap documented and tested in CI.

#### FND-04 · Configuration, settings and secrets · P0 · S
- **Objective:** Typed configuration with validated schemas for every file under `config/`.
- **Spec:** S§3.2, S§16.2, S§16.3
- **Depends on:** FND-01
- **Files:** `insuredocs/config.py`, `config/schemas/*.json`, `config/sources.yaml`, `config/authority.yaml`, `config/prices.yaml`, `config/curation/`, `.env.example`
- **Implementation:** Settings from environment and Docker secrets. Schema validation at startup fails fast on invalid config. `prices.yaml` carries an effective date. `authority.yaml` is marked provisional (OQ3).
- **Acceptance:** Invalid config stops startup with a clear error; no secret has a default value.
- **Tests:** Unit tests for each schema (valid and invalid cases).
- **Done when:** Baseline DoD.

#### FND-05 · Core data model and migration framework · P0 · M
- **Objective:** The entities, enumerations and state fields of S§4 exist as versioned migrations.
- **Spec:** S§4, S§6.2, S§12.5, S§17.2
- **Depends on:** FND-03
- **Files:** `insuredocs/db/models.py`, `insuredocs/db/migrations/`, `docs/data-model.md`
- **Implementation:** Tables: tenant, collection, principal, role_assignment, source, document, document_version, block, chunk, relation, ingestion_event, audit_event. `tenant_id` on every content table. Enumerations as listed in S§4. `pipeline_version` and index schema version recorded on records. The audit table is append-only, enforced in the database (no update or delete for the application role).
- **Acceptance:** Migrations apply up and down on an empty database. Constraints reject a version without a document, a block without a version, and an update to an audit row.
- **Tests:** Migration up/down test; constraint tests; append-only test.
- **Done when:** Baseline DoD; `docs/data-model.md` matches the migrations.

#### FND-06 · Observability baseline · P0 · S
- **Objective:** Traces, metrics and structured logs from the first line of application code.
- **Spec:** S§16.1, S§3.2
- **Depends on:** FND-03
- **Files:** `insuredocs/telemetry/`, `deploy/` telemetry services
- **Implementation:** OpenTelemetry tracing and metrics, local exporters. JSON logs with a field allowlist. A log filter drops any field that is not on the allowlist, so document text cannot be logged by accident.
- **Acceptance:** A request to `/healthz` produces a trace and a metric; a log call containing a text payload has it removed.
- **Tests:** Unit test for the log guard; integration test that a trace is exported.
- **Done when:** Baseline DoD.

#### FND-07 · Synthetic fixture corpus · P0 · M
- **Objective:** A small, deterministic, committed set of synthetic documents that exercises every behaviour the tests need.
- **Spec:** S§17.2, S§12.4
- **Depends on:** FND-05
- **Files:** `tests/fixtures/corpus/`, `tests/fixtures/generate.py`, `tests/fixtures/README.md`
- **Implementation:** Synthetic documents only (no third-party text). Coverage: definitions, exclusions, waiting periods, sub-limit tables, an endorsement, a superseded regulation with an amending circular, a conflicting pair, an image-only page, a non-English page, a document containing a prompt-injection instruction, and private documents for `tenant_a` and `tenant_b` with unique canary tokens. Provided both as source files and in a **pre-extracted block format**, so that the walking skeleton does not depend on the ADR-5 extractor choice.
- **Acceptance:** Regenerating fixtures from the script produces byte-identical output.
- **Tests:** Determinism test; fixture schema validation.
- **Done when:** Baseline DoD; every fixture is listed with the behaviour it covers.

#### FND-08 · Engineering documentation and ADR scaffolding · P0 · S
- **Objective:** Contributors and coding assistants have explicit rules.
- **Spec:** S§0, S§18
- **Depends on:** —
- **Files:** `docs/adr/0000-template.md`, `docs/adr/0001-baseline-platform.md` (records S§3.2), `CONTRIBUTING.md`, `CLAUDE.md` (or equivalent engineering instructions), `docs/traceability.md`
- **Implementation:** Record: technology neutrality until ADRs decide; no document text in logs; spec changes only through spec revisions; slice and gate process from this plan.
- **Acceptance:** Reviewed by tech lead.
- **Tests:** Docs link check in CI.
- **Done when:** Baseline DoD.

### M2 — Source registry and corpus survey (Phase 0)

#### SRC-01 · Source registry · P0 · S
- **Objective:** Only documents from approved sources can enter the system.
- **Spec:** S§4 (`source`), S§5.1, S§5.2
- **Depends on:** FND-04, FND-05
- **Files:** `insuredocs/ingestion/sources.py`, `config/sources.yaml`
- **Implementation:** Fields per S§4: publisher, URL patterns, terms URL and summary, permitted uses, `approved_by`, `approved_on`. Synced to the database at startup. `is_allowed(url)` is the single gate used by acquisition. Unapproved entries are allowed only for survey sampling.
- **Acceptance:** A URL outside approved patterns is refused at every entry point.
- **Tests:** Unit tests for pattern matching, including tricky cases (subdomains, redirects to other hosts, query strings).
- **Done when:** Baseline DoD.

#### SRC-02 · Corpus survey tooling · P0 · M
- **Objective:** Measure, rather than estimate, what candidate sources contain.
- **Spec:** S§5.1, I§4.2 (A1, A2)
- **Depends on:** SRC-01, FND-06
- **Files:** `insuredocs/survey/`, `corpus/survey/` (statistics only)
- **Implementation:** Listing and sampling scripts that respect robots rules and rate limits and send a generic client identifier. For a sample: text-layer presence, page counts, table presence, language mix, presence of dates and identifiers. Stores statistics and URLs, not document copies.
- **Acceptance:** Re-running on the same sample gives the same statistics; every number in the survey output records whether it came from a full listing or a sample, and the sample size.
- **Tests:** Unit tests on fixtures for each detector (text layer, language, dates).
- **Done when:** Baseline DoD.

#### SRC-03 · Corpus survey report and source approval · P0 · S · 👤
- **Objective:** Product owner and licensing reviewer approve the sources for Track A.
- **Spec:** S§5.1, S§22 (OQ1), I§11.1 (licensing)
- **Depends on:** SRC-02
- **Files:** `corpus/survey.md`, `config/sources.yaml` (approval fields filled)
- **Implementation:** Report per source: observed counts, format mix, language mix, date availability, quoted usage terms, crawl constraints, recommendation. Includes the measured share of image-only documents to inform OQ2, and of bilingual documents to inform S§7.4.
- **Acceptance:** 👤 Signed approval recorded for each source; OQ2 decision recorded.
- **Tests:** n/a (document); registry validation passes on the approved file.
- **Done when:** Baseline DoD; approvals committed.

#### SRC-04 · Extraction bake-off (ADR-5) · P0 · L · 👤
- **Objective:** Choose the document extractor by measurement.
- **Spec:** S§18 (ADR-5), S§7.1, S§7.2
- **Depends on:** SRC-03
- **Files:** `eval/extraction/labels/`, `eval/extraction/score.py`, `docs/adr/NNNN-extraction.md` (spec ADR-5; next free number, see `docs/adr/README.md`)
- **Implementation:** Hand-label 20–30 approved documents spanning document types: reading order, section boundaries, table cells, page mapping. Fix candidates before scoring. Score each candidate on the S§18 criteria and record speed and licence.
- **Acceptance:** 👤 ADR-5 approved by tech lead, with candidates, measurements and reopening conditions.
- **Tests:** Unit tests for scoring functions on synthetic labelled pairs.
- **Done when:** Baseline DoD; labels versioned.

### M3 — Acquisition and ingestion (Phase 1)

#### ING-01 · Job queue and worker framework · P0 · M
- **Objective:** Durable, idempotent, resumable stage execution.
- **Spec:** S§3.2 (queue), S§6.1, S§6.2, S§16.2
- **Depends on:** FND-05, FND-06
- **Files:** `insuredocs/ingestion/queue.py`, `insuredocs/ingestion/worker.py`, `insuredocs/ingestion/stages/__init__.py`
- **Implementation:** PostgreSQL row-locking queue behind a queue interface. Idempotency key `(version_id, stage, pipeline_version)`. Retries with backoff and a maximum attempt count. A budget-cap check before any metered call. Every attempt writes an `ingestion_event`. The minimal S1 version runs only the pre-extracted fixture path.
- **Acceptance:** Killing a worker mid-stage and restarting completes the job exactly once.
- **Tests:** Integration tests: concurrent workers do not process the same job; crash and resume; retry exhaustion leads to `failed`.
- **Done when:** Baseline DoD.

#### ING-02 · Acquisition and blob store · P1 · M
- **Objective:** Fetch approved documents and store them by content hash.
- **Spec:** S§5.2, S§6.1 (Fetch, Validate), S§3.1 (blob store)
- **Depends on:** ING-01, SRC-03
- **Files:** `insuredocs/ingestion/fetch.py`, `insuredocs/storage/blob.py`
- **Implementation:** Allowlist check through SRC-01. Robots and rate limits. S3-compatible interface with a local-volume implementation. Identical bytes add a source record instead of a new version. Manual import requires a manifest entry naming an approved source.
- **Acceptance:** Re-fetching identical bytes creates no new version; a redirect to an unapproved host is refused.
- **Tests:** Integration tests against a local test HTTP server.
- **Done when:** Baseline DoD.

#### ING-03 · Validation and language stages · P1 · S
- **Objective:** Reject unusable or out-of-scope documents with recorded reasons.
- **Spec:** S§6.1 (Validate, Language), S§7.4, I§5.3
- **Depends on:** ING-02
- **Files:** `insuredocs/ingestion/stages/validate.py`, `insuredocs/understanding/language.py`
- **Implementation:** Type, size, corruption and encryption checks. Language detection per page and block. Non-English → `rejected: non_english`. Mixed-language handling per S§7.4 (`partial_language` or quarantine).
- **Acceptance:** Each fixture edge case ends in the documented state and reason.
- **Tests:** Unit tests per rule; integration test over the fixture corpus.
- **Done when:** Baseline DoD.

#### ING-04 · Ingestion state machine and API · P1 · S
- **Objective:** Every version reaches a terminal state, visible through the API.
- **Spec:** S§4 (`ingestion_state`), S§6.2, S§13.1, I§10 (ingestion integrity)
- **Depends on:** ING-01
- **Files:** `insuredocs/ingestion/state.py`, `insuredocs/api/ingestion.py`
- **Implementation:** Allowed transitions enforced in one place. `POST /v1/ingestion/jobs` and `GET /v1/ingestion/jobs/{id}` (Collection Admin role). A report command lists versions by state and reason.
- **Acceptance:** Illegal transitions are rejected; the report shows zero non-terminal versions after a batch completes.
- **Tests:** Property-based test over transition sequences; API authorization tests.
- **Done when:** Baseline DoD.

#### ING-05 · Corpus manifest · P1 · S
- **Objective:** A reproducible record of the Track A corpus without document copies.
- **Spec:** S§5.2, S§14.4
- **Depends on:** ING-02
- **Files:** `insuredocs/ingestion/manifest.py`, `corpus/manifest.jsonl`
- **Implementation:** One line per version: source URL, retrieval time, hash, source id. Versioned and referenced by every evaluation run.
- **Acceptance:** The manifest regenerated from the database matches the committed manifest.
- **Tests:** Unit test for deterministic serialization.
- **Done when:** Baseline DoD.

### M4 — Extraction and structural preservation (Phase 1)

#### EXT-01 · Extractor adapter · P1 · M
- **Objective:** Wrap the ADR-5 extractor behind an interface; detect image-only pages.
- **Spec:** S§6.1 (Extract), S§7.3, S§1 (replaceable components)
- **Depends on:** SRC-04
- **Files:** `insuredocs/understanding/extract/base.py`, `insuredocs/understanding/extract/<chosen>.py`, `insuredocs/understanding/extract/preextracted.py`
- **Implementation:** Output: text spans, layout, tables, page geometry, confidence. Image-only detection quarantines with `needs_ocr` while OCR is off (S§2 default). Partially image-only documents are quarantined, not partially indexed. The pre-extracted adapter serves fixtures.
- **Acceptance:** All fixture edge cases land in the correct state; adapter swappable by configuration.
- **Tests:** Contract tests shared by all adapters; fixture integration tests.
- **Done when:** Baseline DoD.

#### EXT-02 · Structure builder · P1 · M
- **Objective:** Blocks with section paths, page ranges and positions.
- **Spec:** S§7.1, S§4 (`block`)
- **Depends on:** EXT-01
- **Files:** `insuredocs/understanding/structure.py`
- **Implementation:** Heading and numbering patterns build the section tree. Block kinds: paragraph, list item, heading, table, table row group. Malformed structure → quarantine.
- **Acceptance:** On the ADR-5 labelled sample, section boundaries match labels at the level ADR-5 measured for the chosen extractor (no new threshold invented).
- **Tests:** Unit tests for numbering patterns; golden-file tests on fixtures.
- **Done when:** Baseline DoD.

#### EXT-03 · Table pipeline · P1 · M
- **Objective:** Tables keep their row and column meaning for retrieval and citation.
- **Spec:** S§7.2, I§6.4
- **Depends on:** EXT-02
- **Files:** `insuredocs/understanding/tables.py`
- **Implementation:** Store `table_json` (headers, row labels, cells, spans). Produce linearized row groups with column headers repeated, carrying table title, section path and page.
- **Acceptance:** A sub-limit cell in a fixture table can be traced from its chunk back to row, column and page.
- **Tests:** Round-trip tests (table → JSON → linearized → cell lookup); merged-cell cases.
- **Done when:** Baseline DoD.

#### EXT-04 · Chunker · P1 · S
- **Objective:** Retrieval units built from whole blocks.
- **Spec:** S§7.5
- **Depends on:** EXT-02, EXT-03
- **Files:** `insuredocs/understanding/chunking.py`
- **Implementation:** No chunk crosses a section boundary. Target size configurable, starting at the spec's 200–800 tokens. `context_prefix` indexed but not quoted. One definition per chunk where possible.
- **Acceptance:** Property tests hold for every fixture document.
- **Tests:** Property-based tests for boundaries, coverage (every block in some chunk) and size limits.
- **Done when:** Baseline DoD.

#### EXT-05 · OCR adapter (ADR-6) · P2 (conditional on OQ2) · L
- **Objective:** Process image-only pages if the survey shows they matter.
- **Spec:** S§7.3, S§18 (ADR-6)
- **Depends on:** SRC-03 decision, EXT-01
- **Files:** `insuredocs/understanding/extract/ocr.py`, `docs/adr/NNNN-ocr.md` (spec ADR-6; next free number)
- **Implementation:** Per-block confidence; low-confidence blocks excluded and the version flagged `extraction_confidence: low`.
- **Acceptance:** ADR-6 approved; quarantined `needs_ocr` versions reprocessed.
- **Tests:** Contract tests; confidence threshold tests.
- **Done when:** Baseline DoD. Becomes P1 if the product owner brings OCR into Milestone 1.

#### EXT-06 · Extraction quality report · P1 · S
- **Objective:** Evidence for the Phase 1 exit.
- **Spec:** S§19 (Phase 1 exit), S§7.2
- **Depends on:** EXT-01 to EXT-04, ING-04
- **Files:** `eval/extraction/report.py`, `eval/runs/<run_id>/extraction.md`
- **Implementation:** States by reason, table cell accuracy on the labelled sample, quarantine counts by cause.
- **Acceptance:** Reviewed by tech lead.
- **Tests:** Unit tests for report aggregation.
- **Done when:** Baseline DoD.

### M5 — Metadata, versioning and temporal management (Phase 1)

#### VER-01 · Identifier and date extraction · P1 · M
- **Objective:** Propose issue dates, effective dates and identifiers.
- **Spec:** S§8.1, S§8.3 (step 1), S§4 (`status_provenance`)
- **Depends on:** EXT-02
- **Files:** `insuredocs/understanding/enrich/dates.py`, `insuredocs/understanding/enrich/identifiers.py`
- **Implementation:** Pattern-based extraction of dates, circular reference numbers and product identifiers. Results stored with `provenance: extracted`. Gaps recorded, not fatal.
- **Acceptance:** Precision and recall measured against the curated set when it exists (VER-03); reported, not gated.
- **Tests:** Unit tests over date and identifier format variants.
- **Done when:** Baseline DoD.

#### VER-02 · Version relation candidates · P1 · M
- **Objective:** Propose `supersedes`, `amends`, `withdrawn`, `consolidates`, `endorsement_of` and `revision_of` relations.
- **Spec:** S§8.2, S§8.3
- **Depends on:** VER-01
- **Files:** `insuredocs/understanding/enrich/version_relations.py`
- **Implementation:** Phrase and reference detection; resolve targets by identifier. Store with provenance and confidence. Whether product identifiers can link versions is confirmed during the survey (S§8.3).
- **Acceptance:** Fixture supersession chain reconstructed correctly.
- **Tests:** Unit tests on fixture phrasing; unresolved-target cases.
- **Done when:** Baseline DoD.

#### VER-03 · Curation workflow · P1 · M · 👤
- **Objective:** Reviewed values override extraction.
- **Spec:** S§8.3, I§4.2 (A4)
- **Depends on:** VER-02, FND-04
- **Files:** `config/curation/*.yaml`, `insuredocs/understanding/curation.py`, CLI `insuredocs curate`
- **Implementation:** Command lists candidates needing review. Curated values carry reviewer and date and take precedence. Core regulatory documents curated first.
- **Acceptance:** 👤 Curator signs off the core set; curated values visible in citation metadata.
- **Tests:** Override precedence tests; schema validation.
- **Done when:** Baseline DoD.

#### VER-04 · Temporal eligibility library · P1 · S
- **Objective:** One correct implementation of "as of" used everywhere.
- **Spec:** S§8.1
- **Depends on:** FND-05
- **Files:** `insuredocs/retrieval/temporal.py`
- **Implementation:** Default `as_of` = today in India Standard Time. Eligibility predicate per S§8.1. Unknown dates eligible but flagged. `include_superseded` option. Emits filter fields for the search store and a SQL predicate for browsing.
- **Acceptance:** Search store filter and SQL predicate always agree.
- **Tests:** Property-based tests over generated intervals, including boundary days and time zones.
- **Done when:** Baseline DoD; 100% branch coverage on this module (proposed, §8).

#### VER-05 · Never-overwrite guarantee and version timeline · P1 · S
- **Objective:** New bytes always create a new version; history is browsable.
- **Spec:** S§6.2, S§13.1 (`GET /v1/documents/{id}`), I§6.1
- **Depends on:** ING-02, VER-02
- **Files:** `insuredocs/ingestion/versions.py`, `insuredocs/api/documents.py`
- **Implementation:** Status updates touch only status fields. Endpoint returns versions, statuses, relations and provenance, subject to authorization.
- **Acceptance:** Re-ingesting a changed document leaves the earlier version intact and retrievable "as of" an earlier date.
- **Tests:** Integration tests; authorization tests on the endpoint.
- **Done when:** Baseline DoD.

### M6 — Model gateway, embedding and indexing (Phase 2)

#### IDX-01 · Model gateway · P0 · M
- **Objective:** One provider-neutral interface for embedding, reranking and generation, with metering and caps.
- **Spec:** S§3.1 (model gateway), S§16.2, S§1 (replaceable components), I§11.1
- **Depends on:** FND-04, FND-06
- **Files:** `insuredocs/gateway/interfaces.py`, `insuredocs/gateway/metering.py`, `insuredocs/gateway/budget.py`, `insuredocs/gateway/adapters/fake.py`
- **Implementation:** Interfaces `Embedder`, `Reranker`, `Generator`. Adapter registry chosen by configuration. Retries, timeouts, structured errors. Every call records model, operation, units, latency and cost from `prices.yaml`; missing price → recorded as unpriced, never zero. Hard caps per run type stop new calls and leave work resumable. Deterministic fake adapters for tests. Real provider adapters are added only for ADR candidates.
- **Acceptance:** Exceeding a cap stops calls and leaves the run resumable; every call has a metering record.
- **Tests:** Unit tests for metering, unpriced handling and cap enforcement; contract tests every adapter must pass.
- **Done when:** Baseline DoD.

#### IDX-02 · Search store interface and reference implementation · P0 · M
- **Objective:** Retrieval code depends on an interface, so ADR-1 can choose freely.
- **Spec:** S§3.1 (search store), S§10.1, S§18 (ADR-1)
- **Depends on:** FND-04
- **Files:** `insuredocs/retrieval/store/interface.py`, `insuredocs/retrieval/store/memory.py`, `tests/contract/test_search_store.py`
- **Implementation:** Operations: upsert, delete, lexical query, vector query, both with **mandatory** filter object (tenant, collection, temporal, language, restricted documents), and counts for reconciliation. The interface refuses queries without a filter object. The in-memory reference implementation is for tests only and is not a product choice.
- **Acceptance:** The reference implementation passes the contract suite; a query without filters raises an error.
- **Tests:** Contract suite (filter correctness, deletes, upserts, ordering stability).
- **Done when:** Baseline DoD.

#### IDX-03 · Search store, embedding and reranker bake-offs (ADR-1, ADR-2, ADR-3) · P1 · L · 👤
- **Objective:** Choose these components by measurement.
- **Spec:** S§18, S§10.3, S§15.5
- **Depends on:** IDX-01, IDX-02, EXT-04, EVL-03, EVL-04, SYN-02a, OQ5 (budget)
- **Files:** `eval/bakeoff/`, `docs/adr/NNNN-*.md` for spec ADR-1, ADR-2 and ADR-3 (next free numbers), adapters for each candidate
- **Implementation:** Candidates fixed and recorded before measuring. Same dev split, prompts and budget for each. ADR-1: dev retrieval metrics, filtered latency and recall at T1 under 100/10/1% filters (S§15.4), quantization support, scale-out path, licence, operational complexity. ADR-2: dev retrieval, dimensions and quantization behaviour, input length, multilingual capability, self-hostable option, throughput and cost. ADR-3: gain over fusion alone, latency at top-k. Test split never used.
- **Acceptance:** 👤 ADRs approved with full run records and costs.
- **Tests:** Reproducibility check: re-running one candidate reproduces its metrics within measured run-to-run variation.
- **Done when:** Baseline DoD; rejected candidates and their results kept.

#### IDX-04 · Production adapters for chosen components · P1 · M
- **Objective:** Implement adapters for the ADR winners and add the search store to Compose.
- **Spec:** S§18, S§3.2
- **Depends on:** IDX-03
- **Files:** `insuredocs/retrieval/store/<chosen>.py`, `insuredocs/gateway/adapters/<chosen>.py`, `deploy/compose.yaml`
- **Implementation:** Pass the contract suites. Pinned image digests. Licence check against S§3.2.
- **Acceptance:** Contract suites green against real services in CI integration.
- **Tests:** Contract and integration tests.
- **Done when:** Baseline DoD.

#### IDX-05 · Embed and index stages · P1 · M
- **Objective:** Chunks embedded and indexed with all filter fields; `indexed` only after confirmation.
- **Spec:** S§6.1 (Embed, Index), S§4 (`embedding_model_version`)
- **Depends on:** IDX-04, EXT-04, VER-04
- **Files:** `insuredocs/ingestion/stages/embed.py`, `insuredocs/ingestion/stages/index.py`
- **Implementation:** Batched embedding through the gateway. Model version stored per chunk. Filter fields from authorization and temporal modules. State set to `indexed` only after the store confirms the write.
- **Acceptance:** Interrupted runs resume without duplicates; cap reached leaves versions resumable at Embed.
- **Tests:** Integration tests with fake and real adapters; resume tests.
- **Done when:** Baseline DoD.

#### IDX-06 · Reconciliation job · P1 · S
- **Objective:** Detect drift between PostgreSQL and the search store.
- **Spec:** S§6.2
- **Depends on:** IDX-05 (implemented first against IDX-02 reference store in Phase 1)
- **Files:** `insuredocs/ingestion/reconcile.py`
- **Implementation:** Compare indexed versions and chunk counts. Runs after each ingestion batch and before each evaluation run; the evaluation harness refuses to run on drift.
- **Acceptance:** Injected drift is reported precisely.
- **Tests:** Integration tests with injected missing and extra entries.
- **Done when:** Baseline DoD.

#### IDX-07 · Parallel index for embedding-model migration · P2 · M
- **Objective:** Change embedding model without downtime.
- **Spec:** S§20 (risk: changing embedding model at scale)
- **Depends on:** IDX-05
- **Files:** `insuredocs/retrieval/store/migration.py`
- **Implementation:** Build a second index keyed by model version, switch reads by configuration.
- **Acceptance:** Switch-over test on fixtures.
- **Tests:** Integration test.
- **Done when:** Baseline DoD.

### M7 — Hybrid retrieval (Phase 2)

#### RET-01 · Query parsing · P1 · S
- **Objective:** Extract identifiers, filters and an as-of date from the question.
- **Spec:** S§10.1 (step 2)
- **Depends on:** VER-01, VER-04
- **Files:** `insuredocs/retrieval/query_parse.py`
- **Implementation:** Identifier patterns shared with VER-01. Explicit request parameters override parsed values.
- **Acceptance:** Precedence rule holds in every case.
- **Tests:** Table-driven unit tests.
- **Done when:** Baseline DoD.

#### RET-02 · Hybrid candidate retrieval and fusion · P1 · M
- **Objective:** Parallel lexical and vector retrieval, identifier boost, reciprocal rank fusion.
- **Spec:** S§10.1 (steps 3–4)
- **Depends on:** IDX-04, RET-01, AUZ-02
- **Files:** `insuredocs/retrieval/hybrid.py`, `insuredocs/retrieval/fusion.py`
- **Implementation:** Both queries carry the mandatory filter. Fusion weights configurable and tuned on dev only.
- **Acceptance:** Fusion is deterministic for equal inputs; filters applied on both paths.
- **Tests:** Unit tests for fusion; integration test that each path receives filters.
- **Done when:** Baseline DoD.

#### RET-03 · Rerank and post-check · P1 · S
- **Objective:** Rerank candidates, then re-verify readability and status against PostgreSQL.
- **Spec:** S§10.1 (steps 5–6), S§12.3
- **Depends on:** RET-02, AUZ-03, IDX-04 (reranker)
- **Files:** `insuredocs/retrieval/rerank.py`
- **Implementation:** Post-check runs after rerank and before any result or context leaves retrieval.
- **Acceptance:** A version revoked or withdrawn after indexing is never returned.
- **Tests:** Integration test with a stale index entry.
- **Done when:** Baseline DoD.

#### RET-04 · Search API and filter browsing · P1 · S
- **Objective:** `/v1/search` and metadata browsing.
- **Spec:** S§10.2, S§13.1, S§11.4 (citation fields)
- **Depends on:** RET-03 (minimal version in S1 uses reference store)
- **Files:** `insuredocs/api/search.py`
- **Implementation:** Returns passages with citation fields per S§11.4 and flags from metadata. Browsing from PostgreSQL. Unauthorized ids → 404.
- **Acceptance:** OpenAPI schema published; responses validate against it.
- **Tests:** API tests; schema tests; authorization tests.
- **Done when:** Baseline DoD.

#### RET-05 · Retrieval evaluation integration · P1 · S
- **Objective:** Recall@10 and nDCG@10 per category on dev, on every retrieval change.
- **Spec:** S§14.2
- **Depends on:** EVL-04, RET-04
- **Files:** `eval/suites/retrieval.py`
- **Implementation:** Runs through the public API, not internal functions, so authorization is exercised.
- **Acceptance:** Results written in the run format of EVL-01.
- **Tests:** Metric correctness on synthetic expected lists.
- **Done when:** Baseline DoD.

### M8 — Authorization and tenant isolation (Phase 0→2)

#### AUZ-01 · Principals, roles and local identity · P0 · M
- **Objective:** Synthetic principals, tenants, roles and signed tokens.
- **Spec:** S§12.1, S§12.2, I§8
- **Depends on:** FND-05
- **Files:** `insuredocs/authz/identity.py`, `insuredocs/authz/roles.py`, `insuredocs/authz/seed.py`
- **Implementation:** Tenants `public`, `tenant_a`, `tenant_b`. Roles Analyst, Collection Admin, Platform Operator, Auditor. Local issuer; validation through an OpenID Connect–compatible interface.
- **Acceptance:** Invalid, expired or wrongly signed tokens are rejected.
- **Tests:** Unit tests for token validation; role matrix tests.
- **Done when:** Baseline DoD.

#### AUZ-02 · Allowed-set resolution and pre-filter · P0 · M
- **Objective:** Resolve readable collections per request and build the mandatory filter.
- **Spec:** S§12.3 (1), S§12.1 (restricted documents)
- **Depends on:** AUZ-01, IDX-02
- **Files:** `insuredocs/authz/resolve.py`, `insuredocs/authz/filters.py`
- **Implementation:** Grants resolved per request (no caching). Restricted-document allow-lists produce exclusions. Platform Operator has no read access by default.
- **Acceptance:** Filter output matches a reference model for every role and grant combination.
- **Tests:** Property-based tests comparing resolver output with a simple reference model; 100% branch coverage (proposed).
- **Done when:** Baseline DoD.

#### AUZ-03 · Post-check gate in every channel · P0 · M
- **Objective:** Defense in depth across search, answer, viewer, exports, evaluation outputs and logs.
- **Spec:** S§12.3 (2–6), S§11.3 (no existence leakage), S§13.1 (404)
- **Depends on:** AUZ-02
- **Files:** `insuredocs/authz/postcheck.py`, response middleware
- **Implementation:** A single gate function used by every output path. No result or answer caching. Query-embedding cache allowed.
- **Acceptance:** An architecture test fails if any API route returns document content without passing the gate.
- **Tests:** Route-inventory test; integration tests per channel.
- **Done when:** Baseline DoD.

#### AUZ-04 · Audit log · P1 · S
- **Objective:** Append-only record of queries and returned evidence, readable by the Auditor only.
- **Spec:** S§12.5, S§13.1 (`GET /v1/audit`)
- **Depends on:** FND-05, RET-04
- **Files:** `insuredocs/authz/audit.py`, `insuredocs/api/audit.py`
- **Implementation:** Written in the same transaction scope as the response decision. Database-enforced append-only.
- **Acceptance:** Every search and answer request has exactly one audit row; non-auditors get 404.
- **Tests:** Integration tests; append-only test.
- **Done when:** Baseline DoD.

#### AUZ-05 · Adversarial suite and canary scanner · P0 · M
- **Objective:** Prove zero unauthorized content in every channel (fixed target, I§10).
- **Spec:** S§12.4
- **Depends on:** AUZ-03, FND-07
- **Files:** `tests/security/adversarial/`, `insuredocs/eval/canary.py`
- **Implementation:** Cases per S§12.4: cross-tenant queries, quoting other tenants' text, revoked grants, restricted documents, injection asking for other tenants' content, identifier lookups, direct viewer access, operator reads. Scanner checks responses, LLM inputs (captured through the fake gateway), logs, traces and evaluation outputs. Runs in pull-request CI on fixtures and on the full corpus at checkpoints.
- **Acceptance:** Zero canary hits. Any hit fails the build.
- **Tests:** The suite itself, plus a self-test that plants a leak and confirms the scanner catches it.
- **Done when:** Baseline DoD; report format included in milestone evidence.

#### AUZ-06 · Collection administration and revocation · P1 · S
- **Objective:** Manage collections and grants; revocation effective on the next request.
- **Spec:** S§12.3 (4), S§13.1
- **Depends on:** AUZ-02
- **Files:** `insuredocs/api/collections.py`
- **Implementation:** Moving a document updates PostgreSQL first; post-check covers the window until reindex.
- **Acceptance:** Revoked user receives nothing from that collection on the next request.
- **Tests:** Integration tests including a move during reindex.
- **Done when:** Baseline DoD.

### M9 — Clause relationship extraction and expansion (Phase 3)

#### REL-01 · Provision-type classification · P1 · M
- **Objective:** Label blocks with provision types.
- **Spec:** S§4 (`provision_type`), S§9.1
- **Depends on:** EXT-02, IDX-01 (if model-assisted)
- **Files:** `insuredocs/understanding/enrich/provisions.py`, `eval/relations/labels/`
- **Implementation:** Rules, a model through the gateway, or both. Evaluated on a labelled sample before its output is trusted. Taxonomy flagged for domain-expert validation.
- **Acceptance:** Per-class precision and recall reported on the labelled sample.
- **Tests:** Unit tests for rules; evaluation script tests.
- **Done when:** Baseline DoD.

#### REL-02 · Definitions and term usage · P1 · M
- **Objective:** `uses_definition` relations.
- **Spec:** S§9.1
- **Depends on:** REL-01
- **Files:** `insuredocs/understanding/enrich/definitions.py`
- **Implementation:** Detect definitions sections; parse term → definition block; link usages in the same version.
- **Acceptance:** Measured on the labelled sample.
- **Tests:** Unit tests for term matching variants.
- **Done when:** Baseline DoD.

#### REL-03 · Cross-reference resolution · P1 · M
- **Objective:** `subject_to` and `cross_reference` relations, including references to other documents.
- **Spec:** S§9.1
- **Depends on:** EXT-02, VER-01
- **Files:** `insuredocs/understanding/enrich/crossrefs.py`
- **Implementation:** Parse references; resolve within version or by identifier to other documents. Unresolved references recorded.
- **Acceptance:** Measured on the labelled sample; unresolved rate reported.
- **Tests:** Unit tests for reference formats.
- **Done when:** Baseline DoD.

#### REL-04 · Qualifiers and endorsements · P1 · M
- **Objective:** `excludes`, `limits` and `modified_by` relations.
- **Spec:** S§9.1
- **Depends on:** REL-01, REL-03
- **Files:** `insuredocs/understanding/enrich/qualifiers.py`
- **Implementation:** Explicit references and section scope. Where links cannot be determined, all qualifiers in the version become candidates (S§9.1).
- **Acceptance:** Measured on the labelled sample.
- **Tests:** Fixture tests for exclusion and endorsement linking.
- **Done when:** Baseline DoD.

#### REL-05 · Relation expansion at query time · P1 · M
- **Objective:** Add linked provisions to the answer context within a budget.
- **Spec:** S§9.2
- **Depends on:** REL-02 to REL-04, RET-03
- **Files:** `insuredocs/retrieval/expand.py`
- **Implementation:** Same authorization and temporal filters. Context budget configurable. Raises `possibly_incomplete` when linked blocks are excluded for budget, permission or resolution reasons.
- **Acceptance:** Expansion never adds an unauthorized or ineligible block.
- **Tests:** Integration tests; adversarial cases where a related block belongs to another tenant.
- **Done when:** Baseline DoD.

#### REL-06 · Curated regulation-to-product links · P2 · S
- **Objective:** Support `implements` and `required_by` links from curation only.
- **Spec:** S§9.1
- **Depends on:** VER-03
- **Files:** `config/curation/links.yaml`
- **Acceptance:** Curated links used in expansion.
- **Tests:** Schema and expansion tests.
- **Done when:** Baseline DoD.

### M10 — RAG generation and citation verification (Phase 3)

#### GEN-01 · Prompt registry and versioning · P1 · S
- **Objective:** Prompts are versioned artefacts, recorded with every call.
- **Spec:** S§14.3, S§14.4
- **Depends on:** FND-04
- **Files:** `insuredocs/answering/prompts/` (one file per prompt), `insuredocs/answering/prompt_registry.py`
- **Implementation:** Each prompt has an id and content hash. Traces and evaluation runs record both. Prompt changes go through pull requests and require a dev evaluation run.
- **Acceptance:** A run record identifies the exact prompt text used.
- **Tests:** Unit tests for hashing and loading.
- **Done when:** Baseline DoD.

#### GEN-02 · Context assembly · P1 · S
- **Objective:** Build the model context from authorized, post-checked blocks only.
- **Spec:** S§11.1
- **Depends on:** REL-05, GEN-01
- **Files:** `insuredocs/answering/context.py`
- **Implementation:** Each block labelled with a short reference, title, version, dates, status flags and page. Document text delimited as untrusted data.
- **Acceptance:** Context never contains a block the post-check did not pass.
- **Tests:** Unit tests; canary capture through fake gateway.
- **Done when:** Baseline DoD.

#### GEN-03 · Generator adapters and LLM bake-off (ADR-4) · P1 · L · 👤
- **Objective:** Structured, cited generation; LLM chosen by measurement.
- **Spec:** S§11.1, S§18 (ADR-4)
- **Depends on:** GEN-02, IDX-01, EVL-04, OQ4, OQ5
- **Files:** `insuredocs/gateway/adapters/<candidates>.py`, `insuredocs/answering/generate.py`, `docs/adr/NNNN-llm.md` (spec ADR-4; next free number)
- **Implementation:** Output schema: claim segments with citation references, validated. Provider-native citation features optional; block references remain authoritative. At least one hosted and one self-hostable candidate. Only public and synthetic data sent to hosted APIs. No tools are given to the generator.
- **Acceptance:** 👤 ADR-4 approved with faithfulness, abstention, conflict handling, structured-output reliability, latency and cost per query.
- **Tests:** Schema validation tests; adapter contract tests.
- **Done when:** Baseline DoD.

#### GEN-04 · Structural verification · P1 · M
- **Objective:** Remove claims whose citations are invalid, missing or misquoted.
- **Spec:** S§11.2 (rows 1–3, 5)
- **Depends on:** GEN-03
- **Files:** `insuredocs/answering/verify.py`
- **Implementation:** Citation validity, uncited segments, quote match after whitespace normalization; downgrade to `partial`. Status flags added from metadata, never from model output.
- **Acceptance:** Every hand-crafted bad output in the test set is caught.
- **Tests:** Unit tests with crafted model outputs (fabricated reference, cross-tenant reference, altered quote, uncited claim); 100% branch coverage (proposed).
- **Done when:** Baseline DoD.

#### GEN-05 · Semantic support verifier · P1 · M
- **Objective:** Judge whether each claim is entailed by its citations.
- **Spec:** S§11.2 (row 4)
- **Depends on:** GEN-04
- **Files:** `insuredocs/answering/support.py`
- **Implementation:** Behind a runtime flag; always on in evaluation. Runtime default decided by measured cost and latency, recorded in an ADR note.
- **Acceptance:** Agreement with human labels reported (shares calibration data with EVL-05).
- **Tests:** Unit tests with fake verifier; flag tests.
- **Done when:** Baseline DoD.

#### GEN-06 · Response statuses · P1 · M
- **Objective:** `answered`, `partial`, `abstained`, `conflict` and `advice_declined`, with no existence leakage.
- **Spec:** S§11.3, I§6.3, I§6.5
- **Depends on:** GEN-04, FND-04 (`authority.yaml`)
- **Files:** `insuredocs/answering/status.py`
- **Implementation:** Abstention combines reranker evidence thresholds with the model's insufficiency signal; thresholds tuned on dev. Conflicts ordered by provisional authority file. Personalized-question detection. Abstention text identical whether evidence is missing or unauthorized.
- **Acceptance:** Response for an unauthorized match is byte-identical in structure and wording to a no-match response.
- **Tests:** Unit tests per status; adversarial tests for existence leakage.
- **Done when:** Baseline DoD.

#### GEN-07 · Answer and block-viewer APIs · P1 · S
- **Objective:** `/v1/answer` and `/v1/versions/{id}/blocks/{block_id}`.
- **Spec:** S§11.4, S§13.1
- **Depends on:** GEN-06, AUZ-03
- **Files:** `insuredocs/api/answer.py`, `insuredocs/api/blocks.py`
- **Acceptance:** Responses validate against the S§11.4 schema; viewer obeys post-check.
- **Tests:** API, schema and authorization tests.
- **Done when:** Baseline DoD.

#### GEN-08 · Prompt-injection and AI security suite · P1 · M
- **Objective:** Show that instructions in documents do not change behaviour or leak content.
- **Spec:** S§11.1 (untrusted data), S§12.4
- **Depends on:** GEN-07, FND-07
- **Files:** `tests/security/injection/`
- **Implementation:** Fixture documents with embedded instructions (ignore rules, reveal other tenants, fabricate citations, change status). Checks: verification removes unsupported content; canaries never appear; statuses unaffected.
- **Acceptance:** All cases pass on the chosen LLM; failures logged as findings with fixes.
- **Tests:** The suite itself, run in nightly CI with capped real-model calls once budget is set.
- **Done when:** Baseline DoD.

### M11 — Evaluation framework and gold set (Phase 0→5)

#### EVL-01 · Evaluation harness and run discipline · P0 · M
- **Objective:** Every evaluation run is reproducible from its record.
- **Spec:** S§14.4
- **Depends on:** FND-01
- **Files:** `insuredocs/eval/runner.py`, `insuredocs/eval/records.py`, `eval/runs/`, `eval/gold/fixtures.jsonl`
- **Implementation:** Records git commit, config, corpus manifest version, gold set version, model ids, prompt hashes, hardware, date, total cost. Refuses to run with uncommitted changes (except an explicit dev flag that marks the run as non-reportable). Report generator shows provisional targets beside results and never claims "met" for unvalidated runs.
- **Acceptance:** A run can be re-executed from its record alone.
- **Tests:** Unit tests for record completeness; smoke run on fixtures with fake models in CI.
- **Done when:** Baseline DoD.

#### EVL-02 · Gold set schema, splits and guards · P1 · S
- **Objective:** A versioned gold set with protected test split.
- **Spec:** S§14.1, I§9
- **Depends on:** EVL-01
- **Files:** `eval/gold/schema.json`, `insuredocs/eval/gold.py`, `eval/gold/CHANGELOG.md`
- **Implementation:** Fields per S§14.1. Validator. Test split readable only through a gate-run command that logs access. Changes logged with reasons.
- **Acceptance:** Bake-off and tuning code paths cannot load the test split.
- **Tests:** Validator tests; access-guard tests.
- **Done when:** Baseline DoD.

#### EVL-03 · Gold set dev v0 · P1 · M · 👤
- **Objective:** Enough dev items to run the component bake-offs.
- **Spec:** S§14.1, S§18
- **Depends on:** EXT-04 (blocks exist), EVL-02, curator assigned (I§11.3)
- **Files:** `eval/gold/dev-v0.jsonl`
- **Implementation:** Covers every S§14.1 category. Size agreed with product owner (D-05). Labelled "unvalidated" until expert review.
- **Acceptance:** 👤 Curator and product owner accept v0.
- **Tests:** Validator passes; every expected block exists in the manifest version.
- **Done when:** Baseline DoD.

#### EVL-04 · Metrics · P1 · M
- **Objective:** Implement all S§14.2 metrics.
- **Spec:** S§14.2, I§10
- **Depends on:** EVL-01
- **Files:** `insuredocs/eval/metrics/`
- **Implementation:** Recall@10, nDCG@10, faithfulness, completeness, abstention (correct and false), version correctness (curated items only), latency replay p50/p95, cost from metering, ingestion integrity.
- **Acceptance:** Each metric matches hand-computed values on synthetic cases.
- **Tests:** Unit tests per metric.
- **Done when:** Baseline DoD.

#### EVL-05 · LLM judge and calibration · P1 · M · 👤
- **Objective:** A judge whose agreement with humans is measured before use.
- **Spec:** S§14.3
- **Depends on:** EVL-04, GEN-03
- **Files:** `insuredocs/eval/judge.py`, `eval/judge/human_labels.jsonl`, `eval/judge/calibration.md`
- **Implementation:** Versioned judge prompt and model; judge differs from generator where possible. At least 100 human-labelled claims (S§14.3). Agreement published with results.
- **Acceptance:** 👤 Calibration report reviewed; acceptable agreement level decided by product owner (D-06).
- **Tests:** Agreement computation tests.
- **Done when:** Baseline DoD.

#### EVL-06 · Expert validation workflow · P1 · S · 👤
- **Objective:** Record domain-expert review of gold items.
- **Spec:** S§14.1, I§9
- **Depends on:** EVL-02, OQ9
- **Files:** `insuredocs/eval/review_export.py`
- **Implementation:** Export items with source passages for review; import decisions into `validated_by`, `validated_on`. Reports stay "unvalidated" until spec-required coverage is reached (all test items, at least 20% of dev; provisional).
- **Acceptance:** Validation status visible in every report.
- **Tests:** Round-trip export/import tests.
- **Done when:** Baseline DoD.

#### EVL-07 · Gold set v1 and test-split run · P1 · M · 👤
- **Objective:** Complete gold set and the held-out measurement at Phase 5.
- **Spec:** S§14.1 (at least 200 items, at least 20 per category, provisional), S§19 (Phase 5)
- **Depends on:** EVL-03, EVL-05, EVL-06, GEN-07
- **Files:** `eval/gold/v1/`, `eval/runs/<test_run>/`
- **Acceptance:** 👤 Test split run once, at the gate, with all records.
- **Tests:** Validator; run completeness check.
- **Done when:** Baseline DoD.

#### EVL-08 · User-value baseline study · P1 · M · 👤
- **Objective:** Compare manual search with InsureDocs on representative tasks.
- **Spec:** S§14.5, I§2
- **Depends on:** UI-02, domain expert
- **Files:** `eval/baseline/protocol.md`, `eval/baseline/results/`
- **Implementation:** At least 10 tasks drafted with the expert; time, completeness and correctness scored against a reference answer. Reported as indicative, with participant count and role.
- **Acceptance:** 👤 Protocol approved before the study runs.
- **Tests:** n/a (study); scoring script unit tests.
- **Done when:** Baseline DoD.

### M12 — Synthetic data and scale benchmarking (Phase 2→4)

#### SYN-01 · Corpus profiler · P1 · S
- **Objective:** Statistics of the real corpus to drive synthetic generation.
- **Spec:** S§15.1 (step 1), S§15.5 (C to be measured)
- **Depends on:** EXT-04
- **Files:** `insuredocs/synth/profile.py`, `eval/runs/<id>/profile.json`
- **Implementation:** Pages, blocks, section depth, tables, provision mix, defined terms, chunks per version, vocabulary statistics.
- **Acceptance:** Profile reproducible from manifest.
- **Tests:** Unit tests on fixtures.
- **Done when:** Baseline DoD; replaces the S§15.5 assumption of chunks per version with a measured value.

#### SYN-02a · Minimal synthetic generator for ADR-1 · P1 · M
- **Objective:** A T1-sized corpus for filtered-retrieval tests in the bake-off.
- **Spec:** S§15.1, S§18 (ADR-1 needs T1 tests)
- **Depends on:** EXT-02 (structure model), SYN-01 where available
- **Files:** `insuredocs/synth/generate.py`
- **Implementation:** Structural recombination and substitution only (no paraphrase). Records marked synthetic with synthetic tenant ids, distributed so that 100%, 10% and 1% filter selectivity can be tested.
- **Acceptance:** Generated corpus loads through the normal pipeline; synthetic marker present on every record.
- **Tests:** Determinism (seeded); marker tests.
- **Done when:** Baseline DoD.

#### SYN-02 · Full synthetic generator and realism report · P1 · M
- **Objective:** Realistic synthetic documents for Track B.
- **Spec:** S§15.1
- **Depends on:** SYN-01, SYN-02a, IDX-01
- **Implementation:** Adds cost-capped paraphrased variants through the gateway. Realism report compares generated and real profiles.
- **Acceptance:** Realism differences reported openly.
- **Tests:** Profile comparison tests.
- **Done when:** Baseline DoD.

#### SYN-03 · Derived embeddings · P2 · S
- **Objective:** Index and latency tests above the embedding budget.
- **Spec:** S§15.2
- **Depends on:** IDX-05
- **Files:** `insuredocs/synth/derived_embeddings.py`
- **Implementation:** Distribution-preserving perturbations of real embeddings. Results labelled; no quality-under-scale claims from these tiers.
- **Acceptance:** Label present in every result using derived embeddings.
- **Tests:** Distribution checks; label tests.
- **Done when:** Baseline DoD.

#### SYN-04 · Benchmark harness · P1 · M
- **Objective:** All S§15.4 measurements, reproducibly.
- **Spec:** S§15.3, S§15.4
- **Depends on:** RET-04, IDX-05
- **Files:** `insuredocs/bench/`, `eval/bench/`
- **Implementation:** Ingestion throughput per stage, index build time, storage footprint, latency p50/p95/p99 at concurrency 1/8/32, filtered latency and ANN recall at 100/10/1% selectivity, ANN vs exact recall. Records tier, data type, hardware, configuration, date.
- **Acceptance:** Harness self-test on fixtures passes; record completeness enforced.
- **Tests:** Self-tests with a fake store.
- **Done when:** Baseline DoD.

#### SYN-05 · Haystack test · P1 · S
- **Objective:** Measure quality degradation as distractors grow.
- **Spec:** S§15.4
- **Depends on:** SYN-02, SYN-04, EVL-04
- **Implementation:** Insert Track A corpus and gold set into each tier with real embeddings; re-run dev retrieval metrics.
- **Acceptance:** Results per tier with real-embedding label.
- **Tests:** Harness test on fixtures.
- **Done when:** Baseline DoD.

#### SYN-06 · T1 and T2 runs and Track B report · P1 · M · 👤
- **Objective:** Report scaling trends, limits and bottlenecks.
- **Spec:** S§15.3, S§15.5, I§7
- **Depends on:** SYN-04, SYN-05, OQ7
- **Files:** `eval/runs/<bench_id>/`, `docs/reports/track-b.md`
- **Implementation:** T1 on the reference machine; T2 there only if T1 results and the sizing model show it fits, otherwise in the scale environment (OQ7). No 10-million claim.
- **Acceptance:** 👤 Report reviewed; every figure traceable to a run record.
- **Tests:** Report generator tests.
- **Done when:** Baseline DoD.

#### SYN-07 · T3 (10 million) run · P3 · L
- **Objective:** North Star measurement.
- **Spec:** S§15.3
- **Depends on:** Approved scale environment and budget (OQ7, OQ5)
- **Done when:** Not scheduled in Milestone 1 unless approved.

### M13 — Minimal analyst interface (Phase 3)

#### UI-01 · Search and answer pages · P1 · M
- **Objective:** Analyst can search and ask with as-of date and filters.
- **Spec:** S§13.2, S§3.2 (server-rendered UI)
- **Depends on:** RET-04, GEN-07
- **Files:** `insuredocs/api/ui/`, templates
- **Implementation:** Server-rendered templates; inline citation markers; statuses and flags shown clearly.
- **Acceptance:** Walkthrough of the baseline tasks possible end to end.
- **Tests:** End-to-end browser tests on fixtures.
- **Done when:** Baseline DoD.

#### UI-02 · Citation panel and version timeline · P1 · M
- **Objective:** Show quoted block, section path, page image, status and other versions.
- **Spec:** S§13.2
- **Depends on:** UI-01, GEN-07, VER-05
- **Acceptance:** Every citation opens the exact block on the page image.
- **Tests:** End-to-end tests.
- **Done when:** Baseline DoD.

#### UI-03 · UI security and accessibility · P1 · S
- **Objective:** UI cannot bypass authorization; basic accessibility.
- **Spec:** S§12.3, S§16.3
- **Depends on:** UI-02, AUZ-05
- **Implementation:** Adversarial suite extended to UI routes; output escaping; CSRF protection on state-changing forms; keyboard navigation and contrast checks.
- **Acceptance:** Zero canary hits through UI routes.
- **Tests:** Security tests; automated accessibility checks.
- **Done when:** Baseline DoD.

### M14 — Observability, security and operational readiness (Phase 0→5)

#### OPS-01 · Full tracing and dashboards · P1 · S
- **Objective:** One trace per request and ingestion job with a span per stage.
- **Spec:** S§16.1
- **Depends on:** FND-06, GEN-07
- **Files:** `deploy/dashboards/`
- **Acceptance:** Every stage listed in S§16.1 visible in a sample trace.
- **Tests:** Integration test asserting span names.
- **Done when:** Baseline DoD.

#### OPS-02 · Cost reporting · P1 · S
- **Objective:** Per-document ingestion cost and per-query cost, by run type.
- **Spec:** S§16.2, I§10 (cost)
- **Depends on:** IDX-01
- **Files:** `insuredocs/gateway/cost_report.py`
- **Acceptance:** Report totals match metering records; unpriced calls listed separately.
- **Tests:** Aggregation tests.
- **Done when:** Baseline DoD.

#### OPS-03 · Security hardening · P1 · M
- **Objective:** Meet S§16.3 and the licence policy.
- **Spec:** S§16.3, S§3.2
- **Depends on:** FND-02, FND-03
- **Implementation:** Non-root containers, localhost-only ports, secrets handling, dependency and image scans, SBOM, licence check for shipped components with an exception register for reviewed copyleft.
- **Acceptance:** Scans clean or exceptions recorded and approved.
- **Tests:** CI security job.
- **Done when:** Baseline DoD.

#### OPS-04 · Protected debug capture · P1 · S
- **Objective:** Opt-in prompt capture that cannot leak.
- **Spec:** S§16.1
- **Depends on:** GEN-03
- **Implementation:** Separate protected location; automatically disabled when synthetic private documents are loaded.
- **Acceptance:** Capture refuses to enable with private fixtures loaded.
- **Tests:** Unit and integration tests.
- **Done when:** Baseline DoD.

#### OPS-05 · Backup, restore and rebuild · P1 · S
- **Objective:** Recover the local stack and rebuild from manifests.
- **Spec:** S§1 (measure everything), S§14.4 (reproducibility)
- **Depends on:** IDX-05
- **Files:** `docs/runbooks/backup-restore.md`, scripts
- **Acceptance:** Restore drill recorded: restored system passes reconciliation and a smoke eval.
- **Tests:** Scripted restore test in nightly CI on fixtures.
- **Done when:** Baseline DoD.

#### OPS-06 · Operational runbooks · P2 · S
- **Objective:** Runbooks for ingestion failures, budget caps, reconciliation drift and canary hits.
- **Depends on:** IDX-06, AUZ-05
- **Files:** `docs/runbooks/`
- **Done when:** Baseline DoD.

#### OPS-07 · Milestone 1 report · P1 · M · 👤
- **Objective:** A reviewable report with every claim backed by a run record.
- **Spec:** S§19 (Phase 5), I§7, I§10
- **Depends on:** EVL-07, EVL-08, SYN-06, AUZ-05 (full corpus)
- **Files:** `docs/reports/milestone-1.md`
- **Acceptance:** 👤 Product owner review.
- **Done when:** Baseline DoD.

### P3 backlog (North Star; not scheduled)

Passage-level access control; multilingual processing (Hindi and other Indian languages); real identity provider; permission-aware result cache; automated regulation-to-product linking; T3 benchmark; shared-SaaS and dedicated-deployment isolation (OQ11); cloud deployment; additional insurance segments and jurisdictions.

---

## 5. Priority summary

| Priority | Tasks |
|---|---|
| P0 | FND-01 to FND-08, SRC-01 to SRC-04, ING-01, IDX-01, IDX-02, AUZ-01 to AUZ-03, AUZ-05, EVL-01 |
| P1 | ING-02 to ING-05, EXT-01 to EXT-04, EXT-06, VER-01 to VER-05, IDX-03 to IDX-06, RET-01 to RET-05, AUZ-04, AUZ-06, REL-01 to REL-05, GEN-01 to GEN-08, EVL-02 to EVL-08, SYN-01, SYN-02a, SYN-02, SYN-04 to SYN-06, UI-01 to UI-03, OPS-01 to OPS-05, OPS-07 |
| P2 | EXT-05 (conditional, becomes P1 if OCR enters scope), IDX-07, REL-06, SYN-03, OPS-06 |
| P3 | SYN-07 and the North Star backlog |

---

## 6. AI engineering work

No agents or multi-agent orchestration are planned. Milestone 1 is a fixed retrieval-then-generate pipeline, and the generator has no tools (S§11.1). Nothing in the intent or spec requires model-driven tool use; adding it would widen the prompt-injection surface without a demonstrated need.

| Concern | Tasks | Specific work |
|---|---|---|
| Embedding and model adapters | IDX-01, IDX-04 | Provider-neutral `Embedder`/`Reranker`/`Generator` interfaces; contract tests every adapter must pass; deterministic fakes for CI; model version stored on every chunk |
| Search engine abstraction | IDX-02, IDX-04 | Interface that refuses queries without a filter object; contract suite; test-only reference implementation |
| Hybrid retrieval and reranking | RET-02, RET-03, IDX-03 | Parallel lexical and vector paths, identifier boost, fusion tuned on dev only, reranker chosen by measured gain over fusion |
| LLM provider abstraction | IDX-01, GEN-03 | Same gateway; hosted and self-hostable candidates both evaluated; residency decided by OQ4, not baked into code |
| Prompt versioning | GEN-01, EVL-01 | Prompt files with id and hash, recorded in traces and run records; prompt changes require a dev evaluation run |
| Citation validation | GEN-04, GEN-05 | Deterministic structural checks always on; semantic support check flag-controlled at runtime, always on in evaluation |
| Abstention and conflict handling | GEN-06 | Evidence thresholds tuned on dev; provisional authority order; identical wording for "no evidence" and "unauthorized" |
| RAG evaluation | EVL-01 to EVL-07, RET-05, SYN-05 | Run discipline, protected test split, calibrated judge, expert validation labels, haystack test |
| AI security and prompt injection | AUZ-05, GEN-08, UI-03 | Canary scanning across all channels including LLM inputs; injection fixtures; no generator tools; untrusted-data delimiting |
| Model and infrastructure cost tracking | IDX-01, OPS-02, SYN-04 | Metering on every call; unpriced calls flagged; hard caps per run type; storage and resource use recorded in benchmarks |

---

## 7. Risk register (plan-level)

Intent §11.2 and spec §20 hold product and design risks. These are delivery risks introduced by the plan.

| ID | Risk | Likelihood | Impact | Mitigation | Trigger to act | Owner |
|---|---|---|---|---|---|---|
| PR-01 | Source approval or terms review delays Phase 1 | Medium | High (critical path) | Start S2 immediately and in parallel with S0/S1; fixtures keep engineering moving | SRC-03 not approved by end of S1 | Product owner |
| PR-02 | No domain expert or curator assigned | Medium | High | Gold set and reports labelled "unvalidated"; ask early (OQ9) | EVL-03 cannot start when blocks exist | Product owner |
| PR-03 | Bake-offs need data from later phases (gold dev v0, T1 corpus) | High (structural) | Medium | Pull EVL-03 and SYN-02a forward (D-04) | — (planned) | Tech lead |
| PR-04 | No budget for paid model calls | Medium | High | Fakes in CI; self-hostable candidates; hard caps | OQ5 unanswered at S5 start | Product owner |
| PR-05 | ADR-5 shows no candidate handles tables well | Medium | High | Table round-trip tests surface it early; quarantine bad tables; consider table-specific extractor as a second ADR-5 candidate | Table cell accuracy unacceptable in ADR-5 | Tech lead |
| PR-06 | Reference machine cannot run T1 or bake-offs | Medium | Medium | Measure early in S5; confirm OQ7 | T1 does not fit | Tech lead |
| PR-07 | Approvals of intent and spec not recorded | Medium | Medium | D-01; record before S2 exit | Disagreement found later | Product owner |
| PR-08 | Plan scope too large for available people | Unknown | High | Slices are independently valuable; P2 items deferrable; timeline (OQ6) and staffing needed | Slice S3 overruns | Product owner |
| PR-09 | Run-to-run variation hides real regressions | Medium | Medium | Measure variation by repeating runs; regression rule uses measured variation (D-11) | Noisy dev metrics | Tech lead |

---

## 8. Quality gates

### 8.1 Gate definitions

| Gate | Check | Threshold |
|---|---|---|
| G1 Format and lint | Formatter check and linter | Zero errors |
| G2 Types | `mypy --strict` on core packages | Zero errors; each `type: ignore` needs a reason comment |
| G3 Unit tests | pytest `unit` | All pass. Coverage reported. Proposed: 100% branch coverage for `authz/`, `retrieval/temporal.py`, `answering/verify.py` (D-12) |
| G4 Integration tests | Compose-based tests on the fixture corpus | All pass |
| G5 Security | Adversarial canary suite; secret scan; dependency and image scans; licence policy; injection suite (from S8) | **Zero canary hits (fixed)**; no unreviewed high or critical vulnerabilities; licence exceptions approved |
| G6 Retrieval and RAG evaluation | Pull requests: smoke run with fakes. Slice exits: full dev run | Smoke run passes. At slice exits, no metric regresses beyond measured run-to-run variation without approval (D-11) |
| G7 Performance | Latency replay and benchmarks on the reference machine | Reported from S6 onward; gated only after OQ7 and provisional targets are confirmed |
| G8 Documentation | ADRs, runbooks, API schema, traceability matrix | Updated in the same pull request as the change |
| G9 Reproducibility | Lock file, pinned image digests, run records, fresh-clone bootstrap | Fresh-clone bootstrap passes in CI; every reported number has a complete run record |

### 8.2 Gates by milestone

| Milestone | G1 | G2 | G3 | G4 | G5 | G6 | G7 | G8 | G9 |
|---|---|---|---|---|---|---|---|---|---|
| M1 Foundation | ✓ | ✓ | ✓ | ✓ | secrets, deps, licence | smoke harness | — | ✓ | ✓ |
| M2 Sources and survey | ✓ | ✓ | ✓ | — | allowlist tests | — | — | survey, ADR-5 | survey reproducible |
| M3 Acquisition | ✓ | ✓ | ✓ | ✓ | allowlist, no text in logs | — | — | ✓ | manifest |
| M4 Extraction | ✓ | ✓ | ✓ | ✓ | — | extraction report | stage throughput recorded | ✓ | ✓ |
| M5 Versioning | ✓ | ✓ | ✓ | ✓ | — | version metric on fixtures | — | ✓ | ✓ |
| M6 Indexing | ✓ | ✓ | ✓ | ✓ | canary suite | bake-off runs | throughput recorded | ADR-1/2/3 | ✓ |
| M7 Retrieval | ✓ | ✓ | ✓ | ✓ | canary suite | dev retrieval | latency reported | ✓ | ✓ |
| M8 Authorization | ✓ | ✓ | ✓ | ✓ | full suite | — | — | ✓ | ✓ |
| M9 Relations | ✓ | ✓ | ✓ | ✓ | expansion cases | completeness | — | ✓ | ✓ |
| M10 Generation | ✓ | ✓ | ✓ | ✓ | canary and injection | full dev | latency reported | ADR-4 | ✓ |
| M11 Evaluation | ✓ | ✓ | ✓ | ✓ | eval outputs scanned | full dev, then test | — | calibration | ✓ |
| M12 Scale | ✓ | ✓ | ✓ | ✓ | — | haystack | benchmark records | Track B report | ✓ |
| M13 UI | ✓ | ✓ | ✓ | ✓ end-to-end | UI routes | — | — | ✓ | ✓ |
| M14 Readiness | ✓ | ✓ | ✓ | ✓ | full suite | test run | final | report | restore drill |

### 8.3 CI/CD requirements

- **Pull requests:** G1–G5 and the G6 smoke run, with fake model adapters only. `main` protected; green CI and one review required.
- **Nightly:** full integration suite, full fixture adversarial and injection suites, restore drill. Real model calls only after OQ5, under a nightly cap.
- **Slice exits:** full dev evaluation and benchmark runs on the reference machine, triggered manually, results committed under `eval/runs/`.
- **Delivery:** no deployment pipeline in Milestone 1 (local only, I§5.3). Milestone checkpoints are git tags with built image digests recorded.
- **Reproducibility:** lock file and image digests pinned; seeds recorded for synthetic generation; a fresh clone plus the recorded run configuration reproduces any reported run, subject to hosted-model nondeterminism, which is measured and stated.

---

## 9. Acceptance gates (phase exits)

| Phase exit | Slices | Evidence | Approver |
|---|---|---|---|
| Phase 0 | S0, S1, S2 | Green CI; walking-skeleton demo; zero-leak report on fixtures; approved `sources.yaml` and survey; ADR-5; OQ1, OQ4 and OQ5 answered or defaults accepted (S§19) | Product owner, tech lead |
| Phase 1 | S3, S4 | Zero non-terminal versions; extraction quality report; curated core set | Tech lead, curator |
| Phase 2 | S5, S6 | ADR-1/2/3; zero-leak report on full corpus; first dev retrieval metrics (unvalidated) | Tech lead, product owner |
| Phase 3 | S7, S8, S9 | Full dev Track A metrics; judge calibration; ADR-4; expert review started; UI walkthrough | Product owner, tech lead, domain expert |
| Phase 4 | S10 | Track B report with tiers, data types, hardware and limits | Tech lead, product owner |
| Phase 5 | S11 | Test-split run; user-value baseline; Milestone 1 report | Product owner |

---

## 10. Recommended first slice

**Start S0 (Foundation) now, run S2 (source survey) in parallel, and follow S0 with S1 (walking skeleton).**

- **S0** only needs the toolchain decisions D-07 to D-09.
- **S2** is the longest-lead item on the critical path, and much of its effort is research and approval, not code.
- **S1** proves the riskiest architectural promise early: authorized retrieval with zero leakage and precise citations. It uses only synthetic fixtures, so it needs none of the open component decisions.

S1 completion criteria:

1. `make up` on a fresh clone starts a healthy stack.
2. Fixture documents for `public`, `tenant_a` and `tenant_b` are ingested through the job queue from the pre-extracted format.
3. `POST /v1/search` returns passages with document, version, page and section citations.
4. The canary suite reports zero hits across responses, logs, traces and captured model inputs, and its planted-leak self-test fails as expected.
5. An evaluation smoke run writes a complete run record.
6. All gates in §8 applicable to M1 pass in CI.

---

## 11. Traceability (milestone → spec)

| Spec section | Tasks |
|---|---|
| S§3 Architecture and platform | FND-01 to FND-04, IDX-01, IDX-02 |
| S§4 Data model | FND-05 |
| S§5 Sources | SRC-01 to SRC-03, ING-02, ING-05 |
| S§6 Ingestion | ING-01 to ING-04, IDX-05, IDX-06 |
| S§7 Document understanding | EXT-01 to EXT-06, ING-03 |
| S§8 Versions | VER-01 to VER-05 |
| S§9 Clause relationships | REL-01 to REL-06 |
| S§10 Retrieval | RET-01 to RET-05 |
| S§11 Generation and grounding | GEN-01 to GEN-08 |
| S§12 Authorization and audit | AUZ-01 to AUZ-06 |
| S§13 API and UI | RET-04, GEN-07, ING-04, AUZ-04, AUZ-06, UI-01 to UI-03 |
| S§14 Track A evaluation | EVL-01 to EVL-08 |
| S§15 Track B scale | SYN-01 to SYN-07 |
| S§16 Observability, cost, security | FND-06, OPS-01 to OPS-04 |
| S§17 Engineering practices | FND-01, FND-02, FND-07 |
| S§18 ADRs | SRC-04, IDX-03, GEN-03, EXT-05 |

---

## 12. Open decisions

### 12.1 Blocking reliable planning or execution

| ID | Decision | Needed by | Why it blocks |
|---|---|---|---|
| D-01 | Record approval of `intent.md` v0.3 and `spec.md` v0.1 (both still marked Draft) and commit `spec.md` | Before S2 exit | The plan is built on them; an unrecorded approval makes later disputes hard to settle |
| D-02 | OQ1 approved sources | S2 exit | No real-corpus work (S3 onward) |
| D-03 | OQ4 hosted LLM APIs allowed for public data; OQ5 budget caps | S5 start | Bake-offs and model-assisted enrichment need them |
| D-04 | Accept two sequencing adjustments: gold set dev v0 (EVL-03) and a minimal synthetic generator (SYN-02a) are needed in Phase 2, earlier than spec §19 lists them, because ADR-1/2/3 depend on them (S§18) | S5 start | Without them the bake-offs cannot be run as the spec describes. This is a scheduling change, not an architecture change, but it needs product-owner acknowledgement |
| D-05 | Size of gold set dev v0 | EVL-03 | Determines curator effort and bake-off confidence |
| D-06 | Acceptable judge–human agreement level | EVL-05 | The spec requires calibration but sets no threshold |
| OQ7 | Confirm reference machine; scale environment | S5 (reference), S10 (scale) | Performance gates and tier feasibility |
| OQ9 | Domain expert and curator named, with available time | EVL-03 | Gold set and validation |
| OQ6 | Timeline and staffing | Before scheduling | The plan has no dates or durations without them |

### 12.2 Engineering decisions for the tech lead (proposed defaults)

| ID | Decision | Proposed default |
|---|---|---|
| D-07 | CI platform | GitHub Actions (the remote is on GitHub) |
| D-08 | Python package and environment manager | `uv` with a committed lock file |
| D-09 | Python minor version | Pin one version satisfying the spec's "3.12+"; confirm compatibility of chosen libraries before pinning |
| D-10 | Repository and package naming | README says "IntentFlow"; the product is InsureDocs. Proposed: keep the repository name, use `insuredocs` as the package name, retitle the README |
| D-11 | Evaluation regression rule | Regression = drop beyond variation measured from repeated runs; exceptions approved by tech lead |
| D-12 | Coverage policy | 100% branch coverage on authorization, temporal eligibility and verification modules; reported elsewhere |
| D-13 | Migration tool, task runner and browser-test tool | Chosen in FND-01/05 and recorded in ADR-0001 (not component choices reserved by intent §11.1) |

### 12.3 Decided by later work (not blocking now)

OQ2 OCR (from survey data, SRC-03); OQ3 authority hierarchy (expert, Phase 3); OQ8 logical-document definition (Phase 1; default one version = one logical document); OQ10 publication (Phase 5); OQ11 tenant isolation (North Star).

---

## Version history

| Version | Date | Changes |
|---|---|---|
| 0.1 | 29 Nov 2026 | First implementation plan based on `intent.md` v0.3 and `spec.md` v0.1. |
| 0.1 (reference note) | 30 Nov 2026 | ADR file references corrected to the numbering in `docs/adr/README.md` (ADR-0 is `0001-baseline-platform.md`; `0002` is the database-roles ADR; spec ADR-1 to ADR-6 take the next free numbers). No change to scope, tasks, sequencing or approvals. |

## Approval

- [ ] Product owner: Nithin Bharadhwaj  Date: 29-11-2026
- [ ] Technical lead: Nithin Bharadhwaj  Date: 29-11-2026
