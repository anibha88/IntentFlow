"""SCRAM verifier and bootstrap secret handling (spec S12.5, S16.3)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
from pathlib import Path

import pytest

from insuredocs.config import ConfigError, load_bootstrap_secrets
from insuredocs.db.roles import BootstrapError, scram_sha256_verifier

pytestmark = pytest.mark.unit

# RFC 7677 section 3 example exchange (user "user", password "pencil").
RFC_SALT = "W22ZaJ0SNY7soEsUEjb6gQ=="
RFC_AUTH_MESSAGE = (
    b"n=user,r=rOprNGfwEbeRWgbNEkqO,"
    b"r=rOprNGfwEbeRWgbNEkqO%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0,s=W22ZaJ0SNY7soEsUEjb6gQ==,i=4096,"
    b"c=biws,r=rOprNGfwEbeRWgbNEkqO%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0"
)
RFC_CLIENT_PROOF = "dHzbZapWIk4jUhN+Ute9ytag9zjfMHgsqmmiz7AndVQ="
RFC_SERVER_SIGNATURE = "6rriTRBi23WpRR/wtup+mMhUZUn/dB5nLTJRsjl95G4="


def _parse(verifier: str) -> tuple[int, bytes, bytes, bytes]:
    scheme, rest = verifier.split("$", 1)
    assert scheme == "SCRAM-SHA-256"
    iterations_salt, keys = rest.split("$")
    iterations, salt = iterations_salt.split(":")
    stored, server = keys.split(":")
    return (
        int(iterations),
        base64.b64decode(salt),
        base64.b64decode(stored),
        base64.b64decode(server),
    )


def test_verifier_matches_rfc_7677_exchange() -> None:
    verifier = scram_sha256_verifier("pencil", salt=base64.b64decode(RFC_SALT))
    iterations, salt, stored_key, server_key = _parse(verifier)
    assert (iterations, salt) == (4096, base64.b64decode(RFC_SALT))

    # The server key must reproduce the RFC's server signature...
    server_signature = hmac.new(server_key, RFC_AUTH_MESSAGE, "sha256").digest()
    assert base64.b64encode(server_signature).decode() == RFC_SERVER_SIGNATURE

    # ...and the stored key must accept the RFC's client proof.
    client_signature = hmac.new(stored_key, RFC_AUTH_MESSAGE, "sha256").digest()
    proof = base64.b64decode(RFC_CLIENT_PROOF)
    client_key = bytes(a ^ b for a, b in zip(proof, client_signature, strict=True))
    assert hashlib.sha256(client_key).digest() == stored_key


def test_verifier_uses_fresh_salt_and_never_contains_password() -> None:
    password = "correct-horse-battery-staple"  # noqa: S105 - test value
    first, second = scram_sha256_verifier(password), scram_sha256_verifier(password)
    assert first != second
    assert password not in first


@pytest.mark.parametrize("password", ["pässwörd-unicode-value", "has a space in it ok", ""])
def test_verifier_rejects_non_printable_ascii(password: str) -> None:
    with pytest.raises(BootstrapError, match="printable ASCII"):
        scram_sha256_verifier(password)


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for key in list(os.environ):
        if key.startswith("INSUREDOCS_"):
            monkeypatch.delenv(key)
    return monkeypatch


def test_bootstrap_secrets_have_no_defaults(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigError, match="migrator_password") as info:
        load_bootstrap_secrets(secrets_dir=None)
    assert "app_password" in str(info.value)


def test_bootstrap_secrets_from_docker_secrets(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "insuredocs_migrator_password").write_text("m" * 20, encoding="utf-8")
    (tmp_path / "insuredocs_app_password").write_text("a" * 20, encoding="utf-8")
    secrets = load_bootstrap_secrets(secrets_dir=tmp_path)
    assert secrets.app_password.get_secret_value() == "a" * 20


def test_bootstrap_secrets_must_differ(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("INSUREDOCS_MIGRATOR_PASSWORD", "same-password-value")
    clean_env.setenv("INSUREDOCS_APP_PASSWORD", "same-password-value")
    with pytest.raises(ConfigError, match="must differ") as info:
        load_bootstrap_secrets(secrets_dir=None)
    assert "same-password-value" not in str(info.value)
