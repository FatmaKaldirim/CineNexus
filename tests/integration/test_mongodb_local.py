"""Read-only local checks. $documents passes values in memory without inserting."""

import os
from datetime import UTC, datetime

import pytest
from bson import ObjectId

from etl.load.mongodb_audit import audit
from etl.load.mongodb_connection import database
from etl.load.mongodb_loader import _validate_documents
from etl.utils.exceptions import LoadError


@pytest.mark.mongodb_local
def test_local_mongodb(pytestconfig: pytest.Config) -> None:
    if (pytestconfig.getoption("markexpr").strip() != "mongodb_local"
            or os.environ.get("CINENEXUS_MONGODB_TEST") != "1"):
        pytest.skip("Select mongodb_local and enable the local test process.")
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    movie = dict(_id=ObjectId(), title="Example", imdb_id="tt0000001", sources=["wikidata"],
                 created_at=stamp, updated_at=stamp)
    with database() as db:
        report = audit(db)
        assert report["collections"] == 18
        assert report["invalid"] == report["orphans"] == 0
        _validate_documents(db, [("movies", movie, None)])
        with pytest.raises(LoadError):
            _validate_documents(db, [("movies", dict(movie, runtime_minutes=-2), None)])
        assert db.movies.find_one({"_id": movie["_id"]}, {"_id": 1}) is None
