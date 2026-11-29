"""docs/data-model.md must list exactly the tables and columns of the models (FND-05)."""

import re

import pytest

from insuredocs.config import REPO_ROOT
from insuredocs.db.models import Base

pytestmark = pytest.mark.unit


def _documented() -> dict[str, set[str]]:
    text = (REPO_ROOT / "docs" / "data-model.md").read_text(encoding="utf-8")
    tables_part = text.split("## Tables", 1)[1].split("\n## ", 1)[0]
    documented: dict[str, set[str]] = {}
    for section in re.split(r"^### ", tables_part, flags=re.M)[1:]:
        name, body = section.split("\n", 1)
        rows = re.findall(r"^\| ([a-z_]+) \|", body, flags=re.M)
        documented[name.strip()] = {row for row in rows if row != "column"}
    return documented


def test_doc_lists_every_table_and_column() -> None:
    expected = {name: set(table.columns.keys()) for name, table in Base.metadata.tables.items()}
    assert _documented() == expected
