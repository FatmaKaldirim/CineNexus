"""Bounded Spotify catalog access with ephemeral application credentials."""

import re
from collections import Counter
from threading import RLock
from time import monotonic

from requests import Session
from requests.auth import HTTPBasicAuth

from etl.clients.base_client import BaseClient
from etl.config import Config
from etl.utils.exceptions import (
    APIError, APIResponseError, ConfigurationError, DataValidationError,
)
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

API = "https://api.spotify.com/v1"
TOKEN = "https://accounts.spotify.com/api/token"
KINDS = ("track", "album", "artist")
LIMITER = RateLimiter(requests_per_second=1)


def spotify_id(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch("[A-Za-z0-9]{22}", value):
        raise DataValidationError("Invalid Spotify ID.")
    return value


def text(value: str) -> str:
    if (not isinstance(value, str) or not value.strip() or not value.isprintable()
            or len(value) > 250 or '"' in value or "\\" in value):
        raise DataValidationError("Invalid search text.")
    return value.strip()


class _Transport(BaseClient):
    """Both hosts charge attempts to the same client."""

    def _send_once(self, send, method, endpoint):
        owner = self.owner
        if owner.stopped or owner.stats["attempts"] >= owner.limit:
            raise APIError(error_code="spotify_stopped")
        owner.stats["attempts"] += 1
        try:
            response = super()._send_once(send, method, endpoint)
        except APIError as exc:
            owner.stats["errors"] += 1
            if exc.status_code in (403, 429) or self.base_url == TOKEN:
                owner.stopped = True
            if owner.stopped or owner.stats["attempts"] >= owner.limit:
                exc.retryable = False
            raise
        owner.stats["success"] += 1
        return response


class SpotifyClient:
    """Separate token and catalog requests, serializing renewal and API calls."""

    def __init__(self, *, session: Session | None = None, max_attempts: int | None = None,
                 retry_policy: RetryPolicy | None = None, clock=monotonic) -> None:
        Config.validate_spotify()
        cap = Config.SPOTIFY_MAX_HTTP_ATTEMPTS
        self.limit = cap if max_attempts is None else max_attempts
        if type(self.limit) is not int or not 1 <= self.limit <= cap:
            raise ConfigurationError("Invalid Spotify attempt limit.")
        self.stats = Counter()
        self.stopped = False
        self._token, self._expires = "", 0
        self._clock, self._lock = clock, RLock()
        options = dict(session=session, source_name="Spotify", rate_limiter=LIMITER,
                       retry_policy=retry_policy)
        self._accounts = _Transport(Config.SPOTIFY_TOKEN_URL, **options)
        self._api = _Transport(Config.SPOTIFY_BASE_URL, **options)
        self._accounts.owner = self._api.owner = self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self) -> None:
        self._token = ""
        self._accounts.close()
        self._api.close()

    def _authorize(self, req):
        req.headers.clear()
        req.headers["Accept"] = "application/json"
        if req.url == TOKEN and req.method == "POST":
            req.headers["Content-Type"] = "application/x-www-form-urlencoded"
            req.headers["Content-Length"] = str(len(req.body))
            return HTTPBasicAuth(Config.SPOTIFY_CLIENT_ID, Config.SPOTIFY_CLIENT_SECRET)(req)
        if req.method != "GET" or not req.url.startswith(API + "/"):
            raise ConfigurationError("Untrusted Spotify route.")
        req.headers["Authorization"] = "Bearer " + self._token
        return req

    def _ensure_token(self) -> None:
        now = self._clock()
        if self._token and now < self._expires:
            return
        payload = self._accounts.post_json(
            "", data={"grant_type": "client_credentials"}, auth=self._authorize, retry=False
        )
        if (not isinstance(payload, dict) or payload.get("token_type") not in ("Bearer", "bearer")
                or type(payload.get("expires_in")) is not int or payload["expires_in"] <= 0
                or not isinstance(payload.get("access_token"), str)
                or not re.fullmatch(r"[A-Za-z0-9._~+/=-]+", payload["access_token"])):
            self.stopped = True
            raise APIResponseError("Invalid Spotify authentication response.")
        self._token = payload["access_token"]
        lifetime = payload["expires_in"]
        self._expires = now + lifetime - min(30, lifetime // 10)
        self.stats["tokens"] += 1

    def _get(self, path: str, **params) -> dict:
        with self._lock:
            if (self._api.session.params or self._accounts.session.params
                    or self._api.base_url != API or self._accounts.base_url != TOKEN):
                raise ConfigurationError("Unsafe Spotify session.")
            for attempt in range(2):
                if self.stopped or self.stats["attempts"] >= self.limit:
                    raise APIError(error_code="spotify_stopped")
                self._ensure_token()
                before = self.stats["attempts"]
                try:
                    result = self._api.get_json(path, params=params, auth=self._authorize)
                except APIError as exc:
                    if exc.status_code != 401:
                        raise
                    self._token = ""
                    if attempt:
                        self.stopped = True
                        raise
                    continue
                finally:
                    self.stats["retries"] += max(0, self.stats["attempts"] - before - 1)
                if not isinstance(result, dict) or "error" in result:
                    raise APIResponseError("Invalid Spotify response.")
                return result
        raise APIError()

    @staticmethod
    def _page(page: dict, size: int) -> dict:
        if (not isinstance(page, dict) or not isinstance(page.get("items"), list)
                or len(page["items"]) > size):
            raise APIResponseError("Invalid Spotify page.")
        return page

    def search(self, kind: str, query: str, *, limit: int = 5, offset: int = 0) -> dict:
        if (kind not in KINDS or type(limit) is not int or not 1 <= limit <= 10
                or type(offset) is not int or not 0 <= offset <= 1000):
            raise DataValidationError("Invalid Spotify search.")
        data = self._get("search", q=text(query), type=kind, limit=limit, offset=offset)
        return self._page(data.get(kind + "s"), limit)

    def search_soundtracks(self, film: str, composer: str, year: int | None = None) -> dict:
        if year is not None and (type(year) is not int or not 1000 <= year <= 9999):
            raise DataValidationError("Invalid year.")
        query = f"album:{text(film)} artist:{text(composer)}"
        return self.search("album", query + (f" year:{year}" if year else ""))

    def get_detail(self, kind: str, identifier: str) -> dict:
        if kind not in KINDS:
            raise DataValidationError("Invalid Spotify type.")
        data = self._get(kind + "s/" + spotify_id(identifier))
        if data.get("id") != identifier or data.get("type") != kind:
            raise APIResponseError("Spotify identity mismatch.")
        return data

    def album_tracks(self, identifier: str, *, limit: int = 20, offset: int = 0) -> dict:
        if (type(limit) is not int or not 1 <= limit <= 50
                or type(offset) is not int or not 0 <= offset <= 10000):
            raise DataValidationError("Invalid track window.")
        return self._page(self._get("albums/" + spotify_id(identifier) + "/tracks",
                                    limit=limit, offset=offset), limit)
