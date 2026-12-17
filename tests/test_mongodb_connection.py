"""No sockets or credentials are required for the connection contract."""

from unittest.mock import MagicMock

import pytest
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError

from etl.load import mongodb_connection as connection
from etl.utils.exceptions import ConfigurationError, DatabaseError


@pytest.fixture
def factory(monkeypatch):
    target = MagicMock()
    target.return_value.__getitem__.return_value.command.return_value = {"ok": 1}
    monkeypatch.setattr(connection, "MongoClient", target)
    monkeypatch.setattr(connection.Config, "MONGO_URI", "mongodb://localhost:27017")
    monkeypatch.setattr(connection.Config, "MONGO_DB_NAME", "cinenexus")
    return target


def test_owned_client(factory):
    with connection.database() as db:
        db.command.assert_called_once_with("ping")
        assert factory.call_args.kwargs["directConnection"]
        assert factory.call_args.kwargs["tz_aware"]
        assert factory.call_args.kwargs["serverSelectionTimeoutMS"] > 0
    factory.return_value.close.assert_called_once()


def test_unowned_client(factory):
    with connection.database(client=factory.return_value):
        pass
    factory.assert_not_called()
    factory.return_value.close.assert_not_called()


@pytest.mark.parametrize("error", [OperationFailure, ServerSelectionTimeoutError])
def test_safe_close(factory, error):
    factory.return_value.__getitem__.return_value.command.side_effect = error("private data")
    with pytest.raises(DatabaseError) as exc:
        with connection.database():
            pytest.fail()
    assert "private" not in str(exc.value)
    factory.return_value.close.assert_called_once()


@pytest.mark.parametrize("field,value", [
    ("MONGO_DB_NAME", "admin"), ("MONGO_URI", "mongodb://example.org:27017"),
    ("MONGO_URI", "mongodb://localhost:27017/?w=0"), ("MONGO_URI", ""),
])
def test_config(factory, monkeypatch, field, value):
    monkeypatch.setattr(connection.Config, field, value)
    with pytest.raises(ConfigurationError):
        with connection.database():
            pytest.fail()
    factory.assert_not_called()
