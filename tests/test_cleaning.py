"""Synthetic missingness, isolation and bounded processing tests."""

import gzip
import json

import numpy as np
import pandas as pd
import pytest

from etl.config import Config
from etl.transform.cleaning import RULES, clean
from etl.transform.cleaning_runner import run


@pytest.mark.parametrize("value", [None, np.nan, pd.NA, pd.NaT, "", "   ", r"\N"])
def test_required(value):
    frame = pd.DataFrame({"tconst": [value], "numVotes": [0]})
    result = clean(frame, "imdb", "ratings")
    assert len(result.review) == 1
    assert result.report["fields"]["tconst"]["before"] == 1
    assert result.report["fields"]["numVotes"]["before"] == 0


@pytest.mark.parametrize("source,category,record", [
    ("imdb", "ratings", {"tconst": "tt0000001"}),
    ("tmdb", "movie", {"tmdb_id": 1, "title": "Unknown", "budget": 0, "genres": []}),
    ("open_library", "edition", {"key": "/books/OL1M", "title": "null"}),
    ("google_books", "volume", {"id": "A", "volumeInfo": {"title": "N/A", "pageCount": 0}}),
    ("wikidata", "item", {"source_id": "Q1", "data": {"claims": {}}}),
    ("musicbrainz", "recording", {"id": "a", "title": "Song", "artist-credit": []}),
    ("spotify", "track", {"id": "b", "name": "Song", "popularity": 0}),
])
def test_optional(source, category, record):
    frame = pd.DataFrame([record])
    result = clean(frame, source, category)
    assert len(result.accepted) == 1
    pd.testing.assert_frame_equal(result.frame, frame)
    json.dumps(result.report, allow_nan=False)


def test_nullable():
    frame = pd.DataFrame({"tconst": ["tt0000001", "tt0000001"], "titleType": ["movie"]*2,
                          "primaryTitle": ["Unknown"]*2, "genres": [r"\N", " "],
                          "isAdult": pd.array([False, None], dtype="boolean"),
                          "runtimeMinutes": pd.array([0, None], dtype="Int64")})
    before = frame.copy()
    first = clean(frame, "imdb", "basics")
    second = clean(first.frame, "imdb", "basics")
    assert first.frame.genres.isna().all()
    assert first.frame.dtypes.equals(frame.dtypes)
    assert first.frame.tconst.tolist() == ["tt0000001"]*2
    assert first.report["fields"]["endYear"]["states"]["not_applicable"] == 2
    assert first.report["fields"]["genres"]["standardized"] == 2
    assert second.report["fields"]["genres"]["standardized"] == 0
    pd.testing.assert_frame_equal(first.frame, second.frame)
    pd.testing.assert_frame_equal(frame, before)


def test_nested():
    raw = {"title": "  ", "pageCount": 0}
    frame = pd.DataFrame([{"id": "A", "volumeInfo": raw}, {"id": "B"}])
    result = clean(frame, "google_books", "volume")
    assert raw["title"] == "  "
    assert result.frame.iloc[0].volumeInfo["title"] is pd.NA
    assert result.report["fields"]["volumeInfo.pageCount"]["states"]["ambiguous_zero"] == 1
    assert len(result.review) == 2


@pytest.mark.parametrize("n", [0, 3])
def test_absent(n):
    result = clean(pd.DataFrame(index=range(n)), "tmdb", "person")
    assert len(result.review) == n
    assert result.report["fields"]["id"]["before_pct"] == (100 if n else None)


def test_evidence_and_platforms():
    rows = pd.DataFrame([dict(movie_id=1, country=None, flatrate=[]),
                         dict(movie_id=2, country="DE", flatrate=None)])
    result = clean(rows, "tmdb", "regions",
                   evidence={(0, "flatrate"): "confirmed_empty", (1, "flatrate"): "api_failure"})
    assert result.report["fields"]["flatrate"]["states"] == {"confirmed_empty": 1, "api_failure": 1}
    assert len(result.review) == 1 and len(result.accepted) == 1
    assert result.frame.iloc[0].flatrate == []


def test_private_and_dry():
    frame = pd.DataFrame({"name": ["  ", "confidential"], "id": ["x", "y"],
                          "access_token": ["private"]*2}, index=[2, 2])
    result = clean(frame, "spotify", "artist", dry_run=True)
    pd.testing.assert_frame_equal(result.frame, frame)
    assert result.report["fields"]["name"]["proposed"] == 1
    assert result.report["fields"]["name"]["standardized"] == 0
    assert len(result.review) + len(result.accepted) == 2
    for term in ("confidential", "private", "access_token"):
        assert term not in json.dumps(result.report)


def test_chunked(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "RAW_DATA_DIR", tmp_path)
    root = tmp_path / "imdb"
    root.mkdir()
    path = root / "title.ratings.tsv.gz"
    raw = gzip.compress(b"tconst\taverageRating\tnumVotes\ntt0000012\t5\t0\n" +
                        b"\\N\t\\N\t12\n"*20000)
    path.write_bytes(raw)
    report = run("imdb", "ratings", limit=101, size=17)["reports"][0]
    assert report["rows_before"] == report["rows_after"] == 101
    assert report["review"] == 100 and report["retained"] == 1
    assert path.read_bytes() == raw


@pytest.mark.parametrize("source", RULES)
def test_offline(tmp_path, monkeypatch, source):
    monkeypatch.setattr(Config, "RAW_DATA_DIR", tmp_path)
    assert run(source)["status"] == "unavailable"


def test_zeros_and_invalid():
    frame = pd.DataFrame([dict(id=1, title="Film", vote_count=0, vote_average=0,
                               budget=0, revenue=-1, runtime="N/A")])
    result = clean(frame, "tmdb", "movie")
    stats = result.report["fields"]
    assert stats["vote_average"]["states"]["no_votes"] == 1
    assert stats["revenue"]["states"]["invalid"] == 1
    assert result.frame.iloc[0].budget == 0 and result.frame.runtime.isna().all()



def test_measured_nulls():
    frame = pd.DataFrame({"tconst": ["tt0000001", "tt0000002"], "averageRating": ["N/A", None]})
    field = clean(frame, "imdb", "ratings").report["fields"]["averageRating"]
    assert field["before"] == field["after"] == 2
    assert (field["nulls_before"], field["nulls_after"]) == (1, 2)


@pytest.mark.parametrize("reason", ["restricted", "not_provided", "api_failure", "unknown"])
def test_spotify_missing_reasons(reason):
    frame = pd.DataFrame([{"id": "a", "name": "Track", "preview_url": None}])
    result = clean(frame, "spotify", "track", evidence={(0, "preview_url"): reason})
    assert result.report["fields"]["preview_url"]["states"] == {reason: 1}
    assert result.report["retained"] == 1
