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

Other targets: `make ps`, `make logs`, `make down` (keeps data), `make clean` (deletes the
`postgres-data` and `prometheus-data` volumes), `make migrate`, `make test-stack`.

## Services

| Service | Image (pinned by digest) | Runs as | Health | Published |
|---|---|---|---|---|
| postgres | postgres:17.12-trixie | postgres (999) | `pg_isready` | No |
| migrate | insuredocs-app (local build) | app (10001) | One-shot; must exit 0 | No |
| api | insuredocs-app | app (10001) | `GET /healthz` (503 if the database is unreachable) | 127.0.0.1:8000 |
| worker | insuredocs-app | app (10001) | Heartbeat file age (`insuredocs-worker --check`) | No |
| otel-collector | otel/opentelemetry-collector:0.166.0 | 10001 | None possible (distroless); Prometheus `up{job="otel-collector"}` | No |
| jaeger | jaegertracing/jaeger:2.23.0 | 10001 | None possible (distroless); checked by `make test-stack` | Opt-in |
| prometheus | prom/prometheus:v3.16.0 | nobody | `/-/healthy` | Opt-in |

The application containers are read-only with a tmpfs `/tmp`, drop all Linux
capabilities and set `no-new-privileges`. Startup order: postgres healthy → migrate
completes → api and worker start.

No search engine or vector store is included; one is added only after ADR-1 (spec S18).

## Secrets

`make secrets` (run by `make up`) writes a random database password to
`deploy/secrets/insuredocs_database_password`. The directory is git-ignored and mode 0700.
The file is mode 0644 so that non-root containers can read the bind-mounted secret.
Existing secrets are never overwritten. To rotate: `make clean`, delete the file, `make up`
(this also deletes the database).

The password is passed as a Docker secret (`/run/secrets/insuredocs_database_password`),
never as an environment variable, and is not baked into the image.

## Telemetry flow

API and worker → OTLP/HTTP → collector → traces to Jaeger (in memory, lost on restart),
metrics exposed on the collector's port 8889 → scraped by Prometheus (kept for 7 days in
the `prometheus-data` volume).

## Integration test database

`deploy/compose.test.yaml` runs a separate PostgreSQL on 127.0.0.1:55432 with tmpfs
storage and a per-run random password. `make test-integration` starts and removes it.

## Troubleshooting

- `stack not ready`: run `make ps` and `make logs`. A failed `migrate` stops the API and
  worker from starting.
- Port in use: set `INSUREDOCS_API_PORT` (or the other port variables) and rerun.
- Docker Compose older than 2.13 may not support every option used here.
