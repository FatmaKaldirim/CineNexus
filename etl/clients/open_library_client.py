"""Public Open Library endpoints over the shared CineNexus transport."""

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from itertools import islice
from threading import RLock
from typing import TypedDict, Unpack
from unicodedata import category
from urllib.parse import urlsplit

from requests import PreparedRequest, Response, Session

from etl.clients.base_client import BaseClient, JSONValue, _RequestOptions
from etl.config import Config
from etl.utils.exceptions import (
    APIError,
    APIHTTPError,
    APIResponseError,
    APIUnsafeURLError,
    ConfigurationError,
    DataValidationError,
)
from etl.utils.isbn_utils import normalize_isbn
from etl.utils.open_library_identifiers import (
    normalize_image_id,
    normalize_olid,
    search_language,
    source_language,
)
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

type JSONObject = dict[str, JSONValue]
type Query = dict[str, str | int]

MAX_PAGE_SIZE = 100
MAX_OFFSET = 999
MAX_BIBKEYS = 20

_DEFAULT_FIELDS = (
    "key", "title", "subtitle", "author_name", "author_key",
    "first_publish_year", "edition_count", "edition_key", "language",
    "isbn", "cover_i", "cover_edition_key", "ebook_access", "has_fulltext",
)
_SEARCH_FIELDS = frozenset(_DEFAULT_FIELDS) | {
    "publish_year", "publish_date", "publisher", "subject", "subject_key",
    "person", "place", "time", "public_scan_b", "ia", "lending_edition_s",
    "lending_identifier_s", "availability", "editions", "editions.key",
    "editions.title", "editions.ebook_access", "editions.language",
}
_REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
_ISBN_PATH = re.compile(r"/isbn/[0-9X]+\.json")
_EDITION_REDIRECT = re.compile(r"/books/(OL[0-9]+M)(?:\.json)?")
_PUBLIC_HEADERS = frozenset({"accept", "user-agent", "accept-encoding", "connection"})
_SEARCH_PATH = "/search.json"
_AUTHOR_SEARCH_PATH = "/search/authors.json"
_ENTITY_PATH = {"work": "/works", "edition": "/books", "author": "/authors"}
_LIST_PATH = {
    "editions": "/works/{identifier}/editions.json",
    "author_works": "/authors/{identifier}/works.json",
}


class BookSearch(TypedDict, total=False):
    query: str | None
    title: str | None
    author: str | None
    isbn: str | None
    subject: str | None
    language: str | None
    edition_language: str | None
    fields: Sequence[str] | None


class OpenLibraryBudgetError(APIError):
    """The run has no remaining HTTP attempts."""


class _ISBNRedirect(APIHTTPError):
    """A validated edition target, with only its canonical identifier."""

    def __init__(self, edition_id: str, *, status: int) -> None:
        super().__init__("ISBN redirects to an edition.", status_code=status)
        self.edition_id = edition_id


@dataclass
class HTTPUsage:
    """Counts transport attempts in one collection scope."""

    limit: int
    attempts: int = 0
    retries: int = 0
    redirects: int = 0
    successes: int = 0
    failures: int = 0
    redirect_responses: int = 0

    @property
    def exhausted(self) -> bool:
        return self.attempts >= self.limit

    def as_dict(self) -> dict[str, int]:
        return {
            "http_attempt_budget": self.limit, "http_attempts": self.attempts,
            "retry_count": self.retries, "redirect_count": self.redirects,
            "http_successes": self.successes, "http_failures": self.failures,
            "redirect_responses": self.redirect_responses,
        }


@dataclass(frozen=True)
class OpenLibraryPage:
    """A raw API page and valid, unique entries with their source positions."""

    data: JSONObject
    records: tuple[tuple[int, str, JSONObject], ...]
    offset: int
    total: int | None
    total_exact: bool | None
    duplicates: int
    invalid: int
    has_more: bool
    truncated: bool


def bounded_int(
    value: object, name: str, maximum: int, *, minimum: int = 1
) -> int:
    """Validate a local integer bound without accepting booleans."""
    if type(value) is not int or not minimum <= value <= maximum:
        raise DataValidationError(f"{name} must be between {minimum} and {maximum}.")
    return value


def _https_origin(value: str, name: str) -> str:
    if isinstance(value, str) and re.fullmatch(
        r"https://[A-Za-z0-9]+(?:[A-Za-z0-9-]*[A-Za-z0-9])?"
        r"(?:\.[A-Za-z0-9]+(?:[A-Za-z0-9-]*[A-Za-z0-9])?)*(?::443)?/?",
        value,
    ):
        return value.rstrip("/")
    raise ConfigurationError(f"{name} must be an HTTPS origin.")


def _text(value: object) -> str:
    if (
        not isinstance(value, str) or len(value) > 300 or not value.strip()
        or any(category(char) in {"Cc", "Cs"} for char in value)
    ):
        raise DataValidationError("Search text must contain 1 to 300 characters.")
    return value.strip()


@lru_cache(maxsize=1)
def _shared_limiter(rate: float) -> RateLimiter:
    return RateLimiter(requests_per_second=rate)


_LIMITER_LOCK = RLock()


def _public_request(request: PreparedRequest) -> PreparedRequest:
    # Passing a callable also bypasses Session.auth and ambient netrc.
    for header in tuple(request.headers):
        if header.lower() not in _PUBLIC_HEADERS:
            del request.headers[header]
    return request


def _bibkey(value: object) -> str:
    if isinstance(value, str) and len(value) <= 100:
        kind, _, identifier = value.partition(":")
        kind = kind.upper()
        if kind == "ISBN":
            return f"ISBN:{normalize_isbn(identifier)}"
        if kind == "OLID":
            return f"OLID:{normalize_olid(identifier, 'edition')}"
        if kind == "OCLC" and re.fullmatch(r"[0-9]{1,24}", identifier):
            return f"OCLC:{identifier}"
        if kind == "LCCN" and re.fullmatch(r"[a-z]{0,3}[0-9]{8,10}", identifier):
            return f"LCCN:{identifier}"
    raise DataValidationError("Invalid Open Library bibliography key.")


class OpenLibraryClient(BaseClient):
    """Fetch public JSON records and build URLs without downloading assets."""

    def __init__(
        self,
        *,
        session: Session | None = None,
        retry_policy: RetryPolicy | None = None,
        rate_limiter: RateLimiter | None = None,
        max_http_attempts: int | None = None,
    ) -> None:
        Config.validate_open_library()
        self.covers_url = _https_origin(
            Config.OPEN_LIBRARY_COVERS_URL, "OPEN_LIBRARY_COVERS_URL"
        )
        base_url = _https_origin(
            Config.OPEN_LIBRARY_BASE_URL, "OPEN_LIBRARY_BASE_URL"
        )
        self._origin = urlsplit(base_url)
        self._request_lock = RLock()
        self._max_attempts = bounded_int(
            Config.OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN
            if max_http_attempts is None else max_http_attempts,
            "max_http_attempts", Config.OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN,
        )
        self._lifetime = HTTPUsage(self._max_attempts)
        self._usage: ContextVar[HTTPUsage | None] = ContextVar(
            "open_library_usage", default=None
        )
        if rate_limiter is None:
            with _LIMITER_LOCK:
                rate_limiter = _shared_limiter(Config.OPEN_LIBRARY_REQUESTS_PER_SECOND)
        super().__init__(
            base_url, headers={"User-Agent": Config.OPEN_LIBRARY_USER_AGENT},
            auth=_public_request, session=session, source_name="OpenLibrary",
            retry_policy=retry_policy, rate_limiter=rate_limiter,
        )

    @property
    def http_attempts(self) -> int:
        return self._lifetime.attempts

    @property
    def http_retries(self) -> int:
        return self._lifetime.retries

    @property
    def http_redirects(self) -> int:
        return self._lifetime.redirects

    @contextmanager
    def collection(self, limit: int | None = None) -> Iterator[HTTPUsage]:
        """Track a bounded run, sharing a surrounding scope when nested."""
        current = self._usage.get()
        if current is not None:
            if limit is not None:
                raise ConfigurationError("Set the HTTP budget on the outer collection.")
            yield current
            return
        usage = HTTPUsage(
            self._max_attempts if limit is None
            else bounded_int(limit, "HTTP attempt budget", self._max_attempts)
        )
        token = self._usage.set(usage)
        try:
            yield usage
        finally:
            self._usage.reset(token)

    def _budget(self, endpoint: str) -> None:
        usage = self._usage.get() or self._lifetime
        if usage.exhausted:
            raise OpenLibraryBudgetError(
                "Open Library HTTP attempt budget exhausted.",
                source_name=self.source_name, method="GET", endpoint=endpoint,
            )

    def request(
        self, method: str, endpoint: str = "", **options: Unpack[_RequestOptions]
    ) -> Response:
        """Send an unauthenticated GET through BaseClient."""
        if method != "GET" or options.keys() - {"params", "timeout", "retry"}:
            raise ConfigurationError("Open Library requests accept public GET options only.")
        with self._request_lock:
            self._budget(endpoint)
            before = self.http_attempts
            usage = self._usage.get()
            try:
                return super().request(method, endpoint, **options)
            finally:
                retries = max(0, self.http_attempts - before - 1)
                self._lifetime.retries += retries
                if usage is not None:
                    usage.retries += retries

    def _send_once(
        self, send: Callable[[], Response], method: str, endpoint: str
    ) -> Response:
        self._budget(endpoint)
        usage = self._usage.get()
        counters = (self._lifetime,) if usage is None else (self._lifetime, usage)
        for counter in counters:
            counter.attempts += 1
        try:
            response = super()._send_once(send, method, endpoint)
        except _ISBNRedirect:
            for counter in counters:
                counter.redirect_responses += 1
            raise
        except APIError as error:
            for counter in counters:
                counter.failures += 1
            if error.retryable and (usage or self._lifetime).exhausted:
                raise OpenLibraryBudgetError(
                    "HTTP attempt budget exhausted after a transient failure.",
                    source_name=self.source_name, status_code=error.status_code,
                    method=method, endpoint=endpoint, retry_after=error.retry_after,
                ) from None
            raise
        for counter in counters:
            counter.successes += 1
        return response

    def _response_error(
        self, response: Response, method: str, endpoint: str,
        original_type: type[BaseException] | None = None,
    ) -> APIHTTPError:
        error = super()._response_error(response, method, endpoint, original_type)
        if (
            method == "GET" and _ISBN_PATH.fullmatch(endpoint)
            and response.status_code in _REDIRECT_CODES
            and error.error_code != "RESPONSE_CLOSE_ERROR"
        ):
            location = response.headers.get("Location", "")
            identifier = self._redirect_edition(location)
            if identifier is not None:
                return _ISBNRedirect(identifier, status=response.status_code)
            raise APIUnsafeURLError(
                "ISBN redirect target is outside the allowed edition paths.",
                source_name=self.source_name, status_code=response.status_code,
                method=method, endpoint=endpoint,
            )
        return error

    def _redirect_edition(self, location: str) -> str | None:
        if not location or re.search(r"[\s\\?#%\x00-\x1f\x7f]", location):
            return None
        try:
            parts = urlsplit(location)
            if parts.netloc or parts.scheme:
                if (
                    parts.scheme != "https" or parts.username is not None
                    or parts.hostname != self._origin.hostname
                    or (parts.port or 443) != (self._origin.port or 443)
                ):
                    return None
            match = _EDITION_REDIRECT.fullmatch(parts.path)
            return match[1] if match else None
        except ValueError:
            return None

    def _invalid(self, endpoint: str, message: str) -> APIResponseError:
        return APIResponseError(message, source_name=self.source_name, method="GET",
                                endpoint=endpoint)

    def _object(self, endpoint: str, params: Query | None = None) -> JSONObject:
        with self._request_lock:
            before = self.http_attempts
            try:
                data = self.get_json(endpoint, params=params)
                if _ISBN_PATH.fullmatch(endpoint):
                    candidates = data.get("editions") if isinstance(data, dict) else data
                    if isinstance(candidates, list) and len(candidates) > 1:
                        raise self._invalid(endpoint, "ISBN lookup returned multiple edition candidates.")
                if not isinstance(data, dict) or "error" in data:
                    raise self._invalid(endpoint, "Expected an Open Library JSON object.")
            except APIError as error:
                if error.attempt is None and self.http_attempts > before:
                    error.attempt = self.http_attempts - before
                raise
            return data

    def _check_record(
        self, data: JSONObject, entity: str, expected: str | None, endpoint: str
    ) -> JSONObject:
        try:
            actual = normalize_olid(data.get("key"), entity)
        except DataValidationError:
            actual = None
        if actual is None or (expected is not None and actual != expected):
            raise self._invalid(endpoint, "Open Library returned an unexpected record ID.")
        return data

    def _detail(self, entity: str, identifier: str) -> JSONObject:
        identifier = normalize_olid(identifier, entity)
        endpoint = f"{_ENTITY_PATH[entity]}/{identifier}.json"
        return self._check_record(self._object(endpoint), entity, identifier, endpoint)

    def get_work(self, work_id: str) -> JSONObject:
        """Return one raw Work by ID or path; invalid IDs and API errors raise."""
        return self._detail("work", work_id)

    def get_edition(self, edition_id: str) -> JSONObject:
        """Return one raw Edition by ID or path; invalid IDs and API errors raise."""
        return self._detail("edition", edition_id)

    def get_author(self, author_id: str) -> JSONObject:
        """Return one raw Author by ID or path; invalid IDs and API errors raise."""
        return self._detail("author", author_id)

    def get_book_by_isbn(self, isbn: str) -> JSONObject:
        """Return a raw Edition for a valid ISBN, following at most one redirect.

        Invalid ISBNs raise before sending. Missing editions raise the shared
        HTTP 404 exception. Only same-origin HTTPS edition targets are followed.
        """
        endpoint = f"/isbn/{normalize_isbn(isbn)}.json"
        with self._request_lock:
            try:
                data = self._object(endpoint)
            except _ISBNRedirect as redirect:
                before = self.http_attempts
                try:
                    return self.get_edition(redirect.edition_id)
                finally:
                    if self.http_attempts > before:
                        self._lifetime.redirects += 1
                        if usage := self._usage.get():
                            usage.redirects += 1
        return self._check_record(data, "edition", None, endpoint)

    def get_books_by_bibkeys(
        self, bibkeys: Iterable[str], *, jscmd: str = "viewapi"
    ) -> JSONObject:
        """Return the legacy JSON mapping for up to 20 ISBN/OLID/OCLC/LCCN keys.

        Unknown keys may be absent; invalid inputs and API failures raise.
        This single request has no pagination and returns bibliography data.
        """
        if isinstance(bibkeys, str) or jscmd not in ("viewapi", "data"):
            raise DataValidationError("Supply bibliography keys and a supported jscmd.")
        keys = [_bibkey(key) for key in islice(bibkeys, MAX_BIBKEYS + 1)]
        bounded_int(len(keys), "bibkeys", MAX_BIBKEYS)
        endpoint = "/api/books"
        data = self._object(
            endpoint, {"bibkeys": ",".join(dict.fromkeys(keys)),
                       "format": "json", "jscmd": jscmd}
        )
        if any(key not in keys or not isinstance(item, dict) for key, item in data.items()):
            raise self._invalid(endpoint, "Unexpected Open Library bibliography mapping.")
        return data

    def book_search_params(self, **search: Unpack[BookSearch]) -> Query:
        """Validate search options and return the parameters sent to Open Library."""
        params: Query = {}
        for name in ("query", "title", "author", "subject", "isbn"):
            value = search.get(name)
            if value is not None:
                key = "q" if name == "query" else name
                params[key] = normalize_isbn(value) if key == "isbn" else _text(value)
        if not params:
            raise DataValidationError("At least one book search term is required.")
        if sum(len(str(value)) for value in params.values()) > 600:
            raise DataValidationError("Combined book search terms exceed 600 characters.")
        language = search.get("language")
        params["lang"] = search_language(
            Config.DEFAULT_LANGUAGE if language is None else language
        )
        if (language := search.get("edition_language")) is not None:
            code = source_language(language)
            query = params.get("q")
            params["q"] = f"({query}) AND language:{code}" if query else f"language:{code}"

        fields = search.get("fields")
        if fields is None:
            fields = _DEFAULT_FIELDS
        if (
            isinstance(fields, (str, bytes)) or not isinstance(fields, Sequence)
            or not 1 <= len(fields) <= len(_SEARCH_FIELDS)
            or any(not isinstance(field, str) or field not in _SEARCH_FIELDS for field in fields)
        ):
            raise DataValidationError("Unsupported Open Library search fields.")
        params["fields"] = ",".join(dict.fromkeys(("key", *fields)))
        return params

    def _page_payload(
        self, endpoint: str, params: Query, array: str, start: int
    ) -> tuple[JSONObject, list[JSONObject], int | None, bool | None]:
        data = self._object(endpoint, params)
        rows = data.get(array)
        keys = ("numFound", "num_found") if array == "docs" else ("size",)
        counts = [data[key] for key in keys if key in data]
        exact = data.get("numFoundExact") if array == "docs" else None
        total = counts[0] if counts else None
        if (
            not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows)
            or len(rows) > params["limit"]
            or any(type(count) is not int or count < 0 for count in counts)
            or any(count != total for count in counts)
            or ("start" in data and (type(data["start"]) is not int or data["start"] != start))
            or ("offset" in data and data["offset"] is not None
                and (type(data["offset"]) is not int or data["offset"] != start))
            or (array == "docs" and "numFoundExact" in data and type(exact) is not bool)
            or (total is not None and exact is not False and rows and start + len(rows) > total)
        ):
            raise self._invalid(endpoint, "Unexpected Open Library page structure.")
        return data, rows, total, exact

    def _single_page(
        self, endpoint: str, params: Query, array: str, start: int, entity: str
    ) -> JSONObject:
        with self._request_lock:
            before = self.http_attempts
            try:
                data, rows, _, _ = self._page_payload(endpoint, params, array, start)
                for row in rows:
                    self._check_record(row, entity, None, endpoint)
            except APIError as error:
                if error.attempt is None and self.http_attempts > before:
                    error.attempt = self.http_attempts - before
                raise
            return data

    @staticmethod
    def _window(limit: int | None, default: int, offset: int) -> int:
        bounded_int(offset, "offset", MAX_OFFSET, minimum=0)
        return bounded_int(default if limit is None else limit, "limit",
                           min(MAX_PAGE_SIZE, MAX_OFFSET + 1 - offset))

    def search_books(
        self, *, page: int = 1, limit: int | None = None, **search: Unpack[BookSearch]
    ) -> JSONObject:
        """Return a raw page of Work candidates using page/limit and search options.

        Language is an ISO 639-1 preference; edition_language is a MARC filter.
        Invalid options, malformed page documents and transport failures raise.
        """
        params = self.book_search_params(**search)
        size = self._window(limit, Config.OPEN_LIBRARY_SEARCH_LIMIT, 0)
        page = bounded_int(page, "page", (MAX_OFFSET + 1) // size)
        params.update(page=page, limit=size)
        start = (page - 1) * size
        return self._single_page(_SEARCH_PATH, params, "docs", start, "work")

    def search_authors(
        self, query: str, *, page: int = 1, limit: int | None = None
    ) -> JSONObject:
        """Return an author-search page by text, page and limit; bad input or API errors raise."""
        size = self._window(limit, Config.OPEN_LIBRARY_SEARCH_LIMIT, 0)
        page = bounded_int(page, "page", (MAX_OFFSET + 1) // size)
        params = {"q": _text(query), "page": page, "limit": size}
        return self._single_page(_AUTHOR_SEARCH_PATH, params, "docs", (page - 1) * size, "author")

    def get_work_editions(
        self, work_id: str, *, offset: int = 0, limit: int | None = None
    ) -> JSONObject:
        """Return a raw Edition page by Work ID and offset/limit; invalid inputs or API errors raise."""
        endpoint = _LIST_PATH["editions"].format(identifier=normalize_olid(work_id, "work"))
        size = self._window(limit, Config.OPEN_LIBRARY_MAX_EDITIONS, offset)
        return self._single_page(endpoint, {"offset": offset, "limit": size}, "entries", offset, "edition")

    def get_author_works(
        self, author_id: str, *, offset: int = 0, limit: int | None = None
    ) -> JSONObject:
        """Return a raw Work page by Author ID and offset/limit; invalid inputs or API errors raise."""
        endpoint = _LIST_PATH["author_works"].format(identifier=normalize_olid(author_id, "author"))
        size = self._window(limit, Config.OPEN_LIBRARY_MAX_AUTHOR_WORKS, offset)
        return self._single_page(endpoint, {"offset": offset, "limit": size}, "entries", offset, "work")

    def _iterate(
        self, endpoint: str, params: Query, array: str, entity: str, *,
        offset: int, limit: int, max_pages: int | None, max_records: int,
    ) -> Iterator[OpenLibraryPage]:
        budget = Config.OPEN_LIBRARY_MAX_PAGES if max_pages is None else max_pages
        bounded_int(budget, "max_pages", Config.OPEN_LIBRARY_MAX_PAGES)
        seen: set[str] = set()
        for index in range(budget):
            size = min(limit, max_records - len(seen), MAX_OFFSET + 1 - offset)
            data, rows, total, exact = self._page_payload(
                endpoint, {**params, "limit": size, "offset": offset}, array, offset
            )
            selected = []
            duplicates = invalid = 0
            for rank, row in enumerate(rows, start=offset + 1):
                try:
                    identifier = normalize_olid(row.get("key"), entity)
                except DataValidationError:
                    invalid += 1
                    continue
                if identifier in seen:
                    duplicates += 1
                    continue
                seen.add(identifier)
                selected.append((rank, identifier, row))
            next_offset = offset + len(rows)
            if not rows:
                has_more = False
            elif total is not None and exact is not False:
                has_more = next_offset < total
            else:
                has_more = len(rows) == size
            truncated = has_more and (
                index + 1 == budget or len(seen) == max_records or next_offset > MAX_OFFSET
            )
            self.logger.debug(
                "source=OpenLibrary category=%s offset=%d rows=%d duplicates=%d invalid=%d",
                entity, offset, len(rows), duplicates, invalid,
            )
            yield OpenLibraryPage(
                data, tuple(selected), offset, total, exact, duplicates,
                invalid, has_more, truncated,
            )
            if not has_more or truncated:
                break
            offset = next_offset

    def iter_book_pages(
        self, *, page: int = 1, limit: int | None = None,
        max_pages: int | None = None, max_results: int | None = None,
        **search: Unpack[BookSearch],
    ) -> Iterator[OpenLibraryPage]:
        """Yield bounded Work search pages, keeping the source position of each candidate."""
        params = self.book_search_params(**search)
        size = self._window(limit, Config.OPEN_LIBRARY_SEARCH_LIMIT, 0)
        page = bounded_int(page, "page", (MAX_OFFSET + 1) // size)
        count = bounded_int(
            Config.OPEN_LIBRARY_SEARCH_LIMIT if max_results is None else max_results,
            "max_results", MAX_PAGE_SIZE * Config.OPEN_LIBRARY_MAX_PAGES,
        )
        return self._iterate(_SEARCH_PATH, params, "docs", "work",
                             offset=(page - 1) * size, limit=size,
                             max_pages=max_pages, max_records=count)

    def iter_author_pages(
        self, query: str, *, page: int = 1, limit: int | None = None,
        max_pages: int | None = None, max_results: int | None = None,
    ) -> Iterator[OpenLibraryPage]:
        """Yield bounded author-search pages; unique author IDs drive selection."""
        size = self._window(limit, Config.OPEN_LIBRARY_SEARCH_LIMIT, 0)
        page = bounded_int(page, "page", (MAX_OFFSET + 1) // size)
        count = bounded_int(
            Config.OPEN_LIBRARY_SEARCH_LIMIT if max_results is None else max_results,
            "max_results", MAX_PAGE_SIZE * Config.OPEN_LIBRARY_MAX_PAGES,
        )
        return self._iterate(_AUTHOR_SEARCH_PATH, {"q": _text(query)}, "docs", "author",
                             offset=(page - 1) * size, limit=size,
                             max_pages=max_pages, max_records=count)

    def iter_work_editions(
        self, work_id: str, *, offset: int = 0, limit: int | None = None,
        max_pages: int | None = None, max_editions: int | None = None,
    ) -> Iterator[OpenLibraryPage]:
        """Yield bounded edition pages; an API error can follow already yielded pages."""
        endpoint = _LIST_PATH["editions"].format(identifier=normalize_olid(work_id, "work"))
        maximum = Config.OPEN_LIBRARY_MAX_EDITIONS
        size = self._window(limit, maximum, offset)
        count = bounded_int(maximum if max_editions is None else max_editions,
                            "max_editions", maximum)
        return self._iterate(endpoint, {}, "entries", "edition", offset=offset,
                             limit=size, max_pages=max_pages, max_records=count)

    def iter_author_works(
        self, author_id: str, *, offset: int = 0, limit: int | None = None,
        max_pages: int | None = None, max_works: int | None = None,
    ) -> Iterator[OpenLibraryPage]:
        """Yield bounded Work pages for one author; duplicate Works are skipped."""
        endpoint = _LIST_PATH["author_works"].format(identifier=normalize_olid(author_id, "author"))
        maximum = Config.OPEN_LIBRARY_MAX_AUTHOR_WORKS
        size = self._window(limit, maximum, offset)
        count = bounded_int(maximum if max_works is None else max_works,
                            "max_works", maximum)
        return self._iterate(endpoint, {}, "entries", "work", offset=offset,
                             limit=size, max_pages=max_pages, max_records=count)

    def build_record_url(self, entity: str, identifier: str) -> str:
        """Build a catalog page URL from a typed identifier."""
        if entity not in _ENTITY_PATH:
            raise DataValidationError("Unknown Open Library record category.")
        return self.build_url(f"{_ENTITY_PATH[entity]}/{normalize_olid(identifier, entity)}")

    def _image_url(self, path: str, identifier: str | None, size: str) -> str | None:
        if size not in ("S", "M", "L"):
            raise DataValidationError("Open Library image size must be S, M or L.")
        if identifier is None:
            return None
        return f"{self.covers_url}/{path}/{identifier}-{size}.jpg?default=false"

    def build_cover_url(self, cover_id: int | str | None, size: str = "M") -> str | None:
        """Build a cover URL for a positive ID, or return None for a missing ID."""
        identifier = None if cover_id is None else normalize_image_id(cover_id)
        return self._image_url("b/id", identifier, size)

    def build_isbn_cover_url(self, isbn: str, size: str = "M") -> str:
        """Build a cover URL for a checksum-validated ISBN."""
        return self._image_url("b/isbn", normalize_isbn(isbn), size)

    def build_olid_cover_url(self, edition_id: str, size: str = "M") -> str:
        """Build a cover URL for an Edition ID."""
        return self._image_url("b/olid", normalize_olid(edition_id, "edition"), size)

    def build_author_photo_url(
        self, photo_id: int | str | None, size: str = "M"
    ) -> str | None:
        """Build a photo URL for a positive ID, or return None for a missing ID."""
        identifier = None if photo_id is None else normalize_image_id(photo_id)
        return self._image_url("a/id", identifier, size)
