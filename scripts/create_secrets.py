"""Create local Docker secrets if missing (``make secrets``; spec S16.3).

Generates a random database password in deploy/secrets/. The directory is ignored by git
and readable only by the current user; the file itself is mode 0644 so that the
non-root container users can read the bind-mounted secret. Existing secrets are never
overwritten.
"""

from __future__ import annotations

import secrets

from insuredocs.config import REPO_ROOT

SECRETS_DIR = REPO_ROOT / "deploy" / "secrets"
NAMES = ("insuredocs_database_password",)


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
