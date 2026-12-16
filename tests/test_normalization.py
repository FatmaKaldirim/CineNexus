"""Deterministic normalization examples with no network access."""

import json
from decimal import Decimal

import pandas as pd
import pytest

from etl.transform.normalization import (
    Ambiguous, calendar, country, identity, language, normalize, number, reference,
)
from etl.transform.normalization_runner import summary


def movie(**fields):
    return normalize(pd.DataFrame([fields], dtype=object), "tmdb", "movie")


def test_text_and_raw():
    result = movie(title="  I\u0307zmir  \t Çığ\x01 ", overview=" A\n\nB! ")
    assert result.frame.title[0] == "İzmir Çığ"
    assert result.frame.overview[0] == "A\n\nB!"
    assert result.original.title[0].startswith("  ")
    assert result.frame.title_search[0] != result.frame.title[0]


@pytest.mark.parametrize("day,precision", [
    ("1965", "year"), ("2021-10", "month"), ("2024-02-29", "day"),
])
def test_calendar(day, precision):
    frame = movie(release_date=day).frame
    assert frame.release_date[0] == day and frame.release_date_precision[0] == precision
    assert frame.release_year[0] == int(day[:4])


@pytest.mark.parametrize("value", ["2021-02-29", "2024-13", "0000", "not a date"])
def test_invalid_date(value):
    assert movie(release_date=value).report["counts"]["invalid_date"] == 1


def test_date_convention():
    with pytest.raises(Ambiguous):
        calendar("02/03/2020")
    assert calendar("02/03/2020", "DMY") == "2020-03-02"


def test_utc():
    result = movie(updated_at="2020-01-01T01:00:00+03:00", fetched_at="2020-01-02")
    assert result.frame.updated_at[0] == pd.Timestamp("2019-12-31T22:00Z")
    assert result.report["counts"]["ambiguous"] == 1


def test_separators():
    assert number("1,000", "integer", "en") == 1000
    assert number("8,7", "score", "comma") == 8.7
    with pytest.raises(Ambiguous):
        number("1,000", "integer")


@pytest.mark.parametrize("field,value", [
    ("runtime", -1), ("budget", "-1"), ("vote_count", 1.5), ("vote_average", "10.001"),
    ("vote_count", True), ("popularity", "inf"), ("vote_count", 2**63),
])
def test_bad_numbers(field, value):
    result = movie(**{field: value})
    assert result.report["counts"]["invalid_number"] == 1
    assert result.report["counts"].get("success", 0) == 0


def test_imdb_nullable():
    data = pd.DataFrame(dict(tconst=["tt0000001", None], averageRating=["10", r"\N"],
                             numVotes=["0", None], isAdult=["0", "1"], startYear=["1990", None]))
    out = normalize(data, "imdb", "ratings").frame
    assert out.imdb_id[0] == "tt0000001" and out.imdb_rating[0] == 10
    assert pd.isna(out.imdb_rating[1])
    assert out.is_adult.tolist() == [False, True]
    assert [str(out[k].dtype) for k in ("imdb_rating", "imdb_vote_count", "is_adult",
                                        "start_year")] == ["Float64", "Int64", "boolean", "Int32"]


def test_money():
    raw = "9007199254740993.123456789"
    out = movie(budget=raw, revenue=0, currency="usd").frame
    assert out.budget[0] == Decimal(raw) and out.revenue_zero_unconfirmed[0]
    assert out.currency[0] == "USD"
    assert pd.isna(movie(budget=None).frame.budget[0])


def test_duration():
    out = normalize(pd.DataFrame([dict(length="1234")]), "musicbrainz", "tracks").frame
    assert out.duration_seconds[0] == Decimal("1.234")


@pytest.mark.parametrize("kind,raw,expected", [
    ("imdb", "tt0000001", "tt0000001"), ("work", "/works/OL1W", "OL1W"),
    ("edition", "/books/OL12M", "OL12M"), ("author", "/authors/OL12A", "OL12A"),
    ("isbn10", "0-306-40615-2", "0306406152"), ("isbn13", "9780306406157", "9780306406157"),
    ("isrc", "USABC1234567", "USABC1234567"), ("wikidata", "Q1", "Q1"),
    ("spotify", "Ab"*11, "Ab"*11), ("google_books", "Aa", "Aa"),
    ("musicbrainz", "469f0459-e626-4a23-8554-9ee61ca0fb9b", "469f0459-e626-4a23-8554-9ee61ca0fb9b"),
    ("tmdb", "157336", 157336),
])
def test_ids(kind, raw, expected):
    assert identity(raw, kind) == expected


@pytest.mark.parametrize("source,category,row", [
    ("spotify", "track", dict(isrc="bad")), ("tmdb", "movie", dict(id=False)),
    ("open_library", "edition", dict(isbn_10=["0306406151"])),
    ("google_books", "volume", dict(volumeInfo=dict(industryIdentifiers=[
        dict(type="ISBN_13", identifier="1")]))),
])
def test_bad_ids(source, category, row):
    assert normalize(pd.DataFrame([row]), source, category).report["counts"]["invalid_id"] == 1


def test_codes():
    assert language("/languages/eng") == "en"
    assert language("pt-br") == "pt-BR"
    assert country("tr") == "TR"
    assert movie(original_language="zzz", country="XX").report["counts"]["failed"] == 2


@pytest.mark.parametrize("url", ["http://open.spotify.com/track/a", "https://open.spotify.com.evil/a",
                                  "https://a@open.spotify.com/a", "https://open.spotify.com/a?token=x"])
def test_bad_url(url):
    with pytest.raises(ValueError):
        reference(url, "spotify")


def test_spotify_url():
    key = "Ab"*11
    url = "https://open.spotify.com/track/"+key
    rows = pd.DataFrame([dict(id=key, spotify_url=url), dict(id="b"*22, spotify_url=url)])
    out = normalize(rows, "spotify", "track").frame
    assert out.spotify_url[0] == url and pd.isna(out.spotify_url[1])


def test_nested_order_and_repeat():
    raw = [{"name": " Z ", "id": 2}, {"name": " A ", "id": 1}]
    df = pd.DataFrame([dict(cast=raw, genres=[], release_date="1965", budget="12.30"),
                       dict(genres=None)], dtype=object)
    out = normalize(df, "tmdb", "movie").frame
    assert [x["name"] for x in out.cast[0]] == ["Z", "A"]
    assert raw[0]["name"] == " Z " and out.genres[0] == [] and pd.isna(out.genres[1])
    pd.testing.assert_frame_equal(out, normalize(out, "tmdb", "movie").frame)


def test_chunks():
    frames = (pd.DataFrame({"runtime": ["1", None, "bad"]*100}) for _ in range(10))
    totals = summary("tmdb", "movie", frames, True)
    assert totals["rows_after"] == totals["rows_before"] == 3000
    assert totals["success"] == totals["failed"] == totals["counts"]["missing"] == 1000
    assert "bad" not in json.dumps(totals)


def test_empty_and_dry():
    assert normalize(pd.DataFrame(), "tmdb", "movie").frame.empty
    df = pd.DataFrame({"runtime": ["42"]})
    pd.testing.assert_frame_equal(normalize(df, "tmdb", "movie", dry_run=True).frame, df)

def test_precision_mismatch():
    data = pd.DataFrame([dict(release_date="2021-01-01", date_precision="year")])
    result = normalize(data, "spotify", "track")
    assert result.report["counts"]["ambiguous"] == 1


def test_google_repeat():
    raw = {"title": "  Dune ", "authors": [" A "], "publishedDate": "1965"}
    result = normalize(pd.DataFrame([dict(volumeInfo=raw)]), "google_books", "volume")
    pd.testing.assert_frame_equal(result.frame, normalize(result.frame, "google_books", "volume").frame)


def test_tmdb_image_and_video():
    result = movie(poster_path="/abc.jpg", backdrop_path="../abc.png",
                   videos={"results": [{"site": "YouTube", "key": "a"*11}]})
    assert result.frame.poster_path[0] == "/abc.jpg"
    assert pd.isna(result.frame.backdrop_path[0])
    assert result.frame.videos[0]["results"][0]["trailer_url"].endswith("a"*11)


def test_open_library_languages():
    raw = dict(languages=[{"key": "/languages/eng"}], authors=[{"key": "/authors/OL1A"}])
    result = normalize(pd.DataFrame([raw]), "open_library", "edition")
    assert result.frame.languages[0][0]["key"] == "en"
    assert result.frame.authors[0][0]["key"] == "OL1A"

def test_edition_date():
    data = pd.DataFrame([dict(publish_date="Oct 25, 2016", first_publish_date="1965")])
    out = normalize(data, "open_library", "edition").frame
    assert out.edition_date[0] == "2016-10-25"
    assert out.first_publish_date[0] == "1965"


def test_blank_role_keeps_filmography():
    data = pd.DataFrame([dict(cast=[dict(id=1, character=""), dict(id=2, character="A")])])
    out = normalize(data, "tmdb", "filmography").frame
    assert out.cast[0] == [dict(id=1, character=None), dict(id=2, character="A")]

def test_optional_field_missing_in_chunk():
    frames = [pd.DataFrame([{"title": "X"}]), pd.DataFrame([{"runtime": 10}])]
    report = summary("tmdb", "movie", frames, False)
    assert report["counts"]["missing"] == 2
    assert report["fields"]["runtime"]["outcomes"]["missing"] == 1


def test_duplicate_columns_rejected():
    with pytest.raises(ValueError):
        normalize(pd.DataFrame([[1, 2]], columns=["id", "id"]), "tmdb", "movie")
