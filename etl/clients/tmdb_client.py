"""TMDb v3 endpoints, input checks and bounded list iteration."""

import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from sys import float_info
from threading import Lock
from typing import TypeGuard
from urllib.parse import urlsplit

from requests import Response, Session

from etl.clients.base_client import BaseClient, JSONValue
from etl.config import Config
from etl.utils.exceptions import (
    APIError,
    APIResponseError,
    APIUnsafeURLError,
    ConfigurationError,
    DataValidationError,
)
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

type JSONObject = dict[str, JSONValue]
type Query = dict[str, str | int | float]
type DiscoverValue = str | int | float | bool | Sequence[int]

_APPEND_LIMIT = 20
MOVIE_APPEND_SECTIONS = frozenset({
    "credits", "external_ids", "keywords", "videos", "images",
})
_COMPONENT_LISTS = {
    "credits": ("cast", "crew"),
    "keywords": ("keywords",),
    "videos": ("results",),
    "images": ("posters", "backdrops"),
}

_DEFAULT_IMAGE_SIZES = frozenset({
    "w45", "w92", "w154", "w185", "w300", "w342", "w500", "w780", "w1280",
    "h632", "original",
})
_IMAGE_SIZE_FIELDS = (
    "poster_sizes", "backdrop_sizes", "profile_sizes", "logo_sizes",
    "still_sizes",
)
_LANGUAGE = re.compile(r"[A-Za-z]{2}(?:-[A-Za-z]{2})?")
_REGION = re.compile(r"[A-Za-z]{2}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_IMAGE = re.compile(r"/?[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp|svg)", re.I)
_IMAGE_SIZE = re.compile(r"(?:[wh][1-9][0-9]*|original)")
_IDS = re.compile(r"[1-9][0-9]*(?:[,|][1-9][0-9]*)*")
_SORT_KEYS = frozenset({
    "original_title", "popularity", "revenue", "primary_release_date",
    "title", "vote_average", "vote_count",
})
_ID_FILTERS = frozenset({
    "with_genres", "without_genres", "with_keywords", "without_keywords",
    "with_cast", "with_crew", "with_people", "with_companies",
    "without_companies", "with_watch_providers", "without_watch_providers",
})
_WATCH_FILTERS = frozenset({
    "with_watch_providers", "without_watch_providers",
    "with_watch_monetization_types",
})
_COUNT_FILTERS = frozenset({"with_runtime.gte", "with_runtime.lte"})
_NUMBER_FILTERS = frozenset({
    "vote_average.gte", "vote_average.lte", "vote_count.gte", "vote_count.lte",
})
_DATE_FILTERS = frozenset({
    "primary_release_date.gte", "primary_release_date.lte",
    "release_date.gte", "release_date.lte",
})
_WATCH_TYPES = frozenset({"flatrate", "free", "ads", "rent", "buy"})
_LIMITERS: dict[float, RateLimiter] = {}
_LIMITER_LOCK = Lock()


def _shared_limiter(rate: float) -> RateLimiter:
    with _LIMITER_LOCK:
        limiter = _LIMITERS.get(rate)
        if limiter is None:
            limiter = RateLimiter(requests_per_second=rate)
            _LIMITERS[rate] = limiter
        return limiter


def is_tmdb_id(value: object) -> TypeGuard[int]:
    """Check that a value is a positive integral TMDb identifier."""
    return type(value) is int and value > 0


def _positive(value: object, name: str, maximum: int | None = None) -> int:
    if not is_tmdb_id(value) or (maximum is not None and value > maximum):
        raise DataValidationError(
            f"{name} must be a positive integer"
            + (f" up to {maximum}." if maximum else ".")
        )
    return value


def _locale(value: object, name: str) -> str:
    if not isinstance(value, str) or not _LANGUAGE.fullmatch(value):
        raise DataValidationError(
            f"{name} must use a language code such as tr-TR."
        )
    language, separator, region = value.partition("-")
    return language.lower() + separator + region.upper()


def _region(value: object, name: str = "region") -> str:
    if not isinstance(value, str) or not _REGION.fullmatch(value):
        raise DataValidationError(
            f"{name} must use a country code such as TR."
        )
    return value.upper()


def _bool_param(value: object, name: str) -> str:
    if type(value) is not bool:
        raise DataValidationError(f"{name} must be a boolean.")
    return "true" if value else "false"


def _query_text(query: str) -> str:
    if not isinstance(query, str) or not query.strip():
        raise DataValidationError("query must contain text.")
    return query.strip()


def _is_object_list(value: object) -> bool:
    return isinstance(value, list) and all(
        isinstance(row, dict) for row in value
    )


def is_movie_append_payload(section: str, value: object) -> bool:
    """Recognize a complete appended component before reusing it."""
    if not isinstance(value, dict) or value.get("success") is False:
        return False
    if section == "external_ids":
        return any(key != "id" and key.endswith("_id") for key in value)
    return section in _COMPONENT_LISTS and all(
        _is_object_list(value.get(key)) for key in _COMPONENT_LISTS[section]
    )


def _https_base(value: str, name: str) -> str:
    if not isinstance(value, str) or re.search(r"[\x00-\x20\\?#]", value):
        raise ConfigurationError(f"{name} must be an HTTPS base URL.")
    try:
        parts = urlsplit(value)
        valid_port = parts.port in {None, 443}
    except ValueError:
        valid_port = False
    if (
        not valid_port or parts.scheme != "https"
        or not parts.hostname or parts.username is not None
    ):
        raise ConfigurationError(f"{name} must be an HTTPS base URL.")
    return value.rstrip("/")


def _id_filter(value: DiscoverValue, name: str) -> str:
    if is_tmdb_id(value):
        return str(value)
    if isinstance(value, str) and _IDS.fullmatch(value):
        return value
    if isinstance(value, (tuple, list)) and value and all(
        map(is_tmdb_id, value)
    ):
        return ",".join(map(str, value))
    raise DataValidationError(f"{name} must contain positive TMDb IDs.")


def _discover_value(name: str, value: DiscoverValue) -> str | int | float:
    if name == "language":
        return _locale(value, name)
    if name in {"region", "watch_region", "with_origin_country"}:
        return _region(value, name)
    if name == "page":
        return _positive(value, name, Config.TMDB_API_PAGE_LIMIT)
    if name in {"include_adult", "include_video"}:
        return _bool_param(value, name)
    if name in {"primary_release_year", "year"}:
        return _positive(value, name, 9999)
    if name in _DATE_FILTERS:
        if isinstance(value, str) and _DATE.fullmatch(value):
            try:
                return date.fromisoformat(value).isoformat()
            except ValueError:
                pass
        raise DataValidationError(f"{name} must use a valid YYYY-MM-DD date.")
    if name in _COUNT_FILTERS:
        if type(value) is int and value >= 0:
            return value
        raise DataValidationError(f"{name} must be a nonnegative integer.")
    if name in _NUMBER_FILTERS:
        limit = 10 if name.startswith("vote_average") else float_info.max
        if type(value) in {int, float} and 0 <= value <= limit:
            return value
        raise DataValidationError(f"{name} is outside its numeric range.")
    if name in _ID_FILTERS:
        return _id_filter(value, name)
    if name == "with_original_language":
        if isinstance(value, str) and _REGION.fullmatch(value):
            return value.lower()
        raise DataValidationError(
            "with_original_language requires a two-letter code."
        )
    if name == "with_watch_monetization_types":
        if isinstance(value, str) and set(
            re.split(r"[,|]", value)
        ) <= _WATCH_TYPES:
            return value
        raise DataValidationError("Invalid watch monetization type.")
    if name == "sort_by":
        if isinstance(value, str):
            key, _, direction = value.partition(".")
            if key in _SORT_KEYS and direction in {"asc", "desc"}:
                return value
        raise DataValidationError("Invalid movie discovery sort order.")
    raise DataValidationError("Unsupported movie discovery filter.")


@dataclass(frozen=True)
class TMDbPage:
    """Retain raw page metadata alongside the selected unique results."""

    metadata: JSONObject
    results: list[JSONObject]
    raw_count: int
    duplicate_count: int

    @property
    def page(self) -> int:
        return self.metadata["page"]

    @property
    def total_pages(self) -> int:
        return self.metadata["total_pages"]

    @property
    def total_results(self) -> int:
        return self.metadata["total_results"]


class TMDbClient(BaseClient):
    """Fetch raw TMDb objects through the shared HTTPS transport."""

    def __init__(
        self,
        *,
        session: Session | None = None,
        retry_policy: RetryPolicy | None = None,
        rate_limiter: RateLimiter | None = None,
        language: str | None = None,
        region: str | None = None,
        max_http_attempts: int | None = None,
    ) -> None:
        Config.validate_tmdb()
        token = Config.TMDB_ACCESS_TOKEN.strip()
        if not token or not re.fullmatch(r"[\x21-\x7e]+", token):
            raise ConfigurationError("A valid TMDB_ACCESS_TOKEN is required.")

        self.language = _locale(
            Config.DEFAULT_LANGUAGE if language is None else language,
            "language",
        )
        self.region = _region(
            Config.DEFAULT_WATCH_REGION if region is None else region
        )
        self.image_base_url = _https_base(
            Config.TMDB_IMAGE_BASE_URL, "TMDB_IMAGE_BASE_URL"
        )
        self.max_pages = Config.TMDB_MAX_PAGES
        self.include_adult = Config.TMDB_INCLUDE_ADULT
        self._image_sizes = _DEFAULT_IMAGE_SIZES
        self._http_attempts = 0
        self._http_retries = 0
        self._max_http_attempts = (
            None if max_http_attempts is None
            else _positive(max_http_attempts, "max_http_attempts")
        )
        super().__init__(
            _https_base(Config.TMDB_BASE_URL, "TMDB_BASE_URL"),
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            source_name="TMDb",
            session=session,
            retry_policy=retry_policy,
            rate_limiter=(
                _shared_limiter(Config.TMDB_REQUESTS_PER_SECOND)
                if rate_limiter is None else rate_limiter
            ),
        )

    @property
    def http_attempts(self) -> int:
        """Count transport attempts, including those scheduled by retry."""
        return self._http_attempts

    @property
    def http_retries(self) -> int:
        """Count extra transport attempts made by TMDb endpoint methods."""
        return self._http_retries

    def _send_once(
        self, send: Callable[[], Response], method: str, endpoint: str
    ) -> Response:
        if (
            self._max_http_attempts is not None
            and self._http_attempts >= self._max_http_attempts
        ):
            raise ConfigurationError("TMDb HTTP attempt budget exhausted.")
        self._http_attempts += 1
        return super()._send_once(send, method, endpoint)

    def _invalid_response(self, endpoint: str) -> APIResponseError:
        return APIResponseError(
            "Unexpected TMDb response structure.",
            source_name=self.source_name,
            method="GET", endpoint=endpoint,
        )

    def _object(
        self,
        endpoint: str,
        params: Query | None = None
    ) -> JSONObject:
        before = self.http_attempts
        try:
            data = self.get_json(endpoint, params=params)
        except APIError as error:
            if error.attempt is None and self.http_attempts > before:
                error.attempt = self.http_attempts - before
            raise
        finally:
            self._http_retries += max(0, self.http_attempts - before - 1)
        if not isinstance(data, dict) or data.get("success") is False:
            error = self._invalid_response(endpoint)
            error.attempt = self.http_attempts - before
            raise error
        return data

    def _language(self, language: str | None) -> str:
        return self.language if language is None else _locale(
            language,
            "language"
        )

    def _region(self, region: str | None) -> str:
        return self.region if region is None else _region(region)

    def _id_object(
        self, entity: str, entity_id: int, params: Query | None = None,
        *, suffix: str = "", list_keys: tuple[str, ...] = (),
    ) -> JSONObject:
        _positive(entity_id, f"{entity}_id")
        endpoint = f"/{entity}/{entity_id}{suffix}"
        value = self._object(endpoint, params)
        # Appended children can omit their ID. Top-level entity details cannot.
        if (not suffix or "id" in value) and (
            not is_tmdb_id(value.get("id")) or value["id"] != entity_id
        ):
            raise self._invalid_response(endpoint)
        if not all(_is_object_list(value.get(key)) for key in list_keys):
            raise self._invalid_response(endpoint)
        return value

    def _list_object(
        self, endpoint: str, key: str, params: Query | None = None
    ) -> JSONObject:
        value = self._object(endpoint, params)
        if not _is_object_list(value.get(key)):
            raise self._invalid_response(endpoint)
        return value

    def _page_data(
        self, payload: object, expected_page: int, endpoint: str
    ) -> list[JSONObject]:
        if isinstance(payload, dict):
            page = payload.get("page")
            counts = [
                payload.get(name) for name in ("total_pages", "total_results")
            ]
            rows = payload.get("results")
            if (
                is_tmdb_id(page) and page == expected_page
                and all(type(count) is int and count >= 0 for count in counts)
                and _is_object_list(rows)
                and all(is_tmdb_id(row.get("id")) for row in rows)
                and (not rows or page <= counts[0])
            ):
                return rows
        raise self._invalid_response(endpoint)

    def _list_params(self, page: int, language: str | None) -> Query:
        return {
            "page": _positive(page, "page", Config.TMDB_API_PAGE_LIMIT),
            "language": self._language(language),
        }

    def _paged(self, endpoint: str, params: Query) -> JSONObject:
        value = self._object(endpoint, params)
        self._page_data(value, params["page"], endpoint)
        return value

    def iter_pages(
        self,
        fetch_page: Callable[..., JSONObject],
        *,
        start_page: int = 1,
        max_pages: int | None = None,
        max_results: int | None = None,
    ) -> Iterator[TMDbPage]:
        """Yield bounded pages of unique rows and propagate page failures."""
        limit = Config.TMDB_API_PAGE_LIMIT
        first = _positive(start_page, "start_page", limit)
        count = self.max_pages if max_pages is None else max_pages
        _positive(count, "max_pages", limit)
        if max_results is not None:
            _positive(max_results, "max_results")
        return self._iter_pages(fetch_page, first, count, max_results)

    def _iter_pages(
        self,
        fetch_page: Callable[..., JSONObject],
        first: int,
        count: int,
        max_results: int | None,
    ) -> Iterator[TMDbPage]:
        seen: set[int] = set()
        last = min(first + count - 1, Config.TMDB_API_PAGE_LIMIT)
        for number in range(first, last + 1):
            payload = fetch_page(page=number)
            raw = self._page_data(payload, number, "")
            selected = []
            duplicates = 0
            for row in raw:
                source_id = row["id"]
                if source_id in seen:
                    duplicates += 1
                elif max_results is None or len(seen) < max_results:
                    selected.append(row)
                    seen.add(source_id)
            page = TMDbPage(
                {
                    key: value for key,
                    value in payload.items() if key != "results"
                },
                selected, len(raw), duplicates,
            )
            yield page
            reached_limit = len(seen) == max_results
            if not raw or number >= page.total_pages or reached_limit:
                return

    def get_movie_details(
        self,
        movie_id: int,
        *,
        language: str | None = None,
        append_to_response: Iterable[str] = (),
    ) -> JSONObject:
        """Fetch raw film details with optional supported appended objects."""
        params: Query = {"language": self._language(language)}
        if isinstance(append_to_response, str):
            append_to_response = append_to_response.split(",")
        sections = []
        for item in append_to_response:
            if not isinstance(item, str) or item not in MOVIE_APPEND_SECTIONS:
                raise DataValidationError(
                    "Unsupported TMDb appended movie component."
                )
            if item not in sections:
                sections.append(item)
            if len(sections) > _APPEND_LIMIT:
                raise DataValidationError(
                    "Too many appended movie components."
                )
        if sections:
            params["append_to_response"] = ",".join(sections)
        return self._id_object("movie", movie_id, params)

    def get_movie_credits(
        self, movie_id: int, *, language: str | None = None
    ) -> JSONObject:
        return self._id_object(
            "movie", movie_id, {"language": self._language(language)},
            suffix="/credits", list_keys=("cast", "crew"),
        )

    def _image_params(
        self, language: str | None, include_image_language: str | None
    ) -> Query:
        params: Query = {"language": self._language(language)}
        if include_image_language is not None:
            if not isinstance(include_image_language, str):
                raise DataValidationError(
                    "Invalid include_image_language value."
                )
            params["include_image_language"] = ",".join(
                "null" if term == "null" else _locale(
                    term,
                    "include_image_language"
                )
                for term in include_image_language.split(",")
            )
        return params

    def get_movie_images(
        self, movie_id: int, *, language: str | None = None,
        include_image_language: str | None = None,
    ) -> JSONObject:
        return self._id_object(
            "movie", movie_id, self._image_params(
                language,
                include_image_language
            ),
            suffix="/images", list_keys=("posters", "backdrops"),
        )

    def get_movie_videos(
        self, movie_id: int, *, language: str | None = None
    ) -> JSONObject:
        return self._id_object(
            "movie", movie_id, {"language": self._language(language)},
            suffix="/videos", list_keys=("results",),
        )

    def get_movie_keywords(self, movie_id: int) -> JSONObject:
        return self._id_object(
            "movie", movie_id, suffix="/keywords", list_keys=("keywords",)
        )

    def get_movie_external_ids(self, movie_id: int) -> JSONObject:
        return self._external_ids("movie", movie_id)

    def _external_ids(self, entity: str, entity_id: int) -> JSONObject:
        value = self._id_object(entity, entity_id, suffix="/external_ids")
        if "id" not in value and not is_movie_append_payload(
            "external_ids",
            value
        ):
            raise self._invalid_response(f"/{entity}/{entity_id}/external_ids")
        return value

    def get_movie_similar(
        self, movie_id: int, *, page: int = 1, language: str | None = None
    ) -> JSONObject:
        _positive(movie_id, "movie_id")
        return self._paged(
            f"/movie/{movie_id}/similar",
            self._list_params(page, language)
        )

    def get_movie_recommendations(
        self, movie_id: int, *, page: int = 1, language: str | None = None
    ) -> JSONObject:
        _positive(movie_id, "movie_id")
        return self._paged(
            f"/movie/{movie_id}/recommendations",
            self._list_params(page, language),
        )

    def get_movie_watch_providers(self, movie_id: int) -> JSONObject:
        value = self._id_object("movie", movie_id, suffix="/watch/providers")
        if not isinstance(value.get("results"), dict) or not all(
            isinstance(region, dict) for region in value["results"].values()
        ):
            raise self._invalid_response("/movie/{movie_id}/watch/providers")
        return value

    def get_movie_watch_providers_for_region(
        self, movie_id: int, region: str | None = None
    ) -> JSONObject | None:
        country = self._region(region)
        return self.get_movie_watch_providers(movie_id)["results"].get(country)

    def get_movie_release_dates(self, movie_id: int) -> JSONObject:
        return self._id_object(
            "movie", movie_id, suffix="/release_dates", list_keys=("results",)
        )

    def get_movie_translations(self, movie_id: int) -> JSONObject:
        return self._id_object(
            "movie", movie_id, suffix="/translations", list_keys=(
                "translations",
            )
        )

    def discover_movies(
        self,
        filters: Mapping[str, DiscoverValue] | None = None,
        **criteria: DiscoverValue,
    ) -> JSONObject:
        return self._paged(
            "/discover/movie",
            self.discover_params(filters, **criteria)
        )

    def discover_params(
        self,
        filters: Mapping[str, DiscoverValue] | None = None,
        **criteria: DiscoverValue,
    ) -> Query:
        """Prepare supported discovery parameters without an HTTP request."""
        if filters is not None and not isinstance(filters, Mapping):
            raise DataValidationError("Discover filters must be a mapping.")
        merged = dict(filters or {})
        if merged.keys() & criteria.keys():
            raise DataValidationError(
                "Discover filters must be supplied only once."
            )
        merged.update(criteria)
        params: Query = {
            "page": 1, "language": self.language, "region": self.region,
            "include_adult": _bool_param(self.include_adult, "include_adult"),
        }
        for name, value in merged.items():
            params[name] = _discover_value(name, value)
        if merged.keys() & _WATCH_FILTERS:
            params.setdefault("watch_region", self.region)
        return params

    def _search_params(
        self, query: str, page: int, language: str | None,
        include_adult: bool | None,
    ) -> Query:
        return {
            **self._list_params(page, language),
            "query": _query_text(query),
            "include_adult": _bool_param(
                self.include_adult if include_adult is None else include_adult,
                "include_adult",
            ),
        }

    def search_movies(
        self, query: str, *, page: int = 1, language: str | None = None,
        region: str | None = None, year: int | None = None,
        primary_release_year: int | None = None,
        include_adult: bool | None = None,
    ) -> JSONObject:
        params = self._search_params(query, page, language, include_adult)
        params["region"] = self._region(region)
        if year is not None:
            params["year"] = _positive(year, "year", 9999)
        if primary_release_year is not None:
            params["primary_release_year"] = _positive(
                primary_release_year, "primary_release_year", 9999
            )
        return self._paged("/search/movie", params)

    def _movie_list(
        self, kind: str, page: int, language: str | None, region: str | None
    ) -> JSONObject:
        params = self._list_params(page, language)
        params["region"] = self._region(region)
        return self._paged(f"/movie/{kind}", params)

    def get_popular_movies(
        self, *, page: int = 1, language: str | None = None,
        region: str | None = None,
    ) -> JSONObject:
        return self._movie_list("popular", page, language, region)

    def get_top_rated_movies(
        self, *, page: int = 1, language: str | None = None,
        region: str | None = None,
    ) -> JSONObject:
        return self._movie_list("top_rated", page, language, region)

    def get_upcoming_movies(
        self, *, page: int = 1, language: str | None = None,
        region: str | None = None,
    ) -> JSONObject:
        return self._movie_list("upcoming", page, language, region)

    def get_now_playing_movies(
        self, *, page: int = 1, language: str | None = None,
        region: str | None = None,
    ) -> JSONObject:
        return self._movie_list("now_playing", page, language, region)

    def get_trending_movies(
        self, time_window: str = "day", *, language: str | None = None
    ) -> JSONObject:
        if time_window not in ("day", "week"):
            raise DataValidationError("time_window must be day or week.")
        endpoint = f"/trending/movie/{time_window}"
        value = self._object(endpoint, {"language": self._language(language)})
        self._page_data(value, 1, endpoint)
        return value

    def get_person_details(
        self, person_id: int, *, language: str | None = None
    ) -> JSONObject:
        return self._id_object(
            "person", person_id, {"language": self._language(language)}
        )

    def get_person_movie_credits(
        self, person_id: int, *, language: str | None = None
    ) -> JSONObject:
        return self._id_object(
            "person", person_id, {"language": self._language(language)},
            suffix="/movie_credits", list_keys=("cast", "crew"),
        )

    def get_person_external_ids(self, person_id: int) -> JSONObject:
        return self._external_ids("person", person_id)

    def get_person_images(self, person_id: int) -> JSONObject:
        return self._id_object(
            "person", person_id, suffix="/images", list_keys=("profiles",)
        )

    def search_people(
        self, query: str, *, page: int = 1, language: str | None = None,
        include_adult: bool | None = None,
    ) -> JSONObject:
        return self._paged(
            "/search/person", self._search_params(
                query,
                page,
                language,
                include_adult
            )
        )

    def get_popular_people(
        self, *, page: int = 1, language: str | None = None
    ) -> JSONObject:
        return self._paged(
            "/person/popular",
            self._list_params(page, language)
        )

    def get_collection_details(
        self, collection_id: int, *, language: str | None = None
    ) -> JSONObject:
        return self._id_object(
            "collection", collection_id, {
                "language": self._language(language)
            },
            list_keys=("parts",),
        )

    def get_collection_images(
        self, collection_id: int, *, language: str | None = None,
        include_image_language: str | None = None,
    ) -> JSONObject:
        return self._id_object(
            "collection", collection_id,
            self._image_params(language, include_image_language),
            suffix="/images", list_keys=("posters", "backdrops"),
        )

    def get_movie_genres(self, *, language: str | None = None) -> JSONObject:
        return self._list_object(
            "/genre/movie/list", "genres", {
                "language": self._language(language)
            }
        )

    def get_company_details(self, company_id: int) -> JSONObject:
        return self._id_object("company", company_id)

    def get_company_images(self, company_id: int) -> JSONObject:
        return self._id_object(
            "company", company_id, suffix="/images", list_keys=("logos",)
        )

    def get_movie_provider_list(
        self, *, region: str | None = None, language: str | None = None
    ) -> JSONObject:
        return self._list_object(
            "/watch/providers/movie", "results",
            {
                "watch_region": self._region(region),
                "language": self._language(language)
            },
        )

    def get_watch_provider_regions(
        self, *, language: str | None = None
    ) -> JSONObject:
        return self._list_object(
            "/watch/providers/regions", "results", {
                "language": self._language(language)
            }
        )

    def get_configuration(self) -> JSONObject:
        """Fetch the raw configuration and refresh accepted CDN image sizes."""
        config = self._object("/configuration")
        images = config.get("images")
        if not isinstance(images, dict):
            raise self._invalid_response("/configuration")
        sizes = {
            size
            for name in _IMAGE_SIZE_FIELDS
            if isinstance(entries := images.get(name), list)
            for size in entries
            if isinstance(size, str) and _IMAGE_SIZE.fullmatch(size)
        }
        if not sizes:
            raise self._invalid_response("/configuration")
        self._image_sizes = frozenset(sizes)
        return config

    def build_image_url(
        self, image_path: str | None, size: str = "w500"
    ) -> str | None:
        """Build a CDN URL for a single TMDb image filename."""
        if image_path is None or isinstance(
            image_path,
            str
        ) and not image_path.strip():
            return None
        if not isinstance(image_path, str) or not _IMAGE.fullmatch(image_path):
            raise APIUnsafeURLError(
                "Unsafe TMDb image path.",
                source_name=self.source_name
            )
        if not isinstance(size, str) or size not in self._image_sizes:
            raise DataValidationError("Unsupported TMDb image size.")
        if image_path.lower().endswith(".svg") and size != "original":
            raise DataValidationError(
                "Use the original size for an SVG image."
            )
        return f"{self.image_base_url}/{size}/{image_path.lstrip('/')}"

    @staticmethod
    def build_video_url(site: str, key: str) -> str | None:
        """Return a viewing URL for a supported video site and valid key."""
        if not isinstance(site, str) or not isinstance(key, str):
            raise DataValidationError("Invalid video site or key.")
        if site.casefold() == "youtube":
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", key):
                raise DataValidationError("Invalid YouTube video key.")
            return f"https://www.youtube.com/watch?v={key}"
        if site.casefold() == "vimeo":
            if not re.fullmatch(r"[0-9]+", key):
                raise DataValidationError("Invalid Vimeo video key.")
            return f"https://vimeo.com/{key}"
        return None
