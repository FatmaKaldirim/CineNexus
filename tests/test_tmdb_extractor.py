"""Offline tests for TMDb extraction plans and partial data envelopes."""

from datetime import datetime

import pytest

from etl.clients.tmdb_client import TMDbClient
from etl.config import Config
from etl.extract import tmdb_extractor as extraction
from etl.extract.tmdb_extractor import TMDbExtractor
from etl.utils.exceptions import (
    APIAuthenticationError,
    APIError,
    APIResourceNotFoundError,
    APIRetryExhaustedError,
    ConfigurationError,
    DataValidationError,
    classify_http_error,
)


class FixtureClient(TMDbClient):
    """Use real endpoint planning with a fixture transport."""

    def __init__(self) -> None:
        self.language, self.region = "tr-TR", "TR"
        self.max_pages, self.include_adult = 5, False
        self.source_name = "TMDb"
        self._http_attempts = 0
        self._http_retries = 0
        self.calls: list[tuple[str, dict]] = []
        self.replies: dict[object, object] = {}
        self.close_count = 0

    def close(self) -> None:
        self.close_count += 1

    def _object(self, endpoint: str, params: dict | None = None) -> dict:
        params = params or {}
        self._http_attempts += 1
        self.calls.append((endpoint, params))
        response = self.replies.get((endpoint, params.get("page")))
        if response is None:
            response = self.replies.get(endpoint)
        if isinstance(response, BaseException):
            raise response
        if response is not None:
            return response

        parts = endpoint.strip("/").split("/")
        suffix = "/".join(parts[2:])
        if (
            parts[0] in {"search", "trending", "discover"}
            or len(parts) == 2 and parts[1] in {
                "popular",
                "top_rated",
                "upcoming",
                "now_playing"
            }
            or suffix in {"similar", "recommendations"}
        ):
            return {
                "page": params.get("page", 1),
                "total_pages": 1, "total_results": 2,
                "results": [{"id": 42}, {"id": 84}],
            }
        if endpoint == "/genre/movie/list":
            return {"genres": [{"id": 18, "name": "Dram"}]}
        if endpoint == "/watch/providers/movie":
            return {"results": [{"provider_id": 7}]}
        if endpoint == "/watch/providers/regions":
            return {"results": [{"iso_3166_1": "TR"}]}

        fragments = {
            "credits": {"cast": [{"id": 7, "character": "Örnek"}], "crew": []},
            "external_ids": {"imdb_id": "tt0000042"},
            "keywords": {"keywords": [{"id": 5, "name": "uzay"}]},
            "images": {
                "posters": [],
                "backdrops": [],
                "logos": [],
                "profiles": []
            },
            "videos": {"results": [{"key": "sample", "site": "Other"}]},
            "watch/providers": {
                "results": {"TR": {"flatrate": []}, "US": {"buy": []}}
            },
            "release_dates": {"results": []},
            "translations": {"translations": []},
            "movie_credits": {
                "cast": [{"id": 42, "title": "Örnek"}],
                "crew": []
            },
        }
        if suffix:
            return {"id": int(parts[1]), **fragments[suffix]}
        result = {
            "id": int(parts[1]), "title": "Örnek", "budget": 0, "revenue": 0,
            "unmapped_raw_field": {"kept": True}, "parts": [],
        }
        for section in params.get("append_to_response", "").split(","):
            if section:
                result[section] = fragments[section]
        return result


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FixtureClient:
    monkeypatch.setattr(Config, "TMDB_USE_APPEND_TO_RESPONSE", True)
    monkeypatch.setattr(Config, "TMDB_DEFAULT_EXTRACTION_PROFILE", "standard")
    return FixtureClient()


def test_basic_profile_uses_combined_request_and_preserves_details(
    fake: FixtureClient
) -> None:
    result = TMDbExtractor(fake).extract_movie(42, profile="basic")
    assert result["status"] == "success"
    assert result["source_id"] == 42 and result["entity_type"] == "movie"
    assert result["language"] == "tr-TR" and result["region"] == "TR"
    assert datetime.fromisoformat(
        result["fetched_at"]
    ).utcoffset().total_seconds() == 0
    assert result["data"]["details"]["budget"] == 0
    assert result["data"]["details"]["unmapped_raw_field"] == {"kept": True}
    assert "external_ids" not in result["data"]["details"]
    assert result["data"]["external_ids"]["imdb_id"] == "tt0000042"
    assert fake.calls == [
        (
            "/movie/42",
            {"language": "tr-TR", "append_to_response": "external_ids"}
        )
    ]
    assert result["http_attempts"] == 1


@pytest.mark.parametrize(
    ("profile", "attempts"),
    [("standard", 2), ("full", 6)]
)
def test_profiles_and_separate_watch_availability(
    fake: FixtureClient, profile: str, attempts: int
) -> None:
    result = TMDbExtractor(fake).extract_movie(42, profile=profile)
    assert result["status"] == "success"
    assert result["http_attempts"] == attempts
    assert result["errors"] == []
    assert set(result["data"]) == set(result["endpoint_categories"])
    assert set(result["data"]["watch_providers"]["results"]) == {"TR", "US"}
    assert sum(path == "/movie/42/credits" for path, _ in fake.calls) == 0
    if profile == "full":
        assert "videos" in result["data"]
        assert "release_dates" in result["data"]
        assert "translations" in result["data"]


def test_custom_profile_and_disabled_append(fake: FixtureClient) -> None:
    result = TMDbExtractor(fake).extract_movie(
        42, categories=[
            "details",
            "images",
            "images"
        ], use_append_to_response=False
    )
    assert result["extraction_profile"] == "custom"
    assert set(result["data"]) == {"details", "images"}
    assert [path for path, _ in fake.calls] == [
        "/movie/42",
        "/movie/42/images"
    ]
    assert "append_to_response" not in fake.calls[0][1]


def test_missing_and_malformed_appended_components_fall_back(
    fake: FixtureClient
) -> None:
    fake.replies["/movie/42"] = {
        "id": 42,
        "title": "Örnek",
        "images": {"success": False}
    }
    result = TMDbExtractor(fake).extract_movie(
        42,
        categories=["images", "external_ids"]
    )
    assert result["status"] == "success"
    assert set(result["data"]) == {"details", "images", "external_ids"}
    assert result["data"]["details"] == {"id": 42, "title": "Örnek"}
    assert [path for path, _ in fake.calls] == [
        "/movie/42", "/movie/42/external_ids", "/movie/42/images",
    ]


@pytest.mark.parametrize(
    "arguments", [
        {"profile": "unknown"},
        {"categories": ["unknown"]},
        {"categories": "credits"}
    ]
)
def test_invalid_selection_is_rejected_before_http(
    fake: FixtureClient, arguments: dict
) -> None:
    with pytest.raises(DataValidationError):
        TMDbExtractor(fake).extract_movie(42, **arguments)
    assert fake.calls == []


def test_mandatory_failure_hides_no_error_and_skips_optional_components(
    fake: FixtureClient,
) -> None:
    fake.replies["/movie/42"] = APIResourceNotFoundError(status_code=404)
    record = TMDbExtractor(fake).extract_movie(42, profile="full")
    assert record["status"] == "failed" and record["data"] == {}
    assert record["errors"][0]["category"] == "details"
    assert record["errors"][0]["status_code"] == 404
    assert record["errors"][0]["attempts"] == 1
    assert len(fake.calls) == 1


def test_optional_failure_retains_successes_and_masks_credentials(
    fake: FixtureClient
) -> None:
    secret = "synthetic-response-token"
    fake.replies["/movie/42/videos"] = APIError(f"access_token={secret}")
    record = TMDbExtractor(fake).extract_movie(
        42, profile="full", use_append_to_response=False
    )
    assert record["status"] == "partial_success"
    assert "videos" not in record["data"]
    assert record["data"]["credits"] and record["data"]["watch_providers"]
    assert record["errors"][0]["category"] == "videos"
    assert secret not in str(record)
    assert "translations" in record["data"]


def test_programming_exception_is_not_swallowed(fake: FixtureClient) -> None:
    fake.replies["/movie/42"] = RuntimeError("programming failure")
    with pytest.raises(RuntimeError, match="programming failure"):
        TMDbExtractor(fake).extract_movie(42)


def test_batch_deduplicates_reports_invalid_ids_and_keeps_request_limit(
    fake: FixtureClient,
) -> None:
    result = TMDbExtractor(fake).extract_movies(
        [42, 42, True, -1, 84, 99], max_movies=2, profile="basic"
    )
    summary = result["summary"]
    assert summary["requested_movies"] == 6
    assert summary["inspected_ids"] == 5
    assert summary["processed_movies"] == summary["successful_movies"] == 2
    assert summary["invalid_ids"] == 2 and summary["duplicate_ids"] == 1
    assert summary["status"] == "partial_success"
    assert summary["http_attempts"] == 2
    assert summary["duration_seconds"] >= 0
    assert len(summary["errors"]) == 2
    assert [item["source_id"] for item in result["records"]] == [42, 84]


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (APIAuthenticationError(status_code=401), "authentication"),
        (classify_http_error(403), "authentication"),
        (
            APIRetryExhaustedError(
                classify_http_error(429, retry_after=120),
                deferred=True
            ),
            "retry_deferred"
        ),
        (APIRetryExhaustedError(classify_http_error(503)), "retry_exhausted"),
    ],
)
def test_batch_stops_for_auth_and_long_running_failures(
    fake: FixtureClient, failure: APIError, reason: str,
) -> None:
    fake.replies["/movie/42/watch/providers"] = failure
    result = TMDbExtractor(fake).extract_movies([42, 84, 99])
    assert result["records"][0]["status"] == "partial_success"
    assert result["summary"]["status"] == "aborted"
    assert result["summary"]["stop_reason"] == reason
    assert result["summary"]["processed_movies"] == 1
    assert all(path.startswith("/movie/42") for path, _ in fake.calls)
    if reason == "retry_deferred":
        assert result["summary"]["errors"][0]["retry_after"] == 120


@pytest.mark.parametrize(
    ("method", "args", "expected_path"),
    [
        ("extract_popular_movies", (), "/movie/popular"),
        ("extract_top_rated_movies", (), "/movie/top_rated"),
        ("extract_upcoming_movies", (), "/movie/upcoming"),
        ("extract_now_playing_movies", (), "/movie/now_playing"),
        ("extract_trending_movies", ("day",), "/trending/movie/day"),
        ("extract_trending_movies", ("week",), "/trending/movie/week"),
        (
            "extract_discovered_movies",
            ({"with_genres": [12]},),
            "/discover/movie"
        ),
        ("extract_searched_movies", ("Örnek Film",), "/search/movie"),
    ],
)
def test_all_list_entrypoints_are_bounded_and_default_to_list_only(
    fake: FixtureClient, method: str, args: tuple, expected_path: str
) -> None:
    result = getattr(TMDbExtractor(fake), method)(*args, max_results=1)
    assert result["movie_ids"] == [42]
    assert result["details"] is None
    assert result["summary"]["http_attempts"] == 1
    assert [path for path, _ in fake.calls] == [expected_path]
    if "trending" in expected_path:
        assert "page" not in fake.calls[0][1]


def test_page_failure_returns_data_and_error_instead_of_silently_finishing(
    fake: FixtureClient,
) -> None:
    fake.replies[("/movie/popular", 1)] = {
        "page": 1, "total_pages": 3,
        "total_results": 42, "results": [{"id": 42}],
    }
    fake.replies[
        ("/movie/popular", 2)
    ] = APIResourceNotFoundError(status_code=404)
    result = TMDbExtractor(fake).extract_popular_movies()
    assert result["movie_ids"] == [42]
    assert result["summary"]["status"] == "partial_success"
    assert result["summary"]["pages_collected"] == 1
    assert result["summary"]["errors"][0]["status_code"] == 404
    assert result["summary"]["http_attempts"] == 2


def test_list_then_details_collects_unique_films_only_once(
    fake: FixtureClient
) -> None:
    fake.replies[("/movie/popular", 1)] = {
        "page": 1, "total_pages": 2, "total_results": 3,
        "results": [{"id": 42}, {"id": 84}],
    }
    fake.replies[("/movie/popular", 2)] = {
        "page": 2, "total_pages": 2, "total_results": 3,
        "results": [{"id": 42}, {"id": 99}],
    }
    result = TMDbExtractor(fake).extract_popular_movies(
        with_details=True,
        profile="basic",
        max_movies=2
    )
    assert result["movie_ids"] == [42, 84, 99]
    assert result["pages"][1]["duplicate_count"] == 1
    assert result["details"]["summary"]["http_attempts"] == 2
    assert result["summary"]["http_attempts"] == 4
    assert [path for path, _ in fake.calls] == [
        "/movie/popular", "/movie/popular", "/movie/42", "/movie/84",
    ]


def test_person_company_collection_genre_and_provider_extraction(
    fake: FixtureClient
) -> None:
    extractor = TMDbExtractor(fake)
    person = extractor.extract_person(7)
    assert person["status"] == "success"
    assert person["source_id"] == 7
    assert person["data"]["movie_credits"]["cast"][0]["id"] == 42
    assert "movie_id" not in person["data"]["movie_credits"]["cast"][0]
    assert person["data"]["external_ids"]["imdb_id"] == "tt0000042"
    assert extractor.extract_company(2)["data"]["details"]["id"] == 2
    assert extractor.extract_collection(4)["data"]["details"]["parts"] == []
    genres = extractor.extract_movie_genres()["data"]["genres"]["genres"]
    assert genres[0]["id"] == 18
    available = extractor.extract_watch_providers()
    assert available["data"]["providers"]["results"][0]["provider_id"] == 7
    assert available["data"]["regions"]["results"][0]["iso_3166_1"] == "TR"


def test_extractor_closes_only_clients_it_creates(
    fake: FixtureClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    with TMDbExtractor(fake) as borrowed:
        assert borrowed.client is fake
    assert fake.close_count == 0
    monkeypatch.setattr(extraction, "TMDbClient", lambda: fake)
    with TMDbExtractor() as owned:
        assert owned.client is fake
    owned.close()
    assert fake.close_count == 1
    with pytest.raises(RuntimeError):
        owned.extract_movie(42)


def test_discovery_provenance_tracks_the_effective_query_locale(
    fake: FixtureClient,
) -> None:
    result = TMDbExtractor(fake).extract_discovered_movies(
        {"language": "en-us", "region": "us", "with_watch_providers": "8"}
    )
    assert result["summary"]["language"] == "en-US"
    assert result["summary"]["region"] == "US"
    assert fake.calls[0][1]["watch_region"] == "TR"


def test_live_smoke_is_opt_in_and_uses_a_bounded_client(
    fake: FixtureClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    budgets = []

    def create(*, max_http_attempts: int) -> FixtureClient:
        budgets.append(max_http_attempts)
        fake._closed = False
        return fake

    monkeypatch.setattr(extraction, "TMDbClient", create)
    monkeypatch.setattr(Config, "TMDB_LIVE_TEST_ENABLED", False)
    assert extraction.run_live_smoke()["status"] == "skipped"
    assert budgets == [] and fake.calls == []
    monkeypatch.setattr(Config, "TMDB_LIVE_TEST_ENABLED", True)
    monkeypatch.setattr(
        Config,
        "TMDB_BASE_URL",
        "https://api.themoviedb.org/3"
    )
    monkeypatch.setattr(Config, "TMDB_LIVE_TEST_MAX_REQUESTS", 15)
    fake.replies["/movie/157336"] = {
        "id": 157336, "original_title": "Interstellar", "budget": 0,
        "revenue": 0, "genres": [{"id": 18}],
        "poster_path": None,
        "external_ids": {"imdb_id": "tt0816692"},
        "credits": {"crew": [{"job": "Director", "id": 17}], "cast": []},
        "videos": {"results": []},
    }
    fake.replies["/search/movie"] = {
        "page": 1, "total_pages": 1, "total_results": 2,
        "results": [
            {"id": 80, "title": "Dune", "release_date": "2021-09-01"},
            {"id": 81, "title": "Dune", "release_date": "2021-10-01"},
        ],
    }
    fake.replies["/movie/80"] = {
        "id": 80, "title": "Dune", "release_date": "2021-09-01",
        "external_ids": {"imdb_id": "tt0000000"},
    }
    fake.replies["/movie/81"] = {
        "id": 81, "title": "Dune", "release_date": "2021-10-01",
        "external_ids": {"imdb_id": "tt1160419"},
        "belongs_to_collection": {"id": 82},
    }
    fake.replies["/collection/82"] = {"id": 82, "parts": [{"id": 81}]}
    fake.replies["/person/17"] = {"id": 17, "name": "Synthetic director"}
    result = extraction.run_live_smoke()
    assert budgets == [15]
    assert result["status"] == "success" and result["http_attempts"] == 10
    assert result["http_retries"] == 0
    assert result["checks"]["interstellar"]["imdb_id"] == "tt0816692"
    assert result["checks"]["dune"]["source_id"] == 81
    assert result["checks"]["dune"]["collection_id"] == 82
    assert result["checks"]["person"]["source_id"] == 17
    assert result["checks"]["pagination"]["pages"] == [1]
    assert "data" not in result
    monkeypatch.setattr(Config, "TMDB_BASE_URL", "https://outside.test/3")
    with pytest.raises(ConfigurationError, match="official"):
        extraction.run_live_smoke()
    assert budgets == [15]


def test_live_smoke_auth_failure_halts_the_remaining_checks(
    fake: FixtureClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Config, "TMDB_LIVE_TEST_ENABLED", True)
    base_url = "https://api.themoviedb.org/3"
    monkeypatch.setattr(Config, "TMDB_BASE_URL", base_url)
    monkeypatch.setattr(Config, "TMDB_LIVE_TEST_MAX_REQUESTS", 45)
    budgets = []

    def create(*, max_http_attempts: int) -> FixtureClient:
        budgets.append(max_http_attempts)
        return fake

    monkeypatch.setattr(extraction, "TMDbClient", create)
    fake.replies["/movie/157336"] = APIAuthenticationError(status_code=401)
    result = extraction.run_live_smoke()
    assert budgets == [20]
    assert result["http_attempts"] == 1
    assert result["checks"]["interstellar"]["issues"][0]["http_status"] == 401
    assert all(
        result["checks"][name] == {
            "status": "skipped", "reason": "authentication",
        }
        for name in ("dune", "person", "pagination")
    )
