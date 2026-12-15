"""Synthetic transport, search and failure contracts."""

import traceback
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from requests.exceptions import ConnectionError, SSLError, Timeout

from etl.clients.base_client import BaseClient
from etl.clients.google_books_client import GoogleBooksClient
from etl.config import Config
from etl.utils.exceptions import APIError, ConfigurationError, DataValidationError


def params(adapter, index=0):
    return parse_qs(urlsplit(adapter.calls[index][0].url).query)


def test_init(books, monkeypatch):
    client, adapter = books
    assert isinstance(client, BaseClient) and not adapter.calls
    assert client.base_url == Config.GOOGLE_BOOKS_BASE_URL
    with GoogleBooksClient() as one, GoogleBooksClient() as two:
        assert one.rate_limiter is two.rate_limiter
    assert one._closed
    monkeypatch.setattr(client.session, "close", Mock())
    client.close()
    client.session.close.assert_not_called()
    monkeypatch.setattr(Config, "GOOGLE_BOOKS_API_KEY", "")
    with pytest.raises(ConfigurationError):
        GoogleBooksClient()


def test_pinned_origin(books, monkeypatch):
    monkeypatch.setattr(Config, "GOOGLE_BOOKS_BASE_URL", "https://www.googleapis.com.evil")
    with pytest.raises(ConfigurationError):
        GoogleBooksClient()


@pytest.mark.parametrize("opts", [
    {"query": ""}, {"query": " "}, {"title": "\n"}, {"query": "a"*1025},
    {"isbn": "0143111581"}, {"isbn": 42}, {"start_index": True}, {"start_index": -1},
    {"max_results": 0}, {"max_results": 41}, {"max_results": True}, {"language": "en-US"},
    {"order_by": "old"}, {"print_type": "pdf"}, {"access_filter": "free"},
    {"projection": "bad"}, {"fields": ["token"]}, {"download": "pdf"}, {"unknown": 3},
])
def test_invalid_search(books, opts):
    client, adapter = books
    with pytest.raises((DataValidationError, TypeError)):
        client.search_volumes(**{"query": "abc", **opts})
    assert not adapter.calls


@pytest.mark.parametrize("access", ["ebooks", "partial", "full", "free-ebooks", "paid-ebooks"])
def test_parameters(books, access):
    client, adapter = books
    client.session.headers.update({"Authorization": "Bearer other", "X-API-Key": "other"})
    adapter.responses.append({"totalItems": 0})
    assert not client.search_volumes(
        query="İz", title='"İki Şehir"', author="A B", publisher="Can", subject="Öykü",
        start_index=2, language="tr", max_results=40, order_by="newest", print_type="all",
        access_filter=access, download="epub", projection="lite", fields=("volumeInfo",),
    )["items"]
    request, options = adapter.calls[0]
    assert request.url.split("?")[0] == "https://www.googleapis.com/books/v1/volumes"
    assert "other" not in str(request.headers)
    assert options["verify"] and request.method == "GET"
    assert params(adapter) == {
        "q": ['İz intitle:"İki Şehir" inauthor:"A B" subject:Öykü inpublisher:Can'],
        "filter": [access], "download": ["epub"], "printType": ["all"],
        "orderBy": ["newest"], "langRestrict": ["tr"], "startIndex": ["2"],
        "maxResults": ["40"], "projection": ["lite"], "key": ["synthetic-secret"],
        "fields": ["totalItems,items(id,volumeInfo)"],
    }


@pytest.mark.parametrize("bad", [[], {}, b"{", {"totalItems": -1}, {"totalItems": True},
                                 {"totalItems": 2}, {"totalItems": 1, "items": {}}])
def test_page_shape(books, bad):
    client, adapter = books
    adapter.responses.append(bad)
    with pytest.raises(APIError):
        client.search_volumes("test")


@pytest.mark.parametrize("payload", [None, {}, {"id": "B"}, {"id": "A", "volumeInfo": []}])
def test_detail_shape(books, payload):
    client, adapter = books
    adapter.responses.append(payload)
    with pytest.raises(APIError):
        client.get_volume("A")


@pytest.mark.parametrize("status,reason,code", [
    (400, "keyInvalid", "invalid_key"), (403, "dailyLimitExceeded", "daily_quota"),
    (403, "accessNotConfigured", "disabled"), (403, "API_KEY_SERVICE_BLOCKED", "restricted_key"),
    (429, "quotaExceeded", "quota"), (401, "", "APIAuthenticationError"),
    (403, "unknown", "APIAuthorizationError"), (400, "", "APIBadRequestError"),
    (404, "", "APIResourceNotFoundError"), (302, "", "APIHTTPError"),
])
def test_errors(books, status, reason, code, caplog):
    client, adapter = books
    body = {"error": {"message": "synthetic-secret", "errors": [{"reason": reason}]}}
    adapter.responses.append((status, body, {"Location": "https://example.org/"}))
    with pytest.raises(APIError) as exc:
        client.get_volume("A")
    assert exc.value.error_code == code
    assert len(adapter.calls) == 1
    assert "synthetic-secret" not in caplog.text + "".join(traceback.format_exception(exc.value))


@pytest.mark.parametrize("failure", [429, 500, 502, 503, 504, Timeout(), ConnectionError()])
def test_retry(books, failure, monkeypatch):
    client, adapter = books
    sleep = Mock()
    monkeypatch.setattr("etl.utils.retry.time.sleep", sleep)
    client.rate_limiter = Mock()
    adapter.responses.extend([(failure, {}, {"Retry-After": "1"})
                              if isinstance(failure, int) else failure, {"id": "A"}])
    assert client.get_volume("A")["id"] == "A"
    if isinstance(failure, int):
        sleep.assert_called_once_with(1)
    assert client.rate_limiter.acquire.call_count == 2
    assert client.stats["retry_count"] == 1


def test_tls_and_budget(books):
    client, adapter = books
    client.limit = 2
    adapter.responses.extend([SSLError("synthetic-secret"), (503, {}, {})])
    for _ in range(3):
        with pytest.raises(APIError):
            client.get_volume("A")
    assert len(adapter.calls) == 2 and client.stats["retry_count"] == 0


def test_isbn_search(books):
    client, adapter = books
    info = {"industryIdentifiers": [{"type": "ISBN_10", "identifier": "0143111582"}]}
    adapter.responses.append({"totalItems": 2, "items": [{"id": "A", "volumeInfo": info},
                                                        {"id": "B"}]})
    assert client.search_by_isbn("978-0143111580")["isbn_matches"] == ["equivalent", "missing"]
    assert params(adapter)["q"] == ["isbn:9780143111580"]


def test_pagination(books):
    client, adapter = books
    adapter.responses.extend({"totalItems": 30, "items": [{"id": x} for x in ids]}
                             for ids in ("AB", "BC", "BC"))
    state = {}
    rows = list(client.iter_volumes(query="test", page_size=2, progress=state))
    assert [v["id"] for v in rows] == list("ABC")
    assert [params(adapter, i)["startIndex"] for i in range(3)] == [["0"], ["2"], ["4"]]
    assert state["duplicates"] == 3 and state["truncated"]
