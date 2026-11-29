# Contributing to InsureDocs

Read `intent.md`, `spec.md` and `plan.md` first. They are the source of truth for scope,
design and sequencing. This guide covers how work is done.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/) 0.11 or later, Docker with Compose v2, GNU Make.

```bash
make sync          # install locked dependencies into .venv
make check         # lock, format, lint, strict types, unit tests (run before every push)
make up            # start the local stack; API on http://127.0.0.1:8000
```

Optional: `uvx pre-commit install` runs format, lint, types and the schema check on commit.

## Workflow

1. Work on a branch; never commit to `main` directly.
2. Keep pull requests small: one plan task or one vertical-slice step (plan §3).
3. The PR description cites the plan task IDs and spec sections it implements
   (for example "FND-05; spec S4").
4. Every quality gate below must pass. One approving review is required.
5. Anything that would change intent.md, spec.md, plan.md or an accepted ADR is proposed
   as a separate revision and approved first; it is never changed silently.

## Quality gates (plan §8)

| Gate | Command | Runs in CI job |
|---|---|---|
| G1 format and lint | `make format-check lint` | quality |
| G2 strict types | `make typecheck` | quality |
| G3 unit tests | `make test-unit` | quality |
| G4 integration tests | `make test-integration` (ephemeral PostgreSQL) | integration |
| G4/G9 stack | `make up-observe && make test-stack` | stack |
| G5 security | `make licences audit secrets-scan` | security |
| Eval smoke | `make test-eval` (fake adapters only) | eval-smoke |
| G8 documentation | ADRs, data model, traceability updated in the same PR | review |
| G9 reproducibility | `make lock-check`; images pinned by digest; actions pinned by SHA | quality, review |

Retrieval evaluation (G6) and performance benchmarks (G7) start in S1 and S6.

## Coding standards

- **Typing:** `mypy --strict` over `insuredocs/`, `tests/` and `scripts/`. A
  `# type: ignore[code]` needs a reason comment.
- **Lint suppressions:** `# noqa: CODE - reason`. No blanket suppressions.
- **Imports:** absolute only (`insuredocs.x.y`).
- **Errors:** fail closed. Invalid configuration stops the process with exit code 2 and a
  message that names the field but never echoes its value.
- **Configuration:** settings come from `INSUREDOCS_*` variables and Docker secrets.
  Secrets have no defaults. Configuration files are validated by the models in
  `insuredocs/config.py`; run `make schemas` after changing them.
- **Logging:** use `logger.info("constant message", extra={...})`. Only field names in
  `insuredocs.telemetry.logs.ALLOWED_FIELDS` are written. Never log document text, chunk
  text, prompts, query text or secrets. Ruff rejects f-strings in log calls.
- **Telemetry attributes:** route templates and identifiers only; never raw paths, query
  strings or content.
- **Database roles:** migrations run as `insuredocs_migrator` (the owner); the API and
  worker run as `insuredocs_app` and refuse to start with more privilege. A migration
  that adds a table must grant `insuredocs_app` exactly the privileges it needs and
  update `EXPECTED_APP_GRANTS` in `tests/integration/test_roles.py`.
- **Database:** every schema change is a new Alembic migration, reviewed by hand (use
  autogenerate only as a draft), with a working downgrade. Update `docs/data-model.md`;
  tests check that it matches the models.
- **Dependencies:** justify each new dependency in the PR. Runtime dependencies must pass
  `make licences` (spec S3.2). Run `uv lock` and commit `uv.lock`.
- **Components reserved for ADRs** (search store, vector database, embedding model,
  reranker, LLM provider, extractor, OCR) are added only after their ADR is accepted.
- **No third-party documents** in the repository (spec S17.2). Test data is synthetic.

## Testing conventions

| Marker | Scope | Needs |
|---|---|---|
| `unit` | Pure logic, in-memory telemetry exporters, FastAPI test client | Nothing |
| `integration` | Real PostgreSQL; each test runs in a rolled-back transaction | `make test-integration` |
| `stack` | Running Compose stack, Jaeger and Prometheus | `make up-observe` |
| `eval` | Evaluation smoke with fake model adapters (from S1) | Nothing |
| `security` | Adversarial and injection suites (from S1) | Varies |
| `benchmark` | Performance runs; never in pull-request CI | Reference machine |

Tests must be deterministic: no sleeps without a polling deadline, no network calls
outside the local stack, no real model or embedding API calls in pull-request CI.
Warnings are errors (`filterwarnings = error`).

## Branch protection for `main` (configure in GitHub settings)

These are not set by code; a repository administrator applies them:

- Require a pull request before merging, with at least one approving review.
- Dismiss stale approvals when new commits are pushed.
- Require status checks to pass, and branches to be up to date before merging:
  `ci / format, lint, types, unit tests (G1-G3)`, `ci / integration tests (G4)`,
  `ci / licences, vulnerabilities, secrets (G5)`,
  `ci / evaluation smoke (fake adapters only)`,
  `ci / fresh-clone stack bootstrap and telemetry (G4, G9)`.
- Require conversation resolution before merging.
- Block force pushes and branch deletion.
- Do not allow bypassing these settings, including for administrators.

## Human approval gates

Some steps need a named person, not a passing build (plan §3, §9). Do not proceed past
them on your own, and never record an approval on someone's behalf:

- Phase exits and slice evidence reviews (plan §9).
- ADR acceptance (`docs/adr/README.md`).
- Source approval and licensing (plan SRC-03), licence exceptions (`make licences`).
- Gold-set and curation sign-offs, budget caps, and LLM hosting decisions (intent §12).
