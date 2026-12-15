"""Explicitly enabled, in-memory public Books verification."""

from etl.clients.google_books_client import GoogleBooksClient
from etl.config import Config
from etl.extract.google_books_extractor import GoogleBooksExtractor
from etl.utils.exceptions import APIError, ConfigurationError
from etl.utils.google_books_identifiers import canonical_isbn

ISBN13 = "9780143111580"
ISBN10 = "0143111582"


def _summary(record: dict) -> dict:
    volume = record["data"]["volume"]
    info = volume.get("volumeInfo", {})
    return dict(
        id=record["source_id"], title=info.get("title"), authors=info.get("authors"),
        published=info.get("publishedDate"), isbn=record["data"]["isbns"],
        pages=info.get("pageCount"), language=info.get("language"),
        match=record.get("isbn_match"), issues=record["quality_issues"],
        present=[k for k in ("description", "imageLinks", "publisher", "pageCount",
                             "averageRating", "previewLink", "subtitle", "categories")
                 if info.get(k) not in (None, "", {}, [])] +
                [k for k in ("saleInfo", "accessInfo") if volume.get(k)],
    )


def _checks(extractor: GoogleBooksExtractor, report: dict) -> None:
    def search(label: str, **options) -> list[dict]:
        result = extractor.extract_book_candidates(
            max_results=5, max_pages=1, profile="full", **options
        )
        rows = [_summary(r) for r in result["data"]["candidates"]]
        report[label] = rows
        if result["errors"]:
            raise APIError(error_code=result["errors"][0])
        return rows

    dune = dict(title="Dune", author="Frank Herbert")
    first = search("dune", **dune)
    matches = search("isbn13", isbn=ISBN13)
    verified = [r["id"] for r in matches if r["match"] in ("exact", "equivalent")]
    if verified:
        target = "daWMEAAAQBAJ" if "daWMEAAAQBAJ" in verified else verified[0]
        detail = extractor.extract_volume(target, profile="full")
        if detail["errors"]:
            raise APIError(error_code=detail["errors"][0])
        report["detail"] = _summary(detail)
        report["envelope"] = (
            detail["source"] == "google_books" and detail["source_id"] == target
            and detail["entity_type"] == "volume" and detail["status"] == "success"
            and detail["extraction_profile"] == "full" and bool(detail["fetched_at"])
            and isinstance(detail["quality_issues"], list)
        )
    report["equivalent"] = canonical_isbn(ISBN10) == canonical_isbn(ISBN13)
    search("isbn10", isbn=ISBN10)
    pride = search("pride", title="Pride and Prejudice", author="Jane Austen")
    second = search("page2", start_index=5, **dune) if len(first) == 5 else []
    report["unique"] = len({row["id"] for row in first + second})
    search("turkish", title="Dune", language="tr")
    if first and pride and report.get("envelope") and report["equivalent"]:
        report["status"] = "success"


def run_live_smoke() -> dict:
    """Use a single client across all stages, including retries."""
    if not Config.GOOGLE_BOOKS_LIVE_TEST_ENABLED:
        raise ConfigurationError("Google Books live verification disabled.")
    limit = min(15, Config.GOOGLE_BOOKS_LIVE_TEST_MAX_REQUESTS,
                Config.GOOGLE_BOOKS_MAX_HTTP_ATTEMPTS_PER_RUN)
    report = {"status": "incomplete", "limit": limit}
    with GoogleBooksClient(max_http_attempts=limit) as client:
        try:
            _checks(GoogleBooksExtractor(client), report)
        except APIError as exc:
            report["error"] = exc.error_code
        report.update(client.stats)
        report["stopped"] = client.stopped
    return report
