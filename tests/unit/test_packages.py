"""Import smoke test for every package in the plan FND-01 layout."""

import importlib

import pytest

PACKAGES = [
    "insuredocs",
    "insuredocs.api",
    "insuredocs.api.main",
    "insuredocs.authz",
    "insuredocs.ingestion",
    "insuredocs.understanding",
    "insuredocs.retrieval",
    "insuredocs.answering",
    "insuredocs.gateway",
    "insuredocs.eval",
    "insuredocs.synth",
    "insuredocs.db",
    "insuredocs.db.models",
    "insuredocs.db.engine",
    "insuredocs.db.migrate",
    "insuredocs.db.roles",
    "insuredocs.db.bootstrap",
    "insuredocs.telemetry",
    "insuredocs.config",
    "insuredocs.worker",
]


@pytest.mark.unit
@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    module = importlib.import_module(name)
    assert module.__doc__, f"{name} needs a docstring stating its purpose"
