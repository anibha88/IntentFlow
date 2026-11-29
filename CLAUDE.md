# Engineering instructions for AI coding assistants

These rules apply to any automated assistant working in this repository. They add to
`CONTRIBUTING.md`, which also applies.

## Source of truth

- `intent.md` (purpose, scope, constraints), `spec.md` (design), `plan.md` (tasks,
  slices, gates). Read the sections relevant to a task before changing code.
- Do not edit these documents, accepted ADRs or approval checkboxes. Propose changes in
  your response and wait for approval.
- Do not record approvals, sign-offs or licence reviews on anyone's behalf.

## Scope discipline

- Implement only the plan tasks you were asked to do. Do not start the next slice.
- Do not add components reserved for measured selection (spec S18): search store, vector
  database, embedding model, reranker, LLM provider, document extractor, OCR engine.
- Do not add infrastructure (Redis, Kafka, Kubernetes, cloud services) that no approved
  document requires.
- No agents or multi-agent orchestration without a demonstrated requirement (plan §6).
- If the spec or plan is unclear or inconsistent, say so and propose a resolution;
  record accepted interpretations in an ADR.

## Safety rules

- Never log, trace or print document text, chunk text, prompts, queries or secrets.
  Use constant log messages and allowlisted `extra` fields (`insuredocs/telemetry/logs.py`).
- Never add default values for secrets. Never commit `.env` or `deploy/secrets/`.
- Long-running services connect only as `insuredocs_app`. Never give them the migrator or
  superuser credential, never grant `insuredocs_app` `UPDATE`, `DELETE`, `TRUNCATE` or
  `TRIGGER` on `audit_event`, and never make it an owner or a member of any role. Triggers are
  not a substitute (ADR-0002).
- Never call real LLM or embedding APIs from tests or CI.
- Never add or edit entries in `docs/licences/reviews.yaml`; only the named human reviewer
  does. Never weaken `scripts/check_licences.py` to make a check pass.
- Never point integration tests at a database `make test-integration` did not create;
  the fixtures drop the schema.
- Never add third-party documents to the repository; test data is synthetic.
- Never claim a test, scan or benchmark passed without running it. Report failures with
  their output. Never invent performance or cost figures.
- Do not commit, push, merge or deploy without explicit authorization.

## Working method

1. `make check` before and after changes; `make test-integration` for database work;
   `make up-observe && make test-stack` for container or telemetry work.
2. Database changes: a new hand-reviewed Alembic migration with a working downgrade, and
   an update to `docs/data-model.md`.
3. Keep `docs/traceability.md` current when a plan task is implemented.

## Architecture boundaries

| Package | Owns | Must not |
|---|---|---|
| `insuredocs.api` | HTTP routes, request/response schemas, request telemetry | Contain business logic or SQL |
| `insuredocs.authz` | Access decisions (from S1) | Be bypassed: every content-returning path goes through it |
| `insuredocs.db` | Models, engine, migrations | Be imported by `gateway` |
| `insuredocs.gateway` | All model calls, metering, budget caps (from S1) | Be bypassed by direct provider SDK calls elsewhere |
| `insuredocs.telemetry` | Logging guard, tracing, metrics | Log content |
| `insuredocs.config` | Settings and config-file validation | Hold defaults for secrets |
