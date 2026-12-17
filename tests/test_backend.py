"""Offline HTTP tests. No running MongoDB instance is needed."""

from contextlib import contextmanager, nullcontext
from unittest.mock import MagicMock

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from backend.main import create_app


def test_health_and_openapi():
    with TestClient(create_app(db_provider=lambda: nullcontext(MagicMock()))) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/openapi.json").json()["info"]["title"] == "CineNexus API"
        assert "SwaggerUI" in client.get("/docs").text


def test_database_opens_once_and_closes():
    events = []
    db = MagicMock()

    @contextmanager
    def provider():
        events.append("open")
        try:
            yield db
        finally:
            events.append("close")

    app = create_app(db_provider=provider)
    assert not events
    with TestClient(app) as client:
        for _ in range(2):
            assert client.get("/ready").json() == {"status": "ready"}
        assert events == ["open"]
        assert db.command.call_count == 2
    assert events == ["open", "close"]
    assert not hasattr(app.state, "db")


MID = ObjectId("000000000000000000000001")
BASE = "/api/v1"
MOVIE = dict(_id=MID, title="Örnek", tmdb_id=1, sources=["secret"], private="secret")


def client_for(db):
    return TestClient(create_app(db_provider=lambda: nullcontext(db)))


def test_movie_list():
    db = MagicMock()
    db["movies"].aggregate.return_value = [{"items": [MOVIE], "counts": [{"n": 1}]}]
    with client_for(db) as client:
        reply = client.get(BASE + "/movies")
    assert reply.status_code == 200
    assert reply.json()["items"][0]["id"] == str(MID)
    assert "secret" not in reply.text


@pytest.mark.parametrize("key,field,value", [
    ("1", "tmdb_id", 1), ("tt0000001", "imdb_id", "tt0000001"),
    ("Q1", "wikidata_id", "Q1"), (str(MID), "_id", MID),
])
def test_movie_details(key, field, value):
    db = MagicMock()
    db["movies"].find_one.return_value = MOVIE
    with client_for(db) as client:
        reply = client.get(BASE + "/movies/" + key)
    assert db["movies"].find_one.call_args.args[0] == {field: value}
    assert reply.json()["title"] == "Örnek"
    assert "secret" not in reply.text


def test_missing_movie():
    db = MagicMock()
    db["movies"].find_one.return_value = None
    with client_for(db) as client:
        assert client.get(BASE + "/movies/invalid").status_code == 422
        assert client.get(BASE + "/movies/42").status_code == 404


PID = ObjectId("000000000000000000000002")


def fake_db():
    db = MagicMock()
    db.__getitem__.side_effect = {name: MagicMock() for name in (
        "movies", "people", "movie_credits", "books", "authors", "book_authorships",
        "movie_book_relations", "movie_soundtrack_relations", "soundtracks", "artists",
        "recordings", "tracks", "soundtrack_releases", "book_editions"
    )}.__getitem__
    return db


def preview(db, name, rows):
    db[name].find.return_value.sort.return_value.limit.return_value = rows


def test_actor_multiple_characters_one_film():
    db = fake_db()
    db["people"].find_one.return_value = dict(_id=PID, name="A", tmdb_id=3)
    db["movies"].find.return_value = [MOVIE]
    preview(db, "movie_credits", [dict(movie_id=MID, role="cast", character=c) for c in "AB"])
    with client_for(db) as client:
        result = client.get(BASE + "/actors/3").json()
        assert db["movie_credits"].find.call_args.args[0] == {"person_id": PID, "role": "cast"}
        assert [r["character"] for r in result["credits"]] == ["A", "B"]
        assert db["movies"].find.call_count == 1
        preview(db, "movie_credits", [])
        assert client.get(BASE + "/directors/3").status_code == 404


def test_book_and_shared_authors():
    db = fake_db()
    db["books"].find_one.return_value = dict(_id=MID, title="Book")
    preview(db, "book_authorships", [dict(author_id=PID)])
    db["authors"].find.return_value = [dict(_id=PID, name="Writer")]
    preview(db, "movie_book_relations", [dict(movie_id=MID)])
    db["movies"].find.return_value = [MOVIE]
    preview(db, "book_editions", [])
    with client_for(db) as client:
        result = client.get(BASE + "/books/Q2").json()
    assert result["authors"][0]["name"] == "Writer"
    assert result["movies"][0]["id"] == str(MID)
    assert result["editions"] == []


def test_release_positions():
    db = fake_db()
    db["soundtrack_releases"].find_one.return_value = dict(
        _id=MID, title="Edition", musicbrainz_release_id="ref")
    preview(db, "tracks", [dict(sequence=1, recording_id=PID)])
    db["recordings"].find.return_value = [dict(
        _id=PID, title="Song", musicbrainz_recording_id="rec")]
    with client_for(db) as client:
        result = client.get(BASE + "/releases/" + str(MID)).json()
    assert result["tracks"][0]["recording"]["id"] == str(PID)


@pytest.mark.parametrize("term,title", [("yuzuk", "Yüzük"), ("ŞİİR", "siir"),
                                        ("cöl", "Çöl"), ("Ç", "C")])
def test_safe_search(term, title):
    import re
    from backend.queries import match_text

    pattern = match_text("movies", term)["$or"][0]["title"]["$regex"]
    assert re.search(pattern, title, re.I)
    special = match_text("movies", ".*")["$or"][0]["title"]["$regex"]
    assert not re.search(special, title)


@pytest.mark.parametrize("params", [{}, {"q": " "}, {"q": "X" * 81}, {"q": "a", "kind": "etl_logs"}])
def test_invalid_search(params):
    with client_for(fake_db()) as client:
        assert client.get(BASE + "/search", params=params).status_code == 422


@pytest.mark.parametrize("params", [
    {"min_year": 2025, "max_year": 2020}, {"order": "unsafe"}, {"sort": "$where"},
    {"min_rating": "nan"}, {"year": -1}, {"country": "123"}, {"q": "bad\x00"},
])
def test_filter_validation(params):
    with client_for(fake_db()) as client:
        assert client.get(BASE + "/movies", params=params).status_code == 422


def test_filter_construction():
    db = fake_db()
    db["movies"].aggregate.return_value = [{"items": [], "counts": []}]
    with client_for(db) as client:
        result = client.get(BASE + "/movies", params=dict(
            min_year=2001, max_year=2010, min_rating=0, sort="imdb_rating",
            order="desc", language="TR", country="tr", genre="A.*"))
    assert result.status_code == 200
    pipeline = db["movies"].aggregate.call_args.args[0]
    where = pipeline[0]["$match"]
    assert where["production_countries"] == "TR" and where["original_language"] == "tr"
    assert where["ratings.imdb_rating"] == {"$gte": 0}
    assert where["genres"]["$regex"] == r"^A\.\*$"
    assert where["release_year"] == {"$gte": 2001, "$lte": 2010}
    assert any(s.get("$sort", {}).get("ratings.imdb_rating") == -1 for s in pipeline)


def test_rating_coverage():
    db = fake_db()
    db["movies"].aggregate.return_value = [{"total": 3, "imdb_n": 1, "imdb": 0.0, "tmdb_n": 0}]
    with client_for(db) as client:
        output = client.get(BASE + "/analytics/ratings").json()
    assert output["imdb"] == {"rated": 1, "missing": 2, "average": 0.0}
    assert output["tmdb"] == {"rated": 0, "missing": 3, "average": None}


def test_genre_distribution_limit():
    db = fake_db()
    db["movies"].aggregate.return_value = [
        {"total": [{"n": 4}], "known": [{"n": 3}],
         "groups": [{"_id": "Drama", "movies": 3}, {"_id": "Comedy", "movies": 2}]}]
    with client_for(db) as client:
        data = client.get(BASE + "/analytics/genres", params={"limit": 1}).json()
    assert data["groups"] == [{"value": "Drama", "movies": 3}]
    assert data["missing"] == 1 and data["truncated"]


@pytest.mark.parametrize("page,total,more,previous", [
    (1, 0, False, False), (1, 3, True, False), (2, 3, False, True), (3, 3, False, True),
])
def test_faceted_pages(page, total, more, previous):
    db = fake_db()
    db["movies"].aggregate.return_value = [
        {"items": [], "counts": [{"n": total}] if total else []}]
    with client_for(db) as client:
        body = client.get(BASE + "/movies", params={"page_size": 2, "page": page}).json()
    assert body["has_next"] is more and body["has_previous"] is previous
    assert body["pages"] == (total + 1) // 2 and body["total"] == total
    pipeline = db["movies"].aggregate.call_args.args[0]
    assert pipeline[-2]["$sort"]["_id"] == 1
    assert pipeline[-1]["$facet"]["items"][0]["$skip"] == (page - 1) * 2


@pytest.mark.parametrize("path", ["movies", "actors", "books", "artists", "soundtracks"])
def test_invalid_pagination_hides_input(path):
    with client_for(fake_db()) as client:
        response = client.get(BASE + "/" + path, params={"page": "private", "page_size": 101})
        assert response.status_code == 422
        assert response.json()["fields"] == ["page", "page_size"]
        assert "private" not in response.text


def test_database_outage_is_safe():
    from pymongo.errors import ServerSelectionTimeoutError

    db = fake_db()
    db.command.side_effect = ServerSelectionTimeoutError("private")
    db["movies"].aggregate.side_effect = ServerSelectionTimeoutError("private")
    with client_for(db) as client:
        for path in ("/ready", BASE + "/movies"):
            r = client.get(path)
            assert r.status_code == 503 and "private" not in r.text
            assert r.json()["code"] == "database_unavailable"
        assert client.get("/health").status_code == 200


@pytest.mark.parametrize("broken", [{"title": "private"}, {"_id": MID, "internal": "private"}])
def test_response_validation_failure_is_safe(broken):
    db = fake_db()
    db["movies"].find_one.return_value = broken
    with client_for(db) as client:
        r = client.get(BASE + "/movies/1")
        assert r.status_code == 500 and "private" not in r.text


def test_read_only_methods_and_unknown_path():
    with client_for(fake_db()) as client:
        assert client.post(BASE + "/movies").status_code == 405
        assert client.delete(BASE + "/movies/1").status_code == 405
        assert client.get("/missing").json()["code"] == "not_found"


def test_api_routes_have_postman_coverage():
    import json
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    collection = json.loads((root / "backend" / "CineNexus.postman_collection.json")
                            .read_text(encoding="utf8"))
    requests = {"/" + "/".join(item["request"]["url"]["path"])
                for folder in collection["item"] for item in folder["item"]
                if item["request"]["method"] == "GET"}
    paths = create_app().openapi()["paths"]
    for path, methods in paths.items():
        assert set(methods) == {"get"}
        assert "503" in methods["get"]["responses"]
        pattern = re.sub(r"\{[^}]+\}", "[^/]+", path)
        assert any(re.fullmatch(pattern, route) for route in requests), path


def test_preview_is_bounded_and_resolves_one_batch():
    db = fake_db()
    db["people"].find_one.return_value = dict(_id=PID, name="First", tmdb_id=42)
    db["movies"].find.return_value = [MOVIE]
    preview(db, "movie_credits", [dict(movie_id=MID, role="cast")] * 101)
    with client_for(db) as client:
        body = client.get(BASE + "/people/42").json()
    assert len(body["credits"]) == 100 and body["truncated"]
    assert db["movies"].find.call_count == 1


def test_missing_credit_target_returns_safe_error():
    db = fake_db()
    db["movies"].find_one.return_value = MOVIE
    preview(db, "movie_credits", [dict(person_id=PID, role="cast")])
    db["people"].find.return_value = []
    with client_for(db) as client:
        reply = client.get(BASE + "/movies/1")
    assert reply.status_code == 500
    assert str(PID) not in reply.text and "secret" not in reply.text
