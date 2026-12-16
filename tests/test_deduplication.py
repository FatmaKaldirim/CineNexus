"""Offline source identity and accounting contracts."""

import pandas as pd
import pytest

from etl.transform.deduplication import deduplicate, plan


@pytest.mark.parametrize("source,kind,row,change", [
    ("tmdb", "movie", dict(id=1, title="Dune"), dict(id=2)),
    ("tmdb", "cast", dict(movie_id=1, id=2, character="A"), dict(character="B")),
    ("tmdb", "crew", dict(movie_id=1, id=2, department="Art", job="A"), dict(job="B")),
    ("tmdb", "crew", dict(credit_id="a"), dict(credit_id="b")),
    *[("tmdb", "providers", dict(movie_id=1, country="TR", provider_id=1, option="buy"), change)
      for change in (dict(country="US"), dict(option="rent"), dict(observed_at="2026"))],
    ("open_library", "edition", dict(key="OL1M", title="A"), dict(key="OL2M")),
    ("google_books", "volume", dict(id="a"), dict(id="A")),
    ("spotify", "track", dict(id="a", name="Song"), dict(id="b")),
    ("musicbrainz", "release", dict(id="a", title="CD"), dict(id="b")),
    ("musicbrainz", "tracks", dict(id="a", position=1), dict(position=2)),
    ("wikidata", "item", dict(source_id="Q1"), dict(source_id="Q2")),
    ("imdb", "basics", dict(tconst="tt001"), dict(tconst="tt01")),
])
def test_keys(source, kind, row, change):
    frame = pd.DataFrame([row, row, row | change], dtype=object)
    before = frame.copy()
    out, review, report = deduplicate(frame, source, kind)
    assert out.index.tolist() == [0, 2] and review.empty
    assert report["removed"] == report["identical"] == 1
    pd.testing.assert_frame_equal(frame, before)
    pd.testing.assert_frame_equal(out, deduplicate(out, source, kind)[0])


def test_late_conflict():
    rows = [dict(tconst="tt001", numVotes=v) for v in [1, 1, 2]]
    result = plan((pd.DataFrame([r]) for r in rows), "imdb", "ratings")
    assert result.review == [0, 1, 2] and not result.removed
    assert result.report["conflicting_groups"] == 1


def test_chunk_pages_and_nested():
    rows = [dict(id=1, page=i, genres=[{"id": 2}, {"id": 2}]) for i in range(3)]
    result = plan((pd.DataFrame([r]) for r in rows), "tmdb", "movie")
    assert result.removed == [1, 2] and result.report["nested_repeats"] == 3
    assert result.report["identical"] == 0
    dry = plan([pd.DataFrame(rows)], "tmdb", "movie", dry_run=True)
    assert dry.report["proposed"] == 2 and not dry.removed


@pytest.mark.parametrize("rows", [[], [{}, {}], [{"id": None}, {"id": ""}], [{"title": "A"}]])
def test_missing(rows):
    result = plan([pd.DataFrame(rows)], "tmdb", "movie")
    assert len(result.review) == result.report["missing_id"] == len(rows)


def test_isbn():
    rows = [dict(key="a", isbn_10=["0306406152"]), dict(key="b", isbn_13=["9780306406157"])]
    assert plan([pd.DataFrame(rows)], "open_library", "edition").review == [0, 1]


def test_isrc():
    rows = [dict(id=i, isrc="USABC1234567") for i in ("a", "b")]
    assert plan([pd.DataFrame(rows)], "spotify", "track").review == [0, 1]


def test_bounds():
    with pytest.raises(ValueError):
        plan([pd.DataFrame(index=range(10001))], "imdb", "ratings")
