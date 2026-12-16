"""No title or invalid identifier may silently produce a verified movie."""

import pytest

from etl.transform.matching import match_movies
from etl.transform.matching_runner import run

KEY = "tt0000001"
RIGHT = {"tconst": KEY, "primaryTitle": "Dune", "startYear": 2021}


@pytest.mark.parametrize("row,status", [
    (dict(imdb_id=KEY), "exact_match"),
    (dict(external_ids=dict(id=1, imdb_id=KEY)), "verified_external_id_match"),
    ({}, "missing_identifier"),
    (dict(imdb_id="nm0000001"), "invalid_identifier"),
    (dict(imdb_id="tt12"), "invalid_identifier"),
    (dict(imdb_id="tt0000002"), "unmatched_tmdb"),
    (dict(imdb_id=KEY, external_ids=dict(imdb_id="tt0000002")), "conflicting_match"),
    (dict(title="Dune", release_date="2021-10"), "candidate_match"),
    (dict(title="Dune", release_date="1984-10"), "missing_identifier"),
    (dict(external_ids=dict(id=3, imdb_id=KEY)), "conflicting_match"),
])
def test_status(row, status):
    result = match_movies({"id": 1, **row}, RIGHT)
    assert result["decisions"][0]["status"] == status
    assert result["report"]["matched"] == int(status in ("exact_match", "verified_external_id_match"))


def test_find():
    found = {KEY: {"movie_results": [{"id": 1}]}}
    assert match_movies({"id": 1}, RIGHT, find_results=found)["report"]["matched"] == 1
    found[KEY]["movie_results"].append({"id": 2})
    assert match_movies({"id": 1}, RIGHT, find_results=found)["report"]["matched"] == 0


def test_remakes():
    other = RIGHT | dict(tconst="tt0000002", startYear=1984)
    result = match_movies(dict(id=1, title="Dune"), [RIGHT, other])
    assert result["decisions"][0]["status"] == "ambiguous_match"
    assert len(result["unused"]) == 2
    exact = match_movies(dict(id=1, title="Dune", imdb_id=KEY), [other, RIGHT])
    assert exact["decisions"][0]["imdb_position"] == 1


@pytest.mark.parametrize("n,m", [(1, 2), (2, 2), (2, 1)])
def test_cardinality(n, m):
    result = match_movies([dict(id=i+1, imdb_id=KEY) for i in range(n)], [RIGHT]*m)
    assert len(result["decisions"]) == n and result["report"]["matched"] == 0
    assert len(result["unused"]) == m


def test_batch():
    class Local:
        calls = 0

        def get_movies_by_imdb_ids(self, ids):
            self.calls += 1
            return dict(records=[dict(tconst=k) for k in ids])
    db = Local()
    out = run([dict(id=i, imdb_id=f"tt{i:07}") for i in range(1, 501)], extractor=db)
    assert db.calls == 1 and out["report"]["matched"] == 500


def test_empty():
    assert match_movies([], [])["report"]["match_pct"] is None
    assert match_movies([], RIGHT)["unused"][0]["status"] == "unmatched_imdb"
