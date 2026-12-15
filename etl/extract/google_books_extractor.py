"""Bounded Google Books collection and source-level quality findings."""

import re
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from itertools import islice
from time import monotonic
from typing import Self
from urllib.parse import urlsplit
from uuid import uuid4

from etl.clients.google_books_client import CATEGORIES, GoogleBooksClient, bounded
from etl.config import Config
from etl.utils.exceptions import APIError, DataValidationError
from etl.utils.google_books_identifiers import (
    canonical_isbn, identifiers, match_isbn, volume_id as check_id,
)
from etl.utils.isbn_utils import normalize_isbn
from etl.utils.logger import get_logger
from etl.utils.security import redact_text


SIZES = ("extraLarge", "large", "medium", "small", "thumbnail", "smallThumbnail")
BASIC = ("title", "subtitle", "authors", "industryIdentifiers", "publishedDate")
DEFAULT = Config.GOOGLE_BOOKS_DEFAULT_EXTRACTION_PROFILE


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _mapping(obj: object) -> dict:
    return obj if isinstance(obj, dict) else {}


def safe_link(value: object) -> bool:
    """Only expose HTTPS references to known Books hosts. Never fetch them."""
    if (not isinstance(value, str) or not value.startswith("https://")
            or re.search(r"[\s\\\x00-\x1f]", value) or redact_text(value).find("[REDACTED]") >= 0):
        return False
    try:
        url = urlsplit(value)
        return url.netloc in ("books.google.com", "books.google.com.tr", "play.google.com",
                              "books.googleusercontent.com", "books.google.co.uk")
    except ValueError:
        return False


def get_available_image_links(info: dict) -> dict:
    images = _mapping(info.get("imageLinks"))
    return {size: images[size] for size in SIZES if safe_link(images.get(size))}


def select_cover_image(info: dict, preferred: str = "thumbnail") -> str | None:
    images = get_available_image_links(info)
    return images.get(preferred) or next(iter(images.values()), None)


def date_precision(value: object) -> str:
    """Validate only the components provided by the publisher."""
    if value in (None, ""):
        return "missing"
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}){0,2}", value):
        return "unexpected"
    parts = value.split("-")
    try:
        datetime.strptime(value, ("%Y", "%Y-%m", "%Y-%m-%d")[len(parts) - 1])
    except ValueError:
        return "invalid"
    return ("year", "month", "day")[len(parts) - 1]


def _quality(volume: dict, info: dict, precision: str) -> list[str]:
    issues = []
    for key in ("title", "language"):
        if not isinstance(info.get(key), str) or not info[key].strip():
            issues.append("missing_" + key)
    for field in ("authors", "categories"):
        values = info.get(field)
        if values is None or values == []:
            issues.append("missing_" + field)
        elif not isinstance(values, list) or not all(
            isinstance(v, str) and v.strip() for v in values
        ):
            issues.append("invalid_" + field)
    if precision != "day":
        issues.append(("imprecise" if precision in ("year", "month") else precision) + "_date")
    pages = info.get("pageCount")
    if pages is None:
        issues.append("missing_page_count")
    elif type(pages) is not int:
        issues.append("invalid_page_count")
    elif pages <= 0:
        issues.append("zero_page_count" if pages == 0 else "negative_page_count")
    rating = info.get("averageRating")
    if rating is not None and (type(rating) not in (int, float) or not 1 <= rating <= 5):
        issues.append("invalid_rating")
    count = info.get("ratingsCount")
    if count is not None and (type(count) is not int or count < 0):
        issues.append("invalid_ratings_count")
    images = info.get("imageLinks", {})
    if not isinstance(images, dict) or any(not safe_link(v) for v in images.values()):
        issues.append("unsafe_image")
    for field in ("saleInfo", "accessInfo", "searchInfo"):
        if field in volume and not isinstance(volume[field], dict):
            issues.append("invalid_" + field)
    sale = _mapping(volume.get("saleInfo"))
    access = _mapping(volume.get("accessInfo"))
    for section in (info, sale, access):
        for name, link in section.items():
            if name.endswith("Link") and not safe_link(link):
                issues.append("unsafe_" + name)
    for name in ("listPrice", "retailPrice"):
        if name in sale:
            price = _mapping(sale[name])
            amount = price.get("amount")
            if type(amount) not in (int, float) or amount < 0:
                issues.append("invalid_price")
            currency = price.get("currencyCode")
            if not isinstance(currency, str) or not re.fullmatch("[A-Z]{3}", currency):
                issues.append("invalid_currency")
    return issues


def _profile(profile: str, categories: tuple[str, ...] | None) -> None:
    if profile == "custom":
        if (not isinstance(categories, (tuple, list)) or not categories
                or any(c not in CATEGORIES for c in categories)):
            raise DataValidationError("Select supported Volume categories.")
    elif profile not in ("basic", "standard", "full") or categories is not None:
        raise DataValidationError("Invalid extraction profile or categories.")


def _envelope(entity: str, profile: str, source_id: str | None = None) -> dict:
    return dict(source="google_books", entity_type=entity, source_id=source_id,
                fetched_at=_now(), extraction_profile=profile, status="success",
                endpoint_category="get" if entity == "volume" else "list",
                data={}, quality_issues=[], errors=[], truncated=False)


def _record(volume: dict, profile: str, categories: tuple | None) -> dict:
    vid = check_id(volume.get("id"))
    record = _envelope("volume", profile, vid)
    info = _mapping(volume.get("volumeInfo"))
    values, issues = identifiers(info)
    precision = date_precision(info.get("publishedDate"))
    issues.extend(_quality(volume, info, precision))
    if profile == "basic":
        selected = {"id": vid, "volumeInfo": {k: info[k] for k in BASIC if k in info}}
    elif profile == "full":
        selected = volume
    else:
        keys = categories or ("kind", "etag", "volumeInfo", "searchInfo", "selfLink")
        selected = {k: v for k, v in volume.items() if k == "id" or k in keys}
    record.update(source_language=info.get("language"), etag=volume.get("etag"),
                  content_version=info.get("contentVersion"), quality_issues=issues)
    record["data"] = {"volume": selected}
    if "volumeInfo" in selected:
        record["data"].update(isbns=values, date_precision=precision)
        if profile != "basic":
            record["data"]["image_references"] = get_available_image_links(info)
    get_logger(__name__).info("GoogleBooks volume success issues=%s", issues)
    return record


def _failure(record: dict, error: APIError | DataValidationError) -> dict:
    code = error.error_code if isinstance(error, APIError) else "invalid_input"
    record["errors"].append(code)
    if code in ("missing_volume_id", "invalid_volume", "volume_id_mismatch"):
        record["quality_issues"].append(code)
    record["status"] = "partial_success" if record["data"].get("candidates") else "failed"
    record["truncated"] = isinstance(error, APIError)
    get_logger(__name__).warning("GoogleBooks status=%s error=%s", record["status"], code)
    return record


class GoogleBooksExtractor:
    """Own only internally created clients. No persistent response cache."""

    def __init__(self, client: GoogleBooksClient | None = None) -> None:
        self._owned = client is None
        self.client = GoogleBooksClient() if client is None else client

    def close(self) -> None:
        if self._owned:
            self.client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def extract_volume(self, volume_id: str, profile: str = DEFAULT, *,
                       categories: tuple[str, ...] | None = None) -> dict:
        """Return one source envelope with a profile-specific payload."""
        _profile(profile, categories)
        check_id(volume_id)
        try:
            return _record(self.client.get_volume(volume_id), profile, categories)
        except APIError as exc:
            return _failure(_envelope("volume", profile, volume_id), exc)

    def extract_book_candidates(self, *, max_results: int = 10, profile: str = DEFAULT,
                                categories: tuple[str, ...] | None = None,
                                **search) -> dict:
        """Preserve search order, duplicates by ISBN and partial pages."""
        _profile(profile, categories)
        bounded(max_results, Config.GOOGLE_BOOKS_MAX_PAGES * 40)
        record = _envelope("volume_search", profile)
        candidates = []
        state = {}
        isbn = search.get("isbn")
        if isbn is not None:
            normalized = normalize_isbn(isbn)
            record.update(original_isbn=isbn, normalized_isbn=normalized,
                          isbn_type=f"ISBN_{len(normalized)}", checksum_valid=True)
        language = search.get("language")
        if language == "default":
            language = Config.DEFAULT_LANGUAGE.split("-")[0]
        record.update(requested_language=language, requested_limit=max_results)
        record["data"] = {"candidates": candidates}
        try:
            for volume in self.client.iter_volumes(
                max_records=max_results, progress=state, **search
            ):
                item = _record(volume, profile, categories)
                item.update(rank=state["rank"], endpoint_category="list")
                item["requested_language"] = language
                if language and item["source_language"] and item["source_language"] != language:
                    item["quality_issues"].append("language_mismatch")
                if isbn is not None:
                    values, _ = identifiers(volume.get("volumeInfo", {}))
                    item["isbn_match"] = match_isbn(isbn, values)
                    get_logger(__name__).info("GoogleBooks isbn_match=%s", item["isbn_match"])
                candidates.append(item)
        except APIError as exc:
            _failure(record, exc)
        record["data"]["query"] = {
            k: redact_text(v) if isinstance(v, str) else v for k, v in search.items()
        }
        record["truncated"] |= state["truncated"]
        record.update(duplicates=state["duplicates"], invalid_positions=state["invalid"])
        if state["invalid"]:
            record["errors"].append("invalid_volume")
            record["status"] = "partial_success" if candidates else "failed"
        record["quality_issues"] = state["issues"] + [
            issue for c in candidates for issue in c["quality_issues"]
        ]
        return record

    def extract_by_isbn(self, isbn: str, profile: str = DEFAULT,
                        max_candidates: int = Config.GOOGLE_BOOKS_MAX_ISBN_CANDIDATES,
                        *, categories: tuple[str, ...] | None = None) -> dict:
        return self.extract_book_candidates(
            isbn=isbn, profile=profile, categories=categories,
            max_results=bounded(max_candidates, 40),
        )

    def extract_volumes(self, volume_ids: Iterable[str], profile: str = DEFAULT,
                        max_volumes: int | None = None, *,
                        categories: tuple[str, ...] | None = None) -> dict:
        return self._batch(volume_ids, max_volumes, profile, categories, None)

    def extract_books_by_isbns(self, isbns: Iterable[str], max_books: int | None = None,
                               max_candidates_per_isbn: int = Config.GOOGLE_BOOKS_MAX_ISBN_CANDIDATES,
                               profile: str = DEFAULT, *, categories: tuple | None = None) -> dict:
        return self._batch(isbns, max_books, profile, categories,
                           bounded(max_candidates_per_isbn, 40))

    def _batch(self, inputs: Iterable[str], maximum: int | None, profile: str,
               categories: tuple | None, size: int | None) -> dict:
        """Deduplicate within this batch only. Bound even invalid input streams."""
        _profile(profile, categories)
        if isinstance(inputs, (str, bytes)):
            raise DataValidationError("Expected an iterable of identifiers.")
        limit = 1000 if maximum is None else bounded(maximum, 1000)
        start, started, before = monotonic(), _now(), self.client.stats.copy()
        records, seen, duplicates = [], {}, []
        reason = None
        requested = 0
        get_logger(__name__).info("GoogleBooks batch started")
        for position, value in enumerate(islice(inputs, limit + 1), 1):
            if position > limit:
                reason = "record_limit"
                break
            if self.client.stopped or self.client.http_attempts >= self.client.limit:
                reason = self.client.stopped or "budget"
                break
            requested += 1
            try:
                key = canonical_isbn(value) if size else check_id(value)
                if key in seen:
                    duplicates.append(dict(position=position, original_position=seen[key]))
                    continue
                seen[key] = position
                if size:
                    item = self.extract_by_isbn(value, profile, size, categories=categories)
                else:
                    item = self.extract_volume(value, profile, categories=categories)
            except DataValidationError as exc:
                item = _failure(_envelope("volume_search" if size else "volume", profile), exc)
            item["input_position"] = position
            records.append(item)
            if self.client.stopped:
                reason = self.client.stopped
                break
        counts = Counter(r["status"] for r in records)
        errors = [e for r in records for e in r["errors"]]
        volumes = [v for r in records for v in (
            r["data"].get("candidates", []) if size else [r] if r["data"] else []
        )]
        status = "success"
        if errors or reason:
            status = "partial_success" if counts["success"] or counts["partial_success"] else "failed"
        metrics = self.client.stats - before
        summary = dict(
            source="google_books", run_id=uuid4().hex, started_at=started,
            finished_at=_now(), duration_seconds=monotonic() - start, status=status,
            requested_records=requested, processed_records=len(records),
            successful_records=counts["success"], failed_records=counts["failed"],
            partial_records=counts["partial_success"], duplicates=duplicates,
            volumes_found=len(volumes), unique_volumes=len({v["source_id"] for v in volumes}),
            isbn_matches=sum(v.get("isbn_match") in ("exact", "equivalent") for v in volumes),
            truncated=bool(reason) or any(r["truncated"] for r in records),
            stop_reason=reason, errors=errors,
            invalid_isbns=errors.count("invalid_input") if size else 0,
            repeated_volumes=len(volumes) - len({v["source_id"] for v in volumes})
            + sum(r.get("duplicates", 0) for r in records),
            quality_issues=dict(Counter(q for r in records for q in r["quality_issues"])),
        )
        for name in ("http_attempts", "retry_count", "http_success", "http_failed",
                     "transport_errors", "pages_processed", "search_calls",
                     "detail_calls", "isbn_calls"):
            summary[name] = metrics[name]
        get_logger(__name__).info("GoogleBooks batch status=%s stop=%s", status, reason)
        return {"records": records, "summary": summary}
