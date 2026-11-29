# Local deployment

Docker Compose stack for development and evaluation on one machine (intent D5; spec S3).
Nothing here is a production or cloud deployment.

## Start from a fresh clone

```bash
make sync         # Python dependencies (needed for make's helper scripts)
make up           # creates the local secret, builds the image, starts, waits until ready
curl -s http://127.0.0.1:8000/healthz      # {"status":"ok"}
```

`make up-observe` does the same and also publishes the trace viewer and Prometheus:

| Service | URL |
|---|---|
| API | http://127.0.0.1:8000 (`/healthz`, `/openapi.json`) |
| Jaeger (traces) | http://127.0.0.1:16686 (only with `make up-observe`) |
| Prometheus (metrics) | http://127.0.0.1:9090 (only with `make up-observe`) |

Ports can be changed with `INSUREDOCS_API_PORT`, `INSUREDOCS_JAEGER_PORT` and
`INSUREDOCS_PROMETHEUS_PORT`.

**Running more than one stack on one machine** (another checkout or session): give each
its own Compose project, image tag and ports, for example
`COMPOSE_PROJECT_NAME=insuredocs-b INSUREDOCS_IMAGE_TAG=b INSUREDOCS_API_PORT=18000
INSUREDOCS_JAEGER_PORT=26686 INSUREDOCS_PROMETHEUS_PORT=19090 make up-observe`. Every
`make` target honours these variables; `make clean` then deletes only that project's
containers and volumes. For `make test-stack`, also set `INSUREDOCS_STACK_API_URL`,
`INSUREDOCS_STACK_JAEGER_URL` and `INSUREDOCS_STACK_PROMETHEUS_URL` to the chosen ports.

Other targets: `make ps`, `make logs`, `make down` (keeps data), `make clean` (deletes the
`postgres-data` and `prometheus-data` volumes), `make migrate`, `make test-stack`.

## Services

| Service | Image (pinned by digest) | Runs as | Health | Published |
|---|---|---|---|---|
| postgres | postgres:17.12-trixie | postgres (999) | `pg_isready` | No |
| db-bootstrap | insuredocs-app (local build) | app (10001) | One-shot; must exit 0. Creates the database roles as the superuser | No |
| migrate | insuredocs-app | app (10001) | One-shot; must exit 0. Runs migrations as `insuredocs_migrator` | No |
| api | insuredocs-app | app (10001) | `GET /healthz` (503 if the database is unreachable) | 127.0.0.1:8000 |
| worker | insuredocs-app | app (10001) | Heartbeat file age (`insuredocs-worker --check`) | No |
| otel-collector | otel/opentelemetry-collector:0.166.0 | 10001 | None possible (distroless); Prometheus `up{job="otel-collector"}` | No |
| jaeger | jaegertracing/jaeger:2.23.0 | 10001 | None possible (distroless); checked by `make test-stack` | Opt-in |
| prometheus | prom/prometheus:v3.16.0 | nobody | `/-/healthy` | Opt-in |

The application containers are read-only with a tmpfs `/tmp`, drop all Linux
capabilities and set `no-new-privileges`. Startup order: postgres healthy →
db-bootstrap completes → migrate completes → api and worker start.

No search engine or vector store is included; one is added only after ADR-1 (spec S18).

## Secrets

`make secrets` (run by `make up`) writes three random passwords to `deploy/secrets/`:

| File | Role | Given to |
|---|---|---|
| `postgres_superuser_password` | `postgres` (superuser) | postgres (initialisation), db-bootstrap |
| `insuredocs_migrator_password` | `insuredocs_migrator` (schema owner) | db-bootstrap, migrate |
| `insuredocs_app_password` | `insuredocs_app` (least privilege) | db-bootstrap, api, worker |

Each job receives only its own login credential, mounted as
`/run/secrets/insuredocs_database_password`. db-bootstrap also receives the two role
passwords so that it can set them. Credentials are never environment variables and are
not baked into the image. The directory is git-ignored and mode 0700; the files are mode
0644 so that non-root containers can read the bind-mounted secrets. Existing secrets are
never overwritten.

The API and worker refuse to start (exit code 2) if their database role is a superuser,
an owner, or can modify audit events. See ADR-0002.

**Rotating role passwords:** delete `insuredocs_migrator_password` and/or
`insuredocs_app_password`, then `make up`. db-bootstrap sets the new passwords on the
existing database. Rotating the superuser password requires `make clean` (it is fixed
when the database is first initialised).

**Upgrading a stack created before 2026-11-29:** that database was initialised with a
superuser named `insuredocs`, which no longer matches. Run `make clean`, then `make up`.
The old `deploy/secrets/insuredocs_database_password` file is no longer used and can be
deleted.

## Telemetry flow

API and worker → OTLP/HTTP → collector → traces to Jaeger (in memory, lost on restart),
metrics exposed on the collector's port 8889 → scraped by Prometheus (kept for 7 days in
the `prometheus-data` volume).

## Integration test database

`make test-integration` (`scripts/run_integration_tests.py`) starts a private PostgreSQL
from `deploy/compose.test.yaml` for each run: its own Compose project
(`insuredocs-test-<run id>`), database name, random password, and a host port chosen by
Docker on 127.0.0.1. Data lives in tmpfs. The container is removed when the run ends,
including on failure. Parallel runs, other checkouts and other sessions on the same
machine cannot collide with it, and the test fixtures refuse to reset any database other
than the one created for the run.

## Troubleshooting

- `unsafe database role` in api or worker logs: the service is not using
  `insuredocs_app`, or someone changed that role. `make up` re-runs db-bootstrap, which
  corrects the role.
- `stack not ready`: run `make ps` and `make logs`. A failed `migrate` stops the API and
  worker from starting.
- Port in use: set `INSUREDOCS_API_PORT` (or the other port variables) and rerun.
- Docker Compose older than 2.13 may not support every option used here.
