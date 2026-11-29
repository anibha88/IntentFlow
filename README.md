# InsureDocs

Grounded, cited retrieval over Indian health insurance regulatory and product documents,
for compliance and product-governance analysts. A technical portfolio and benchmarking
project (see `intent.md`).

| Document | Purpose |
|---|---|
| [intent.md](intent.md) | Purpose, users, scope, constraints |
| [spec.md](spec.md) | Technical and functional specification |
| [plan.md](plan.md) | Implementation plan, slices and quality gates |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Workflow, coding standards, gates, branch protection |
| [deploy/README.md](deploy/README.md) | Running the local stack |
| [docs/](docs/) | ADRs, data model, traceability |

## Quick start

Requires uv 0.11+, Docker with Compose v2 and GNU Make.

```bash
make sync     # install locked dependencies
make check    # format, lint, strict types, unit tests
make up       # start PostgreSQL, API, worker and telemetry; API on 127.0.0.1:8000
make help     # all targets
```

Status: S0 (engineering foundation), awaiting human acceptance. No documents, retrieval
or answering yet. Architecture decisions: [docs/adr/](docs/adr/).
