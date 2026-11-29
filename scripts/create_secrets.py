"""Create local Docker secrets if missing (``make secrets``; spec S16.3).

Generates random database passwords in deploy/secrets/: one for the bootstrap
superuser, one for the migrator role and one for the application role (see
insuredocs.db.roles). The directory is ignored by git and readable only by the current
user; the files are mode 0644 so that the non-root container users can read the
bind-mounted secrets. Existing secrets are never overwritten.
"""

from __future__ import annotations

import secrets

from insuredocs.config import REPO_ROOT

SECRETS_DIR = REPO_ROOT / "deploy" / "secrets"
NAMES = (
    "postgres_superuser_password",
    "insuredocs_migrator_password",
    "insuredocs_app_password",
)


def main() -> None:
    SECRETS_DIR.mkdir(mode=0o700, exist_ok=True)
    SECRETS_DIR.chmod(0o700)
    for name in NAMES:
        path = SECRETS_DIR / name
        if path.exists():
            print(f"kept existing deploy/secrets/{name}")
            continue
        path.write_text(secrets.token_urlsafe(32), encoding="utf-8")
        path.chmod(0o644)
        print(f"created deploy/secrets/{name}")


if __name__ == "__main__":
    main()
