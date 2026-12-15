"""Read-only Google Books v1 client. One instance spans a bounded run."""

import logging
import re
from collections import Counter
from collections.abc import Callable, Iterator
from functools import lru_cache
from threading import RLock
from urllib.parse import unquote, urlsplit

from requests import PreparedRequest, Response, Session

from etl.clients.base_client import BaseClient
from etl.config import Config
from etl.utils.exceptions import (
    APIError, APIHTTPError, APIResponseError, ConfigurationError, DataValidationError,
)
from etl.utils.google_books_identifiers import identifiers, match_isbn, volume_id as check_id
from etl.utils.isbn_utils import normalize_isbn
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

ORDER = ("relevance", "newest")
PRINT = ("books", "magazines", "all")
FILTER = ("partial", "full", "free-ebooks", "paid-ebooks", "ebooks")
CATEGORIES = ("kind", "etag", "selfLink", "volumeInfo", "saleInfo",
              "accessInfo", "searchInfo", "id")
REASONS = {
    "invalid_key": ("keyInvalid", "API_KEY_INVALID", "API_KEY_EXPIRED"),
    "restricted_key": ("ipRefererBlocked", "API_KEY_SERVICE_BLOCKED",
                       "API_KEY_HTTP_REFERRER_BLOCKED", "API_KEY_IP_ADDRESS_BLOCKED"),
    "disabled": ("accessNotConfigured", "SERVICE_DISABLED"),
    "daily_quota": ("dailyLimitExceeded", "dailyLimitExceededUnreg"),
    "quota": ("quotaExceeded", "QUOTA_EXCEEDED"),
    "rate_limit": ("rateLimitExceeded", "userRateLimitExceeded", "RATE_LIMIT_EXCEEDED"),
}


@lru_cache(maxsize=1)
def _limiter(rate: float) -> RateLimiter:
    return RateLimiter(requests_per_second=rate)


def bounded(value: object, maximum: int, minimum: int = 1) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise DataValidationError("Invalid Google Books limit.")
    return value


def _text(value: object) -> str:
    if (not isinstance(value, str) or not value.strip() or len(value) > 1024
            or not value.isprintable()):
        raise DataValidationError("Invalid search text.")
    return value.strip()


def build_query(query: str | None = None, *, title: str | None = None,
                author: str | None = None, isbn: str | None = None,
                subject: str | None = None, publisher: str | None = None) -> str:
    """Append structured terms to free text, quoting multiword phrases."""
    terms = [] if query is None else [_text(query)]
    for operator, value in (("intitle", title), ("inauthor", author),
                            ("subject", subject), ("inpublisher", publisher)):
        if value is not None:
            phrase = _text(_text(value).replace('"', ' '))
            terms.append(f'{operator}:"{phrase}"' if " " in phrase else f"{operator}:{phrase}")
    if isbn is not None:
        terms.append("isbn:" + normalize_isbn(isbn))
    return _text(" ".join(terms))


def _selection(projection: str | None, fields: tuple[str, ...] | None,
               search: bool) -> dict:
    result = {}
    if projection is not None:
        if projection not in ("full", "lite"):
            raise DataValidationError("Invalid projection.")
        result["projection"] = projection
    if fields is not None:
        if (not isinstance(fields, (tuple, list)) or not fields
                or any(f not in CATEGORIES for f in fields)):
            raise DataValidationError("Invalid volume fields.")
        mask = ",".join(dict.fromkeys(("id", *fields)))
        result["fields"] = f"totalItems,items({mask})" if search else mask
    return result


def _suppress_books_url(record: logging.LogRecord) -> bool:
    """Do not propagate urllib3 wire logs containing a Books query."""
    return "/books/v1/volumes" not in record.getMessage()


def _public(request: PreparedRequest) -> PreparedRequest:
    for name in tuple(request.headers):
        if name.lower() not in ("accept", "accept-encoding", "connection"):
            del request.headers[name]
    request.headers["User-Agent"] = "CineNexus/1.0"
    return request


def _reason(response: Response) -> str | None:
    try:
        error = response.json()["error"]
        rows = [error, *error.get("errors", []), *error.get("details", [])]
        reasons = [row.get("reason") for row in rows if isinstance(row, dict)]
        for code, allowed in REASONS.items():
            if any(reason in allowed for reason in reasons):
                return code
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        pass
    return None


def _protect(value: object, key: str) -> object:
    """Remove private fields and credential-bearing URLs before returning JSON."""
    if isinstance(value, dict):
        return {k: _protect(v, key) for k, v in value.items()
                if k not in ("userInfo", "acsTokenLink", "downloadLink")
                and not re.search(r"(?i)^(api_?key|key|.*token|authorization)$", k)
                and key not in k}
    if isinstance(value, list):
        return [_protect(v, key) for v in value]
    if isinstance(value, str):
        decoded = unquote(value)
        if key in value or key in decoded or re.search(
            r"(?i)[?&](?:key|api_?key|[^=&]*token|signature|auth|password)=", decoded
        ) or re.search(r"(?i)https?://[^/\s]*@", decoded):
            return None
    return value


class GoogleBooksClient(BaseClient):
    """Bound retries and pagination to the same real transport budget."""

    def __init__(self, *, session: Session | None = None,
                 retry_policy: RetryPolicy | None = None,
                 rate_limiter: RateLimiter | None = None,
                 max_http_attempts: int | None = None) -> None:
        Config.validate_google_books()
        self._key = Config.GOOGLE_BOOKS_API_KEY
        if not isinstance(self._key, str) or not re.fullmatch(r"[\w-]+", self._key, re.ASCII):
            raise ConfigurationError("GOOGLE_BOOKS_API_KEY is missing or invalid.")
        base = Config.GOOGLE_BOOKS_BASE_URL
        if base != "https://www.googleapis.com/books/v1":
            raise ConfigurationError("Untrusted Google Books API origin.")
        limit = Config.GOOGLE_BOOKS_MAX_HTTP_ATTEMPTS_PER_RUN
        self.limit = limit if max_http_attempts is None else bounded(max_http_attempts, limit)
        self.stats = Counter()
        self.stopped = None
        self._lock = RLock()
        logging.getLogger("urllib3.connectionpool").addFilter(_suppress_books_url)
        super().__init__(base, session=session, auth=_public, source_name="GoogleBooks",
                         retry_policy=retry_policy, rate_limiter=rate_limiter or
                         _limiter(Config.GOOGLE_BOOKS_REQUESTS_PER_SECOND))

    @property
    def http_attempts(self) -> int:
        return self.stats["http_attempts"]

    def request(self, method: str, endpoint: str = "", **options) -> Response:
        """Only allow public GETs to the configured, pinned Books routes."""
        if (method != "GET" or not re.fullmatch(r"volumes(?:/[\w-]{1,128})?", endpoint, re.ASCII)
                or options.keys() - {"params"} or self.session.params
                or urlsplit(self.build_url(endpoint)).netloc != "www.googleapis.com"
                or not self.base_url.startswith("https://") or self._key in endpoint):
            raise ConfigurationError("Unsafe Google Books request.")
        params = dict(options.get("params") or {})
        if params.keys() - {"q", "startIndex", "maxResults", "langRestrict", "orderBy",
                            "printType", "filter", "download", "projection", "fields"}:
            raise DataValidationError("Unsupported parameter.")
        if self._key in str(params) or self._key in unquote(str(params)):
            raise DataValidationError("Sensitive search input.")
        with self._lock:
            if self.stopped or self.http_attempts >= self.limit:
                raise APIError(error_code=self.stopped or "budget")
            self.stats["search_calls" if endpoint == "volumes" else "detail_calls"] += 1
            before = self.http_attempts
            try:
                response = super().request(method, endpoint, params={**params, "key": self._key})
                response.url = self.build_url(endpoint)
                if response.request is not None:
                    response.request = response.request.copy()
                    response.request.url = response.url
                return response
            except APIError as exc:
                if exc.status_code == 429:
                    self.stopped = self.stopped or "rate_limit"
                raise
            finally:
                self.stats["retry_count"] += max(0, self.http_attempts - before - 1)

    def _send_once(self, send: Callable[[], Response], method: str, endpoint: str) -> Response:
        if self.stopped or self.http_attempts >= self.limit:
            self.stopped = self.stopped or "budget"
            raise APIError(error_code=self.stopped)
        self.stats["http_attempts"] += 1
        try:
            response = super()._send_once(send, method, endpoint)
        except APIError as exc:
            self.stats["transport_errors" if exc.status_code is None else "http_failed"] += 1
            if self.http_attempts >= self.limit:
                exc.retryable = False
            raise
        self.stats["http_success"] += 1
        return response

    def _response_error(self, response: Response, method: str, endpoint: str,
                        original_type: type | None = None) -> APIHTTPError:
        reason = _reason(response)
        failure = super()._response_error(response, method, endpoint, original_type)
        if reason:
            failure.error_code = reason
            failure.retryable = reason == "rate_limit" and response.status_code == 429
        if response.status_code in (401, 403) or (reason and reason != "rate_limit"):
            self.stopped = reason or failure.error_code
            failure.retryable = False
        return failure

    def _object(self, endpoint: str, params: dict) -> dict:
        obj = _protect(self.get_json(endpoint, params=params), self._key)
        if not isinstance(obj, dict) or "error" in obj:
            raise APIResponseError("Invalid Google Books response.")
        return obj

    def get_volume(self, volume_id: str, *, projection: str | None = None,
                   fields: tuple[str, ...] | None = None) -> dict:
        """Fetch one Volume, rejecting a response for a different ID."""
        obj = self._object("volumes/" + check_id(volume_id),
                           _selection(projection, fields, False))
        if (obj.get("id") != volume_id or obj.get("kind", "books#volume") != "books#volume"
                or not isinstance(obj.get("volumeInfo", {}), dict)):
            code = "missing_volume_id" if not obj.get("id") else "invalid_volume"
            if obj.get("id") and obj["id"] != volume_id:
                code = "volume_id_mismatch"
            raise APIResponseError("Unexpected Volume record.", error_code=code)
        return obj

    def search_volumes(self, query: str | None = None, *, start_index: int = 0,
                       max_results: int | None = None, language: str | None = None,
                       order_by: str = Config.GOOGLE_BOOKS_DEFAULT_ORDER_BY,
                       print_type: str = Config.GOOGLE_BOOKS_DEFAULT_PRINT_TYPE,
                       access_filter: str | None = None, download: str | None = None,
                       projection: str | None = None, fields: tuple[str, ...] | None = None,
                       **terms: str) -> dict:
        """Return one validated page. Missing items represent an empty page."""
        size = Config.GOOGLE_BOOKS_SEARCH_LIMIT if max_results is None else max_results
        if order_by not in ORDER or print_type not in PRINT:
            raise DataValidationError("Invalid ordering or print type.")
        if terms.keys() - {"title", "author", "subject", "publisher", "isbn"}:
            raise DataValidationError("Unsupported search term.")
        params = dict(q=build_query(query, **terms), maxResults=bounded(size, 40),
                      startIndex=bounded(start_index, 2**32 - 1, 0),
                      orderBy=order_by, printType=print_type)
        if language == "default":
            language = Config.DEFAULT_LANGUAGE.split("-")[0]
        if language is not None:
            if not isinstance(language, str) or not re.fullmatch("[a-z]{2}", language):
                raise DataValidationError("Invalid language code.")
            params["langRestrict"] = language
        for name, value, choices in (("filter", access_filter, FILTER),
                                     ("download", download, ("epub",))):
            if value is not None:
                if value not in choices:
                    raise DataValidationError("Invalid search filter.")
                params[name] = value
        params.update(_selection(projection, fields, True))
        if terms.get("isbn") is not None:
            self.stats["isbn_calls"] += 1
        page = self._object("volumes", params)
        total = page.get("totalItems")
        if "items" not in page and type(total) is int and total > start_index:
            raise APIResponseError("Missing Volume items.")
        items = page.setdefault("items", [])
        if (type(total) is not int or total < 0 or not isinstance(items, list)
                or len(items) > size or (total == 0 and items)
                or page.get("kind", "books#volumes") != "books#volumes"):
            raise APIResponseError("Unexpected Volume search page.")
        self.stats["pages_processed"] += 1
        self.logger.info("GoogleBooks startIndex=%d results=%d", start_index, len(items))
        return page

    def search_by_isbn(self, isbn: str, **options) -> dict:
        """Expose independent match outcomes alongside the original items."""
        page = self.search_volumes(isbn=isbn, **options)
        page["isbn_matches"] = []
        for item in page["items"]:
            info = item.get("volumeInfo") if isinstance(item, dict) else None
            values, _ = identifiers(info if isinstance(info, dict) else {})
            page["isbn_matches"].append(match_isbn(isbn, values))
        return page

    def iter_volumes(self, *, start_index: int = 0, page_size: int | None = None,
                     max_pages: int | None = None, max_records: int = 100,
                     progress: dict | None = None, **search) -> Iterator[dict]:
        """Yield unique Volumes, recording source positions even across duplicates."""
        size = Config.GOOGLE_BOOKS_SEARCH_LIMIT if page_size is None else bounded(page_size, 40)
        limit = Config.GOOGLE_BOOKS_MAX_PAGES
        pages = limit if max_pages is None else bounded(max_pages, limit)
        bounded(max_records, 40 * limit)
        state = {} if progress is None else progress
        state.update(truncated=False, invalid=[], duplicates=0, issues=[])
        seen = set()
        for _ in range(pages):
            count = min(size, max_records - len(seen))
            page = self.search_volumes(start_index=start_index, max_results=count, **search)
            previous = len(seen)
            for index, item in enumerate(page["items"], start_index + 1):
                try:
                    if not isinstance(item, dict) or not isinstance(item.get("volumeInfo", {}), dict):
                        raise DataValidationError("Invalid item.")
                    vid = check_id(item.get("id"))
                except DataValidationError:
                    state["invalid"].append(index)
                    if not isinstance(item, dict) or not isinstance(item.get("volumeInfo", {}), dict):
                        state["issues"].append("invalid_volume")
                    else:
                        state["issues"].append("invalid_volume_id" if item.get("id")
                                               else "missing_volume_id")
                    continue
                if vid in seen:
                    state["duplicates"] += 1
                    continue
                seen.add(vid)
                state["rank"] = index
                yield item
            start_index += len(page["items"])
            if len(page["items"]) < count or start_index >= page["totalItems"]:
                return
            if previous == len(seen) or len(seen) == max_records:
                break
        state["truncated"] = True
