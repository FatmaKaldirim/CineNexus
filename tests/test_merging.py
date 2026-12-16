from copy import deepcopy

import pytest

from etl.transform.merging import merge_movies

A = dict(id=7, imdb_id="tt0000001", title="A", vote_average=5, vote_count=2,
         release_date="2021", runtime=100, genres=[dict(name="Drama")])
B = dict(tconst=A["imdb_id"], primaryTitle="B", averageRating=8, numVotes=10,
         startYear=2022, runtimeMinutes=98, genres="Action")


def test_roles():
    before = deepcopy((A, B))
    result = merge_movies(A, B)
    film = result["movies"][0]
    assert film["title"] == "A" and film["runtime"] == 100
    assert film["imdb_rating"] == 8 and film["tmdb_rating"] == 5
    assert film["imdb_vote_count"] == 10 and film["tmdb_vote_count"] == 2
    assert film["adult"] is None
    assert set(film["conflicts"]) == {"title", "release_year", "runtime_minutes", "genres"}
    assert film["movie_id"] == merge_movies(A, B)["movies"][0]["movie_id"]
    assert (A, B) == before


def test_missing():
    film = merge_movies(A, [])["movies"][0]
    assert film["imdb_rating"] is None and film["tmdb_rating"] == 5
    assert not merge_movies([], B)["movies"]
    assert merge_movies([], B, include_imdb=True)["movies"][0]["title"] == "B"


@pytest.mark.parametrize("key,value,target", [
    ("vote_average", 11, "tmdb_rating"), ("vote_count", -1, "tmdb_vote_count"),
    ("runtime", -1, "runtime_minutes"), ("release_date", "2022-13", "release_date"),
])
def test_invalid(key, value, target):
    movie = merge_movies(A | {key: value}, [])["movies"][0]
    assert movie[target] is None and movie["sources"]["tmdb"][key] == value


def test_duplicates():
    assert len(merge_movies([A, A], B)["review"]) == 2
    movies = merge_movies([A, A | {"id": 9}], B)["movies"]
    assert len(movies) == 2 and all(m["imdb_rating"] is None for m in movies)


def test_no_candidate_merge():
    film = merge_movies(dict(id=5, title="B"), B)["movies"][0]
    assert film["match"]["status"] == "candidate_match" and film["imdb_rating"] is None
