"""Offline preflight tests using outputs from the actual transformation stages."""

from copy import deepcopy
import json

import pandas as pd
import pytest

from etl.transform.book_matching import match_books
from etl.transform.merging import merge_movies
from etl.transform.provider_matching import match_providers
from etl.transform.relationships import build_relationships
from etl.transform.soundtrack_matching import match_soundtracks
from etl.transform.validation import validate
from etl.transform.validation_runner import run


def movie(i=1):
    iid = f"tt{i:07d}"
    return merge_movies([dict(id=i, title="Example", imdb_id=iid, release_date="2000-01-01")],
                        [dict(tconst=iid, primaryTitle="Example", startYear=2000)])["movies"][0]


@pytest.fixture(scope="module")
def sample():
    row = movie()
    wd = {"Q1": dict(claims=dict(P31=["Q11424"], P4947=["1"], P144=["Q2"], P406=["Q3"])),
          "Q2": dict(label="Book", claims=dict(P31=["Q8261"])), "Q3": dict(label="Music")}
    crew = [dict(id=2, name="Example", department="Directing", job="Director")]
    people = build_relationships([dict(id=1, credits=dict(crew=crew, cast=[dict(id=3, name="A")]))])
    offer = dict(provider_id=5, provider_name="Service", logo_path="/logo.jpg")
    platforms = match_providers([dict(row, fetched_at="2026-01-01T00:00:00Z",
                                      watch_providers=dict(id=1, results=dict(TR=dict(buy=[offer]))))])
    return dict(movies=[row], people=people, books=match_books([row], wd),
                music=match_soundtracks(people, wd), platforms=platforms)


def test_integrated(sample):
    before = deepcopy(sample)
    result = validate(**sample)
    assert result["report"]["ready"], result["findings"]
    assert result["report"]["checked"] == len(result["clean"])
    assert sample == before


@pytest.mark.parametrize("key,value", [
    ("movie_id", "x"), ("tmdb_id", True), ("imdb_id", "tt1"), ("title", " "),
    ("title", 1), ("adult", 1), ("runtime_minutes", 0), ("runtime_minutes", 2.5),
    ("budget", -1), ("revenue", 2**63), ("imdb_vote_count", False),
    ("tmdb_vote_count", -1), ("tmdb_rating", float("inf")), ("imdb_rating", float("nan")),
    ("imdb_rating", 10.1), ("release_year", 2001), ("release_date", "2001-02-29"),
    ("release_date", "20000101"), ("match", None), ("sources", []),
    ("match", dict(status="candidate_match")), ("imdb_id", []),
])
def test_fields(sample, key, value):
    row = dict(sample["movies"][0], **{key: value})
    result = validate(row)
    assert result["report"]["state"] == "blocked"
    assert result["rejected"] == [("movies", 0)]


@pytest.mark.parametrize("graph,section,key,value", [
    ("people", "relationships", "tmdb_person_id", 999),
    ("people", "relationships", "role", "invalid"),
    ("people", "relationships", "tmdb_movie_id", 333),
    ("books", "adaptations", "work_id", "Q404"),
    ("books", "adaptations", "evidence", []),
    ("music", "soundtracks", "album", "Q404"),
    ("music", "soundtracks", "evidence", []),
    ("platforms", "offers", "observation_id", "missing"),
    ("platforms", "offers", "access_type", "other"),
    ("platforms", "offers", "provider_id", 555),
    ("platforms", "observations", "region", "???"),
    ("platforms", "observations", "status", "no_offers_found"),
])
def test_broken_graph(sample, graph, section, key, value):
    data = deepcopy(sample)
    data[graph][section][0][key] = value
    assert validate(**data)["report"]["state"] == "blocked"


def test_batches(sample):
    rows = sample["movies"] * 2
    assert len(validate(rows)["rejected"]) == 2
    assert validate(pd.DataFrame(rows[:1]))["report"]["state"] == "partial"
    assert validate([])["report"]["clean_pct"] is None
    assert validate([None])["report"]["rejected"] == 1
    assert validate(rows[:1], people={})["report"]["severity"]["critical"] == 1


def test_outliers():
    rows = [dict(movie(i), budget=i if i < 8 else 999) for i in range(1, 9)]
    assert not validate(rows[:7])["review"]
    result = validate(rows)
    assert result["review"] == [("movies", 7)]
    assert result["report"]["clean_pct"] == 87.5


def test_review(sample):
    graph = deepcopy(sample)
    graph["music"]["soundtracks"][0]["status"] = "candidate_match"
    assert validate(**graph)["report"]["state"] == "review"


def test_runner():
    class Archive:
        def get_movies_by_imdb_ids(self, ids):
            return dict(records=[dict(tconst=ids[0], primaryTitle="Private", titleType="movie")])

    result = run(limit=1, extractor=Archive())
    assert result["state"] == "partial" and "Private" not in json.dumps(result)
    assert run(limit=2, extractor=Archive())["state"] == "blocked"
    with pytest.raises(ValueError):
        run(limit=11)


def test_aliases(sample):
    row = deepcopy(sample["movies"][0])
    left = row["sources"]["tmdb"]
    left["tmdb_id"] = left.pop("id")
    assert validate(row)["report"]["clean"] == 1
    left["id"] = 2
    assert validate(row)["report"]["codes"]["source_mismatch"] == 1


def test_claim_without_evidence(sample):
    row = deepcopy(sample["movies"][0])
    row["match"]["evidence"] = {}
    assert "unproven_match" in validate(row)["report"]["codes"]


def test_historical_observations(sample):
    data = deepcopy(sample)
    obs = data["platforms"]["observations"][0]
    old = dict(obs, observation_id="previous", status="no_offers_found", current=False)
    data["platforms"]["observations"].append(old)
    assert validate(**data)["report"]["ready"]
    old["current"] = True
    assert "duplicate_current_region" in validate(**data)["report"]["codes"]


def test_release_integrity(sample):
    graph = deepcopy(sample)
    music = graph["music"]
    music["recordings"]["song"] = {}
    music["releases"]["press"] = dict(album="Q3")
    edge = dict(album="Q3", release="press", recording="song", evidence=["mb_tracklist"],
                disc=1, sequence=1, status="verified_recording_match")
    music["membership"].append(edge)
    assert validate(**graph)["report"]["ready"]
    music["releases"]["press"]["album"] = "different"
    assert "release_album_mismatch" in validate(**graph)["report"]["codes"]
