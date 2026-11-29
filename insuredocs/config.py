"""Typed settings and validated configuration files (plan FND-04; spec S3.2, S16.2, S16.3).

Two kinds of configuration exist:

* **Settings** come from environment variables prefixed ``INSUREDOCS_`` and from Docker
  secrets (one file per secret under ``/run/secrets``). Secrets have no default values:
  a missing secret stops startup.
* **Configuration files** under ``config/`` (sources, authority, prices) are validated
  against the Pydantic models below. ``config/schemas/*.json`` is generated from these
  models (``make schemas``) and a unit test keeps the two in sync.

Any invalid value raises :class:`ConfigError`, so the API and the worker fail fast.
"""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from urllib.parse import quote

import yaml
from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

DOCKER_SECRETS_DIR = Path("/run/secrets")
REPO_ROOT = Path(__file__).resolve().parent.parent


class ConfigError(RuntimeError):
    """Raised when settings or a configuration file are missing or invalid."""


# --------------------------------------------------------------------------------------
# Enumerations shared with the data model (spec S4).
# --------------------------------------------------------------------------------------


class DocType(StrEnum):
    """Document types (spec S4). Refined after the corpus survey."""

    REGULATION = "regulation"
    CIRCULAR = "circular"
    GUIDELINE = "guideline"
    MASTER_CIRCULAR = "master_circular"
    PRODUCT_WORDING = "product_wording"
    PROSPECTUS = "prospectus"
    ENDORSEMENT = "endorsement"
    CUSTOMER_INFORMATION_SHEET = "customer_information_sheet"
    OTHER = "other"


# --------------------------------------------------------------------------------------
# Configuration file models.
# --------------------------------------------------------------------------------------

NonEmptyStr = Annotated[str, Field(min_length=1)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceEntry(_Strict):
    """One document source (spec S4 ``source``, S5.1).

    An entry may be present before approval so that it can be surveyed (plan SRC-01),
    but ``approved_by`` and ``approved_on`` must then both be empty.
    """

    id: Annotated[
        str, Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    ]
    publisher: NonEmptyStr
    base_urls: Annotated[list[AnyHttpUrl], Field(min_length=1)]
    terms_url: AnyHttpUrl
    terms_summary: NonEmptyStr
    permitted_uses: Annotated[list[NonEmptyStr], Field(min_length=1)]
    approved_by: NonEmptyStr | None = None
    approved_on: dt.date | None = None

    @model_validator(mode="after")
    def _approval_is_complete(self) -> Self:
        if (self.approved_by is None) != (self.approved_on is None):
            msg = "approved_by and approved_on must both be set or both be empty"
            raise ValueError(msg)
        return self


class SourcesFile(_Strict):
    """``config/sources.yaml``: the registry of document sources."""

    sources: list[SourceEntry]

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        duplicates = [k for k, n in Counter(s.id for s in self.sources).items() if n > 1]
        if duplicates:
            msg = f"duplicate source ids: {sorted(duplicates)}"
            raise ValueError(msg)
        return self


class AuthorityFile(_Strict):
    """``config/authority.yaml``: source precedence used to order conflicts (spec S11.3).

    The order is provisional until a domain expert reviews it (intent OQ3). A file may
    only drop the provisional marker when it records who approved it and when.
    """

    provisional: bool
    pending: str | None = None
    approved_by: NonEmptyStr | None = None
    approved_on: dt.date | None = None
    tiers: Annotated[list[Annotated[list[DocType], Field(min_length=1)]], Field(min_length=1)]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.provisional and (self.approved_by is None or self.approved_on is None):
            msg = "a non-provisional authority order needs approved_by and approved_on"
            raise ValueError(msg)
        if self.provisional and not self.pending:
            msg = "a provisional authority order must say what it is pending"
            raise ValueError(msg)
        listed = [doc_type for tier in self.tiers for doc_type in tier]
        repeated = sorted({d.value for d in listed if listed.count(d) > 1})
        if repeated:
            msg = f"document types listed in more than one tier: {repeated}"
            raise ValueError(msg)
        missing = sorted(d.value for d in DocType if d not in listed)
        if missing:
            msg = f"every document type needs a tier; missing: {missing}"
            raise ValueError(msg)
        return self


class PriceEntry(_Strict):
    """Price of one model operation (spec S16.2). Values come from provider price lists."""

    provider: NonEmptyStr
    model: NonEmptyStr
    operation: Literal["embedding", "rerank", "generation_input", "generation_output"]
    unit: Literal["token", "request"]
    price_per_million_units: Annotated[Decimal, Field(ge=0)]
    source_url: AnyHttpUrl


class PricesFile(_Strict):
    """``config/prices.yaml``. Missing prices are recorded as unpriced, never as zero."""

    effective_date: dt.date
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    prices: list[PriceEntry]

    @model_validator(mode="after")
    def _unique_keys(self) -> Self:
        keys = Counter((p.provider, p.model, p.operation) for p in self.prices)
        duplicates = sorted(k for k, n in keys.items() if n > 1)
        if duplicates:
            msg = f"duplicate price entries: {duplicates}"
            raise ValueError(msg)
        return self


CONFIG_FILE_MODELS: dict[str, type[_Strict]] = {
    "sources": SourcesFile,
    "authority": AuthorityFile,
    "prices": PricesFile,
}


class ConfigFiles(BaseModel):
    """All validated configuration files."""

    model_config = ConfigDict(frozen=True)

    sources: SourcesFile
    authority: AuthorityFile
    prices: PricesFile


def _load_yaml(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as handle:
            return yaml.safe_load(handle)
    except FileNotFoundError as exc:
        msg = f"configuration file not found: {path}"
        raise ConfigError(msg) from exc
    except yaml.YAMLError as exc:
        msg = f"configuration file is not valid YAML: {path}: {exc}"
        raise ConfigError(msg) from exc


def _validation_summary(exc: ValidationError) -> str:
    # Report locations and messages only. Input values are left out so that a
    # misplaced secret in a config file is never echoed into logs.
    parts = []
    for error in exc.errors(include_input=False, include_url=False):
        location = ".".join(str(item) for item in error["loc"]) or "<root>"
        parts.append(f"{location}: {error['msg']}")
    return "; ".join(parts)


def load_config_file[ModelT: _Strict](path: Path, model: type[ModelT]) -> ModelT:
    """Load and validate one YAML configuration file."""
    data = _load_yaml(path)
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        msg = f"invalid configuration in {path}: {_validation_summary(exc)}"
        raise ConfigError(msg) from exc


def load_config_files(config_dir: Path) -> ConfigFiles:
    """Load and validate every configuration file in ``config_dir``."""
    return ConfigFiles(
        sources=load_config_file(config_dir / "sources.yaml", SourcesFile),
        authority=load_config_file(config_dir / "authority.yaml", AuthorityFile),
        prices=load_config_file(config_dir / "prices.yaml", PricesFile),
    )


def config_json_schemas() -> dict[str, str]:
    """JSON schemas for the configuration files, keyed by file stem."""
    return {
        name: json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"
        for name, model in CONFIG_FILE_MODELS.items()
    }


# --------------------------------------------------------------------------------------
# Settings.
# --------------------------------------------------------------------------------------


class Settings(BaseSettings):
    """Process settings from ``INSUREDOCS_*`` environment variables and Docker secrets.

    ``database_password`` has no default. Supply it as the Docker secret file
    ``insuredocs_database_password`` or the environment variable
    ``INSUREDOCS_DATABASE_PASSWORD``.
    """

    model_config = SettingsConfigDict(
        env_prefix="INSUREDOCS_",
        extra="forbid",
        frozen=True,
        case_sensitive=False,
        # Empty variables count as unset, so a blank required secret fails validation.
        env_ignore_empty=True,
    )

    environment: Literal["local", "test", "ci"] = "local"
    config_dir: Path = REPO_ROOT / "config"

    database_host: NonEmptyStr
    database_port: Annotated[int, Field(ge=1, le=65535)] = 5432
    database_name: NonEmptyStr
    database_user: NonEmptyStr
    database_password: SecretStr
    # pg8000 applies this to the TCP connect *and to every later network wait* on the
    # connection, so it also bounds the longest single statement (ADR-0001). Raise it
    # for jobs that run long statements.
    database_socket_timeout_seconds: Annotated[float, Field(gt=0, le=3600)] = 30.0

    otel_service_name: NonEmptyStr = "insuredocs"
    # OTLP/HTTP endpoint of the collector, e.g. http://otel-collector:4318. When unset,
    # telemetry is recorded in-process but not exported.
    otel_exporter_otlp_endpoint: AnyHttpUrl | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Loopback by default. Compose sets 0.0.0.0 inside the container and publishes the
    # port on 127.0.0.1 only (spec S16.3).
    api_host: NonEmptyStr = "127.0.0.1"
    api_port: Annotated[int, Field(ge=1, le=65535)] = 8000

    worker_heartbeat_seconds: Annotated[float, Field(gt=0, le=300)] = 10.0
    worker_heartbeat_file: Path = Path("/tmp/insuredocs-worker-heartbeat")  # noqa: S108

    @model_validator(mode="after")
    def _password_not_blank(self) -> Self:
        if not self.database_password.get_secret_value().strip():
            msg = "database_password must not be empty"
            raise ValueError(msg)
        return self

    def database_url(self) -> str:
        """SQLAlchemy URL for pg8000 (ADR-0001). Contains the password: never log it."""
        user = quote(self.database_user, safe="")
        password = quote(self.database_password.get_secret_value(), safe="")
        return (
            f"postgresql+pg8000://{user}:{password}@{self.database_host}:"
            f"{self.database_port}/{quote(self.database_name, safe='')}"
        )


class BootstrapSecrets(BaseSettings):
    """Passwords for the roles created by ``insuredocs-db-bootstrap`` (spec S16.3).

    Read from the Docker secrets ``insuredocs_migrator_password`` and
    ``insuredocs_app_password`` (or ``INSUREDOCS_MIGRATOR_PASSWORD`` /
    ``INSUREDOCS_APP_PASSWORD``). No defaults. Only the bootstrap job loads these.
    """

    model_config = SettingsConfigDict(
        env_prefix="INSUREDOCS_",
        extra="ignore",
        frozen=True,
        case_sensitive=False,
        env_ignore_empty=True,
    )

    migrator_password: SecretStr
    app_password: SecretStr

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        if self.migrator_password.get_secret_value() == self.app_password.get_secret_value():
            msg = "migrator and app passwords must differ"
            raise ValueError(msg)
        return self


def load_bootstrap_secrets(secrets_dir: Path | None = DOCKER_SECRETS_DIR) -> BootstrapSecrets:
    """Build :class:`BootstrapSecrets`, converting failures into :class:`ConfigError`."""
    secrets = str(secrets_dir) if secrets_dir is not None and secrets_dir.is_dir() else None
    try:
        return BootstrapSecrets(_secrets_dir=secrets)
    except ValidationError as exc:
        msg = f"invalid bootstrap secrets: {_validation_summary(exc)}"
        raise ConfigError(msg) from exc


def load_settings(secrets_dir: Path | None = DOCKER_SECRETS_DIR, **overrides: Any) -> Settings:
    """Build :class:`Settings`, converting validation failures into :class:`ConfigError`.

    ``secrets_dir`` is only used when it exists, so local runs without Docker secrets
    rely on environment variables alone.
    """
    secrets = str(secrets_dir) if secrets_dir is not None and secrets_dir.is_dir() else None
    try:
        return Settings(_secrets_dir=secrets, **overrides)
    except ValidationError as exc:
        msg = f"invalid settings: {_validation_summary(exc)}"
        raise ConfigError(msg) from exc


def load_runtime_config(
    secrets_dir: Path | None = DOCKER_SECRETS_DIR,
) -> tuple[Settings, ConfigFiles]:
    """Load settings and every configuration file. Used at process startup."""
    settings = load_settings(secrets_dir)
    return settings, load_config_files(settings.config_dir)
