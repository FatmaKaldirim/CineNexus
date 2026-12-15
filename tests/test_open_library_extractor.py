"""Open Library extraction, partial results and real transport accounting."""

from datetime import datetime
from urllib.parse import urlsplit

import pytest

from etl.config import Config
from etl.extract.open_library_extractor import OpenLibraryExtractor
from etl.extract.open_library_smoke import _verify, _verify_second_book, run_live_smoke
from etl.utils.exceptions import ConfigurationError, DataValidationError
from etl.utils.file_utils import RawJSONStore


def work(identifier="OL1W", *, authors=None):
    return {
        "key": f"/works/{identifier}", "title": "Aynı Başlık",
        "authors": authors if authors is not None else [{"author": {"key": "/authors/OL1A"}}],
        "covers": [12, -1], "description": {"value": "Özgün veri"},
        "first_publish_date": "1965", "revision": 9, "subjects": ["Science fiction"],
    }


def edition(identifier="OL1M", *, works=("OL1W",)):
    return {
        "key": f"/books/{identifier}", "title": "Aynı Başlık",
        "works": [{"key": f"/works/{key}"} for key in works],
        "isbn_13": ["9780143111580", "9780143111581", "9780143111580"],
        "isbn_10": ["0143111582"], "publish_date": "August 1, 1999",
        "languages": [{"key": "/languages/eng"}, {"key": "/languages/tur"}],
        "number_of_pages": 0, "series": ["Source series"],
    }


def author(identifier='OL1A', name='Same Name', **extra):
    return {"key": f"/authors/{identifier}", "name": name, **extra}


def paths(adapter):
    return [urlsplit(req.url).path for req, _ in adapter.calls]


def test_basic_profile_preserves_raw_and_provenance(ol_client):
    client, adapter = ol_client
    payload = work(authors=["/authors/OL1A", {"author": "OL2A"},
                            {"key": "/authors/OL1A"}, {"key": "OL3W"}])
    adapter.responses.append(payload)
    with OpenLibraryExtractor(client) as extractor:
        record = extractor.extract_work("/works/OL1W", "basic")
    assert record["status"] == "success"
    assert (record["source"], record["entity_type"], record["source_id"]) == (
        "open_library", "work", "OL1W",
    )
    assert record["endpoint"] == "/works/{work_id}.json"
    assert datetime.fromisoformat(record["fetched_at"]).utcoffset().total_seconds() == 0
    assert record["data"] == {"work": payload, "cover_references": ["12"]}
    assert record["related_author_ids"] == ["OL1A", "OL2A"]
    assert record["quality_issues"]["duplicate_author_id"] == 1
    assert record["quality_issues"]["invalid_author_id"] == 1
    assert record["quality_issues"]["invalid_covers"] == 1
    assert record["errors"] == []
    assert paths(adapter) == ["/works/OL1W.json"]
    assert not client._closed


def test_standard_optional_errors_and_source_quality(ol_client):
    client, adapter = ol_client
    first = edition(works=("OL2W", "OL3W"))
    adapter.responses.extend([
        work(authors=["OL1A", "OL2A", "OL3A"]),
        {"size": 1, "entries": [first]},
        author(bio="Plain biography"),
        (404, {"password": "never output this"}, {}),
    ])
    result = OpenLibraryExtractor(client).extract_work("OL1W")
    assert result["status"] == "partial_success" and result["truncated"]
    assert result["category_status"]["authors"] == "partial_success"
    assert result["source_languages"] == ["eng", "tur"]
    assert result["related_edition_ids"] == ["OL1M"]
    assert result["related_work_ids"] == ["OL2W", "OL3W"]
    assert result["data"]["editions"][0] == first
    assert result["data"]["work"]["first_publish_date"] == "1965"
    assert result["data"]["editions"][0]["publish_date"] == "August 1, 1999"
    assert result["quality_issues"]["conflicting_work_edition_link"] == 1
    assert result["quality_issues"]["invalid_isbn"] == 1
    assert result["quality_issues"]["duplicate_isbn"] == 1
    assert result["quality_issues"]["invalid_page_count"] == 1
    assert result["errors"][0]["http_status"] == 404
    assert result["errors"][0]["attempts"] == 1
    assert "never output" not in str(result)
    assert paths(adapter) == ["/works/OL1W.json", "/works/OL1W/editions.json",
                              "/authors/OL1A.json", "/authors/OL2A.json"]


@pytest.mark.parametrize("profile", ["full", "custom"])
def test_full_and_custom_detail_caps(ol_client, monkeypatch, profile):
    client, adapter = ol_client
    monkeypatch.setattr(Config, "OPEN_LIBRARY_MAX_EDITIONS", 1)
    adapter.responses.extend([work(), {"size": 9, "entries": [edition()]}, edition()])
    options = {"categories": ("edition_details",)} if profile == "custom" else {}
    if profile == "full":
        adapter.responses.append(author())
    record = OpenLibraryExtractor(client).extract_work("OL1W", profile, **options)
    assert record["status"] == "success" and record["truncated"]
    assert len(record["data"]["edition_details"]) == 1
    assert record["selected_limits"]["max_editions"] == 1
    assert ("authors" in record["data"]) is (profile == "full")
    assert "author_works" not in record["category_status"]


@pytest.mark.parametrize(("profile", "categories"), [
    ("invalid", None), ("basic", ("authors",)), ("custom", None),
    ("custom", ["unsupported"]), ("custom", "authors"),
])
def test_invalid_profiles_fail_before_http(ol_client, profile, categories):
    client, adapter = ol_client
    with pytest.raises(DataValidationError):
        OpenLibraryExtractor(client).extract_work("OL1W", profile, categories=categories)
    assert not adapter.calls


def test_custom_author_work_listing_without_details(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([work(), {"size": 1, "entries": [work("OL2W")]}])
    record = OpenLibraryExtractor(client).extract_work(
        "OL1W", "custom", categories=["author_works"],
    )
    assert record["data"]["author_works"]["OL1A"][0]["key"] == "/works/OL2W"
    assert record["related_work_ids"] == ["OL2W"]
    assert paths(adapter) == ["/works/OL1W.json", "/authors/OL1A/works.json"]


def test_work_failure_and_editions_failure_have_distinct_status(ol_client):
    client, adapter = ol_client
    extractor = OpenLibraryExtractor(client)
    adapter.responses.extend([(404, {}, {}), work(), (404, {}, {})])
    absent = extractor.extract_work("OL1W")
    partial = extractor.extract_work("OL1W", "custom", categories=["editions"])
    assert absent["status"] == "failed" and absent["data"] == {}
    assert partial["status"] == "partial_success"
    assert "editions" not in partial["data"]
    assert partial["category_status"]["editions"] == "failed"


def test_optional_empty_page_is_success(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([work(), {"size": 0, "entries": []}])
    record = OpenLibraryExtractor(client).extract_work("OL1W", "custom", categories=["editions"])
    assert record["data"]["editions"] == []
    assert record["errors"] == [] and not record["truncated"]


def test_edition_list_keeps_previous_pages_on_failure(ol_client):
    client, adapter = ol_client
    editions = [edition(f"OL{i}M") for i in range(1, 6)]
    adapter.responses.extend([work(), {"size": 12, "entries": editions}, (404, {}, {})])
    record = OpenLibraryExtractor(client).extract_work("OL1W", "custom", categories=["editions"])
    assert record["data"]["editions"] == editions
    assert record["status"] == record["category_status"]["editions"] == "partial_success"
    assert record["truncated"]


def test_edition_can_reference_multiple_works(ol_client):
    client, adapter = ol_client
    raw = edition(works=("OL1W", "OL2W"))
    raw.pop("isbn_10")
    raw.pop("isbn_13")
    adapter.responses.extend([raw, work("OL1W"), work("OL2W"), author()])
    record = OpenLibraryExtractor(client).extract_edition("OL1M", True, True)
    assert record["entity_type"] == "edition"
    assert record["source_id"] == "OL1M"
    assert record["related_work_ids"] == ["OL1W", "OL2W"]
    assert record["data"]["edition"] == raw
    assert len(record["data"]["works"]) == 2
    assert record["quality_issues"]["missing_isbn"] == 1
    assert len(paths(adapter)) == 4


def test_isbn_identity_and_404(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([edition(works=()), (404, {}, {})])
    extractor = OpenLibraryExtractor(client)
    record = extractor.extract_by_isbn("0-14-311158-2")
    assert record["data"]["works"] == [] and record["source_id"] == "OL1M"
    assert record["related_work_ids"] == [] and record["query"] == {"isbn": "0143111582"}
    missing = extractor.extract_by_isbn("0143111582")
    assert missing["status"] == "failed" and missing["source_id"] is None
    assert missing["errors"][0]["http_status"] == 404


def test_author_works_are_opt_in_bounded_and_deduplicated(ol_client):
    client, adapter = ol_client
    raw = author(bio={"value": "Structured bio"}, photos=[321])
    adapter.responses.extend([raw, raw, {"size": 9, "entries": [work(), work()]} , (404, {}, {})])
    extractor = OpenLibraryExtractor(client)
    assert extractor.extract_author("OL1A")["data"] == {"author": raw, "photo_references": ["321"]}
    record = extractor.extract_author("OL1A", include_works=True, max_works=2)
    assert record["data"]["works"] == [work()]
    assert record["status"] == "partial_success"
    assert record["pagination"]["works"][0]["duplicates"] == 1
    assert all("/editions" not in path for path in paths(adapter))


def test_book_candidates_keep_distinct_same_title_records(ol_client):
    client, adapter = ol_client
    docs = [
        {"key": "OL1W", "title": "Aynı", "author_name": ["Same"], "author_key": ["OL1A"],
         "language": ["eng"], "first_publish_year": 1958, "has_fulltext": True},
        {"key": "/works/OL2W", "title": "Aynı", "author_name": ["Same"], "author_key": ["OL2A"],
         "subtitle": "Alt başlık", "language": ["tur"], "isbn": ["0143111582"]},
        {"key": "/books/OL3M", "title": "Edition"},
    ]
    adapter.responses.append({"docs": docs, "start": 0, "numFound": 3})
    record = OpenLibraryExtractor(client).extract_book_candidates(title="Aynı")
    candidates = record["data"]["search"]["candidates"]
    assert [(row["work_id"], row["source_rank"]) for row in candidates] == [("OL1W", 1), ("OL2W", 2)]
    assert [row["raw"] for row in candidates] == docs[:2]
    assert record["related_author_ids"] == ["OL1A", "OL2A"]
    assert record["source_languages"] == ["eng", "tur"]
    assert record["summary"]["search_results"] == 2
    assert record["summary"]["invalid_ids"] == 1
    assert record["summary"]["http_attempts"] == 1


def test_book_candidates_empty_and_failed_are_distinct(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([{"docs": [], "numFound": 0}, (400, {}, {})])
    extractor = OpenLibraryExtractor(client)
    assert extractor.extract_book_candidates(title="missing")["data"]["search"]["candidates"] == []
    assert extractor.extract_book_candidates(title="failed")["status"] == "failed"


def test_batch_preserves_successes_and_caches_shared_entities(ol_client):
    client, adapter = ol_client
    listed = {"size": 1, "entries": [edition()]}
    adapter.responses.extend([work(), listed, edition(), author(), work("OL2W"), listed])
    result = OpenLibraryExtractor(client).extract_works(
        ["OL1W", "/works/OL1W", "OL2W", "../private"], "full",
    )
    assert [row["status"] for row in result["records"]] == ["success", "success", "failed"]
    summary = result["summary"]
    assert summary["requested_records"] == 4
    assert summary["processed_records"] == 3 and summary["successful_records"] == 2
    assert (summary["work_count"], summary["edition_count"], summary["author_count"]) == (2, 1, 1)
    assert (summary["http_attempts"], summary["duplicates_skipped"], summary["invalid_ids"]) == (6, 1, 1)
    assert paths(adapter).count("/authors/OL1A.json") == paths(adapter).count("/books/OL1M.json") == 1
    assert "../private" not in str(summary)


@pytest.mark.parametrize(("method", "identifiers", "payload", "key"), [
    ("extract_editions", ["OL1M", "/books/OL1M"], edition(), "edition_count"),
    ("extract_authors", ["OL1A", "/authors/OL1A"], author(), "author_count"),
    ("extract_books_by_isbns", ["0143111582", "978-0-14-311158-0"], edition(), "edition_count"),
])
def test_batch_entity_methods(ol_client, method, identifiers, payload, key):
    client, adapter = ol_client
    adapter.responses.append(payload)
    result = getattr(OpenLibraryExtractor(client), method)(identifiers)
    assert result["summary"][key] == 1
    assert result["summary"]["duplicates_skipped"] == 1
    assert result["summary"]["http_attempts"] == 1


def test_batch_http_budget_spans_retries_and_records(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([(503, {}, {}), work(), (503, {}, {})])
    with client.collection(3):
        batch = OpenLibraryExtractor(client).extract_works(["OL1W", "OL2W", "OL3W"])
    summary = batch["summary"]
    assert [record["status"] for record in batch["records"]] == ["success", "failed"]
    assert summary["http_attempts"] == 3
    assert summary["retry_count"] == 1
    assert summary["truncated"] and summary["processed_records"] == 2


def test_batch_stops_on_rate_limit_retry_after_deferral(ol_client):
    client, adapter = ol_client
    adapter.responses.append((429, {}, {"Retry-After": "999"}))
    batch = OpenLibraryExtractor(client).extract_works(["OL1W", "OL2W"])
    assert batch["summary"]["http_attempts"] == 1
    assert batch["summary"]["truncated"] and batch["summary"]["failed_records"] == 1


def test_storage_is_explicit_collision_safe_and_utf8(ol_client, tmp_path):
    client, adapter = ol_client
    adapter.responses.append(work())
    store = RawJSONStore(tmp_path / "open_library")
    extractor = OpenLibraryExtractor(client)
    record = extractor.extract_work("OL1W", "basic")
    assert not store.root.exists()
    first = extractor.write_record(record, store)
    second = extractor.write_record(record, store)
    assert first != second and first.parent.name == "works"
    assert "Aynı Başlık" in first.read_text(encoding="utf-8")
    assert not list(first.parent.glob("*.tmp"))
    with pytest.raises(DataValidationError):
        extractor.write_record({**record, "source_id": "../evil"}, store)


def test_owned_extractor_closes_client():
    with OpenLibraryExtractor() as extractor:
        assert not extractor.client._closed
    assert extractor.client._closed
    with pytest.raises(RuntimeError):
        extractor.extract_work("OL1W", "basic")


def test_smoke_reuses_work_and_reports_only_summaries(ol_client, monkeypatch):
    client, adapter = ol_client
    monkeypatch.setattr(Config, "OPEN_LIBRARY_LIVE_TEST_ENABLED", False)
    with pytest.raises(ConfigurationError):
        run_live_smoke()
    dune = {"key": "/works/OL893414W", "title": "Dune", "author_name": ["Frank Herbert"],
            "author_key": ["OL79034A"], "first_publish_year": 1965, "edition_count": 19}
    dune_work = {**work("OL893414W", authors=["OL79034A"]), "title": "Dune"}
    dune_edition = edition(works=("OL893414W",))
    adapter.responses.extend([
        {"docs": [{"key": "/works/OL99W", "title": "Other"}, dune], "numFound": 2},
        dune_work, author("OL79034A", name="Frank Herbert"),
        {"size": 1, "entries": [dune_edition]}, dune_edition,
        (302, {}, {"Location": "/books/OL1M.json"}), dune_edition,
        {"docs": [{"key": "OL2W", "title": "Pride and Prejudice",
                   "author_name": ["Jane Austen"], "author_key": ["OL2A"]}]},
    ])
    report = _verify(client, 15)
    assert report["status"] == "success" and report["http_attempts"] == 8
    assert report["redirect_count"] == 1
    assert report["dune_search"]["candidates_returned"] == 2
    assert report["pride_and_prejudice"]["work_id"] == "OL2W"
    assert report["cover_url"]["status"] == "success"
    assert paths(adapter).count("/works/OL893414W.json") == 1
    assert "Özgün veri" not in str(report)


@pytest.mark.parametrize(("raw", "expected"), [
    ({"ebook_access": "public"}, "open_access"),
    ({"ebook_access": "borrowable"}, "borrowable"),
    ({"preview": "full"}, "preview_available"),
    ({"preview": "noview", "preview_url": "https://openlibrary.org"}, "bibliographic_only"),
    ({"ebook_access": "no_ebook"}, "bibliographic_only"),
    ({"has_fulltext": True}, "unknown"),
    ({"ebook_access": "printdisabled"}, "unknown"),
])
def test_access_status_uses_explicit_source_fields(raw, expected):
    from etl.extract.open_library_extractor import book_access_status

    assert book_access_status(raw) == expected


def test_nested_collection_summary_only_counts_its_operation(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([work(), {"docs": [], "numFound": 0}])
    with client.collection(2) as usage:
        client.get_work("OL1W")
        result = OpenLibraryExtractor(client).extract_book_candidates(title="Dune")
    assert usage.attempts == 2
    assert result["summary"]["http_attempts"] == 1


@pytest.mark.parametrize('other_year', [1960, 1813])
def test_second_book_keeps_verified_candidates_and_samples_earliest(ol_client, other_year):
    client, adapter = ol_client
    adapter.responses.extend([
        {"docs": [
            {"key": "OL2W", "title": "Pride and Prejudice", "author_name": ["Jane Austen"],
             "author_key": ["OL2A"], "first_publish_year": other_year, "edition_count": 20},
            {"key": "OL3W", "title": "Pride and Prejudice", "author_name": ["Jane Austen"],
             "author_key": ["OL2A"], "first_publish_year": 1813, "edition_count": 100},
            {"key": "OL4W", "title": "Pride and Prejudice", "author_name": ["Another Author"]},
        ]},
        {"key": "/works/OL3W", "title": "Pride and Prejudice", "authors": ["OL2A"]},
    ])
    report = _verify_second_book(client)
    assert report["status"] == "success"
    assert [match["work_id"] for match in report["matches"]] == ["OL2W", "OL3W"]
    assert report["work_sample"]["work_id"] == "OL3W"
    assert report["work_sample"]["status"] == "success"
    assert "work_id" not in report
