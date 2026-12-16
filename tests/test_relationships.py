"""Synthetic graph, identity, reference and replay contracts."""

from copy import deepcopy

import pytest

from etl.transform.relationships import build_relationships, query
from etl.transform.relationships_runner import run

ACTOR = dict(id=1, name="Ada", character="A", order=1, credit_id="credit1")
DIRECTOR = dict(id=1, name="Ada", job="Director", department="Directing")


def film(mid=10, cast=(), crew=(), year=2020):
    return dict(id=mid, release_date=str(year), credits=dict(cast=list(cast), crew=list(crew)))


def test_profiles_and_roles():
    raw = film(cast=[ACTOR, ACTOR | dict(id=3, order=0, credit_id="c2")],
               crew=[DIRECTOR, DIRECTOR | dict(id=2), DIRECTOR | dict(job="Writer")])
    before = deepcopy(raw)
    graph = build_relationships(raw)
    assert len(graph["people"]) == 3 and graph["report"]["multi_role"] == 1
    assert len(query(graph, movie_id=10, role="director")) == 2
    assert [e["cast_order"] for e in query(graph, role="cast")] == [0, 1]
    assert len(query(graph, person_id=1)) == 3
    assert raw == before
    assert graph["relationships"] == build_relationships(raw)["relationships"]


def test_derived():
    cast = [ACTOR | dict(character=c, credit_id=None) for c in "ABB"]
    graph = build_relationships(film(cast=cast))
    assert len(graph["relationships"]) == 2
    assert graph["report"]["duplicates"] == 1
    assert graph["report"]["missing_credit_id"] == 3


@pytest.mark.parametrize("job", ["Assistant Director", "Director of Photography",
                                 "Writer", "Producer", "Original Music Composer"])
def test_crew(job):
    graph = build_relationships(film(crew=[DIRECTOR | dict(job=job)]))
    assert not query(graph, role="director")
    assert query(graph, job=job)[0]["role"] == "crew"


def test_wrong_department():
    graph = build_relationships(film(crew=[DIRECTOR | dict(department="Art")]))
    assert not query(graph, role="director")


@pytest.mark.parametrize("change", [
    dict(id=True), dict(id=None), dict(id=-1), dict(id="1"), dict(credit_id="bad key"),
    dict(movie_id=12), dict(order=-1), dict(character=[]),
])
def test_invalid(change):
    graph = build_relationships(film(cast=[ACTOR | change]))
    assert graph["report"]["invalid"] == 1
    assert not graph["relationships"]


@pytest.mark.parametrize("row", [film(), {}, dict(id=1), dict(id=1, credits=dict(id=2))])
def test_empty(row):
    graph = build_relationships(row)
    assert not graph["relationships"] and not graph["people"]


def test_invalid_job():
    assert build_relationships(film(crew=[dict(id=1)]))["report"]["invalid"] == 1


def test_conflict():
    graph = build_relationships(film(cast=[ACTOR, ACTOR | dict(character="B")]))
    assert graph["report"]["conflicting"] == 2 and not graph["relationships"]


def test_profile_priority():
    profile = dict(id=1, name="Known", external_ids=dict(imdb_id="nm0000001"))
    graph = build_relationships(film(cast=[ACTOR]), details=[profile])
    assert graph["people"][1]["name"] == "Known"
    assert graph["people"][1]["imdb_id"] == "nm0000001"
    assert graph["report"]["conflicting_people"] == 1


def test_filmography():
    movies = [film(10, crew=[DIRECTOR]), film(11, crew=[DIRECTOR], year=2021)]
    graph = build_relationships(movies, filmographies={
        1: dict(id=1, cast=[], crew=[dict(id=10, job="Director"), dict(id=12, job="Director")])
    })
    assert [x["tmdb_movie_id"] for x in query(graph, person_id=1)] == [11, 10]
    assert len(query(graph, year=2021)) == 1
    assert len(graph["external"]) == len(graph["differences"]) == 1
    assert 12 not in graph["films"] and len(graph["people"]) == 1


def test_chunks():
    rows = (film(i, crew=[DIRECTOR]) for i in range(1, 1001))
    graph = build_relationships(rows, chunk_size=30)
    assert graph["report"]["director"] == 1000 and len(graph["people"]) == 1


def test_duplicate_movie():
    graph = build_relationships([film(), film()])
    assert graph["report"]["duplicate_movie"] == 1


def test_local_runner():
    graph = run(rows=[film(cast=[ACTOR])])
    assert graph["report"]["attempts"] == 0 and graph["report"]["cast"] == 1


def test_references():
    graph = build_relationships(film(cast=[dict(id=2)]))
    assert graph["people"][2]["status"] == "reference_only"
    assert graph["people"][2]["name"] is None

def test_runner_limit():
    graph = run(rows=[film(1), film(2)], limit=1)
    assert len(graph["films"]) == 1


def test_reject_mismatched_film():
    graph = build_relationships(film(cast=[ACTOR]) | {"tmdb_id": 3})
    assert graph["report"]["missing_movie"] == 1 and not graph["relationships"]
