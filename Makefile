# InsureDocs developer workflow (plan FND-01..FND-03). Run `make help` for targets.
# Requires: uv (ADR-0001) and Docker with Compose v2.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

UV ?= uv
RUN := $(UV) run --frozen
COMPOSE := docker compose -f deploy/compose.yaml
COMPOSE_OBSERVE := $(COMPOSE) -f deploy/compose.observe.yaml
COMPOSE_TEST := docker compose -f deploy/compose.test.yaml
PIP_AUDIT_VERSION := 2.9.0
GITLEAKS_IMAGE := zricethezav/gitleaks:v8.28.0@sha256:cdbb7c955abce02001a9f6c9f602fb195b7fadc1e812065883f695d1eeaba854
ACTIONLINT_IMAGE := rhysd/actionlint:1.7.7@sha256:887a259a5a534f3c4f36cb02dca341673c6089431057242cdc931e9f133147e9

.PHONY: help
help: ## List targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

# --- Environment ----------------------------------------------------------------------

.PHONY: sync
sync: ## Install locked dependencies into .venv
	$(UV) sync --frozen

.PHONY: lock-check
lock-check: ## Fail if uv.lock is out of date with pyproject.toml
	$(UV) lock --check

# --- Gates G1-G3 (make check) ---------------------------------------------------------

.PHONY: fmt
fmt: ## Format code and apply safe lint fixes
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

.PHONY: format-check
format-check: ## G1: check formatting
	$(RUN) ruff format --check .

.PHONY: lint
lint: ## G1: lint
	$(RUN) ruff check .

.PHONY: typecheck
typecheck: ## G2: strict type checks
	$(RUN) mypy

.PHONY: test-unit
test-unit: ## G3: unit tests with coverage report
	$(RUN) pytest -m unit --cov --cov-report=term-missing:skip-covered

.PHONY: check
check: lock-check format-check lint typecheck test-unit ## Lock, format, lint, types and unit tests

# --- Gate G4: integration tests -------------------------------------------------------

.PHONY: test-integration
test-integration: ## G4: integration tests against an ephemeral PostgreSQL
	@export INSUREDOCS_TEST_DB_PASSWORD="$$($(RUN) python -c 'import secrets; print(secrets.token_urlsafe(24))')"; \
	trap '$(COMPOSE_TEST) down -v --remove-orphans >/dev/null 2>&1' EXIT; \
	$(COMPOSE_TEST) up -d --wait; \
	INSUREDOCS_REQUIRE_INTEGRATION=1 \
	INSUREDOCS_DATABASE_HOST=127.0.0.1 \
	INSUREDOCS_DATABASE_PORT="$${INSUREDOCS_TEST_DB_PORT:-55432}" \
	INSUREDOCS_DATABASE_NAME=insuredocs_test \
	INSUREDOCS_DATABASE_USER=insuredocs_test \
	INSUREDOCS_DATABASE_PASSWORD="$$INSUREDOCS_TEST_DB_PASSWORD" \
	$(RUN) pytest -m integration

.PHONY: test-eval
test-eval: ## Evaluation smoke tests (fake model adapters only; none exist before S1)
	@status=0; $(RUN) pytest -m eval || status=$$?; \
	if [ $$status -eq 5 ]; then echo "No eval tests yet: the harness (EVL-01) and fake adapters (IDX-01) arrive in S1."; \
	elif [ $$status -ne 0 ]; then exit $$status; fi

# --- Gate G5: security ----------------------------------------------------------------

.PHONY: licences
licences: ## G5: runtime licence policy (spec S3.2)
	$(RUN) python -m scripts.check_licences

.PHONY: audit
audit: ## G5: known vulnerabilities in locked runtime dependencies
	$(UV) export --frozen --no-dev --no-emit-project --format requirements-txt \
		| $(UV) tool run --from pip-audit==$(PIP_AUDIT_VERSION) pip-audit --strict --require-hashes --disable-pip -r /dev/stdin

.PHONY: secrets-scan
secrets-scan: ## G5: scan the working tree for secrets
	docker run --rm -v "$$PWD:/repo:ro" -w /repo $(GITLEAKS_IMAGE) dir . --config .gitleaks.toml --no-banner --redact

.PHONY: security
security: licences audit secrets-scan ## G5: all local security checks

.PHONY: workflow-lint
workflow-lint: ## Validate GitHub Actions workflows with actionlint
	docker run --rm -v "$$PWD:/repo:ro" -w /repo $(ACTIONLINT_IMAGE) -color .github/workflows/ci.yml .github/workflows/nightly.yml

# --- Local stack ----------------------------------------------------------------------

.PHONY: secrets
secrets: ## Create local Docker secrets if missing (deploy/secrets, git-ignored)
	$(RUN) python -m scripts.create_secrets

.PHONY: up
up: secrets ## Build and start the stack; API on 127.0.0.1:8000
	$(COMPOSE) up -d --build
	$(RUN) python -m scripts.wait_for_stack deploy/compose.yaml

.PHONY: up-observe
up-observe: secrets ## As `up`, and publish Jaeger (16686) and Prometheus (9090) on 127.0.0.1
	$(COMPOSE_OBSERVE) up -d --build
	$(RUN) python -m scripts.wait_for_stack deploy/compose.yaml deploy/compose.observe.yaml

.PHONY: ps
ps: ## Show service status and health
	$(COMPOSE) ps

.PHONY: logs
logs: ## Follow service logs
	$(COMPOSE) logs -f

.PHONY: down
down: ## Stop the stack (keeps volumes)
	$(COMPOSE_OBSERVE) down --remove-orphans

.PHONY: clean
clean: ## Stop the stack and delete its volumes (all local data)
	$(COMPOSE_OBSERVE) down -v --remove-orphans

.PHONY: migrate
migrate: ## Apply migrations inside the stack
	$(COMPOSE) run --rm migrate

.PHONY: test-stack
test-stack: ## Stack tests: health, traces in Jaeger, metrics in Prometheus (needs up-observe)
	INSUREDOCS_REQUIRE_STACK=1 $(RUN) pytest -m stack

# --- Generated files ------------------------------------------------------------------

.PHONY: schemas
schemas: ## Regenerate config/schemas from the configuration models
	$(RUN) python -m scripts.generate_config_schemas
