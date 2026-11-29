"""Settings and configuration-file validation (plan FND-04)."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

import pytest
import yaml

from insuredocs.config import (
    REPO_ROOT,
    AuthorityFile,
    ConfigError,
    PricesFile,
    SourcesFile,
    config_json_schemas,
    load_config_file,
    load_config_files,
    load_settings,
)

pytestmark = pytest.mark.unit

DB_ENV = {
    "INSUREDOCS_DATABASE_HOST": "db.internal",
    "INSUREDOCS_DATABASE_NAME": "insuredocs",
    "INSUREDOCS_DATABASE_USER": "insuredocs",
}
SECRET = "s3cret/with:special@chars"  # noqa: S105 - test value


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for key in list(os.environ):
        if key.startswith("INSUREDOCS_"):
            monkeypatch.delenv(key)
    for key, value in DB_ENV.items():
        monkeypatch.setenv(key, value)
    return monkeypatch


# --- Settings -------------------------------------------------------------------------


def test_missing_password_fails_closed(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigError, match="database_password"):
        load_settings(secrets_dir=None)


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_password_rejected(clean_env: pytest.MonkeyPatch, value: str) -> None:
    clean_env.setenv("INSUREDOCS_DATABASE_PASSWORD", value)
    with pytest.raises(ConfigError, match="database_password"):
        load_settings(secrets_dir=None)


def test_password_from_environment(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("INSUREDOCS_DATABASE_PASSWORD", SECRET)
    settings = load_settings(secrets_dir=None)
    assert settings.database_password.get_secret_value() == SECRET


def test_password_from_docker_secret(clean_env: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "insuredocs_database_password").write_text(SECRET, encoding="utf-8")
    settings = load_settings(secrets_dir=tmp_path)
    assert settings.database_password.get_secret_value() == SECRET


def test_missing_secrets_dir_is_ignored(clean_env: pytest.MonkeyPatch, tmp_path: Path) -> None:
    clean_env.setenv("INSUREDOCS_DATABASE_PASSWORD", SECRET)
    settings = load_settings(secrets_dir=tmp_path / "does-not-exist")
    assert settings.database_password.get_secret_value() == SECRET


def test_password_never_rendered(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("INSUREDOCS_DATABASE_PASSWORD", SECRET)
    settings = load_settings(secrets_dir=None)
    assert SECRET not in repr(settings)
    assert SECRET not in str(settings.model_dump())


def test_database_url_quotes_credentials(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("INSUREDOCS_DATABASE_PASSWORD", SECRET)
    url = load_settings(secrets_dir=None).database_url()
    assert url == (
        "postgresql+psycopg://insuredocs:s3cret%2Fwith%3Aspecial%40chars@db.internal:5432/insuredocs"
    )


def test_unknown_setting_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("INSUREDOCS_DATABASE_PASSWORD", SECRET)
    with pytest.raises(ConfigError, match="not_a_setting"):
        load_settings(secrets_dir=None, not_a_setting=1)


def test_invalid_value_error_does_not_echo_input(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("INSUREDOCS_DATABASE_PASSWORD", SECRET)
    clean_env.setenv("INSUREDOCS_DATABASE_PORT", "not-a-port-" + SECRET)
    with pytest.raises(ConfigError) as info:
        load_settings(secrets_dir=None)
    assert "database_port" in str(info.value)
    assert SECRET not in str(info.value)


def test_api_binds_loopback_by_default(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("INSUREDOCS_DATABASE_PASSWORD", SECRET)
    assert load_settings(secrets_dir=None).api_host == "127.0.0.1"


# --- Repository configuration files ---------------------------------------------------


def test_repository_config_files_are_valid() -> None:
    files = load_config_files(REPO_ROOT / "config")
    assert files.authority.provisional, "authority order must stay provisional until OQ3"
    assert files.prices.prices == [], "no prices may be added before a model is selected"


def test_json_schemas_match_models() -> None:
    for name, expected in config_json_schemas().items():
        path = REPO_ROOT / "config" / "schemas" / f"{name}.schema.json"
        assert path.read_text(encoding="utf-8") == expected, f"run `make schemas` ({path})"


def _write(tmp_path: Path, data: Any) -> Path:
    path = tmp_path / "file.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config_file(tmp_path / "absent.yaml", SourcesFile)


def test_malformed_yaml(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("sources: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_config_file(path, SourcesFile)


VALID_SOURCE: dict[str, Any] = {
    "id": "0b7f3c1e-6a2d-4e8f-9c10-2d3e4f5a6b7c",
    "publisher": "Example publisher",
    "base_urls": ["https://example.org/publications/"],
    "terms_url": "https://example.org/terms",
    "terms_summary": "Example terms",
    "permitted_uses": ["non-commercial benchmarking"],
}


def test_valid_unapproved_source(tmp_path: Path) -> None:
    parsed = load_config_file(_write(tmp_path, {"sources": [VALID_SOURCE]}), SourcesFile)
    assert parsed.sources[0].approved_on is None


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"approved_by": "Reviewer"}, "both be set"),
        ({"approved_on": "2026-11-29"}, "both be set"),
        ({"base_urls": []}, "base_urls"),
        ({"id": "not-a-uuid"}, "id"),
        ({"terms_url": "ftp://example.org"}, "terms_url"),
        ({"unexpected": 1}, "unexpected"),
    ],
)
def test_invalid_source(tmp_path: Path, change: dict[str, Any], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_config_file(_write(tmp_path, {"sources": [{**VALID_SOURCE, **change}]}), SourcesFile)


def test_duplicate_source_ids(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="duplicate source ids"):
        load_config_file(_write(tmp_path, {"sources": [VALID_SOURCE, VALID_SOURCE]}), SourcesFile)


ALL_TIERS = [
    ["regulation"],
    ["master_circular", "circular", "guideline"],
    ["product_wording", "prospectus", "endorsement", "customer_information_sheet"],
    ["other"],
]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"provisional": False, "tiers": ALL_TIERS}, "needs approved_by and approved_on"),
        ({"provisional": True, "tiers": ALL_TIERS}, "must say what it is pending"),
        (
            {"provisional": True, "pending": "OQ3", "tiers": [*ALL_TIERS, ["regulation"]]},
            "more than one tier",
        ),
        ({"provisional": True, "pending": "OQ3", "tiers": ALL_TIERS[:-1]}, "missing"),
        (
            {"provisional": True, "pending": "OQ3", "tiers": [*ALL_TIERS[:-1], ["commentary"]]},
            "tiers",
        ),
    ],
)
def test_invalid_authority(tmp_path: Path, data: dict[str, Any], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_config_file(_write(tmp_path, data), AuthorityFile)


def test_final_authority_with_approval_is_valid(tmp_path: Path) -> None:
    data = {
        "provisional": False,
        "approved_by": "Domain expert",
        "approved_on": "2026-12-01",
        "tiers": ALL_TIERS,
    }
    parsed = load_config_file(_write(tmp_path, data), AuthorityFile)
    assert parsed.approved_on == dt.date(2026, 12, 1)


VALID_PRICE: dict[str, Any] = {
    "provider": "p",
    "model": "m",
    "operation": "embedding",
    "unit": "token",
    "price_per_million_units": "0.10",
    "source_url": "https://example.org/pricing",
}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"effective_date": "2026-11-29", "currency": "usd", "prices": []}, "currency"),
        ({"currency": "USD", "prices": []}, "effective_date"),
        (
            {
                "effective_date": "2026-11-29",
                "currency": "USD",
                "prices": [{**VALID_PRICE, "price_per_million_units": "-1"}],
            },
            "price_per_million_units",
        ),
        (
            {"effective_date": "2026-11-29", "currency": "USD", "prices": [VALID_PRICE] * 2},
            "duplicate price entries",
        ),
    ],
)
def test_invalid_prices(tmp_path: Path, data: dict[str, Any], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_config_file(_write(tmp_path, data), PricesFile)
