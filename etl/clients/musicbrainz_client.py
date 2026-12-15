"""Public MusicBrainz metadata search and lookup."""

import re
from collections import Counter
from collections.abc import Callable, Iterator
from threading import RLock

from requests import PreparedRequest, Response, Session

from etl.clients.base_client import BaseClient
from etl.config import Config
from etl.utils.exceptions import APIError, APIResponseError, ConfigurationError, DataValidationError
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

ROOT = "https://musicbrainz.org/ws/2"
ENTITIES = ("release-group", "release", "recording", "artist")
_LIMITER = RateLimiter(requests_per_second=1)


def mbid(value: object) -> str:
    """Only canonical UUID path segments are accepted."""
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value
    ):
        raise DataValidationError("Invalid MusicBrainz ID.")
    return value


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
                or not 1 <= self.limit <= cap <= 500):
            raise ConfigurationError("Check MusicBrainz endpoint, contact and request budget.")
        self.stats = Counter()
        self.stopped = False
        self._lock = RLock()
        super().__init__(ROOT, source_name="MusicBrainz", session=session,
                         rate_limiter=_LIMITER, auth=self._public, retry_policy=retry_policy)

    def _public(self, request: PreparedRequest) -> PreparedRequest:
        request.headers.clear()
        request.headers.update({"User-Agent": self._agent, "Accept": "application/json"})
        return request

    def request(self, *args, **kwargs) -> Response:
        raise ConfigurationError("Use MusicBrainz search or lookup.")

    def _send_once(self, send: Callable[[], Response], method: str, endpoint: str) -> Response:
        if self.stats["attempts"] >= self.limit:
            raise APIError(error_code="budget")
        self.stats["attempts"] += 1
        try:
            response = super()._send_once(send, method, endpoint)
        except APIError as exc:
            self.stats["errors"] += 1
            if self.stats["attempts"] >= self.limit:
                exc.retryable = False
            raise
        self.stats["success"] += 1
        return response

    def _read(self, endpoint: str, **params) -> dict:
        with self._lock:
            if self.base_url != ROOT or self.session.params:
                raise ConfigurationError("Unsafe MusicBrainz session.")
            before = self.stats["attempts"]
            if self.stopped or before >= self.limit:
                raise APIError(error_code="stopped" if self.stopped else "budget")
            try:
                response = super().request("GET", endpoint, params={"fmt": "json", **params})
            except APIError as exc:
                self.stopped = exc.status_code in (401, 403, 429, 503)
                raise
            finally:
                self.stats["retries"] += max(0, self.stats["attempts"] - before - 1)
            data = self.parse_json(response)
            if not isinstance(data, dict) or "error" in data:
                raise APIResponseError("Invalid MusicBrainz response.")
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
        if (not isinstance(rows, list) or len(rows) > limit or type(page.get("count")) is not int
                or page["count"] < 0 or page.get("offset") != offset):
            raise APIResponseError("Invalid MusicBrainz search page.")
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
                try:
                    key = mbid(row.get("id") if isinstance(row, dict) else None)
                except DataValidationError:
                    raise APIResponseError("Invalid MusicBrainz candidate.") from None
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
            raise APIResponseError("MusicBrainz ID mismatch.")
        return data
