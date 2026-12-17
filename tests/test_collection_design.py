"""Check the 5.2 logical design against synthetic, in-memory ETL results."""

from pathlib import Path

import pytest

from etl.transform import book_matching, provider_matching, relationships, soundtrack_matching
from etl.transform.merging import merge_movies
from etl.transform.validation import validate


@pytest.fixture(scope="module")
def results() -> dict:
    """Exercise independent sets of entities without storing API or database data."""
    actor = dict(id=9, name="Test")
    director = dict(actor, department="Directing", job="Director")
    raw = [dict(id=i, title=f"Film {i}", credits=dict(cast=[actor], crew=[director]))
           for i in (1, 2)]
    catalogue = merge_movies(raw, [])
    movies = catalogue["movies"]
    people = relationships.build_relationships(raw)
    group, recording, first, second = [
        f"00000000-0000-0000-0000-{number:012d}" for number in range(1, 5)
    ]
    entities = {
        "Q1": dict(claims=dict(P31=["Q11424"], P4947=["1"], P144=["Q3"], P406=["Q6"])),
        "Q2": dict(claims=dict(P31=["Q11424"], P4947=["2"], P144=["Q3"])),
        "Q3": dict(label="Book", claims=dict(P31=["Q8261"], P50=["Q4", "Q5"], P648=["OL3W"])),
        "Q4": dict(label="Writer A"),
        "Q5": dict(label="Writer B"),
        "Q6": dict(claims=dict(P436=[group])),
    }
    work = dict(key="/works/OL3W", title="Book")
    editions = [dict(key=f"/books/OL{i}M", works=[dict(key=work["key"])]) for i in (1, 2)]
    books = book_matching.match_books(movies, entities, ol_works=[work], editions=editions)
    track = dict(position=1, recording=dict(id=recording, title="Song"))
    releases = [{"id": rid, "release-group": {"id": group},
                 "media": [dict(position=1, tracks=[track])]} for rid in (first, second)]
    music = soundtrack_matching.match_soundtracks(people, entities, releases=releases)
    provider = dict(provider_id=7, provider_name="Platform", logo_path="/logo.jpg")
    offers = dict(flatrate=[provider], rent=[provider])
    observations = [
        dict(movies[0], fetched_at=f"2026-01-0{i}T00:00:00Z",
             watch_providers=dict(id=1, results=dict(TR=options)))
        for i, options in enumerate((offers, dict(flatrate=[], rent=[])), start=1)
    ]
    platforms = provider_matching.match_providers(observations)
    return {"4.5": catalogue, "4.6": people, "4.7": books, "4.8": music,
            "4.9": platforms, "4.10": validate(movies)}


def test_documented_sources_and_references(results):
    """Every planned collection has a real input and every named target exists."""
    path = Path(__file__).resolve().parents[1] / "docs" / "mongodb_collections.md"
    table = path.read_text(encoding="utf-8").split("|---|---|---|---|", 1)[1].split("\n\n", 1)[0]
    names, targets, sources = set(), set(), set()
    for line in table.strip().splitlines():
        name, origin, meaning, references = (part.strip() for part in line.strip("|").split("|"))
        assert name not in names and name.isidentifier() and meaning
        names.add(name)
        stage, keys = origin.split(" ", 1)
        for key in keys.split(", "):
            assert key in results[stage]
            sources.add((stage, key))
        if references != "—":
            targets.update(references.split(", "))
    assert targets <= names
    assert len(names) == 18
    assert {("4.7", "authorships"), ("4.8", "usage"), ("4.9", "observations")} <= sources


def test_filmography_preserves_each_credit(results):
    graph = results["4.6"]
    rows = relationships.query(graph, person_id=9)
    assert len(graph["people"]) == 1
    assert len(rows) == 4
    assert {r["role"] for r in rows} == {"cast", "director"}
    assert len({r["movie_id"] for r in rows}) == 2


def test_adaptation_is_independent_of_edition_and_author_count(results):
    graph = results["4.7"]
    assert len(graph["works"]) == 1
    assert len(graph["authorships"]) == len(graph["editions"]) == 2
    for author in ("Q4", "Q5"):
        rows = book_matching.query(graph, author=author)
        assert len(rows) == 2
        assert {row["tmdb_id"] for row in rows} == {1, 2}


def test_two_track_placements_do_not_prove_film_usage(results):
    graph = results["4.8"]
    assert len(graph["albums"]) == len(graph["recordings"]) == 1
    assert len(graph["membership"]) == len(graph["releases"]) == 2
    assert graph["soundtracks"] and not graph["usage"]


def test_empty_observation_replaces_previous_offers(results):
    graph = results["4.9"]
    assert not provider_matching.query(graph, movie=1)
    current = provider_matching.query(graph, movie=1, observations=True)
    assert [row["status"] for row in current] == ["no_offers_found"]
    previous = provider_matching.query(graph, movie=1, period="history")
    assert {row["access_type"] for row in previous} == {"flatrate", "rent"}
    assert len({row["observation_id"] for row in previous}) == 1


def test_catalogue_alone_cannot_authorize_loading(results):
    report = results["4.10"]["report"]
    assert report["state"] == "partial"
    assert not report["ready"]


def test_missing_region_payload_preserves_last_verified_offer():
    provider = dict(provider_id=7, provider_name="Example")
    rows = [dict(tmdb_id=1, fetched_at=f"2026-01-0{i}T00:00:00Z",
                 watch_providers=dict(id=1, results=dict(TR=block)))
            for i, block in enumerate((dict(rent=[provider]), {}), start=1)]
    graph = provider_matching.match_providers(rows)
    assert len(provider_matching.query(graph, movie=1)) == 1
    history = provider_matching.query(graph, observations=True, period="all")
    assert {r["status"] for r in history} == {"available", "missing_provider_data"}
