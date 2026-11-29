"""Wait until the Compose stack is ready (used by ``make up``; plan FND-03).

Ready means: the migration job exited 0, every long-running service is running, and
every service that has a health check reports ``healthy``. Fails with a status table
after the timeout.

Usage: ``python -m scripts.wait_for_stack deploy/compose.yaml [more compose files]``
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from typing import Any

TIMEOUT_SECONDS = 240
POLL_SECONDS = 3
ONE_SHOT = {"db-bootstrap", "migrate"}
HEALTH_CHECKED = {"postgres", "api", "worker", "prometheus"}
RUNNING_ONLY = {"otel-collector", "jaeger"}


def services(compose_files: list[str]) -> list[dict[str, Any]]:
    command = ["docker", "compose"]
    for path in compose_files:
        command += ["-f", path]
    output = subprocess.run(  # noqa: S603 - fixed docker command; paths come from the Makefile
        [*command, "ps", "--all", "--format", "json"], check=True, capture_output=True, text=True
    ).stdout.strip()
    if not output:
        return []
    # Compose < 2.21 prints one JSON array; later versions print one object per line.
    if output.startswith("["):
        parsed: list[dict[str, Any]] = json.loads(output)
        return parsed
    return [json.loads(line) for line in output.splitlines() if line.strip()]


def problems(states: list[dict[str, Any]]) -> list[str]:
    by_service = {state["Service"]: state for state in states}
    issues = []
    for name in sorted(ONE_SHOT | HEALTH_CHECKED | RUNNING_ONLY):
        state = by_service.get(name)
        if state is None:
            issues.append(f"{name}: missing")
        elif name in ONE_SHOT:
            if state["State"] != "exited" or int(state.get("ExitCode", 1)) != 0:
                issues.append(f"{name}: {state['State']} (exit {state.get('ExitCode')})")
        elif state["State"] != "running":
            issues.append(f"{name}: {state['State']}")
        elif name in HEALTH_CHECKED and state.get("Health") != "healthy":
            issues.append(f"{name}: {state.get('Health') or 'no health status'}")
    return issues


def main() -> int:
    compose_files = sys.argv[1:] or ["deploy/compose.yaml"]
    deadline = time.monotonic() + TIMEOUT_SECONDS
    issues = ["not checked"]
    while time.monotonic() < deadline:
        states = services(compose_files)
        issues = problems(states)
        failed_jobs = [
            s
            for s in states
            if s["Service"] in ONE_SHOT
            and s["State"] == "exited"
            and int(s.get("ExitCode", 0)) != 0
        ]
        if failed_jobs:
            break  # fail fast: dependent services will never start
        if not issues:
            print("stack ready: " + ", ".join(sorted(ONE_SHOT | HEALTH_CHECKED | RUNNING_ONLY)))
            return 0
        time.sleep(POLL_SECONDS)
    print("stack not ready:\n  " + "\n  ".join(issues), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
