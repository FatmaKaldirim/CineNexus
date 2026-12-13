"""Offline tests for TMDb endpoint mapping and pagination."""

import json
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from requests import PreparedRequest, Response, Session

from etl.clients.base_client import BaseClient
from etl.clients.tmdb_client import TMDbClient
from etl.config import Config
from etl.extract.tmdb_extractor import TMDbExtractor
from etl.utils.exceptions import (
    APIAuthenticationError,
    APIResponseError,
    APIUnsafeURLError,
    ConfigurationError,
    DataValidationError,
)
from etl.utils.file_utils import RawJSONStore
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

_TEST_TOKEN = "synthetic-tmdb-read-token"


def page(
    number: int = 1,
    total: int = 1,
    ids: tuple[int, ...] = (42,)
) -> dict:
    return {
        "page": number, "total_pages": total, "total_results": total * 20,
        "results": [{"id": value, "title": "Örnek"} for value in ids],
    }


class Transport:
    """A Requests adapter double that records real prepared requests."""

    def __init__(self) -> None:
        self.requests: list[PreparedRequest] = []
        self.payloads: list[tuple[int, object]] = []

    def send(self, request: PreparedRequest, **options: object) -> Response:
        assert options["verify"] is True
        self.requests.append(request)
        status, payload = self.payloads.pop(0)
        response = Response()
        response.request = request
        response.url = request.url
        response.status_code = status
        response._content = json.dumps(
            payload,
            ensure_ascii=False
        ).encode("utf-8")
        response._content_consumed = True
        return response


@pytest.fixture
def client_setup(
    monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Session, Transport]]:
    monkeypatch.setattr(Config, "TMDB_ACCESS_TOKEN", _TEST_TOKEN)
    monkeypatch.setattr(Config, "TMDB_API_KEY", "unused-synthetic-key")
    monkeypatch.setattr(
        Config,
        "TMDB_BASE_URL",
        "https://api.themoviedb.org/3"
    )
    monkeypatch.setattr(
        Config,
        "TMDB_IMAGE_BASE_URL",
        "https://image.tmdb.org/t/p/"
    )
    monkeypatch.setattr(Config, "DEFAULT_LANGUAGE", "tr-TR")
    monkeypatch.setattr(Config, "DEFAULT_WATCH_REGION", "TR")
    monkeypatch.setattr(Config, "TMDB_INCLUDE_ADULT", False)
    transport = Transport()
    with Session() as session:
        session.trust_env = False
        monkeypatch.setattr(
            session.get_adapter("https://api.themoviedb.org"),
            "send",
            transport.send
        )
        yield session, transport


@pytest.fixture
def client(
    client_setup: tuple[Session, Transport]
) -> Iterator[tuple[TMDbClient, Transport]]:
    session, transport = client_setup
    with TMDbClient(
        session=session, retry_policy=RetryPolicy(max_retries=0),
        rate_limiter=RateLimiter(),
    ) as tmdb:
        yield tmdb, transport


def test_constructor_reuses_base_without_requests(
    client_setup: tuple[Session, Transport], monkeypatch: pytest.MonkeyPatch
) -> None:
    session, transport = client_setup
    monkeypatch.setattr(Config, "GOOGLE_BOOKS_API_KEY", "")
    monkeypatch.setattr(Config, "SPOTIFY_CLIENT_SECRET", "")
    monkeypatch.setattr(Config, "REQUEST_TIMEOUT", 11)
    monkeypatch.setattr(Config, "MAX_RETRIES", 1)
    monkeypatch.setattr(Config, "RETRY_DELAY", 0.75)
    with TMDbClient(
        session=session
    ) as first, TMDbClient(session=session) as second:
        assert isinstance(first, BaseClient)
        assert first.language == "tr-TR" and first.region == "TR"
        assert first.headers["Authorization"] == f"Bearer {_TEST_TOKEN}"
        assert first.headers["Accept"] == "application/json"
        assert first.timeout == 11
        assert first.retry_policy.max_retries == 1
        assert first.retry_policy.base_delay == 0.75
        assert first.rate_limiter is second.rate_limiter
        assert first.http_attempts == 0
    assert transport.requests == []


@pytest.mark.parametrize("token", ["", " ", "invalid token", "bad\nvalue"])
def test_missing_or_invalid_token_is_rejected(
    client_setup: tuple[Session, Transport], monkeypatch: pytest.MonkeyPatch,
    token: str,
) -> None:
    session, transport = client_setup
    monkeypatch.setattr(Config, "TMDB_ACCESS_TOKEN", token)
    with pytest.raises(
        ConfigurationError,
        match="TMDB_ACCESS_TOKEN"
    ) as caught:
        TMDbClient(session=session)
    if token.strip():
        assert token not in str(caught.value)
    assert transport.requests == []


@pytest.mark.parametrize(
    ("method", "args", "path", "params", "body"),
    [
        (
            "get_movie_details",
            (42,),
            "/movie/42",
            {"language": "tr-TR"},
            {"id": 42, "budget": 0}
        ),
        (
            "get_movie_credits",
            (42,),
            "/movie/42/credits",
            {"language": "tr-TR"},
            {"cast": [], "crew": []}
        ),
        (
            "get_movie_images",
            (42,),
            "/movie/42/images",
            {"language": "tr-TR"},
            {"posters": [], "backdrops": [], "logos": []}
        ),
        (
            "get_movie_videos",
            (42,),
            "/movie/42/videos",
            {"language": "tr-TR"},
            {"results": []}
        ),
        (
            "get_movie_keywords",
            (42,),
            "/movie/42/keywords",
            {},
            {"keywords": []}
        ),
        (
            "get_movie_external_ids",
            (42,),
            "/movie/42/external_ids",
            {},
            {"id": 42, "imdb_id": None}
        ),
        (
            "get_movie_similar",
            (42,),
            "/movie/42/similar",
            {"language": "tr-TR", "page": "1"},
            page()
        ),
        (
            "get_movie_recommendations",
            (42,),
            "/movie/42/recommendations",
            {"language": "tr-TR", "page": "1"},
            page()
        ),
        (
            "get_movie_watch_providers",
            (42,),
            "/movie/42/watch/providers",
            {},
            {"id": 42, "results": {}}
        ),
        (
            "get_movie_release_dates",
            (42,),
            "/movie/42/release_dates",
            {},
            {"results": []}
        ),
        (
            "get_movie_translations",
            (42,),
            "/movie/42/translations",
            {},
            {"translations": []}
        ),
        (
            "discover_movies",
            (),
            "/discover/movie",
            {
                "language": "tr-TR",
                "region": "TR",
                "page": "1",
                "include_adult": "false"
            },
            page()
        ),
        (
            "search_movies",
            ("örnek film",),
            "/search/movie",
            {
                "query": "örnek film",
                "region": "TR",
                "language": "tr-TR",
                "page": "1",
                "include_adult": "false"
            },
            page()
        ),
        (
            "get_popular_movies",
            (),
            "/movie/popular",
            {"region": "TR", "language": "tr-TR", "page": "1"},
            page()
        ),
        (
            "get_top_rated_movies",
            (),
            "/movie/top_rated",
            {"region": "TR", "language": "tr-TR", "page": "1"},
            page()
        ),
        (
            "get_upcoming_movies",
            (),
            "/movie/upcoming",
            {"region": "TR", "language": "tr-TR", "page": "1"},
            page()
        ),
        (
            "get_now_playing_movies",
            (),
            "/movie/now_playing",
            {"region": "TR", "language": "tr-TR", "page": "1"},
            page()
        ),
        (
            "get_trending_movies",
            ("week",),
            "/trending/movie/week",
            {"language": "tr-TR"},
            page()
        ),
        (
            "get_person_details",
            (42,),
            "/person/42",
            {"language": "tr-TR"},
            {"id": 42, "biography": "Örnek"}
        ),
        (
            "get_person_movie_credits",
            (42,),
            "/person/42/movie_credits",
            {"language": "tr-TR"},
            {"cast": [{"id": 71}], "crew": []}
        ),
        (
            "get_person_external_ids",
            (42,),
            "/person/42/external_ids",
            {},
            {"id": 42, "imdb_id": "nm0000001"}
        ),
        (
            "get_person_images",
            (42,),
            "/person/42/images",
            {},
            {"profiles": []}
        ),
        (
            "search_people",
            ("örnek kişi",),
            "/search/person",
            {
                "query": "örnek kişi",
                "language": "tr-TR",
                "page": "1",
                "include_adult": "false"
            },
            page()
        ),
        (
            "get_popular_people",
            (),
            "/person/popular",
            {"language": "tr-TR", "page": "1"},
            page()
        ),
        (
            "get_collection_details",
            (42,),
            "/collection/42",
            {"language": "tr-TR"},
            {"id": 42, "parts": []}
        ),
        (
            "get_collection_images",
            (42,),
            "/collection/42/images",
            {"language": "tr-TR"},
            {"posters": [], "backdrops": []}
        ),
        (
            "get_movie_genres",
            (),
            "/genre/movie/list",
            {"language": "tr-TR"},
            {"genres": []}
        ),
        (
            "get_company_details",
            (42,),
            "/company/42",
            {},
            {"id": 42, "name": "Örnek"}
        ),
        ("get_company_images", (42,), "/company/42/images", {}, {"logos": []}),
        (
            "get_movie_provider_list",
            (),
            "/watch/providers/movie",
            {"watch_region": "TR", "language": "tr-TR"},
            {"results": []}
        ),
        (
            "get_watch_provider_regions",
            (),
            "/watch/providers/regions",
            {"language": "tr-TR"},
            {"results": []}
        ),
        (
            "get_configuration",
            (),
            "/configuration",
            {},
            {"images": {"poster_sizes": ["w500"]}}
        ),
    ],
    ids=[
        "movie-details", "movie-credits", "movie-images", "movie-videos",
        "movie-keywords", "movie-external-ids", "movie-similar",
        "movie-recommendations", "movie-watch", "movie-dates",
        "movie-translations", "discover", "search-movies", "popular",
        "top-rated", "upcoming", "playing",
        "trending", "person-details", "person-credits", "person-external-ids",
        "person-images", "search-people", "popular-people", "collection",
        "collection-images", "genres", "company", "company-images",
        "provider-list", "provider-regions", "configuration",
    ],
)
def test_endpoint(
    client: tuple[TMDbClient, Transport], method: str, args: tuple, path: str,
    params: dict[str, str], body: dict,
) -> None:
    tmdb, transport = client
    transport.payloads.append((200, body))
    result = getattr(tmdb, method)(*args)
    assert result == body
    assert tmdb.http_attempts == 1
    assert len(transport.requests) == 1
    request = transport.requests[0]
    assert request.method == "GET"
    assert request.headers["Authorization"] == f"Bearer {_TEST_TOKEN}"
    url = urlsplit(request.url)
    assert url.path == "/3" + path
    assert parse_qs(url.query) == {
        key: [value] for key,
        value in params.items()
    }


@pytest.mark.parametrize(
    ("method", "args", "kwargs"),
    [
        ("get_movie_details", (-1,), {}),
        ("get_movie_credits", (0,), {}),
        ("get_movie_external_ids", ("42",), {}),
        ("get_movie_images", (True,), {}),
        ("get_person_details", (False,), {}),
        ("get_company_details", (float("nan"),), {}),
        ("get_collection_images", (0,), {}),
        ("search_movies", ("  ",), {}),
        ("search_people", ("",), {}),
        ("get_popular_movies", (), {"page": 501}),
        ("get_top_rated_movies", (), {"page": True}),
        ("get_trending_movies", ("month",), {}),
        ("search_movies", ("film",), {"year": False}),
        ("search_movies", ("film",), {"region": "Turkey"}),
        ("get_movie_credits", (42,), {"language": "Turkish"}),
        (
            "get_movie_details",
            (42,),
            {"append_to_response": ["account_states"]}
        ),
        ("discover_movies", (), {"api_key": "blocked"}),
        ("discover_movies", (), {"include_adult": "yes"}),
        ("discover_movies", (), {"with_runtime.gte": -1}),
        ("discover_movies", (), {"vote_average.gte": float("nan")}),
        ("discover_movies", (), {"primary_release_date.lte": "2026-02-30"}),
        ("discover_movies", (), {"with_watch_monetization_types": "piracy"}),
        ("discover_movies", (), {"sort_by": "unknown.asc"}),
        ("iter_pages", (Mock(),), {"max_results": 0}),
        ("iter_pages", (Mock(),), {"start_page": False}),
        ("iter_pages", (Mock(),), {"max_pages": 501}),
    ],
)
def test_invalid_inputs_never_send(
    client: tuple[
        TMDbClient,
        Transport
    ], method: str, args: tuple, kwargs: dict
) -> None:
    tmdb, transport = client
    with pytest.raises(DataValidationError):
        getattr(tmdb, method)(*args, **kwargs)
    assert transport.requests == []


def test_search_discover_and_image_params(
    client: tuple[TMDbClient, Transport]
) -> None:
    tmdb, transport = client
    transport.payloads.extend(
        [
            (200, page(2, 3)),
            (200, page()),
            (200, {"posters": [], "backdrops": []})
        ]
    )
    tmdb.search_movies(
        "  Gün Işığı  ",
        language="en-us",
        region="us",
        year=2020,
        page=2
    )
    tmdb.discover_movies({
        "with_genres": [12, 14], "with_watch_providers": "8|9",
        "with_watch_monetization_types": "rent,buy", "with_runtime.gte": 80,
        "primary_release_date.gte": "2010-01-01",
        "sort_by": "vote_average.desc",
        "include_video": True, "vote_count.gte": 900,
    })
    tmdb.get_collection_images(42, include_image_language="en-US,null")
    queries = [parse_qs(urlsplit(req.url).query) for req in transport.requests]
    assert queries[0] == {
        "query": ["Gün Işığı"], "region": ["US"], "language": ["en-US"],
        "year": ["2020"], "page": ["2"], "include_adult": ["false"],
    }
    assert queries[1]["watch_region"] == ["TR"]
    assert queries[1]["with_genres"] == ["12,14"]
    assert queries[1]["with_watch_providers"] == ["8|9"]
    assert queries[1]["include_video"] == ["true"]
    assert "page_size" not in queries[1]
    assert queries[2]["include_image_language"] == ["en-US,null"]


def test_append_deduplicates_and_preserves_all_payload_fields(
    client: tuple[TMDbClient, Transport],
) -> None:
    tmdb, transport = client
    payload = {
        "id": 42,
        "title": "Örnek",
        "budget": 0,
        "credits": {"cast": [], "crew": []}
    }
    transport.payloads.append((200, payload))
    actual = tmdb.get_movie_details(
        42,
        append_to_response=["credits", "credits", "videos"]
    )
    assert actual == payload
    assert parse_qs(
        urlsplit(transport.requests[0].url).query
    )["append_to_response"] == [
        "credits,videos",
    ]


def test_watch_providers_preserve_regions_and_access_types(
    client: tuple[TMDbClient, Transport],
) -> None:
    tmdb, transport = client
    tr = {
        "flatrate": [{"provider_id": 1}], "rent": [{"provider_id": 2}],
        "buy": [{"provider_id": 4}], "free": [], "ads": [],
        "link": "https://example.test/watch",
    }
    payload = {
        "id": 42,
        "results": {"TR": tr, "US": {"buy": [{"provider_id": 3}]}}
    }
    transport.payloads.extend([(200, payload)] * 3)
    assert tmdb.get_movie_watch_providers(42) == payload
    assert tmdb.get_movie_watch_providers_for_region(42) == tr
    assert tmdb.get_movie_watch_providers_for_region(42, "DE") is None
    assert all(not urlsplit(req.url).query for req in transport.requests)


def test_watch_provider_data_can_be_empty_but_not_malformed(
    client: tuple[TMDbClient, Transport],
) -> None:
    tmdb, transport = client
    empty = {"id": 42, "results": {}}
    no_link = {"id": 42, "results": {"TR": {"buy": []}}}
    transport.payloads.extend([
        (200, empty), (200, no_link), (200, {"id": 42, "results": []}),
    ])
    assert tmdb.get_movie_watch_providers_for_region(42) is None
    assert tmdb.get_movie_watch_providers_for_region(42) == {"buy": []}
    with pytest.raises(APIResponseError):
        tmdb.get_movie_watch_providers(42)


def test_extracted_json_contains_no_request_credentials(
    client: tuple[TMDbClient, Transport], tmp_path: Path,
) -> None:
    tmdb, transport = client
    transport.payloads.append((200, {
        "id": 42, "title": "Örnek Film",
        "external_ids": {"imdb_id": "tt0000042"},
    }))
    with TMDbExtractor(tmdb) as extractor:
        record = extractor.extract_movie(42, profile="basic")
    path = RawJSONStore(tmp_path).write_record(record)
    saved = path.read_text(encoding="utf-8")
    assert record["status"] == "success"
    assert transport.requests[0].headers["Authorization"] == (
        f"Bearer {_TEST_TOKEN}"
    )
    assert all(value not in saved for value in (
        _TEST_TOKEN, "unused-synthetic-key", "Authorization", "Bearer ",
    ))


def test_invalid_response_body_and_auth_error(
    client: tuple[TMDbClient, Transport]
) -> None:
    tmdb, transport = client
    transport.payloads.extend(
        [(200, {"id": 4}), (401, {"token": _TEST_TOKEN})]
    )
    with pytest.raises(APIResponseError):
        tmdb.get_movie_details(42)
    with pytest.raises(APIAuthenticationError) as caught:
        tmdb.get_movie_details(42)
    assert caught.value.status_code == 401
    assert _TEST_TOKEN not in str(caught.value)


def test_retry_attempt_count_and_cap(
    client_setup: tuple[Session, Transport]
) -> None:
    session, transport = client_setup
    policy = RetryPolicy(max_retries=2, base_delay=0, jitter=False)
    with TMDbClient(
        session=session,
        retry_policy=policy,
        rate_limiter=RateLimiter()
    ) as tmdb:
        transport.payloads.extend([(503, {}), (200, {"id": 42})])
        assert tmdb.get_movie_details(42)["id"] == 42
        assert tmdb.http_attempts == 2
        assert tmdb.http_retries == 1
    with TMDbClient(
        session=session, retry_policy=policy, rate_limiter=RateLimiter(),
        max_http_attempts=1,
    ) as tmdb:
        transport.payloads.append((503, {}))
        with pytest.raises(ConfigurationError, match="attempt budget"):
            tmdb.get_movie_details(42)
        assert tmdb.http_attempts == 1
        assert tmdb.http_retries == 0
    assert len(transport.requests) == 3


def test_image_and_video_helpers(client: tuple[TMDbClient, Transport]) -> None:
    tmdb, transport = client
    assert tmdb.build_image_url(None) is None
    assert tmdb.build_image_url(" ") is None
    assert tmdb.build_image_url("/example.jpg") == (
        "https://image.tmdb.org/t/p/w500/example.jpg"
    )
    assert tmdb.build_image_url(
        "/logo.svg",
        "original"
    ).endswith("/original/logo.svg")
    for path in (
        "//other.test/a.jpg",
        "https://other.test/a.jpg",
        "/../a.png",
        "/%2e/a.jpg"
    ):
        with pytest.raises(APIUnsafeURLError):
            tmdb.build_image_url(path)
    with pytest.raises(DataValidationError):
        tmdb.build_image_url("/example.jpg", "w99999")
    with pytest.raises(DataValidationError):
        tmdb.build_image_url("/logo.svg")
    assert tmdb.build_video_url(
        "YouTube",
        "abcdefghijk"
    ) == "https://www.youtube.com/watch?v=abcdefghijk"
    assert tmdb.build_video_url("Vimeo", "12345") == "https://vimeo.com/12345"
    assert tmdb.build_video_url("Other", "sample") is None
    with pytest.raises(DataValidationError):
        tmdb.build_video_url("YouTube", "../../../x")
    assert not transport.requests
    transport.payloads.append(
        (200, {"images": {"poster_sizes": ["w777", "original"]}})
    )
    tmdb.get_configuration()
    assert tmdb.build_image_url(
        "example.jpg",
        "w777"
    ).endswith("/w777/example.jpg")
    with pytest.raises(DataValidationError):
        tmdb.build_image_url("example.jpg")


def test_pagination_preserves_counts_and_deduplicates(
    client: tuple[TMDbClient, Transport]
) -> None:
    tmdb, _ = client
    fetch = Mock(
        side_effect=[page(2, 5, (1, 1, 2)), page(3, 5, (2, 3, 4)), page(4, 5)]
    )
    pages = list(tmdb.iter_pages(fetch, start_page=2, max_results=3))
    assert [
        [row["id"] for row in item.results] for item in pages
    ] == [[1, 2], [3]]
    assert [item.duplicate_count for item in pages] == [1, 1]
    assert pages[0].total_results == 100
    assert pages[0].raw_count == 3
    assert [call.kwargs["page"] for call in fetch.call_args_list] == [2, 3]


@pytest.mark.parametrize(
    ("first", "max_pages", "first_response", "expected"),
    [
        (1, 3, page(1, 1), [1]),
        (1, 3, page(1, 4, ()), [1]),
        (2, 1, page(2, 4), [2]),
        (500, 4, page(500, 1_000), [500]),
    ],
)
def test_pagination_stop_conditions(
    client: tuple[TMDbClient, Transport], first: int, max_pages: int,
    first_response: dict, expected: list[int],
) -> None:
    tmdb, _ = client
    fetch = Mock(return_value=first_response)
    assert [
        p.page for p in tmdb.iter_pages(
            fetch,
            start_page=first,
            max_pages=max_pages
        )
    ] == expected
    fetch.assert_called_once_with(page=first)


@pytest.mark.parametrize("bad", [{"page": 1}, page(1, 3), page(2, 4, (0,))])
def test_bad_or_repeated_page_stops_after_preserving_first_page(
    client: tuple[TMDbClient, Transport], bad: dict
) -> None:
    tmdb, _ = client
    fetch = Mock(side_effect=[page(1, 3), bad])
    pages = tmdb.iter_pages(fetch)
    assert next(pages).page == 1
    with pytest.raises(APIResponseError):
        next(pages)
    assert fetch.call_count == 2
