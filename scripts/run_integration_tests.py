"""Run the integration tests against a private, throwaway PostgreSQL (``make test-integration``).

Every run gets its own Compose project, database name and random password, and Docker
chooses a free host port. Before running any test the script checks that the container
it started is running and that the published port belongs to it. The integration
fixtures reset the database schema, so connecting to someone else's database (another
checkout or another session on the same machine) must be impossible, not just unlikely.

The container and its tmpfs data are removed when the script exits, including on
failure, Ctrl-C or SIGTERM.

Usage: ``python -m scripts.run_integration_tests [extra pytest arguments]``
"""

from __future__ import annotations

import os
import secrets
import signal
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = REPO_ROOT / "deploy" / "compose.test.yaml"
SERVICE = "postgres-test"


def _compose(project: str, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed docker command; project is generated here
        ["docker", "compose", "-p", project, "-f", str(COMPOSE_FILE), *args],  # noqa: S607
        env=env,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def main(pytest_args: list[str]) -> int:
    run_id = secrets.token_hex(4)
    project = f"insuredocs-test-{run_id}"
    database = f"insuredocs_test_{run_id}"
    env = {
        **os.environ,
        "INSUREDOCS_TEST_DB_NAME": database,
        "INSUREDOCS_TEST_DB_PASSWORD": secrets.token_urlsafe(24),
    }
    try:
        started = _compose(project, "up", "-d", "--wait", env=env)
        if started.returncode != 0:
            sys.stderr.write(f"could not start the test database:\n{started.stderr}")
            return 1

        container = _compose(project, "ps", "-q", SERVICE, env=env).stdout.strip()
        published = _compose(project, "port", SERVICE, "5432", env=env).stdout.strip()
        host, _, port = published.rpartition(":")
        if not container or host != "127.0.0.1" or not port.isdigit():
            sys.stderr.write(f"test database not published as expected: {published!r}\n")
            return 1
        print(
            f"integration database: project {project}, 127.0.0.1:{port}, database {database}",
            flush=True,
        )

        test_env = {
            **env,
            "INSUREDOCS_REQUIRE_INTEGRATION": "1",
            "INSUREDOCS_TEST_RUN_ID": run_id,
            "INSUREDOCS_DATABASE_HOST": "127.0.0.1",
            "INSUREDOCS_DATABASE_PORT": port,
            "INSUREDOCS_DATABASE_NAME": database,
            "INSUREDOCS_DATABASE_USER": "insuredocs_test",
            "INSUREDOCS_DATABASE_PASSWORD": env["INSUREDOCS_TEST_DB_PASSWORD"],
        }
        return subprocess.run(  # noqa: S603 - fixed pytest command
            [sys.executable, "-m", "pytest", "-m", "integration", *pytest_args],
            env=test_env,
            cwd=REPO_ROOT,
            check=False,
        ).returncode
    finally:
        _compose(project, "down", "-v", "--remove-orphans", env=env)


def _exit_on_sigterm(signum: int, _frame: object) -> None:
    # Python's default SIGTERM handling skips ``finally``; exit normally so the test
    # database is still removed when the run is terminated (for example by a timeout).
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _exit_on_sigterm)
    sys.exit(main(sys.argv[1:]))
