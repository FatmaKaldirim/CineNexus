"""Bounded collection of raw Open Library records with source metadata."""

from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from time import monotonic
from types import TracebackType
from typing import Self, Unpack
from uuid import uuid4

from etl.clients.open_library_client import (
    BookSearch,
    HTTPUsage,
    JSONObject,
    OpenLibraryBudgetError,
    OpenLibraryClient,
    OpenLibraryPage,
    bounded_int,
)
from etl.config import Config
from etl.utils.exceptions import (
    APIConnectionError,
    APIError,
    APIRetryExhaustedError,
    APITimeoutError,
    DataValidationError,
)
from etl.utils.file_utils import RawJSONStore, safe_json_name
from etl.utils.isbn_utils import isbn10_to_isbn13, normalize_isbn
from etl.utils.logger import get_logger
from etl.utils.open_library_identifiers import (
    normalize_image_id,
    normalize_olid,
    reference_ids,
    reference_value,
    source_languages,
    source_text,
)
from etl.utils.security import safe_label

type Envelope = dict[str, object]

_SOURCE = "open_library"
_PROFILES = {
    "basic": (),
    "standard": ("editions", "authors"),
    "full": ("editions", "edition_details", "authors"),
}
_CATEGORIES = ("editions", "edition_details", "authors", "author_works")
_ENDPOINTS = {
    "work": "/works/{work_id}.json",
    "edition": "/books/{edition_id}.json",
    "author": "/authors/{author_id}.json",
    "editions": "/works/{work_id}/editions.json",
    "author_works": "/authors/{author_id}/works.json",
    "isbn": "/isbn/{isbn}.json",
    "search": "/search.json",
}
_FOLDERS = {"work": "works", "edition": "editions", "author": "authors",
            "search": "searches", "run": "runs"}
_MAX_BATCH_INPUTS = 1000


def _utc() -> str:
    return datetime.now(UTC).isoformat()


def _profile(
    profile: str | None, categories: Sequence[str] | None
) -> tuple[str, tuple[str, ...]]:
    name = Config.OPEN_LIBRARY_DEFAULT_EXTRACTION_PROFILE if profile is None else profile
    if isinstance(name, str) and name in _PROFILES and categories is None:
        return name, _PROFILES[name]
    if (
        name != "custom" or not isinstance(categories, Sequence)
        or isinstance(categories, (str, bytes))
        or len(categories) > len(_CATEGORIES)
        or any(category not in _CATEGORIES for category in categories)
    ):
        raise DataValidationError("Supply a valid Open Library profile and custom categories.")
    selected = set(categories)
    if "edition_details" in selected:
        selected.add("editions")
    return name, tuple(category for category in _CATEGORIES if category in selected)


def _flag(value: bool, name: str) -> None:
    if type(value) is not bool:
        raise DataValidationError(f"{name} must be a boolean.")


def _issue(section: str, identifier: str | None, error: APIError | None) -> dict:
    return {
        "source": _SOURCE, "category": section, "source_id": identifier,
        "endpoint": _ENDPOINTS[section],
        "error_class": type(error).__name__ if error else "DataValidationError",
        "error_code": error.error_code if error else "INVALID_SOURCE_ID",
        "http_status": error.status_code if error else None,
        "attempts": error.attempt if error else 0,
        "message": safe_label(error.message) if error else "Invalid source identifier.",
        "timestamp": _utc(),
    }


def _terminal(error: APIError) -> bool:
    return (
        isinstance(error, (OpenLibraryBudgetError, APIRetryExhaustedError,
                           APIConnectionError, APITimeoutError))
        or error.status_code in {401, 403, 429}
        or (error.status_code is not None and error.status_code >= 500)
    )


def _read_images(values: object) -> tuple[list[str], int]:
    if not isinstance(values, list):
        return [], int(values is not None)
    images: dict[str, None] = {}
    invalid = 0
    for item in values:
        try:
            images[normalize_image_id(item)] = None
        except DataValidationError:
            invalid += 1
    return list(images), invalid



def book_access_status(data: Mapping[str, object]) -> str:
    """Describe explicit source signals without following preview or loan links."""
    status = data.get("ebook_access")
    if status == "public":
        return "open_access"
    if status == "borrowable":
        return "borrowable"
    if data.get("preview") == "full":
        return "preview_available"
    if status == "no_ebook" or data.get("preview") == "noview":
        return "bibliographic_only"
    return "unknown"


def _quality(data: JSONObject, entity: str) -> dict[str, int]:
    issues: Counter[str] = Counter()
    label = "name" if entity == "author" else "title"
    if not source_text(data.get(label)):
        issues[f"missing_{label}"] += 1
    image_field = "photos" if entity == "author" else "covers"
    images, invalid = _read_images(data.get(image_field))
    if not images:
        issues[f"missing_{image_field}"] += 1
    if invalid:
        issues[f"invalid_{image_field}"] += invalid
    if entity == "author":
        if not source_text(data.get("bio")):
            issues["missing_bio"] += 1
        return dict(issues)

    for field_name, kind in (("authors", "author"), ("works", "work")):
        if field_name == "works" and entity != "edition":
            continue
        values = data.get(field_name)
        if values is None or values == []:
            issues[f"missing_{field_name}"] += 1
            continue
        if not isinstance(values, list):
            issues[f"invalid_{field_name}"] += 1
            continue
        seen = set()
        for item in values:
            try:
                identifier = normalize_olid(reference_value(item, kind), kind)
            except DataValidationError:
                issues[f"invalid_{kind}_id"] += 1
            else:
                if identifier in seen:
                    issues[f"duplicate_{kind}_id"] += 1
                seen.add(identifier)

    date_field = "publish_date" if entity == "edition" else "first_publish_date"
    date = data.get(date_field)
    if date is None or date == "":
        issues[f"missing_{date_field}"] += 1
    elif not isinstance(date, str) or not any(char.isdigit() for char in date):
        issues[f"ambiguous_{date_field}"] += 1
    if not source_text(data.get("description")):
        issues["missing_description"] += 1
    if entity == "edition":
        if not source_languages(data.get("languages")):
            issues["missing_language"] += 1
        page_count = data.get("number_of_pages")
        if page_count is not None and (type(page_count) is not int or page_count <= 0):
            issues["invalid_page_count"] += 1
        seen_isbns = set()
        for name, length in (("isbn_10", 10), ("isbn_13", 13)):
            values = data.get(name, [])
            if not isinstance(values, list):
                issues["invalid_isbn"] += 1
                continue
            for value in values:
                try:
                    isbn = normalize_isbn(value)
                    if len(isbn) != length:
                        raise DataValidationError("Unexpected source ISBN length.")
                except DataValidationError:
                    issues["invalid_isbn"] += 1
                    continue
                if isbn in seen_isbns:
                    issues["duplicate_isbn"] += 1
                seen_isbns.add(isbn)
        if not data.get("isbn_10") and not data.get("isbn_13"):
            issues["missing_isbn"] += 1
    return dict(issues)


@dataclass
class _Run:
    usage: HTTPUsage
    run_id: str = field(default_factory=lambda: uuid4().hex)
    started_at: str = field(default_factory=_utc)
    started: float = field(default_factory=monotonic)
    cache: dict[tuple[str, str], JSONObject] = field(default_factory=dict)
    observed: dict[str, set[str]] = field(
        default_factory=lambda: {entity: set() for entity in ("work", "edition", "author")}
    )
    halt: bool = False
    pages: int = 0
    duplicates: int = 0
    invalid: int = 0
    candidates: int = 0
    initial_http: dict[str, int] = field(init=False)

    def __post_init__(self) -> None:
        self.initial_http = self.usage.as_dict()

    def http_summary(self) -> dict[str, int]:
        return {
            key: value if key == "http_attempt_budget" else value - self.initial_http[key]
            for key, value in self.usage.as_dict().items()
        }

    def remember(self, entity: str, identifier: str, value: JSONObject) -> None:
        self.observed[entity].add(identifier)
        if len(self.cache) < self.usage.limit:
            self.cache[entity, identifier] = value


@dataclass
class _Record:
    entity: str
    identifier: str | None
    profile: str
    section: str
    data: JSONObject = field(default_factory=dict)
    errors: list[dict] = field(default_factory=list)
    categories: dict[str, str] = field(default_factory=dict)
    quality: Counter[str] = field(default_factory=Counter)
    relations: dict[str, dict[str, None]] = field(
        default_factory=lambda: {entity: {} for entity in ("work", "edition", "author")}
    )
    truncated: bool = False
    requested_language: str | None = None
    query: dict[str, str] | None = None
    page_metadata: dict[str, list[dict]] = field(default_factory=dict)
    limits: dict[str, int] = field(default_factory=dict)
    languages: dict[str, None] = field(default_factory=dict)

    def describe(self, run: _Run) -> Envelope:
        return {
            "source": _SOURCE, "entity_type": self.entity, "source_id": self.identifier,
            "fetched_at": _utc(), "run_id": run.run_id,
            "extraction_profile": self.profile, "endpoint_category": self.section,
            "endpoint": _ENDPOINTS[self.section],
            "query": self.query, "requested_language": self.requested_language,
            "source_languages": list(self.languages),
            "related_work_ids": list(self.relations["work"]),
            "related_edition_ids": list(self.relations["edition"]),
            "related_author_ids": list(self.relations["author"]),
            "status": (
                "failed" if self.entity not in self.data
                else "partial_success" if self.errors else "success"
            ),
            "data": self.data, "errors": self.errors,
            "category_status": self.categories, "quality_issues": dict(self.quality),
            "truncated": self.truncated, "selected_limits": self.limits,
            "pagination": self.page_metadata,
        }

    def add_relations(self, entity: str, identifiers: Iterable[str]) -> None:
        self.relations[entity].update(dict.fromkeys(identifiers))

    def inspect(self, data: JSONObject, entity: str) -> None:
        self.quality.update(_quality(data, entity))
        self.add_relations("author", reference_ids(data.get("authors"), "author"))
        self.add_relations("work", reference_ids(data.get("works"), "work"))
        for name in ("languages", "original_languages"):
            self.languages.update(dict.fromkeys(source_languages(data.get(name))))


class OpenLibraryExtractor:
    """Collect records in memory using an owned or supplied client."""

    def __init__(self, client: OpenLibraryClient | None = None) -> None:
        self._owns_client = client is None
        self.client = OpenLibraryClient() if client is None else client
        self._closed = False
        self.logger = get_logger(__name__)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None,
        exc_value: BaseException | None, traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Retire the extractor and close a client created here."""
        if not self._closed:
            self._closed = True
            if self._owns_client:
                self.client.close()

    def _collection(self) -> AbstractContextManager[HTTPUsage]:
        if self._closed:
            raise RuntimeError("The Open Library extractor is closed.")
        return self.client.collection()

    def _finish(self, record: _Record, run: _Run) -> Envelope:
        output = record.describe(run)
        status = output["status"]
        log = self.logger.info if status == "success" else self.logger.warning
        log("source=OpenLibrary entity=%s id=%s status=%s",
            record.entity, record.identifier, status)
        return output

    def _capture[Result](
        self, record: _Record, run: _Run, category: str, section: str,
        identifier: str | None, fetch: Callable[[], Result],
    ) -> Result | None:
        if run.halt or run.usage.exhausted:
            record.truncated = True
            record.categories[category] = "skipped"
            if category == record.entity:
                record.errors.append(_issue(section, identifier, OpenLibraryBudgetError(
                    "Open Library collection stopped before this operation."
                )))
            return None
        try:
            result = fetch()
        except APIError as error:
            record.errors.append(_issue(section, identifier, error))
            record.categories[category] = "failed"
            if _terminal(error):
                run.halt = True
                record.truncated = True
            return None
        record.categories[category] = "success"
        return result

    def _detail(
        self, record: _Record, run: _Run, entity: str, identifier: str, category: str
    ) -> JSONObject | None:
        if (cached := run.cache.get((entity, identifier))) is not None:
            record.categories[category] = "success"
            return cached
        getters = {"work": self.client.get_work, "edition": self.client.get_edition,
                   "author": self.client.get_author}
        result = self._capture(record, run, category, entity, identifier,
                               lambda: getters[entity](identifier))
        if result is not None:
            run.remember(entity, identifier, result)
        return result

    def _list(
        self, record: _Record, run: _Run, category: str, section: str, entity: str,
        fetch: Callable[[], Iterator[OpenLibraryPage]], identifier: str | None = None,
    ) -> list[tuple[int, str, JSONObject]] | None:
        selected: list[tuple[int, str, JSONObject]] = []

        def collect() -> None:
            for page in fetch():
                run.pages += 1
                run.duplicates += page.duplicates
                run.invalid += page.invalid
                if page.invalid:
                    record.quality[f"invalid_{entity}_id"] += page.invalid
                selected.extend(page.records)
                run.observed[entity].update(key for _, key, _ in page.records)
                record.truncated |= page.truncated
                record.page_metadata.setdefault(category, []).append({
                    "offset": page.offset, "total": page.total,
                    "total_exact": page.total_exact, "duplicates": page.duplicates,
                    "invalid": page.invalid, "has_more": page.has_more,
                    "truncated": page.truncated,
                })

        self._capture(record, run, category, section, identifier, collect)
        if category in record.page_metadata or record.categories[category] == "success":
            if record.categories[category] == "failed":
                record.categories[category] = "partial_success"
                record.truncated = True
            return selected
        return None

    def _details(
        self, record: _Record, run: _Run, entity: str, identifiers: list[str], category: str
    ) -> None:
        data: list[JSONObject] = []
        outcomes: set[str] = set()
        for identifier in identifiers:
            item = self._detail(record, run, entity, identifier, category)
            outcomes.add(record.categories[category])
            if item is not None:
                record.inspect(item, entity)
                data.append(item)
        if data or not identifiers:
            record.data[category] = data
        record.categories[category] = self._category_status(outcomes, bool(data))

    @staticmethod
    def _category_status(outcomes: set[str], has_data: bool) -> str:
        if len(outcomes) > 1:
            return "partial_success" if has_data else "failed"
        return next(iter(outcomes), "success")



    def _work(
        self, identifier: str, run: _Run, profile: str, categories: tuple[str, ...]
    ) -> Envelope:
        record = _Record("work", identifier, profile, "work")
        max_editions = Config.OPEN_LIBRARY_MAX_EDITIONS
        max_authors = Config.OPEN_LIBRARY_MAX_AUTHORS
        max_author_works = Config.OPEN_LIBRARY_MAX_AUTHOR_WORKS
        if profile == "standard":
            max_editions = min(max_editions, 10)
            max_authors = min(max_authors, 2)
        record.limits.update(
            max_pages=Config.OPEN_LIBRARY_MAX_PAGES, max_editions=max_editions,
            max_authors=max_authors, max_author_works=max_author_works,
            max_http_attempts=run.usage.limit,
        )
        work = self._detail(record, run, "work", identifier, "work")
        if work is None:
            return self._finish(record, run)
        record.data["work"] = work
        record.inspect(work, "work")
        covers, _ = _read_images(work.get("covers"))
        record.data["cover_references"] = covers
        author_ids = list(record.relations["author"])
        edition_ids: list[str] = []
        if "editions" in categories:
            editions = self._list(
                record, run, "editions", "editions", "edition",
                lambda: self.client.iter_work_editions(
                    identifier, limit=min(5, max_editions), max_editions=max_editions
                ),
                identifier,
            )
            if editions is not None:
                record.data["editions"] = [item for _, _, item in editions]
                edition_ids = [edition_id for _, edition_id, _ in editions]
                record.add_relations("edition", edition_ids)
                for _, _, edition in editions:
                    work_ids = reference_ids(edition.get("works"), "work")
                    if work_ids and identifier not in work_ids:
                        record.quality["conflicting_work_edition_link"] += 1
                    record.inspect(edition, "edition")
        if "edition_details" in categories:
            if "editions" in record.data:
                self._details(record, run, "edition", edition_ids, "edition_details")
            else:
                record.categories["edition_details"] = "skipped"
        if "authors" in categories or "author_works" in categories:
            record.truncated |= len(author_ids) > max_authors
            author_ids = author_ids[:max_authors]
        if "authors" in categories:
            self._details(record, run, "author", author_ids, "authors")
        if "author_works" in categories:
            works: JSONObject = {}
            statuses = set()
            for author_id in author_ids:
                category = f"author_works:{author_id}"
                collected = self._author_pages(record, run, author_id, category, max_author_works)
                statuses.add(record.categories[category])
                if collected is not None:
                    works[author_id] = collected
            if works or not author_ids:
                record.data["author_works"] = works
            record.categories["author_works"] = self._category_status(statuses, bool(works))
        record.relations["work"].pop(identifier, None)
        return self._finish(record, run)

    def extract_work(
        self, work_id: str, profile: str | None = None, *,
        categories: Sequence[str] | None = None,
    ) -> Envelope:
        """Collect a required Work and optional profile categories in one bounded run."""
        identifier = normalize_olid(work_id, "work")
        name, selection = _profile(profile, categories)
        with self._collection() as usage:
            return self._work(identifier, _Run(usage), name, selection)

    def _edition(
        self, identifier: str, run: _Run, *,
        include_work: bool = False, include_authors: bool = False, isbn: bool = False,
    ) -> Envelope:
        profile = "custom" if include_work or include_authors else "basic"
        record = _Record("edition", None if isbn else identifier, profile,
                         "isbn" if isbn else "edition")
        limit = Config.OPEN_LIBRARY_MAX_EDITIONS
        record.limits.update(max_related_works=limit,
                             max_authors=Config.OPEN_LIBRARY_MAX_AUTHORS,
                             max_http_attempts=run.usage.limit)
        if isbn:
            record.query = {"isbn": identifier}
            edition = self._capture(record, run, "edition", "isbn", identifier,
                                    lambda: self.client.get_book_by_isbn(identifier))
            if edition is not None:
                record.identifier = normalize_olid(edition.get("key"), "edition")
                run.remember("edition", record.identifier, edition)
        else:
            edition = self._detail(record, run, "edition", identifier, "edition")
        if edition is None:
            return self._finish(record, run)
        record.data["edition"] = edition
        record.inspect(edition, "edition")
        if include_work:
            works = list(record.relations["work"])
            record.truncated |= len(works) > limit
            self._details(record, run, "work", works[:limit], "works")
        if include_authors:
            maximum = Config.OPEN_LIBRARY_MAX_AUTHORS
            authors = list(record.relations["author"])
            record.truncated |= len(authors) > maximum
            self._details(record, run, "author", authors[:maximum], "authors")
        return self._finish(record, run)

    def extract_edition(
        self, edition_id: str, include_work: bool = False, include_authors: bool = False
    ) -> Envelope:
        """Collect an edition with optional linked works and authors."""
        identifier = normalize_olid(edition_id, "edition")
        _flag(include_work, "include_work")
        _flag(include_authors, "include_authors")
        with self._collection() as usage:
            return self._edition(identifier, _Run(usage), include_work=include_work,
                                 include_authors=include_authors)

    def extract_by_isbn(
        self, isbn: str, include_work: bool = True, include_authors: bool = False
    ) -> Envelope:
        """Look up a valid ISBN and preserve the returned Edition identity."""
        identifier = normalize_isbn(isbn)
        _flag(include_work, "include_work")
        _flag(include_authors, "include_authors")
        with self._collection() as usage:
            return self._edition(identifier, _Run(usage), isbn=True,
                                 include_work=include_work, include_authors=include_authors)

    def _author_pages(
        self, record: _Record, run: _Run, author_id: str, category: str, maximum: int
    ) -> list[JSONObject] | None:
        matches = self._list(
            record, run, category, "author_works", "work",
            lambda: self.client.iter_author_works(
                author_id, limit=min(10, maximum), max_works=maximum,
            ),
            author_id,
        )
        if matches is None:
            return None
        record.add_relations("work", (work_id for _, work_id, _ in matches))
        return [item for _, _, item in matches]

    def _author(
        self, identifier: str, run: _Run, *, max_works: int | None = None
    ) -> Envelope:
        profile = "basic" if max_works is None else "custom"
        record = _Record("author", identifier, profile, "author")
        record.limits["max_http_attempts"] = run.usage.limit
        author = self._detail(record, run, "author", identifier, "author")
        if author is not None:
            record.data["author"] = author
            record.inspect(author, "author")
            photos, _ = _read_images(author.get("photos"))
            record.data["photo_references"] = photos
            if max_works is not None:
                record.limits.update(max_works=max_works, max_pages=Config.OPEN_LIBRARY_MAX_PAGES)
                matches = self._author_pages(record, run, identifier, "works", max_works)
                if matches is not None:
                    record.data["works"] = matches
        return self._finish(record, run)

    def extract_author(
        self, author_id: str, include_works: bool = False, max_works: int | None = None
    ) -> Envelope:
        """Collect an author and optionally a bounded list of the author's Works."""
        identifier = normalize_olid(author_id, "author")
        _flag(include_works, "include_works")
        maximum = Config.OPEN_LIBRARY_MAX_AUTHOR_WORKS
        count = bounded_int(maximum if max_works is None else max_works, "max_works", maximum)
        with self._collection() as usage:
            return self._author(identifier, _Run(usage), max_works=count if include_works else None)

    def extract_book_candidates(
        self, *, max_results: int = 10, **search: Unpack[BookSearch]
    ) -> Envelope:
        """Collect ranked search candidates while keeping their raw source documents."""
        params = self.client.book_search_params(**search)
        bounded_int(max_results, "max_results", 100 * Config.OPEN_LIBRARY_MAX_PAGES)
        with self._collection() as usage:
            run = _Run(usage)
            record = _Record("search", None, "basic", "search")
            record.query = {
                name: safe_label(str(value)) for name, value in params.items() if name != "fields"
            }
            record.requested_language = str(params["lang"])
            record.limits.update(max_results=max_results, max_pages=Config.OPEN_LIBRARY_MAX_PAGES,
                                 max_http_attempts=usage.limit)
            self.logger.info("source=OpenLibrary category=book_search status=started")
            matches = self._list(
                record, run, "search", "search", "work",
                lambda: self.client.iter_book_pages(max_results=max_results, **search),
            )
            if matches is not None:
                candidates = []
                for rank, identifier, data in matches:
                    authors = reference_ids(data.get("author_key"), "author")
                    languages = source_languages(data.get("language"))
                    if not source_text(data.get("title")):
                        record.quality["missing_title"] += 1
                    if not authors:
                        record.quality["missing_author_id"] += 1
                    record.add_relations("work", [identifier])
                    record.add_relations("author", authors)
                    record.add_relations("edition", reference_ids(data.get("edition_key"), "edition"))
                    record.languages.update(dict.fromkeys(languages))
                    candidates.append({"work_id": identifier, "source_rank": rank,
                                       "author_ids": authors,
                                       "access_status": book_access_status(data), "raw": data})
                run.candidates = len(candidates)
                record.data["search"] = {"candidates": candidates}
            result = self._finish(record, run)
            result["summary"] = self._summary(run, [result], requested=1)
            return result

    @staticmethod
    def _summary(
        run: _Run, records: list[Envelope], *, requested: int | None, truncated: bool = False
    ) -> dict:
        statuses = Counter(record["status"] for record in records)
        success, partial, failed = (statuses[status] for status in
                                    ("success", "partial_success", "failed"))
        return {
            "source": _SOURCE, "entity_type": "run", "run_id": run.run_id,
            "started_at": run.started_at, "finished_at": _utc(),
            "status": (
                "failed" if failed and not success and not partial
                else "partial_success" if partial or failed or truncated
                else "completed"
            ),
            "requested_records": requested, "processed_records": len(records),
            "successful_records": success, "partial_records": partial, "failed_records": failed,
            "work_count": len(run.observed["work"]), "edition_count": len(run.observed["edition"]),
            "author_count": len(run.observed["author"]), "search_results": run.candidates,
            "processed_pages": run.pages, "duplicates_skipped": run.duplicates,
            "invalid_ids": run.invalid, "duration_seconds": round(monotonic() - run.started, 6),
            "truncated": truncated or any(record["truncated"] for record in records),
            "limited_records": sum(bool(record["truncated"]) for record in records),
            "errors": [error for record in records for error in record["errors"]],
            **run.http_summary(),
        }

    def _batch(
        self, entity: str, identifiers: Iterable[str], maximum: int,
        collect: Callable[[str, _Run], Envelope], *, isbn: bool = False,
    ) -> dict:
        if isinstance(identifiers, (str, bytes, Mapping)):
            raise DataValidationError("Batch collection requires an iterable of identifiers.")
        requested = len(identifiers) if isinstance(identifiers, Sequence) else None
        with self._collection() as usage:
            run = _Run(usage)
            self.logger.info("source=OpenLibrary entity=%s batch=%s status=started", entity, run.run_id)
            records = []
            seen = set()
            truncated = False
            consumed = 0
            for position, value in enumerate(islice(identifiers, _MAX_BATCH_INPUTS + 1)):
                if position == _MAX_BATCH_INPUTS:
                    truncated = True
                    break
                consumed += 1
                try:
                    key = normalize_isbn(value) if isbn else normalize_olid(value, entity)
                except DataValidationError:
                    key = None
                if key is not None:
                    comparison = isbn10_to_isbn13(key) if isbn and len(key) == 10 else key
                    if comparison in seen:
                        run.duplicates += 1
                        continue
                    seen.add(comparison)
                if len(records) >= maximum or usage.exhausted or run.halt:
                    truncated = True
                    break
                if key is None:
                    run.invalid += 1
                    section = "isbn" if isbn else entity
                    record = _Record(entity, None, "basic", section)
                    record.errors.append(_issue(section, None, None))
                    records.append(self._finish(record, run))
                else:
                    records.append(collect(key, run))
            else:
                if requested is None:
                    requested = consumed
            summary = self._summary(run, records, requested=requested, truncated=truncated)
            self.logger.info("source=OpenLibrary entity=%s batch=%s status=%s attempts=%d",
                             entity, run.run_id, summary["status"], summary["http_attempts"])
            return {"records": records, "summary": summary}

    def extract_works(
        self, work_ids: Iterable[str], profile: str = "basic", *,
        categories: Sequence[str] | None = None, max_works: int | None = None,
    ) -> dict:
        """Collect unique Works using one run budget and a bounded detail cache."""
        name, selected = _profile(profile, categories)
        limit = Config.OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN
        maximum = bounded_int(limit if max_works is None else max_works, "max_works", limit)
        return self._batch("work", work_ids, maximum,
                           lambda identifier, run: self._work(identifier, run, name, selected))

    def extract_editions(
        self, edition_ids: Iterable[str], *, max_editions: int | None = None
    ) -> dict:
        """Collect unique Edition records with no optional detail requests."""
        limit = Config.OPEN_LIBRARY_MAX_EDITIONS
        maximum = bounded_int(limit if max_editions is None else max_editions, "max_editions", limit)
        return self._batch("edition", edition_ids, maximum, self._edition)

    def extract_authors(
        self, author_ids: Iterable[str], *, max_authors: int | None = None
    ) -> dict:
        """Collect unique Author records with no automatic Works requests."""
        limit = Config.OPEN_LIBRARY_MAX_AUTHORS
        maximum = bounded_int(limit if max_authors is None else max_authors, "max_authors", limit)
        return self._batch("author", author_ids, maximum, self._author)

    def extract_books_by_isbns(
        self, isbns: Iterable[str], *, max_books: int | None = None
    ) -> dict:
        """Collect Edition records by ISBN with equivalent ISBN forms deduplicated."""
        limit = Config.OPEN_LIBRARY_MAX_EDITIONS
        maximum = bounded_int(limit if max_books is None else max_books, "max_books", limit)
        return self._batch("edition", isbns, maximum, isbn=True,
                           collect=lambda identifier, run: self._edition(identifier, run, isbn=True))

    @staticmethod
    def write_record(record: Mapping[str, object], store: RawJSONStore) -> Path:
        """Explicitly save an authorized envelope or summary in a trusted store."""
        entity = record.get("entity_type")
        if not isinstance(entity, str) or entity not in _FOLDERS or record.get("source") != _SOURCE:
            raise DataValidationError("A supported Open Library envelope is required.")
        identifier = record.get("source_id")
        if identifier is not None:
            identifier = normalize_olid(identifier, entity)
        profile = record.get("extraction_profile", "summary")
        if profile not in (*_PROFILES, "custom", "summary"):
            raise DataValidationError("Invalid Open Library file profile.")
        name = safe_json_name(str(identifier or entity), profile, uuid4().hex)
        return store.write_json(Path(_FOLDERS[entity]) / name, dict(record))
