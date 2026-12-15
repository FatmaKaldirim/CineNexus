"""Open Library client tests using the real Requests preparation path."""

from urllib.parse import parse_qs, urlsplit

import pytest
from requests.adapters import HTTPAdapter
from requests.exceptions import ConnectionError, SSLError, Timeout

from etl.clients.base_client import BaseClient
from etl.clients.open_library_client import OpenLibraryBudgetError, OpenLibraryClient
from etl.config import Config
from etl.utils.exceptions import (
    APIBadRequestError, APIConnectionError, APIHTTPError, APIInvalidJSONError,
    APIResourceNotFoundError, APIResponseError, APIRetryExhaustedError,
    APIUnsafeURLError, ConfigurationError, DataValidationError,
)
from etl.utils.rate_limiter import RateLimiter


def _request(adapter, index=0):
    request, kwargs = adapter.calls[index]
    parts = urlsplit(request.url)
    return request, kwargs, parts.path, parse_qs(parts.query)


def test_construction_and_anonymous_headers(ol_http, monkeypatch):
    session, adapter = ol_http
    session.auth = ("user", "pass")
    session.headers["Authorization"] = "Bearer secret"
    session.headers["X-Api-Key"] = "secret"
    session.cookies.set("session", "secret")
    monkeypatch.setattr(Config, "TMDB_ACCESS_TOKEN", "")
    monkeypatch.setattr(Config, "GOOGLE_BOOKS_API_KEY", "")
    monkeypatch.setattr(Config, "OPEN_LIBRARY_USER_AGENT", "LocalTest/2.0")
    monkeypatch.setattr(Config, "OPEN_LIBRARY_BASE_URL", "https://api.example.org")
    monkeypatch.setattr(Config, "OPEN_LIBRARY_COVERS_URL", "https://covers.example.org")
    monkeypatch.setattr(session, "close", lambda: pytest.fail("injected session closed"))
    with OpenLibraryClient(session=session) as client, OpenLibraryClient() as second:
        assert isinstance(client, BaseClient)
        assert client.rate_limiter is second.rate_limiter
        assert adapter.calls == []
        adapter.responses.append({"key": "/works/OL1W"})
        client.get_work("OL1W")
        req, kw, path, query = _request(adapter)
        assert (req.method, urlsplit(req.url).hostname, path, query) == (
            "GET", "api.example.org", "/works/OL1W.json", {},
        )
        assert req.headers["Accept"] == "application/json"
        assert req.headers["User-Agent"] == "LocalTest/2.0"
        assert {"authorization", "cookie", "x-api-key"}.isdisjoint(
            header.lower() for header in req.headers
        )
        assert kw["verify"] is True
        assert kw["timeout"] == Config.REQUEST_TIMEOUT
        assert client.build_cover_url(4).startswith("https://covers.example.org/")
    with pytest.raises(RuntimeError):
        client.get_work("OL1W")


@pytest.mark.parametrize("url", [
    "http://openlibrary.org", "https://name:password@openlibrary.org",
    "https://openlibrary.org/?x=1", "https://openlibrary.org/subdir",
    "https://openlibrary.org:8000", "https://openlibrary.org/#",
])
def test_unsafe_base_url_rejected(monkeypatch, url):
    monkeypatch.setattr(Config, "OPEN_LIBRARY_BASE_URL", url)
    with pytest.raises(ConfigurationError):
        OpenLibraryClient()


@pytest.mark.parametrize(("name", "identifier", "path", "key"), [
    ("get_work", "/works/OL1W", "/works/OL1W.json", "OL1W"),
    ("get_edition", "OL2M", "/books/OL2M.json", "/books/OL2M"),
    ("get_author", "/authors/OL3A", "/authors/OL3A.json", "OL3A"),
    ("get_book_by_isbn", "978-0-14-311158-0", "/isbn/9780143111580.json", "/books/OL2M"),
])
def test_detail_endpoints(ol_client, name, identifier, path, key):
    client, adapter = ol_client
    payload = {"key": key, "description": {"value": "Özgün"}, "unknown": ["raw"]}
    adapter.responses.append(payload)
    assert getattr(client, name)(identifier) == payload
    assert _request(adapter)[2:] == (path, {})


@pytest.mark.parametrize(("name", "identifier"), [
    ("get_work", "OL2M"), ("get_edition", "OL3A"), ("get_author", "OL1W"),
    ("get_work", "https://openlibrary.org/works/OL1W"),
    ("get_work", "/works/../OL1W"), ("get_book_by_isbn", "9780143111581"),
])
def test_invalid_details_send_nothing(ol_client, name, identifier):
    client, adapter = ol_client
    with pytest.raises(DataValidationError):
        getattr(client, name)(identifier)
    assert not adapter.calls


@pytest.mark.parametrize("payload", [None, [], {}, {"key": "OL2W"}, {"key": "OL1M"}, {"error": "redacted"}])
def test_invalid_detail_structure(ol_client, payload):
    client, adapter = ol_client
    adapter.responses.append(payload)
    with pytest.raises(APIResponseError):
        client.get_work("OL1W")


@pytest.mark.parametrize("payload", [b"", b'{"bad":NaN}', b"invalid JSON body"])
def test_empty_or_malformed_json(ol_client, payload):
    client, adapter = ol_client
    adapter.responses.append((200, payload, {}))
    expected = APIInvalidJSONError if payload else APIResponseError
    with pytest.raises(expected):
        client.get_work("OL1W")


@pytest.mark.parametrize(("options", "params"), [
    ({"title": "Yüzüklerin Efendisi"}, {"title": "Yüzüklerin Efendisi"}),
    ({"author": "Jane Austen"}, {"author": "Jane Austen"}),
    ({"title": "Dune", "author": "Frank Herbert"}, {"title": "Dune", "author": "Frank Herbert"}),
    ({"isbn": "0-14-311158-2"}, {"isbn": "0143111582"}),
    ({"subject": "Science fiction", "language": "fr", "edition_language": "fre"},
     {"subject": "Science fiction", "lang": "fr", "q": "language:fre"}),
    ({"query": "Dune & author=none", "fields": ["title"]},
     {"q": "Dune & author=none", "fields": "key,title"}),
])
def test_book_search_params(ol_client, options, params):
    client, adapter = ol_client
    payload = {"docs": [], "num_found": 0, "start": 5}
    adapter.responses.append(payload)
    assert client.search_books(limit=5, page=2, **options) == payload
    _, _, path, query = _request(adapter)
    assert path == "/search.json"
    assert query["page"] == ["2"] and query["limit"] == ["5"]
    for key, value in params.items():
        assert query[key] == [value]
    assert "*" not in query["fields"][0]
    assert query["lang"] == [params.get("lang", "tr")]


@pytest.mark.parametrize("options", [
    {}, {"query": "  "}, {"title": "a\nb"}, {"title": "a" * 301},
    {"title": "a" * 300, "query": "b" * 300, "author": "c"},
    {"title": "Dune", "language": "zzz"}, {"title": "Dune", "edition_language": "en"},
    {"title": "Dune", "fields": ["*"]}, {"title": "Dune", "fields": ["series_name"]},
    {"title": "Dune", "fields": "title"}, {"title": "Dune", "fields": []},
    {"title": "Dune", "page": 0}, {"title": "Dune", "page": True},
    {"title": "Dune", "limit": 0}, {"title": "Dune", "limit": 101},
    {"title": "Dune", "page": 12, "limit": 100},
])
def test_search_validation(ol_client, options):
    client, adapter = ol_client
    with pytest.raises(DataValidationError):
        client.search_books(**options)
    assert not adapter.calls


@pytest.mark.parametrize(("method", "args", "path", "params", "array"), [
    ("search_authors", ("austen",), "/search/authors.json",
     {"q": ["austen"], "page": ["1"], "limit": ["3"]}, "docs"),
    ("get_work_editions", ("OL1W",), "/works/OL1W/editions.json",
     {"offset": ["0"], "limit": ["3"]}, "entries"),
    ("get_author_works", ("OL2A",), "/authors/OL2A/works.json",
     {"offset": ["0"], "limit": ["3"]}, "entries"),
])
def test_single_list_endpoints(ol_client, method, args, path, params, array):
    client, adapter = ol_client
    adapter.responses.append({array: []})
    assert getattr(client, method)(*args, limit=3) == {array: []}
    assert _request(adapter)[2:] == (path, params)


@pytest.mark.parametrize("payload", [
    {"docs": {}}, {"docs": [1]}, {"docs": [], "start": 1},
    {"docs": [], "numFound": -1}, {"docs": [], "numFound": True},
    {"docs": [], "numFound": 2, "num_found": 3},
    {"docs": [], "numFoundExact": "true"},
    {"docs": [{"key": "OL1W"}], "numFound": 0},
])
def test_malformed_page(ol_client, payload):
    client, adapter = ol_client
    adapter.responses.append(payload)
    with pytest.raises(APIResponseError):
        client.search_books(query="Dune")


def test_pagination_preserves_ranks_and_nested_editions(ol_client):
    client, adapter = ol_client
    nested = {"docs": [{"key": "/books/OL1M"}, {"key": "/books/OL2M"}]}
    adapter.responses.extend([
        {"docs": [{"key": "/works/OL1W", "editions": nested}, {"key": "OL9M"}],
         "start": 0, "numFound": 4, "numFoundExact": True},
        {"docs": [{"key": "OL1W"}, {"key": "/works/OL2W"}],
         "start": 2, "num_found": 4, "numFoundExact": True},
    ])
    pages = list(client.iter_book_pages(query="Dune", limit=2, max_results=3))
    assert pages[0].records[0][2]["editions"] == nested
    assert pages[0].invalid == 1
    assert pages[1].duplicates == 1
    assert pages[1].records[0][:2] == (4, "OL2W")
    assert not pages[1].truncated
    assert _request(adapter, 1)[3]["offset"] == ["2"]


def test_author_search_pages_stop_on_empty(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([
        {"docs": [{"key": "OL1A"}, {"key": "OL2A"}], "start": 0},
        {"docs": [], "start": 2},
    ])
    pages = list(client.iter_author_pages("same name", limit=2))
    assert [key for _, key, _ in pages[0].records] == ["OL1A", "OL2A"]
    assert not pages[1].has_more


def test_paginated_editions_bound_and_unsafe_links(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([
        {"size": 70, "entries": [{"key": "OL1M"}, {"key": "OL2M"}],
         "links": {"next": "https://external.example"}},
        {"size": 70, "entries": [{"key": "OL3M"}]},
    ])
    pages = list(client.iter_work_editions("OL1W", offset=4, limit=2, max_editions=3))
    assert pages[-1].truncated
    assert _request(adapter, 1)[3] == {"offset": ["6"], "limit": ["1"]}
    assert all(urlsplit(req.url).netloc == "openlibrary.org" for req, _ in adapter.calls)


def test_page_failure_retains_already_yielded_data(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([{"size": 4, "entries": [{"key": "OL1W"}]}, (404, {}, {})])
    pages = client.iter_author_works("OL1A", limit=1)
    assert next(pages).records[0][1] == "OL1W"
    with pytest.raises(APIResourceNotFoundError):
        next(pages)


def test_bibkeys_mapping_and_validation(ol_client):
    client, adapter = ol_client
    payload = {"ISBN:0143111582": {"preview": "noview", "info_url": "https://openlibrary.org/"}}
    adapter.responses.append(payload)
    keys = ["ISBN:0-14-311158-2", "OLID:OL1M", "ISBN:0143111582",
            "LCCN:93005405", "OCLC:1234"]
    assert client.get_books_by_bibkeys(keys) == payload
    assert _request(adapter)[2:] == (
        "/api/books", {"bibkeys": ["ISBN:0143111582,OLID:OL1M,LCCN:93005405,OCLC:1234"],
                       "format": ["json"], "jscmd": ["viewapi"]},
    )
    for bad in (["OLID:OL1W"], ["ISBN:bad"], ["OLID:../OL1M"], [], keys * 7):
        with pytest.raises(DataValidationError):
            client.get_books_by_bibkeys(bad)
    assert len(adapter.calls) == 1


@pytest.mark.parametrize("location", [
    "/books/OL2M.json", "/books/OL2M", "https://openlibrary.org:443/books/OL2M.json",
])
def test_isbn_redirect(ol_client, location):
    client, adapter = ol_client
    adapter.responses.extend([(302, {}, {"Location": location}), {"key": "/books/OL2M"}])
    with client.collection(2) as usage:
        assert client.get_book_by_isbn("0143111582")["key"] == "/books/OL2M"
    assert _request(adapter, 1)[2] == "/books/OL2M.json"
    assert (usage.attempts, usage.redirects, usage.retries, usage.successes) == (2, 1, 0, 1)


@pytest.mark.parametrize("location", [
    "https://external.example/books/OL2M", "https://user@openlibrary.org/books/OL2M",
    "http://openlibrary.org/books/OL2M", "//openlibrary.org/books/OL2M",
    "/books/OL2M.json?q=1", "/books/OL2M#x", "/books/../OL2M", "/works/OL2W",
    "/isbn/0143111582.json", "",
])
def test_reject_unsafe_isbn_redirects(ol_client, location):
    client, adapter = ol_client
    adapter.responses.append((302, {}, {"Location": location}))
    with pytest.raises(APIUnsafeURLError):
        client.get_book_by_isbn("0143111582")
    assert len(adapter.calls) == 1


def test_redirect_chain_stops_at_second_response(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([
        (302, {}, {"Location": "/books/OL1M.json"}),
        (302, {}, {"Location": "/isbn/0143111582.json"}),
    ])
    with pytest.raises(APIHTTPError):
        client.get_book_by_isbn("0143111582")
    assert client.http_attempts == 2


def test_redirect_and_retry_share_budget(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([(429, {}, {"Retry-After": "0"}), (302, {}, {"Location": "/books/OL1M"})])
    with client.collection(2) as usage, pytest.raises(OpenLibraryBudgetError):
        client.get_book_by_isbn("0143111582")
    assert (usage.attempts, usage.retries, usage.redirects) == (2, 1, 0)


@pytest.mark.parametrize(("status", "error_type"), [
    (400, APIBadRequestError), (404, APIResourceNotFoundError), (301, APIHTTPError),
])
def test_permanent_http_errors(ol_client, status, error_type):
    client, adapter = ol_client
    adapter.responses.append((status, {}, {"Location": "/works/OL2W"}))
    with pytest.raises(error_type) as caught:
        client.get_work("OL1W")
    assert caught.value.status_code == status and caught.value.attempt == 1
    assert len(adapter.calls) == 1


@pytest.mark.parametrize("failure", [
    (429, {}, {"Retry-After": "2"}), (500, {}, {}), (502, {}, {}),
    (503, {}, {}), (504, {}, {}), Timeout("sensitive body"), ConnectionError("secret"),
])
def test_retry_uses_limiter_and_retry_after(ol_client, monkeypatch, failure):
    client, adapter = ol_client
    sleeps = []
    limiter_waits = []
    client.rate_limiter = RateLimiter(
        clock=lambda: 0, minimum_interval=0.5, sleep=limiter_waits.append,
    )
    monkeypatch.setattr("etl.utils.retry.time.sleep", sleeps.append)
    adapter.responses.extend([failure, {"key": "OL1W"}])
    assert client.get_work("OL1W")["key"] == "OL1W"
    assert client.http_retries == 1 and limiter_waits == [0.5]
    assert sleeps == ([2.0] if isinstance(failure, tuple) and failure[0] == 429 else [])


def test_retry_exhausted_and_nonretryable_tls(ol_client):
    client, adapter = ol_client
    adapter.responses.extend([(503, {}, {})] * 3 + [SSLError("TLS verification failed")])
    with pytest.raises(APIRetryExhaustedError) as caught:
        client.get_work("OL1W")
    assert caught.value.attempt == 3
    with pytest.raises(APIConnectionError, match="TLS connection failed"):
        client.get_work("OL1W")
    assert client.http_attempts == 4 and client.http_retries == 2


def test_adapter_retry_is_rejected(ol_client):
    client, adapter = ol_client
    client.session.mount("https://", HTTPAdapter(max_retries=1))
    with pytest.raises(ConfigurationError):
        client.get_work("OL1W")
    assert client.http_attempts == 0 and not adapter.calls


@pytest.mark.parametrize("size", ["S", "M", "L"])
def test_asset_and_reference_urls(ol_client, size):
    client, adapter = ol_client
    prefix = Config.OPEN_LIBRARY_COVERS_URL
    assert client.build_cover_url(5, size) == f"{prefix}/b/id/5-{size}.jpg?default=false"
    assert client.build_isbn_cover_url("0143111582", size) == (
        f"{prefix}/b/isbn/0143111582-{size}.jpg?default=false"
    )
    assert client.build_olid_cover_url("OL1M", size) == (
        f"{prefix}/b/olid/OL1M-{size}.jpg?default=false"
    )
    assert client.build_author_photo_url("17", size) == (
        f"{prefix}/a/id/17-{size}.jpg?default=false"
    )
    assert client.build_cover_url(None) is None
    assert client.build_author_photo_url(None) is None
    assert client.build_record_url("work", "OL1W").endswith("/works/OL1W")
    for method, value, image_size in (
        (client.build_cover_url, True, "M"), (client.build_cover_url, 1, "XS"),
        (client.build_olid_cover_url, "OL1W", "L"), (client.build_author_photo_url, "../1", "M"),
        (client.build_isbn_cover_url, "https://example.org", "M"),
    ):
        with pytest.raises(DataValidationError):
            method(value, image_size)
    assert not adapter.calls


@pytest.mark.parametrize(("method", "arguments", "payload"), [
    ("search_books", {"title": "Test"}, {"docs": [{"key": "OL1A"}]}),
    ("search_authors", {"query": "Test"}, {"docs": [{"key": "/works/OL1W"}]}),
    ("get_work_editions", {"work_id": "OL1W"}, {"entries": [{"key": "OL2W"}]}),
    ("get_author_works", {"author_id": "OL1A"}, {"entries": [{"key": "OL2M"}]}),
])
def test_single_pages_validate_record_kind(ol_client, method, arguments, payload):
    client, adapter = ol_client
    adapter.responses.append(payload)
    with pytest.raises(APIResponseError, match="unexpected record ID") as caught:
        getattr(client, method)(**arguments)
    assert caught.value.attempt == 1


def test_page_count_limit_and_approximate_total(ol_client):
    client, adapter = ol_client
    adapter.responses.append({
        "docs": [{"key": "OL1W"}], "numFound": 1, "numFoundExact": False,
    })
    pages = list(client.iter_book_pages(
        title="Test", limit=1, max_pages=1, max_results=4,
    ))
    assert pages[0].total == 1 and not pages[0].total_exact
    assert pages[0].has_more and pages[0].truncated
    assert len(adapter.calls) == 1


@pytest.mark.parametrize("wrapped", [False, True])
def test_multiple_isbn_candidates_are_reported_without_selecting(ol_client, wrapped):
    client, adapter = ol_client
    candidates = [{"key": "OL1M"}, {"key": "OL2M"}]
    adapter.responses.append({"editions": candidates} if wrapped else candidates)
    with pytest.raises(APIResponseError, match="multiple edition candidates") as caught:
        client.get_book_by_isbn("0143111582")
    assert caught.value.attempt == 1
    assert len(adapter.calls) == 1
