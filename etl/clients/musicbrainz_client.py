"""Public MusicBrainz metadata search and lookup."""

import re
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import RLock

from requests import PreparedRequest, Response, Session

from etl.clients.base_client import BaseClient
from etl.config import Config
from etl.utils.exceptions import (
    APIError,
    APIResponseError,
    ConfigurationError,
    DataValidationError,
)
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

ROOT = "https://musicbrainz.org/ws/2"
ENTITIES = ("release-group", "release", "recording", "artist")
_MAX_HTTP_ATTEMPTS = 500
_LIMITER = RateLimiter(requests_per_second=1)


def mbid(value: object) -> str:
    """Only canonical UUID path segments are accepted."""
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value
    ):
        raise DataValidationError("Invalid MusicBrainz ID.")
    return value


def mbid_issue(value: object, field: str = "mbid") -> str | None:
    """Distinguish missing and malformed MusicBrainz IDs."""
    if value is None or (isinstance(value, str) and value == ""):
        return f"missing_{field}"
    try:
        mbid(value)
    except DataValidationError:
        return f"invalid_{field}"
    return None


class MusicBrainzResponseError(APIResponseError):
    """Describe invalid source data with a quality code and no response body."""

    def __init__(self, message: str, quality_issue: str) -> None:
        super().__init__(message, error_code="APIResponseError")
        self.quality_issue = quality_issue


def _phrase(text: str) -> str:
    if not isinstance(text, str) or not text.strip() or not text.isprintable() or len(text) > 200:
        raise DataValidationError("Invalid MusicBrainz search term.")
    return '"' + text.strip().replace("\\", "\\\\").replace('"', '\\"') + '"'


class MusicBrainzClient(BaseClient):
    """Share the one-request-per-second limit across clients and retries."""

    def __init__(self, *, session: Session | None = None, max_attempts: int | None = None,
                 retry_policy: RetryPolicy | None = None) -> None:
        self._agent = Config.MUSICBRAINZ_USER_AGENT
        cap = Config.MUSICBRAINZ_MAX_HTTP_ATTEMPTS
        self.limit = cap if max_attempts is None else max_attempts
        if (Config.MUSICBRAINZ_BASE_URL != ROOT or not isinstance(self._agent, str)
                or not self._agent.isascii() or not self._agent.isprintable()
                or not re.fullmatch(r"[\w.-]+/[\w.-]+ \((?:https?://\S+|[^ ]+@[^ ]+)\)", self._agent)
                or type(cap) is not int or type(self.limit) is not int
                or not 1 <= self.limit <= cap <= _MAX_HTTP_ATTEMPTS):
            raise ConfigurationError("Check MusicBrainz endpoint, contact and request budget.")
        self.stats = Counter()
        self.stopped = False
        self._lock = RLock()
        self._attempt_ceiling: int | None = None
        super().__init__(ROOT, source_name="MusicBrainz", session=session,
                         rate_limiter=_LIMITER, auth=self._public, retry_policy=retry_policy)

    def _public(self, request: PreparedRequest) -> PreparedRequest:
        request.headers.clear()
        request.headers.update({"User-Agent": self._agent, "Accept": "application/json"})
        return request

    def request(self, *args, **kwargs) -> Response:
        raise ConfigurationError("Use MusicBrainz search or lookup.")

    @property
    def _attempt_limit(self) -> int:
        if self._attempt_ceiling is None:
            return self.limit
        return min(self.limit, self._attempt_ceiling)

    @property
    def stop_reason(self) -> str | None:
        """Report whether another lookup can start on this client."""
        with self._lock:
            if self.stopped:
                return "stopped"
            if self.stats["attempts"] >= self._attempt_limit:
                return "budget"
            return None

    @contextmanager
    def request_budget(
        self, max_http_attempts: int | None = None
    ) -> Iterator[None]:
        """Reserve this client for one run and optionally lower its attempt cap."""
        if max_http_attempts is not None and (
            type(max_http_attempts) is not int
            or not 1 <= max_http_attempts <= _MAX_HTTP_ATTEMPTS
        ):
            raise DataValidationError("Invalid MusicBrainz HTTP attempt limit.")
        with self._lock:
            previous = self._attempt_ceiling
            if max_http_attempts is not None:
                ceiling = self.stats["attempts"] + max_http_attempts
                self._attempt_ceiling = (
                    ceiling if previous is None else min(previous, ceiling)
                )
            try:
                yield
            finally:
                self._attempt_ceiling = previous

    def _send_once(
        self, send: Callable[[], Response], method: str, endpoint: str
    ) -> Response:
        if self.stats["attempts"] >= self._attempt_limit:
            raise APIError(error_code="budget")
        self.stats["attempts"] += 1
        try:
            response = super()._send_once(send, method, endpoint)
        except APIError as exc:
            self.stats["errors"] += 1
            if self.stats["attempts"] >= self._attempt_limit:
                exc.retryable = False
            raise
        self.stats["success"] += 1
        return response

    def _read(self, endpoint: str, **params) -> dict:
        with self._lock:
            if self.base_url != ROOT or self.session.params:
                raise ConfigurationError("Unsafe MusicBrainz session.")
            before = self.stats["attempts"]
            reason = self.stop_reason
            if reason is not None:
                raise APIError(error_code=reason)
            try:
                response = super().request("GET", endpoint, params={"fmt": "json", **params})
            except APIError as exc:
                self.stopped = exc.status_code in (401, 403, 429, 503)
                raise
            finally:
                self.stats["retries"] += max(0, self.stats["attempts"] - before - 1)
            data = self.parse_json(response)
            if not isinstance(data, dict) or "error" in data:
                raise MusicBrainzResponseError(
                    "Invalid MusicBrainz response.", "unexpected_json_structure"
                )
            return data

    def search(self, entity: str, text: str, *, artist: str | None = None,
               limit: int = 10, offset: int = 0) -> dict:
        """Search a literal title or artist name, optionally restricting its credit."""
        if (entity not in ENTITIES or type(limit) is not int or not 1 <= limit <= 100
                or type(offset) is not int or not 0 <= offset <= 100000):
            raise DataValidationError("Invalid MusicBrainz search parameters.")
        field = "releasegroup" if entity == "release-group" else entity
        query = field + ":" + _phrase(text)
        if artist is not None:
            query += " AND artist:" + _phrase(artist)
        page = self._read(entity, query=query, limit=limit, offset=offset)
        rows = page.get(entity + "s")
        if (
            not isinstance(rows, list)
            or len(rows) > limit
            or type(page.get("count")) is not int
            or page["count"] < 0
            or type(page.get("offset")) is not int
            or page["offset"] != offset
        ):
            raise MusicBrainzResponseError(
                "Invalid MusicBrainz search page.", "unexpected_json_structure"
            )
        return page

    def iter_results(self, entity: str, text: str, *, artist: str | None = None,
                     maximum: int = 10) -> Iterator[dict]:
        if type(maximum) is not int or not 1 <= maximum <= 500:
            raise DataValidationError("Invalid result limit.")
        seen = set()
        offset = 0
        while len(seen) < maximum:
            size = min(100, maximum - len(seen))
            page = self.search(entity, text, artist=artist, limit=size, offset=offset)
            rows = page[entity + "s"]
            previous = len(seen)
            for row in rows:
                if not isinstance(row, dict):
                    raise MusicBrainzResponseError(
                        "Invalid MusicBrainz candidate.", "unexpected_json_structure"
                    )
                key = row.get("id")
                issue = mbid_issue(key)
                if issue is not None:
                    raise MusicBrainzResponseError("Invalid MusicBrainz candidate.", issue)
                if key not in seen:
                    seen.add(key)
                    yield row
            offset += len(rows)
            if len(seen) == previous or offset >= page["count"] or len(rows) < size:
                break

    def lookup(self, entity: str, identifier: str) -> dict:
        if entity not in ENTITIES:
            raise DataValidationError("Unknown MusicBrainz entity.")
        includes = {"release": "artists+release-groups+recordings+artist-credits",
                    "release-group": "artists+releases", "artist": "aliases+tags",
                    "recording": "artists+releases+isrcs+artist-rels"}
        data = self._read(entity + "/" + mbid(identifier), inc=includes[entity])
        if data.get("id") != identifier:
            issue = mbid_issue(data.get("id")) or "mbid_mismatch"
            raise MusicBrainzResponseError("Invalid MusicBrainz response ID.", issue)
        return data
