"""Offline MongoDB installation checks."""

from unittest.mock import MagicMock

import pytest

from etl.load.mongodb_schema import validators
from etl.load.mongodb_setup import check_schemas
from etl.utils.exceptions import LoadError


def existing():
    return [dict(name=name, type="collection", options={"validator": rule})
            for name, rule in validators().items()]


def test_schema_setup_preserves_empty_movies_and_rechecks():
    db = MagicMock()
    db.list_collections.side_effect = [[dict(name="movies", type="collection")], existing()]
    db["movies"].find_one.return_value = None
    assert check_schemas(db, install=True) == 18
    assert db.command.call_count == 18
    assert db.command.call_args_list[0].args[0]["collMod"] == "movies"
    assert db.command.call_args_list[1].args[0]["create"] == "people"


@pytest.mark.parametrize("options", [{}, {"validator": {"unexpected": 1}},
                                     {"capped": True}, {"validationAction": "warn"}])
def test_refuse_unexpected_schema_before_writes(options):
    db = MagicMock()
    db.list_collections.return_value = [dict(name="people", type="collection", options=options)]
    with pytest.raises(LoadError):
        check_schemas(db, install=True)
    db.command.assert_not_called()


def test_no_implicit_install():
    db = MagicMock()
    with pytest.raises(LoadError):
        check_schemas(db)
    db.command.assert_not_called()
    db.list_collections.return_value = existing()
    assert check_schemas(db, install=True) == 18
    db.command.assert_not_called()
