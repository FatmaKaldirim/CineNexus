"""Opt-in, read-only Open Library verification with a safe summary."""

from collections.abc import Callable
from urllib.parse import urlsplit

from etl.clients.open_library_client import (
    JSONObject,
    OpenLibraryBudgetError,
    OpenLibraryClient,
)
from etl.config import Config
from etl.extract.open_library_extractor import OpenLibraryExtractor
from etl.utils.exceptions import (
    APIConnectionError,
    APIError,
    APIResourceNotFoundError,
    APIRetryExhaustedError,
    APITimeoutError,
    ConfigurationError,
    DataValidationError,
)
from etl.utils.isbn_utils import isbn10_to_isbn13, normalize_isbn, validate_isbn
from etl.utils.open_library_identifiers import (
    normalize_image_id,
    normalize_olid,
    reference_ids,
    source_languages,
    source_text,
)

_DUNE = "OL893414W"
_HERBERT = "OL79034A"
_ISBN = "9780143111580"
_ISBN10 = "0143111582"
_ORIGIN = "https://openlibrary.org"
_COVERS_ORIGIN = "https://covers.openlibrary.org"


def _edition_summary(edition: JSONObject, isbn: str | None = None) -> dict:
    return {
        "status": "success", "isbn": isbn,
        "edition_id": normalize_olid(edition["key"], "edition"),
        "work_ids": reference_ids(edition.get("works"), "work"),
        "title": edition.get("title"), "publish_date": edition.get("publish_date"),
        "languages": source_languages(edition.get("languages")),
        "publishers": edition.get("publishers"),
        "isbn_10": edition.get("isbn_10"), "isbn_13": edition.get("isbn_13"),
    }


def _search_item(doc: JSONObject, total: int) -> dict:
    return {
        "status": "success", "candidates_returned": total,
        "work_id": normalize_olid(doc.get("key"), "work"),
        "title": doc.get("title"), "author_names": doc.get("author_name"),
        "author_ids": reference_ids(doc.get("author_key"), "author"),
        "first_publish_year": doc.get("first_publish_year"),
        "edition_count": doc.get("edition_count"),
        "cover_id": doc.get("cover_i"),
    }


def _verify_second_book(client: OpenLibraryClient) -> dict:
    """Verify matching candidates and optionally check one dated Work sample."""
    response = client.search_books(
        title="Pride and Prejudice", author="Jane Austen", limit=5,
    )
    docs = response["docs"]
    matches = {}
    for doc in docs:
        if (
            str(doc.get("title")).casefold() != "pride and prejudice"
            or "Jane Austen" not in (doc.get("author_name") or [])
        ):
            continue
        identifiers = reference_ids([doc.get("key")], "work")
        if identifiers:
            matches.setdefault(identifiers[0], _search_item(doc, len(docs)))
    result = {
        "status": "success" if matches else "not_found",
        "candidates_returned": len(docs),
        "matches": list(matches.values()),
    }
    if len(matches) == 1:
        result.update(next(iter(matches.values())))

    # Select one Work for detail verification using source year and edition
    # count. This only picks the sample; all matching Works are still reported.
    dated = [
        item for item in matches.values()
        if type(item["first_publish_year"]) is int
    ]
    if dated:
        oldest = min(item["first_publish_year"] for item in dated)
        samples = [item for item in dated if item["first_publish_year"] == oldest]
        if len(samples) > 1:
            counts = [
                item["edition_count"] for item in samples
                if type(item["edition_count"]) is int
            ]
            if counts:
                highest = max(counts)
                samples = [item for item in samples if item["edition_count"] == highest]
        if len(samples) == 1:
            result["work_sample"] = _verify_work_sample(client, samples[0])
    return result


def _verify_work_sample(client: OpenLibraryClient, sample: dict) -> dict:
    try:
        work = client.get_work(sample["work_id"])
    except APIError as error:
        return {
            "status": "skipped" if isinstance(error, OpenLibraryBudgetError) else "failed",
            "error_class": type(error).__name__, "http_status": error.status_code,
        }
    author_ids = reference_ids(work.get("authors"), "author")
    verified = (
        str(work.get("title")).casefold() == "pride and prejudice"
        and bool(set(author_ids) & set(sample["author_ids"]))
    )
    return {
        "status": "success" if verified else "unexpected",
        "work_id": sample["work_id"], "title": work.get("title"),
        "author_ids": author_ids, "first_publish_date": work.get("first_publish_date"),
    }


def _verify(client: OpenLibraryClient, limit: int) -> dict:
    report: dict = {}
    halted = False

    def capture[Result](name: str, operation: Callable[[], Result]) -> Result | None:
        nonlocal halted
        if halted or usage.exhausted:
            report[name] = {"status": "skipped", "reason": "transport_or_budget"}
            return None
        try:
            return operation()
        except APIError as error:
            report[name] = {
                "status": "not_found" if isinstance(error, APIResourceNotFoundError) else "failed",
                "error_class": type(error).__name__, "http_status": error.status_code,
                "attempts": error.attempt,
            }
            halted = (
                isinstance(error, (APIConnectionError, APIRetryExhaustedError, APITimeoutError))
                or error.status_code in {401, 403, 429}
                or (error.status_code is not None and error.status_code >= 500)
            )
            return None

    with client.collection(limit) as usage, OpenLibraryExtractor(client) as extractor:
        dune = capture("dune_search", lambda: client.search_books(
            title="Dune", author="Frank Herbert", limit=5,
        ))
        dune_candidate = None
        if dune is not None:
            docs = dune["docs"]
            dune_candidate = next(
                (doc for doc in docs if _DUNE in reference_ids([doc.get("key")], "work")),
                None,
            )
            report["dune_search"] = (
                _search_item(dune_candidate, len(docs)) if dune_candidate is not None
                else {"status": "not_found", "candidates_returned": len(docs)}
            )

        work = None
        if dune_candidate is not None and not halted and not usage.exhausted:
            work_record = extractor.extract_work(_DUNE, profile="basic")
            report["extractor"] = {
                key: work_record[key] for key in (
                    "source", "entity_type", "source_id", "fetched_at",
                    "extraction_profile", "status", "errors",
                )
            }
            work = work_record["data"].get("work")
            if work is None:
                halted = any(
                    issue["http_status"] in {401, 403, 429, 500, 502, 503, 504}
                    or issue["error_class"] in {
                        "APIConnectionError", "APIRetryExhaustedError",
                        "APITimeoutError", "OpenLibraryBudgetError",
                    }
                    for issue in work_record["errors"]
                )
                report["dune_work"] = {"status": "failed", "errors": work_record["errors"]}
        else:
            report["dune_work"] = {"status": "skipped", "reason": "unverified_search_or_budget"}
        if work is not None:
            authors = reference_ids(work.get("authors"), "author")
            report["dune_work"] = {
                "status": "success" if work.get("title") == "Dune" else "unexpected",
                "work_id": _DUNE, "title": work.get("title"), "author_ids": authors,
                "has_description": source_text(work.get("description")) is not None,
                "cover_count": len(work.get("covers") or []),
                "has_subjects": bool(work.get("subjects")),
                "first_publish_date": work.get("first_publish_date"),
            }
            if _HERBERT in authors:
                author = capture("frank_herbert", lambda: client.get_author(_HERBERT))
                if author is not None:
                    report["frank_herbert"] = {
                        "status": "success" if author.get("name") == "Frank Herbert" else "unexpected",
                        "author_id": _HERBERT, "name": author.get("name"),
                        "alternate_names": author.get("alternate_names"),
                        "birth_date": author.get("birth_date"), "death_date": author.get("death_date"),
                        "has_bio": source_text(author.get("bio")) is not None,
                        "photos": author.get("photos"),
                    }

        entries = []
        if work is not None:
            editions = capture("dune_editions", lambda: client.get_work_editions(_DUNE, limit=5))
            if editions is not None:
                entries = [entry for entry in editions["entries"]
                           if reference_ids([entry.get("key")], "edition")]
                report["dune_editions"] = {
                    "status": "success" if entries else "not_found",
                    "returned": len(editions["entries"]), "total": editions.get("size"),
                    "sample": [_edition_summary(entry) for entry in entries],
                }
            if entries:
                selected = next((entry for entry in entries
                                 if _DUNE in reference_ids(entry.get("works"), "work")), entries[0])
                identifier = normalize_olid(selected["key"], "edition")
                edition = capture("selected_edition", lambda: client.get_edition(identifier))
                if edition is not None:
                    report["selected_edition"] = _edition_summary(edition)

        report["isbn_checksum"] = {
            _ISBN: validate_isbn(_ISBN), _ISBN10: validate_isbn(_ISBN10),
        }
        isbn_edition = capture("isbn", lambda: client.get_book_by_isbn(_ISBN))
        if isbn_edition is not None:
            report["isbn"] = _edition_summary(isbn_edition, _ISBN)
        elif report["isbn"]["status"] == "not_found" and not usage.exhausted:
            fallback = None
            for entry in entries:
                for field in ("isbn_13", "isbn_10"):
                    for item in entry.get(field) or ():
                        if not validate_isbn(item):
                            continue
                        isbn = normalize_isbn(item)
                        equivalent = isbn10_to_isbn13(isbn) if len(isbn) == 10 else isbn
                        if equivalent != _ISBN:
                            fallback = isbn
                            break
                    if fallback:
                        break
                if fallback:
                    break
            if fallback:
                other = capture("fallback_isbn", lambda: client.get_book_by_isbn(fallback))
                if other is not None:
                    report["fallback_isbn"] = _edition_summary(other, fallback)
                else:
                    report["fallback_isbn"]["isbn"] = fallback

        second = capture("pride_and_prejudice", lambda: _verify_second_book(client))
        if second is not None:
            report["pride_and_prejudice"] = second

        cover_candidates = list((work or {}).get("covers") or ())
        if dune_candidate is not None:
            cover_candidates.append(dune_candidate.get("cover_i"))
        for value in cover_candidates:
            try:
                identifier = normalize_image_id(value)
            except DataValidationError:
                continue
            before = usage.attempts
            url = client.build_cover_url(identifier, size="M")
            parsed = urlsplit(url)
            report["cover_url"] = {
                "status": "success" if parsed.netloc == urlsplit(_COVERS_ORIGIN).netloc
                and parsed.scheme == "https" and parsed.path == f"/b/id/{identifier}-M.jpg"
                and usage.attempts == before else "unexpected",
                "cover_id": identifier, "url": url,
            }
            break

        for key in ("frank_herbert", "dune_editions", "selected_edition", "cover_url", "extractor"):
            report.setdefault(key, {"status": "skipped", "reason": "required_source_record_unavailable"})
        report.update(usage.as_dict())

    required = ("dune_search", "dune_work", "frank_herbert", "dune_editions",
                "selected_edition", "pride_and_prejudice", "cover_url", "extractor")
    isbn_status = report["isbn"]["status"]
    report["status"] = (
        "success" if all(report[key]["status"] == "success" for key in required)
        and isbn_status in {"success", "not_found"} else "incomplete"
    )
    return report


def run_live_smoke() -> dict:
    """Verify only official Open Library addresses with an explicit opt-in."""
    Config.validate_open_library()
    if not Config.OPEN_LIBRARY_LIVE_TEST_ENABLED:
        raise ConfigurationError("Enable OPEN_LIBRARY_LIVE_TEST_ENABLED for the live check.")
    if (
        Config.OPEN_LIBRARY_BASE_URL.rstrip("/") != _ORIGIN
        or Config.OPEN_LIBRARY_COVERS_URL.rstrip("/") != _COVERS_ORIGIN
    ):
        raise ConfigurationError("The live check requires the official Open Library origins.")
    budget = min(Config.OPEN_LIBRARY_LIVE_TEST_MAX_REQUESTS,
                 Config.OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN)
    with OpenLibraryClient(max_http_attempts=budget) as client:
        return _verify(client, budget)
