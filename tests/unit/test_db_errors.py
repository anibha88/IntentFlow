"""SQLSTATE classification of driver errors (insuredocs.db.errors)."""

import pytest
from sqlalchemy.exc import ProgrammingError

from insuredocs.db.errors import server_error

pytestmark = pytest.mark.unit


def _wrapped(fields: object) -> ProgrammingError:
    return ProgrammingError("INSERT ...", None, Exception(fields))


def test_reads_sqlstate_and_constraint_from_pg8000_fields() -> None:
    error = server_error(
        _wrapped({"C": "23503", "n": "fk_block_version_tenant", "D": "Key (...) secret"})
    )
    assert (error.sqlstate, error.constraint) == ("23503", "fk_block_version_tenant")
    assert error.is_integrity_violation
    assert "secret" not in repr(error)


@pytest.mark.parametrize("fields", ["plain message", {}, {"C": 42}])
def test_missing_or_malformed_fields_give_none(fields: object) -> None:
    error = server_error(_wrapped(fields))
    assert error.sqlstate is None
    assert not error.is_integrity_violation


def test_non_integrity_sqlstate() -> None:
    assert not server_error(_wrapped({"C": "42501"})).is_integrity_violation
