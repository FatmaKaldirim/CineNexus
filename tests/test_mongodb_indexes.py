"""Index plans follow the documented identities, without a live server."""

from unittest.mock import MagicMock

import pytest

from etl.load import mongodb_indexes as idx
from etl.load.mongodb_schema import validators
from etl.utils.exceptions import LoadError


def test_coverage_and_key_order():
    rules = validators()
    assert rules.keys() == idx.indexes().keys()
    for name, models in idx.indexes().items():
        specs = [model.document for model in models]
        assert len({spec["name"] for spec in specs}) == len(specs)
        assert any(spec.get("unique") for spec in specs)
        for spec in specs:
            assert spec["key"].keys() <= rules[name]["$jsonSchema"]["properties"].keys()


def test_partial_keys_and_history():
    spec = idx.indexes()
    for model in spec["movies"][:3]:
        doc = model.document
        key = next(iter(doc["key"]))
        assert doc["partialFilterExpression"] == {key: {"$exists": True}}
    historical, current = spec["availability_observations"]
    assert "observed_at" in historical.document["key"]
    assert current.document["partialFilterExpression"] == {"current": True}
    assert len([m for m in spec["movie_soundtrack_relations"] if m.document.get("unique")]) == 5


def test_no_install_when_name_conflicts(monkeypatch):
    monkeypatch.setattr(idx, "check_schemas", lambda db: 18)
    db = MagicMock()
    db["movies"].index_information.return_value = {
        "uq_tmdb_id": dict(key=[("tmdb_id", 1)], unique=False)}
    with pytest.raises(LoadError):
        idx.check_indexes(db, install=True)
    db["movies"].create_indexes.assert_not_called()


def test_read_only_default(monkeypatch):
    monkeypatch.setattr(idx, "check_schemas", lambda db: 18)
    db = MagicMock()
    db["movies"].index_information.return_value = {}
    with pytest.raises(LoadError):
        idx.check_indexes(db)
    db["movies"].create_indexes.assert_not_called()
