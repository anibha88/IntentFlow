"""Static checks on the data model metadata (FND-05). Database behaviour is in integration."""

import pytest

from insuredocs.config import DocType
from insuredocs.db.models import DOC_TYPES, TENANT_SCOPED_TABLES, Base

pytestmark = pytest.mark.unit


def test_every_content_table_is_tenant_scoped() -> None:
    assert set(Base.metadata.tables) - set(TENANT_SCOPED_TABLES) == {"tenant", "source"}


def test_tenant_id_is_not_nullable() -> None:
    for name in TENANT_SCOPED_TABLES:
        assert not Base.metadata.tables[name].c.tenant_id.nullable, name


def test_doc_types_match_configuration_enum() -> None:
    assert tuple(d.value for d in DocType) == DOC_TYPES
