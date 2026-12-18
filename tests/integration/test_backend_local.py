"""Opt-in HTTP checks against the local IMDb/Wikidata catalogue from stage 5."""

import hashlib
import os

import pytest
from bson import BSON
from fastapi.testclient import TestClient

from backend.main import app
from etl.load.mongodb_schema import validators

pytestmark = pytest.mark.backend_local
BASE = "/api/v1"


def _fingerprint(db):
    """Compare stored bytes without keeping documents in fixtures or logs."""
    digest = hashlib.sha256()
    for name in sorted(validators()):
        digest.update(name.encode())
        for row in db[name].find().sort("_id", 1):
            digest.update(BSON.encode(row))
    return digest.digest()


@pytest.fixture(scope="module")
def api(pytestconfig):
    if (pytestconfig.getoption("markexpr").strip() != "backend_local"
            or os.environ.get("CINENEXUS_BACKEND_TEST") != "1"):
        pytest.skip("Select backend_local and enable the local test process.")
    with TestClient(app) as client:
        before = _fingerprint(app.state.db)
        yield client
        assert _fingerprint(app.state.db) == before


def test_real_graph(api):
    assert api.get("/ready").status_code == 200
    movie = api.get(BASE + "/movies/438631").json()
    assert movie["wikidata_id"] == "Q60834962"
    assert movie == api.get(BASE + "/movies/" + movie["id"]).json()
    assert movie == api.get(BASE + "/movies/tt1160419").json()
    assert "sources" not in movie and "_id" not in movie
    book = api.get(BASE + "/books/" + movie["books"][0]["id"]).json()
    assert any(m["id"] == movie["id"] for m in book["movies"])
    assert any(a["wikidata_id"] == "Q7934" for a in book["authors"])
    assert any(link["artist"] for link in movie["music"])
    assert any(link["soundtrack"] for link in movie["music"])
    lead = next(c for c in movie["credits"] if c["role"] == "cast" and "Paul" in (c["character"] or ""))
    actor = api.get(BASE + "/actors/" + lead["person"]["imdb_id"]).json()
    assert any(c["movie"]["id"] == movie["id"] for c in actor["credits"])
    actors = api.get(BASE + "/actors", params={"q": actor["name"]}).json()
    assert any(row["id"] == actor["id"] for row in actors["items"])
    movies = api.get(BASE + "/movies", params={"actor_id": actor["id"], "page_size": 100}).json()
    assert any(row["id"] == movie["id"] for row in movies["items"])


def test_real_filters_and_pagination(api):
    result = api.get(BASE + "/search", params={"q": "yuzuk", "kind": "movies"}).json()
    assert any(item["wikidata_id"] == "Q127367" for item in result["items"])
    movies = api.get(BASE + "/movies", params={"director_id": "Q4465"}).json()
    assert any(movie["tmdb_id"] == 120 for movie in movies["items"])
    pages = [api.get(BASE + "/movies", params={"page_size": 1, "page": p}).json()
             for p in (1, 2, 3)]
    assert len({page["items"][0]["id"] for page in pages}) == 3
    assert all(page["total"] >= 10000 for page in pages)
    assert api.get(BASE + "/search", params={"q": ".*"}).json()["total"] == 0


def test_real_metrics(api):
    total = api.get(BASE + "/movies").json()["total"]
    stats = api.get(BASE + "/analytics/overview").json()
    assert stats["movies"] == total
    assert stats["adapted_movies"] >= 3 and stats["movies_with_album"] >= 3
    assert api.get(BASE + "/analytics/years").json()["total_movies"] == total
    for metric in api.get(BASE + "/analytics/ratings").json().values():
        assert metric["rated"] + metric["missing"] == total
        if not metric["rated"]:
            assert metric["average"] is None
