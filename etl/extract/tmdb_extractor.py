"""Collect raw TMDb records and preserve provenance and partial results."""

from collections.abc import Callable, Iterable, Mapping, Sized
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from math import isfinite
from time import monotonic
from typing import TypedDict, Unpack
from uuid import uuid4

from etl.clients.tmdb_client import (
    MOVIE_APPEND_SECTIONS,
    DiscoverValue,
    JSONObject,
    TMDbClient,
    is_movie_append_payload,
    is_tmdb_id,
)
from etl.config import Config
from etl.utils.exceptions import (
    APIError,
    APIRetryExhaustedError,
    ConfigurationError,
    DataValidationError,
)
from etl.utils.security import safe_label

_MOVIE_PATH = "/movie/{movie_id}"
_MOVIE_COMPONENTS = {
    "credits": ("get_movie_credits", "/credits"),
    "keywords": ("get_movie_keywords", "/keywords"),
    "external_ids": ("get_movie_external_ids", "/external_ids"),
    "watch_providers": ("get_movie_watch_providers", "/watch/providers"),
    "images": ("get_movie_images", "/images"),
    "videos": ("get_movie_videos", "/videos"),
    "similar": ("get_movie_similar", "/similar"),
    "recommendations": ("get_movie_recommendations", "/recommendations"),
    "release_dates": ("get_movie_release_dates", "/release_dates"),
    "translations": ("get_movie_translations", "/translations"),
}
_PROFILES = {
    "basic": ("external_ids",),
    "standard": ("credits", "keywords", "external_ids", "watch_providers"),
    "full": tuple(_MOVIE_COMPONENTS),
}


class ExtractionIssue(TypedDict):
    source: str
    category: str
    source_id: int | None
    error_type: str
    status_code: int | None
    attempts: int | None
    retry_after: float | None
    message: str
    fetched_at: str


class ExtractionRecord(TypedDict):
    source: str
    entity_type: str
    source_id: int | None
    fetched_at: str
    language: str
    region: str
    extraction_profile: str | None
    endpoint_categories: dict[str, str]
    status: str
    stop_reason: str | None
    http_attempts: int | None
    data: dict[str, JSONObject]
    errors: list[ExtractionIssue]


class _ListOptions(TypedDict, total=False):
    start_page: int
    max_pages: int | None
    max_results: int | None
    with_details: bool
    profile: str | None
    max_movies: int | None


@dataclass(frozen=True)
class _Selection:
    profile: str
    categories: tuple[str, ...]
    append: bool


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(
        timespec="milliseconds"
    ).replace("+00:00", "Z")


def _movie_limit(value: int | None) -> int:
    limit = Config.ETL_INITIAL_MOVIE_LIMIT if value is None else value
    if not is_tmdb_id(limit):
        raise DataValidationError("max_movies must be a positive integer.")
    return limit


def _selection(
    profile: str | None, categories: Iterable[str] | None, append: bool | None
) -> _Selection:
    if append is not None and type(append) is not bool:
        raise DataValidationError("use_append_to_response must be a boolean.")
    use_append = (
        Config.TMDB_USE_APPEND_TO_RESPONSE if append is None else append
    )
    name = (
        Config.TMDB_DEFAULT_EXTRACTION_PROFILE if profile is None else profile
    )
    if not isinstance(name, str) or name not in _PROFILES:
        raise DataValidationError("Unknown TMDb extraction profile.")
    if categories is None:
        return _Selection(name, _PROFILES[name], use_append)
    if isinstance(categories, str):
        raise DataValidationError("categories must be a collection of names.")
    requested = set()
    for category in categories:
        if not isinstance(category, str) or (
            category != "details" and category not in _MOVIE_COMPONENTS
        ):
            raise DataValidationError("Unknown TMDb movie component.")
        requested.add(category)
    return _Selection(
        "custom", tuple(
            name for name in _MOVIE_COMPONENTS if name in requested
        ),
        use_append,
    )


def _issue(
    error: APIError | DataValidationError,
    category: str,
    source_id: int | None,
    attempts: int | None = None,
) -> ExtractionIssue:
    retry_after = error.retry_after if isinstance(error, APIError) else None
    if retry_after is not None and not isfinite(retry_after):
        retry_after = None
    return {
        "source": "tmdb",
        "category": category,
        "source_id": source_id,
        "error_type": type(error).__name__,
        "status_code": error.status_code if isinstance(
            error,
            APIError
        ) else None,
        "attempts": attempts,
        "retry_after": retry_after,
        "message": safe_label(str(error)),
        "fetched_at": _utc_now(),
    }


def _stop_reason(error: APIError) -> str | None:
    if error.status_code in {401, 403}:
        return "authentication"
    if isinstance(error, APIRetryExhaustedError):
        return "retry_deferred" if error.deferred else "retry_exhausted"
    if error.status_code == 429:
        return "rate_limited"
    return None


class TMDbExtractor:
    """Orchestrate synchronous, in-memory extraction through a TMDb client.

    The extractor closes clients it creates. An injected client stays owned by
    its caller. The extractor fetches person profiles only on explicit request.
    """

    def __init__(self, client: TMDbClient | None = None) -> None:
        self.client = TMDbClient() if client is None else client
        self._owns_client = client is None
        self._closed = False

    def __enter__(self) -> "TMDbExtractor":
        return self

    def __exit__(
        self,
        exc_type: object,
        exc: object,
        traceback: object
    ) -> None:
        self.close()

    def close(self) -> None:
        """Close only an owned client and retire the extractor."""
        if not self._closed:
            self._closed = True
            if self._owns_client:
                self.client.close()

    def _counter(self) -> int | None:
        if self._closed:
            raise RuntimeError("The TMDb extractor is closed.")
        count = getattr(self.client, "http_attempts", None)
        return count if type(count) is int else None

    def _attempts_since(self, before: int | None) -> int | None:
        after = self._counter()
        if before is None or after is None:
            return None
        return after - before

    def _record(
        self, entity: str, source_id: int | None, endpoints: dict[str, str],
        profile: str | None = None,
    ) -> ExtractionRecord:
        return {
            "source": "tmdb", "entity_type": entity, "source_id": source_id,
            "fetched_at": _utc_now(), "language": self.client.language,
            "region": self.client.region, "extraction_profile": profile,
            "endpoint_categories": endpoints, "status": "failed",
            "stop_reason": None, "http_attempts": None,
            "data": {}, "errors": [],
        }

    def _capture(
        self, record: ExtractionRecord, key: str,
        operation: Callable[[], JSONObject],
    ) -> JSONObject | None:
        before = self._counter()
        try:
            return operation()
        except APIError as error:
            attempts = self._attempts_since(before)
            record["errors"].append(_issue(
                error, key, record["source_id"],
                error.attempt if attempts is None else attempts,
            ))
            record["stop_reason"] = _stop_reason(error)
            return None

    def _collect(
        self,
        record: ExtractionRecord,
        tasks: Mapping[str, Callable[[], JSONObject]],
        *,
        required: str | None = None,
    ) -> None:
        for key, operation in tasks.items():
            if record["stop_reason"] is not None:
                break
            if key in record["data"]:
                continue
            payload = self._capture(record, key, operation)
            if payload is not None:
                record["data"][key] = payload
            elif key == required:
                break

    def _finish_record(
        self, record: ExtractionRecord, before: int | None
    ) -> ExtractionRecord:
        record["fetched_at"] = _utc_now()
        record["http_attempts"] = self._attempts_since(before)
        if record["data"]:
            status = "partial_success" if record["errors"] else "success"
            record["status"] = status
        return record

    def extract_movie(
        self, movie_id: int, *, profile: str | None = None,
        categories: Iterable[str] | None = None,
        use_append_to_response: bool | None = None,
    ) -> ExtractionRecord:
        """Collect one film with details as the required component."""
        selection = _selection(profile, categories, use_append_to_response)
        if not is_tmdb_id(movie_id):
            raise DataValidationError("movie_id must be a positive integer.")
        return self._extract_movie(movie_id, selection)

    def _extract_movie(
        self,
        movie_id: int,
        selection: _Selection
    ) -> ExtractionRecord:
        before = self._counter()
        endpoints = {"details": _MOVIE_PATH}
        tasks = {}
        for key in selection.categories:
            method, suffix = _MOVIE_COMPONENTS[key]
            endpoints[key] = _MOVIE_PATH + suffix
            tasks[key] = partial(getattr(self.client, method), movie_id)
        record = self._record("movie", movie_id, endpoints, selection.profile)
        appended = tuple(
            key for key in selection.categories
            if selection.append and key in MOVIE_APPEND_SECTIONS
        )
        details = self._capture(
            record, "details", partial(
                self.client.get_movie_details, movie_id,
                append_to_response=appended,
            )
        )
        if details is not None:
            record["data"]["details"] = {
                key: value for key, value in details.items()
                if key not in appended
            }
            for key in appended:
                part = details.get(key)
                if is_movie_append_payload(key, part):
                    record["data"][key] = part
            self._collect(record, tasks)
        return self._finish_record(record, before)

    def extract_movies(
        self, movie_ids: Iterable[int], *, profile: str | None = None,
        max_movies: int | None = None, categories: Iterable[str] | None = None,
        use_append_to_response: bool | None = None,
    ) -> dict[str, object]:
        """Collect unique film IDs up to the limit and return a run summary."""
        selection = _selection(profile, categories, use_append_to_response)
        limit = _movie_limit(max_movies)
        if isinstance(movie_ids, (str, bytes)):
            raise DataValidationError("movie_ids must be an iterable of IDs.")

        before = self._counter()
        started_at, started = _utc_now(), monotonic()
        run_id = uuid4().hex
        records = []
        errors: list[ExtractionIssue] = []
        seen: set[int] = set()
        duplicate_count = invalid_count = inspected = 0
        stop_reason = None
        requested = len(movie_ids) if isinstance(movie_ids, Sized) else None
        for movie_id in movie_ids:
            inspected += 1
            if not is_tmdb_id(movie_id):
                invalid_count += 1
                errors.append(_issue(
                    DataValidationError(
                        "movie_id must be a positive integer."
                    ),
                    "movie_id", None, 0,
                ))
                continue
            if movie_id in seen:
                duplicate_count += 1
                continue
            seen.add(movie_id)
            record = self._extract_movie(movie_id, selection)
            records.append(record)
            errors.extend(record["errors"])
            stop_reason = record["stop_reason"]
            if stop_reason is not None or len(records) == limit:
                break
        else:
            requested = inspected if requested is None else requested

        successful = sum(item["status"] == "success" for item in records)
        partial_count = sum(
            item["status"] == "partial_success" for item in records
        )
        failed = len(records) - successful - partial_count
        status = "completed"
        if stop_reason:
            status = "aborted"
        elif errors:
            has_data = successful or partial_count
            status = "partial_success" if has_data else "failed"
        return {
            "summary": {
                "source": "tmdb", "run_id": run_id, "started_at": started_at,
                "finished_at": _utc_now(), "status": status,
                "requested_movies": requested, "inspected_ids": inspected,
                "processed_movies": len(records),
                "successful_movies": successful,
                "partial_movies": partial_count, "failed_movies": failed,
                "duplicate_ids": duplicate_count, "invalid_ids": invalid_count,
                "http_attempts": self._attempts_since(before),
                "duration_seconds": monotonic() - started,
                "extraction_profile": selection.profile,
                "stop_reason": stop_reason, "errors": errors,
            },
            "records": records,
        }

    def _extract_list(
        self,
        kind: str,
        endpoint: str,
        fetch_page: Callable[..., JSONObject],
        *,
        start_page: int = 1,
        max_pages: int | None = None,
        max_results: int | None = None,
        with_details: bool = False,
        profile: str | None = None,
        max_movies: int | None = None,
        request_language: str | None = None,
        request_region: str | None = None,
    ) -> dict[str, object]:
        if type(with_details) is not bool:
            raise DataValidationError("with_details must be a boolean.")
        if profile is not None or with_details:
            _selection(profile, None, None)
        if max_movies is not None or with_details:
            _movie_limit(max_movies)
        result_limit = (
            _movie_limit(None) if max_results is None else max_results
        )
        pages = self.client.iter_pages(
            fetch_page, start_page=start_page, max_pages=max_pages,
            max_results=result_limit,
        )
        before = previous = self._counter()
        started_at, started = _utc_now(), monotonic()
        run_id = uuid4().hex
        results = []
        metadata = []
        errors = []
        stop_reason = None
        try:
            for page in pages:
                results.extend(page.results)
                metadata.append({
                    "data": page.metadata, "raw_count": page.raw_count,
                    "selected_count": len(page.results),
                    "duplicate_count": page.duplicate_count,
                })
                previous = self._counter()
        except APIError as error:
            errors.append(_issue(
                error, "pagination", None, self._attempts_since(previous)
            ))
            stop_reason = _stop_reason(error)

        ids = [row["id"] for row in results]
        details = None
        if with_details and ids and stop_reason is None:
            details = self.extract_movies(
                ids,
                profile=profile,
                max_movies=max_movies
            )
            stop_reason = details["summary"]["stop_reason"]
            errors.extend(details["summary"]["errors"])
        status = "completed"
        if stop_reason:
            status = "aborted"
        elif errors:
            status = "partial_success" if results else "failed"
        return {
            "summary": {
                "source": "tmdb", "run_id": run_id, "started_at": started_at,
                "finished_at": _utc_now(), "status": status, "list_type": kind,
                "endpoint": endpoint,
                "language": request_language or self.client.language,
                "region": request_region or self.client.region,
                "pages_collected": len(metadata),
                "selected_movies": len(ids),
                "http_attempts": self._attempts_since(before),
                "duration_seconds": monotonic() - started,
                "stop_reason": stop_reason,
                "errors": errors,
            },
            "pages": metadata, "results": results,
            "movie_ids": ids, "details": details,
        }

    def extract_popular_movies(
        self,
        **options: Unpack[_ListOptions]
    ) -> dict[str, object]:
        return self._extract_list(
            "popular", "/movie/popular", self.client.get_popular_movies,
            **options,
        )

    def extract_top_rated_movies(
        self, **options: Unpack[_ListOptions]
    ) -> dict[str, object]:
        return self._extract_list(
            "top_rated", "/movie/top_rated", self.client.get_top_rated_movies,
            **options,
        )

    def extract_upcoming_movies(
        self,
        **options: Unpack[_ListOptions]
    ) -> dict[str, object]:
        return self._extract_list(
            "upcoming", "/movie/upcoming", self.client.get_upcoming_movies,
            **options,
        )

    def extract_now_playing_movies(
        self, **options: Unpack[_ListOptions]
    ) -> dict[str, object]:
        return self._extract_list(
            "now_playing", "/movie/now_playing",
            self.client.get_now_playing_movies,
            **options,
        )

    def extract_trending_movies(
        self, time_window: str = "day", **options: Unpack[_ListOptions]
    ) -> dict[str, object]:
        if time_window not in ("day", "week"):
            raise DataValidationError("time_window must be day or week.")
        start = options.get("start_page", 1)
        if type(start) is not int or start != 1:
            raise DataValidationError(
                "TMDb trending only exposes the first page."
            )
        pages = options.get("max_pages")
        if pages is not None and (
            not is_tmdb_id(pages) or pages > Config.TMDB_API_PAGE_LIMIT
        ):
            raise DataValidationError(
                "max_pages must be a positive supported page limit."
            )

        def fetch(*, page: int) -> JSONObject:
            return self.client.get_trending_movies(time_window)

        options["max_pages"] = 1
        return self._extract_list(
            f"trending_{time_window}", "/trending/movie/{time_window}",
            fetch, **options,
        )

    def extract_discovered_movies(
        self, filters: Mapping[str, DiscoverValue] | None = None,
        **options: Unpack[_ListOptions],
    ) -> dict[str, object]:
        if isinstance(filters, Mapping) and "page" in filters:
            raise DataValidationError(
                "Use start_page to set the discovery page."
            )
        params = self.client.discover_params(filters)
        return self._extract_list(
            "discover", "/discover/movie", partial(
                self.client.discover_movies,
                filters
            ),
            request_language=params["language"],
            request_region=params["region"],
            **options,
        )

    def extract_searched_movies(
        self, query: str, *, year: int | None = None,
        include_adult: bool | None = None, **options: Unpack[_ListOptions],
    ) -> dict[str, object]:
        return self._extract_list(
            "search", "/search/movie",
            partial(
                self.client.search_movies,
                query,
                year=year,
                include_adult=include_adult
            ),
            **options,
        )

    def _reference(
        self, entity: str, entity_id: int | None, tasks: Mapping[
            str,
            Callable[[], JSONObject]
        ],
        endpoints: dict[str, str], *, required: str,
    ) -> ExtractionRecord:
        before = self._counter()
        record = self._record(entity, entity_id, endpoints)
        self._collect(record, tasks, required=required)
        return self._finish_record(record, before)

    def extract_person(self, person_id: int) -> ExtractionRecord:
        return self._reference(
            "person", person_id,
            {
                "details": partial(self.client.get_person_details, person_id),
                "movie_credits": partial(
                    self.client.get_person_movie_credits,
                    person_id
                ),
                "external_ids": partial(
                    self.client.get_person_external_ids,
                    person_id
                ),
                "images": partial(self.client.get_person_images, person_id),
            },
            {
                "details": "/person/{person_id}",
                "movie_credits": "/person/{person_id}/movie_credits",
                "external_ids": "/person/{person_id}/external_ids",
                "images": "/person/{person_id}/images",
            },
            required="details",
        )

    def extract_collection(self, collection_id: int) -> ExtractionRecord:
        return self._reference(
            "collection", collection_id,
            {
                "details": partial(
                    self.client.get_collection_details,
                    collection_id
                ),
                "images": partial(
                    self.client.get_collection_images,
                    collection_id
                ),
            },
            {
                "details": "/collection/{collection_id}",
                "images": "/collection/{collection_id}/images"
            },
            required="details",
        )

    def extract_company(self, company_id: int) -> ExtractionRecord:
        return self._reference(
            "company", company_id,
            {
                "details": partial(
                    self.client.get_company_details,
                    company_id
                ),
                "images": partial(self.client.get_company_images, company_id),
            },
            {
                "details": "/company/{company_id}",
                "images": "/company/{company_id}/images"
            },
            required="details",
        )

    def extract_movie_genres(self) -> ExtractionRecord:
        return self._reference(
            "genres", None, {"genres": self.client.get_movie_genres},
            {"genres": "/genre/movie/list"}, required="genres",
        )

    def extract_watch_providers(self) -> ExtractionRecord:
        return self._reference(
            "providers", None,
            {
                "providers": self.client.get_movie_provider_list,
                "regions": self.client.get_watch_provider_regions,
            },
            {
                "providers": "/watch/providers/movie",
                "regions": "/watch/providers/regions"
            },
            required="providers",
        )


def run_live_smoke() -> dict[str, object]:
    """Return an opt-in, bounded read-only TMDb verification summary."""
    if not Config.TMDB_LIVE_TEST_ENABLED:
        return {
            "status": "skipped",
            "reason": "TMDB_LIVE_TEST_ENABLED is false."
        }
    if Config.TMDB_BASE_URL.rstrip("/") != "https://api.themoviedb.org/3":
        raise ConfigurationError(
            "Live verification needs the official TMDb v3 URL."
        )
    from etl.extract.tmdb_smoke import verify_tmdb

    budget = min(Config.TMDB_LIVE_TEST_MAX_REQUESTS, 20)
    with TMDbClient(max_http_attempts=budget) as client:
        with TMDbExtractor(client) as extractor:
            checks = verify_tmdb(extractor)
        return {
            "source": "tmdb",
            "status": (
                "success" if all(check["status"] == "success"
                                 for check in checks.values()) else "failed"
            ),
            "http_attempt_budget": budget,
            "http_attempts": client.http_attempts,
            "http_retries": client.http_retries,
            "checks": checks,
        }


if __name__ == "__main__":
    import json
    import sys

    try:
        result = run_live_smoke()
    except ConfigurationError as error:
        result = {"status": "failed", "reason": safe_label(str(error))}
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result["status"] in {"success", "skipped"} else 1)
