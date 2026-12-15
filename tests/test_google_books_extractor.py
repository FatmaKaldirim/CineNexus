"""Bounded extraction against synthetic Google Books responses."""

import json

import pytest

from etl.extract.google_books_extractor import (
    GoogleBooksExtractor, date_precision, safe_link, select_cover_image,
)
from etl.utils.exceptions import DataValidationError
from etl.utils.file_utils import RawJSONStore

URL = "https://books.google.com/books?id=A"
ISBN = "9780143111580"


def volume(key="A", **info):
    return {
        "id": key, "etag": "v1",
        "volumeInfo": {"title": "İz", "authors": ["A", "B"], "publishedDate": "2016-10",
                       "industryIdentifiers": [{"type": "ISBN_13", "identifier": ISBN}],
                       "description": "<b>text</b>", "language": "tr", "categories": ["Art"],
                       "previewLink": URL, "canonicalVolumeLink": URL, "infoLink": URL,
                       "imageLinks": {"medium": URL}, **info},
        "saleInfo": {"country": "TR", "buyLink": URL, "saleability": "FOR_SALE",
                     "listPrice": {"amount": 10, "currencyCode": "TRY"}},
        "accessInfo": {"viewability": "PARTIAL", "publicDomain": False,
                       "epub": {"isAvailable": True, "acsTokenLink": "sensitive"},
                       "pdf": {"isAvailable": False}},
        "searchInfo": {"textSnippet": "fragment"},
    }


@pytest.mark.parametrize("value,expected", [
    ("2001", "year"), ("2001-04", "month"), ("2024-02-29", "day"),
    ("2023-02-29", "invalid"), ("2000-13", "invalid"), (None, "missing"),
    ("circa 2001", "unexpected"), (True, "unexpected"),
])
def test_precision(value, expected):
    assert date_precision(value) == expected


@pytest.mark.parametrize("bad", [
    "http://books.google.com/a", "javascript:alert(1)", "file:///a", "data:text/html,foo",
    "https://books.google.com.evil/", "https://a@books.google.com/", URL+"&key=abc",
    "https://[", None, "", "https://books.google.com/abc\n",
])
def test_cover_fallback(bad):
    assert not safe_link(bad)
    assert select_cover_image({"imageLinks": {"large": URL, "thumbnail": bad}}) == URL
    assert select_cover_image({}) is None


@pytest.mark.parametrize("profile", ["basic", "standard", "custom", "full"])
def test_profile(books, profile):
    client, adapter = books
    adapter.responses.append(volume())
    with GoogleBooksExtractor(client) as extractor:
        result = extractor.extract_volume(
            "A", profile, categories=("saleInfo",) if profile == "custom" else None
        )
    assert not client._closed and len(adapter.calls) == 1
    assert result["status"] == "success" and result["source"] == "google_books"
    assert result["fetched_at"].endswith("+00:00") and result["etag"] == "v1"
    raw = result["data"]["volume"]
    assert ("saleInfo" in raw) == (profile in ("custom", "full"))
    assert ("accessInfo" in raw) == (profile == "full")
    assert ("description" in raw.get("volumeInfo", {})) == (profile in ("standard", "full"))
    assert "sensitive" not in str(result)


@pytest.mark.parametrize("info,issue", [
    ({"pageCount": None}, "missing_page_count"), ({"pageCount": 0}, "zero_page_count"),
    ({"pageCount": -1}, "negative_page_count"), ({"pageCount": True}, "invalid_page_count"),
    ({"pageCount": 1.5}, "invalid_page_count"), ({"averageRating": 6}, "invalid_rating"),
    ({"ratingsCount": -1}, "invalid_ratings_count"), ({"language": ""}, "missing_language"),
    ({"authors": []}, "missing_authors"), ({"authors": "X"}, "invalid_authors"),
    ({"categories": {}}, "invalid_categories"), ({"title": None}, "missing_title"),
    ({"imageLinks": {"large": "data:a"}}, "unsafe_image"),
    ({"previewLink": "javascript:test"}, "unsafe_previewLink"),
])
def test_quality(books, info, issue):
    client, adapter = books
    adapter.responses.append(volume(**info))
    row = GoogleBooksExtractor(client).extract_volume("A")
    assert row["status"] == "success" and issue in row["quality_issues"]
    assert row["data"]["volume"]["volumeInfo"].items() >= info.items()


@pytest.mark.parametrize("sale", ["FREE", "FOR_SALE", "NOT_FOR_SALE", "FOR_PREORDER", None])
def test_source_fields(books, sale):
    client, adapter = books
    raw = volume(averageRating=4.1, ratingsCount=3)
    raw["saleInfo"].update(saleability=sale, retailPrice={"amount": -1, "currencyCode": "xx"})
    raw["accessInfo"]["webReaderLink"] = URL + "&token=private"
    adapter.responses.append(raw)
    record = GoogleBooksExtractor(client).extract_volume("A", "full")
    assert {"invalid_currency", "invalid_price"} <= set(record["quality_issues"])
    result = record["data"]["volume"]
    assert result["volumeInfo"] == raw["volumeInfo"]
    assert result["saleInfo"] == raw["saleInfo"]
    assert result["accessInfo"]["epub"] == {"isAvailable": True}
    assert result["searchInfo"] == raw["searchInfo"]
    assert "private" not in str(result)


def test_batch(books):
    client, adapter = books
    adapter.responses.extend([volume(), (404, {}, {}), volume("C")])
    batch = GoogleBooksExtractor(client).extract_volumes(["A", "A", "../", "B", "C"])
    summary = batch["summary"]
    assert summary["status"] == "partial_success"
    assert summary["successful_records"] == summary["failed_records"] == 2
    assert summary["http_attempts"] == 3 and summary["http_failed"] == 1
    assert len(summary["duplicates"]) == 1


def test_batch_isbn(books):
    client, adapter = books
    adapter.responses.append({"totalItems": 2, "items": [volume(), volume("B")]})
    batch = GoogleBooksExtractor(client).extract_books_by_isbns(["0143111582", ISBN, "invalid"])
    assert len(adapter.calls) == 1
    assert batch["summary"]["isbn_matches"] == batch["summary"]["unique_volumes"] == 2
    assert batch["summary"]["failed_records"] == 1
    assert batch["records"][0]["data"]["candidates"][1]["rank"] == 2


def test_limits(books):
    client, adapter = books
    client.limit = 2
    adapter.responses.extend([(503, {}, {}), volume()])
    result = GoogleBooksExtractor(client).extract_volumes(["A", "B"])
    assert result["summary"]["retry_count"] == 1
    assert result["summary"]["stop_reason"] == "budget"


def test_quota(books):
    client, adapter = books
    adapter.responses.append((403, {"error": {"errors": [{"reason": "dailyLimitExceeded"}]}}, {}))
    result = GoogleBooksExtractor(client).extract_volumes(["A", "B"])
    assert result["summary"]["stop_reason"] == "daily_quota"
    assert result["summary"]["status"] == "failed" and len(adapter.calls) == 1


def test_partial(books):
    client, adapter = books
    adapter.responses.extend([{"totalItems": 9, "items": [volume(), {}]}, (503, {}, {}), (503, {}, {})])
    result = GoogleBooksExtractor(client).extract_book_candidates(title="İz", page_size=2)
    assert result["status"] == "partial_success" and result["invalid_positions"] == [2]
    assert len(result["data"]["candidates"]) == 1 and result["truncated"]


def test_synthetic_export_only(books, tmp_path):
    client, adapter = books
    adapter.responses.append(volume(previewLink=URL + "&key=synthetic-secret"))
    extractor = GoogleBooksExtractor(client)
    with pytest.raises(DataValidationError):
        extractor.extract_volume("A", "unknown")
    result = extractor.extract_volume("A")
    assert "synthetic-secret" not in str(result)
    assert not list(tmp_path.iterdir())
    store = RawJSONStore(tmp_path)
    path = store.write_json("volumes/A_standard.json", result)
    assert json.loads(path.read_text(encoding="utf8")) == result
    with pytest.raises(FileExistsError):
        store.write_json("volumes/A_standard.json", result)


def test_language_mismatch_is_preserved(books):
    client, adapter = books
    adapter.responses.append({"totalItems": 1, "items": [volume(language="es")]})
    result = GoogleBooksExtractor(client).extract_book_candidates(title="Dune", language="tr")
    item = result["data"]["candidates"][0]
    assert "language_mismatch" in result["quality_issues"]
    assert item["source_language"] == "es" and item["requested_language"] == "tr"
    assert "langRestrict=tr" in adapter.calls[0][0].url


def test_empty_search(books):
    client, adapter = books
    adapter.responses.append({"totalItems": 0})
    result = GoogleBooksExtractor(client).extract_by_isbn(ISBN)
    assert result["status"] == "success" and not result["data"]["candidates"]


@pytest.mark.parametrize("limit,maximum,count", [(1, 4, 2), (3, 3, 3)])
def test_page_and_record_caps(books, limit, maximum, count):
    client, adapter = books
    adapter.responses.extend([{"totalItems": 8, "items": [volume(), volume("B")]},
                              {"totalItems": 8, "items": [volume("C")]}])
    result = GoogleBooksExtractor(client).extract_book_candidates(
        title="test", max_pages=limit, page_size=2, max_results=maximum
    )
    assert len(result["data"]["candidates"]) == count and result["truncated"]


def test_smoke_reuses_first_page_and_detail(books, monkeypatch):
    from etl.extract import google_books_smoke as smoke

    client, adapter = books
    monkeypatch.setattr(smoke.Config, "GOOGLE_BOOKS_LIVE_TEST_ENABLED", False)
    from etl.utils.exceptions import ConfigurationError

    with pytest.raises(ConfigurationError):
        smoke.run_live_smoke()
    monkeypatch.setattr(smoke.Config, "GOOGLE_BOOKS_LIVE_TEST_ENABLED", True)
    monkeypatch.setattr(smoke, "GoogleBooksClient", lambda **kw: client)
    page = {"totalItems": 10, "items": [volume(k) for k in "ABCDE"]}
    single = {"totalItems": 1, "items": [volume()]}
    adapter.responses.extend([page, single, volume(), single, page, single, {"totalItems": 0}])
    result = smoke.run_live_smoke()
    assert result["status"] == "success" and result["envelope"]
    assert result["http_attempts"] == 7 and result["detail_calls"] == 1
    assert result["unique"] == 5 and result["turkish"] == []
