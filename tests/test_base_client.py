"""Offline tests for the shared HTTP transport."""

import json
import traceback
from collections.abc import Iterator
from functools import partial
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from requests import PreparedRequest, Response, Session
from requests.adapters import HTTPAdapter
from requests.exceptions import (
    ConnectionError,
    ConnectTimeout,
    HTTPError,
    InvalidHeader,
    InvalidURL,
    ReadTimeout,
    RequestException,
    SSLError,
    Timeout,
)

from etl.clients.base_client import BaseClient
from etl.config import Config
from etl.utils import retry as retry_module
from etl.utils.exceptions import (
    APIConnectionError,
    APIError,
    APIHTTPError,
    APIInvalidJSONError,
    APIRetryExhaustedError,
    APITimeoutError,
    APIUnsafeURLError,
    ConfigurationError,
)
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

_BASE_URL = "https://example.test/3"


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_send(*args: object, **kwargs: object) -> None:
        pytest.fail("A test attempted network I/O without a mock adapter.")

    monkeypatch.setattr(HTTPAdapter, "send", unexpected_send)


def _reply(
    request: PreparedRequest,
    *,
    status: int = 200,
    body: bytes = b"{}",
    headers: dict[str, str] | None = None,
    **options: object,
) -> Response:
    response = Response()
    response.request = request
    response.url = request.url
    response.status_code = status
    response._content = body
    response._content_consumed = True
    if headers is not None:
        response.headers.update(headers)
    return response


@pytest.fixture
def transport(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[Session, Mock]]:
    with requests.Session() as session:
        session.trust_env = False
        send = Mock(side_effect=_reply)
        monkeypatch.setattr(session.get_adapter(_BASE_URL), "send", send)
        yield session, send


def test_constructor_uses_config_and_creates_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Config, "REQUEST_TIMEOUT", 41)
    session = Mock(spec=Session)
    factory = Mock(return_value=session)
    monkeypatch.setattr(requests, "Session", factory)

    with BaseClient(_BASE_URL) as client:
        assert client.session is session
        assert client.timeout == 41
        assert client.headers["Accept"] == "application/json"
        factory.assert_called_once_with()
        session.request.assert_not_called()


def test_each_owned_client_gets_its_own_session() -> None:
    with BaseClient(_BASE_URL) as first, BaseClient(_BASE_URL) as second:
        assert first.session is not second.session


def test_constructor_accepts_external_session_and_timeout(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    with BaseClient(_BASE_URL, timeout=(2, 5), session=session) as client:
        assert client.session is session
        assert client.timeout == (2, 5)
        send.assert_not_called()
        client.get()
        assert send.call_args.kwargs["timeout"] == (2, 5)


@pytest.mark.parametrize(
    "url",
    [
        "",
        " ",
        "example.test/api",
        "//example.test/api",
        "ftp://example.test/api",
        "https:///missing-host",
        "https://example.test:invalid",
        "https://example.test:70000",
        "https://[broken",
        "https://example.test/a path",
        "https://example.test/path#fragment",
        "https://example.test/api?flag=1",
        "https://example.test\\other.test",
    ],
)
def test_invalid_base_urls(url: str) -> None:
    with pytest.raises(ValueError, match="base_url"):
        BaseClient(url)


def test_base_url_cannot_embed_credentials() -> None:
    username = "synthetic-user"
    password = "synthetic-password"
    with pytest.raises(ValueError, match="base_url") as caught:
        BaseClient(f"https://{username}:{password}@example.test/api")
    assert username not in str(caught.value)
    assert password not in str(caught.value)


@pytest.mark.parametrize(
    ("base", "endpoint", "expected"),
    [
        (_BASE_URL, "/movie/42", f"{_BASE_URL}/movie/42"),
        (_BASE_URL + "/", "movie/42", f"{_BASE_URL}/movie/42"),
        (_BASE_URL + "/", "/movie/42", f"{_BASE_URL}/movie/42"),
        (_BASE_URL, "movie/42", f"{_BASE_URL}/movie/42"),
        ("https://example.test/v1", "/items", "https://example.test/v1/items"),
        (
            "http://example.test/ws/2", "artist",
            "http://example.test/ws/2/artist",
        ),
        (_BASE_URL, "", _BASE_URL),
        (_BASE_URL + "/", "", _BASE_URL + "/"),
        (_BASE_URL, "?limit=2", f"{_BASE_URL}?limit=2"),
    ],
)
def test_relative_url_joining(base: str, endpoint: str, expected: str) -> None:
    with BaseClient(base) as client:
        assert client.build_url(endpoint) == expected


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://outside.test/path",
        "https://example.test/same-host",
        "//outside.test/path",
        "///outside.test",
        "ftp://outside.test",
        "\\outside.test",
        "../outside-prefix",
        "/%2e%2e/outside-prefix",
        "/item#fragment",
        "\n//outside.test",
    ],
)
def test_unsafe_endpoint_rejected_before_sending(
    transport: tuple[Session, Mock], endpoint: str
) -> None:
    session, send = transport
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(ValueError, match="endpoint"):
            client.get(endpoint)
    send.assert_not_called()


def test_redirects_never_forward_credentials(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    send.side_effect = partial(
        _reply, status=307, headers={"Location": "https://outside.test/target"}
    )
    token = "synthetic-bearer"
    with BaseClient(
        _BASE_URL,
        headers={"Authorization": f"Bearer {token}"},
        session=session,
    ) as client:
        with pytest.raises(HTTPError) as caught:
            client.post("/token", data={"field": "value"})
    send.assert_called_once()
    assert send.call_args.args[0].url == f"{_BASE_URL}/token"
    assert send.call_args.args[0].headers["Authorization"] == f"Bearer {token}"
    assert caught.value.response.status_code == 307
    assert caught.value.response.headers == {}
    assert token not in str(caught.value)


@pytest.mark.parametrize(
    ("helper", "method"), [("get", "GET"), ("post", "POST")]
)
def test_helpers_delegate_to_request(
    monkeypatch: pytest.MonkeyPatch, helper: str, method: str
) -> None:
    with BaseClient(_BASE_URL) as client:
        request = Mock(return_value=Response())
        monkeypatch.setattr(client, "request", request)
        response = getattr(client, helper)("/items", timeout=4)
    request.assert_called_once_with(method, "/items", timeout=4)
    assert response is request.return_value


@pytest.mark.parametrize(
    "method", ["", "invalid", "GET\r\nPOST", "CONNECT", "TRACE"]
)
def test_bad_http_method_rejected(
    transport: tuple[Session, Mock], method: str
) -> None:
    session, send = transport
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(ValueError, match="HTTP method"):
            client.request(method)
    send.assert_not_called()


def test_request_method_is_case_insensitive(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    with BaseClient(_BASE_URL, session=session) as client:
        assert client.request("put", "/items/42").status_code == 200
    assert send.call_args.args[0].method == "PUT"


def test_get_encodes_query_values_and_uses_default_timeout(
    transport: tuple[Session, Mock], monkeypatch: pytest.MonkeyPatch
) -> None:
    session, send = transport
    monkeypatch.setattr(Config, "REQUEST_TIMEOUT", 37)
    sparql = 'SELECT ?item WHERE { ?item rdfs:label "İstanbul"@tr }'
    with BaseClient(_BASE_URL, session=session) as client:
        response = client.get(
            "/search",
            params={
                "q": "Türkçe film",
                "page": 2,
                "rating": 8.5,
                "include_video": True,
                "genres": ["drama", "bilim kurgu"],
                "query": sparql,
            },
        )
    sent = send.call_args.args[0]
    assert response.status_code == 200
    assert sent.method == "GET"
    assert urlsplit(sent.url).path == "/3/search"
    assert parse_qs(urlsplit(sent.url).query) == {
        "q": ["Türkçe film"],
        "page": ["2"],
        "rating": ["8.5"],
        "include_video": ["True"],
        "genres": ["drama", "bilim kurgu"],
        "query": [sparql],
    }
    assert send.call_args.kwargs["timeout"] == 37


def test_empty_endpoint_requests_the_base_address(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    with BaseClient(_BASE_URL + "/", session=session) as client:
        client.get()
    assert send.call_args.args[0].url == _BASE_URL + "/"


def test_post_json_uses_requests_encoding_and_returns_response(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    send.side_effect = partial(_reply, status=201)
    payload = {"title": "Bir film", "genres": ["drama"], "released": True}
    with BaseClient(_BASE_URL, session=session) as client:
        result = client.post("/items", json=payload, timeout=1.5)
    sent = send.call_args.args[0]
    assert result.status_code == 201
    assert sent.method == "POST"
    assert sent.headers["Content-Type"] == "application/json"
    assert json.loads(sent.body) == payload
    assert send.call_args.kwargs["timeout"] == 1.5


def test_post_form_and_basic_auth_override(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    with BaseClient(
        _BASE_URL, auth=("default", "credential"), session=session
    ) as client:
        client.get()
        client.post(
            "/token",
            data={"grant_type": "client_credentials", "scope": "read movies"},
            auth=("example", "credential"),
            headers={"X-Client": "fixture"},
        )
    first, second = [call.args[0] for call in send.call_args_list]
    assert first.headers["Authorization"] == "Basic ZGVmYXVsdDpjcmVkZW50aWFs"
    assert second.headers["Authorization"] == "Basic ZXhhbXBsZTpjcmVkZW50aWFs"
    assert second.headers["X-Client"] == "fixture"
    form_type = "application/x-www-form-urlencoded"
    assert second.headers["Content-Type"] == form_type
    assert parse_qs(second.body) == {
        "grant_type": ["client_credentials"],
        "scope": ["read movies"],
    }


def test_post_supports_raw_body(transport: tuple[Session, Mock]) -> None:
    session, send = transport
    with BaseClient(_BASE_URL, session=session) as client:
        client.post(
            "/upload", data=b"sample", headers={"Content-Type": "text/plain"}
        )
    sent = send.call_args.args[0]
    assert sent.body == b"sample"
    assert sent.headers["Content-Type"] == "text/plain"


def test_headers_merge_by_case_without_mutating_defaults(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    defaults = {
        "authorization": "Bearer synthetic-token",
        "User-Agent": "CineNexus-Test",
        "X-Api-Key": "synthetic-key",
    }
    overrides = {"uSeR-aGeNt": "One-Request", "ACCEPT": "text/plain"}
    with BaseClient(_BASE_URL, headers=defaults, session=session) as client:
        defaults["User-Agent"] = "Changed outside client"
        client.get(headers=overrides)
        client.get()
    first, second = [call.args[0] for call in send.call_args_list]
    assert first.headers["User-Agent"] == "One-Request"
    assert first.headers["Accept"] == "text/plain"
    assert second.headers["User-Agent"] == "CineNexus-Test"
    assert second.headers["Accept"] == "application/json"
    assert first.headers["Authorization"] == "Bearer synthetic-token"
    assert first.headers["X-Api-Key"] == "synthetic-key"
    assert "Content-Type" not in first.headers
    assert overrides == {"uSeR-aGeNt": "One-Request", "ACCEPT": "text/plain"}


def test_bearer_header_takes_priority_over_netrc(
    transport: tuple[Session, Mock], monkeypatch: pytest.MonkeyPatch
) -> None:
    session, send = transport
    session.trust_env = True
    netrc = Mock(return_value=("fixture-user", "fixture-password"))
    monkeypatch.setattr(requests.sessions, "get_netrc_auth", netrc)
    with BaseClient(
        _BASE_URL, session=session, headers={"Authorization": "Bearer fixture"}
    ) as client:
        client.get()
    netrc.assert_not_called()
    assert send.call_args.args[0].headers["Authorization"] == "Bearer fixture"


def test_request_authorization_header_overrides_default_basic_auth(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    with BaseClient(
        _BASE_URL, session=session, auth=("fixture", "credential")
    ) as client:
        client.get(headers={"Authorization": "Bearer fixture"})
        client.get(
            headers={"Authorization": "Bearer fixture"},
            auth=("example", "credential"),
        )
    first, second = [call.args[0] for call in send.call_args_list]
    assert first.headers["Authorization"] == "Bearer fixture"
    assert second.headers["Authorization"] == "Basic ZXhhbXBsZTpjcmVkZW50aWFs"


@pytest.mark.parametrize(
    "timeout",
    [
        0, -1, True, "3", float("inf"), float("nan"), (2,),
        (None, 3), (2, 0), (2, 3, 4), pytest.param(10**400, id="too-large"),
    ],
)
def test_invalid_timeout_rejected_at_construction_and_request(
    transport: tuple[Session, Mock], timeout: object
) -> None:
    session, send = transport
    with pytest.raises(ValueError, match="timeout"):
        BaseClient(_BASE_URL, timeout=timeout, session=session)
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(ValueError, match="timeout"):
            client.get(timeout=timeout)
    send.assert_not_called()


def test_certificate_verification_enabled(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    session.verify = False
    with BaseClient(_BASE_URL, session=session) as client:
        client.get()
    assert send.call_args.kwargs["verify"] is True
    assert session.verify is False


@pytest.mark.parametrize(
    ("status", "payload", "expected"),
    [
        (200, b'{"film": "Example"}', {"film": "Example"}),
        (200, b'[1, "two"]', [1, "two"]),
        (200, b'"title"', "title"),
        (200, b"42", 42),
        (200, b"2.5", 2.5),
        (200, b"true", True),
        (200, b"false", False),
        (200, b"null", None),
        (200, b"", None),
        (204, b"", None),
        (204, b"unexpected bytes", None),
    ],
)
def test_get_json_preserves_json_types_and_empty_behavior(
    transport: tuple[Session, Mock],
    status: int,
    payload: bytes,
    expected: object,
) -> None:
    session, send = transport
    send.side_effect = partial(_reply, status=status, body=payload)
    with BaseClient(_BASE_URL, session=session) as client:
        result = client.get_json("/items")
    assert result == expected
    assert type(result) is type(expected)


def test_post_json_decodes_response(transport: tuple[Session, Mock]) -> None:
    session, send = transport
    send.side_effect = partial(_reply, status=201, body=b'{"created": true}')
    with BaseClient(_BASE_URL, session=session) as client:
        assert client.post_json("/items", json={"item": "new"}) == {
            "created": True,
        }


@pytest.mark.parametrize(
    "payload",
    [b"synthetic-private-body", b" ", b"NaN", b'{"value": Infinity}'],
)
def test_invalid_json_raises_without_exposing_response_body(
    transport: tuple[Session, Mock], payload: bytes
) -> None:
    session, send = transport
    send.side_effect = partial(_reply, body=payload)
    with BaseClient(_BASE_URL, session=session) as client:
        assert client.get().content == payload
        with pytest.raises(APIInvalidJSONError) as caught:
            client.get_json()
    assert "Invalid JSON" in str(caught.value)
    assert caught.value.status_code == 200
    assert caught.value.original_error_type is not None
    send.assert_called()
    assert send.call_count == 2
    assert caught.value.__context__ is None
    assert "synthetic-private-body" not in str(caught.value)


@pytest.mark.parametrize(
    "status", [400, 401, 403, 404, 429, 500, 502, 503, 504]
)
def test_http_errors_keep_only_the_status(
    transport: tuple[Session, Mock], status: int
) -> None:
    session, send = transport
    send.side_effect = partial(_reply, status=status, body=b"secret-body")
    secrets = {
        "query": "secret-query",
        "header": "secret-header",
        "body": "secret-body",
    }
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(HTTPError, match=str(status)) as caught:
            client.get_json(
                "/items",
                params={"api_key": secrets["query"]},
                headers={"Authorization": f'Bearer {secrets["header"]}'},
                retry=False,
            )
    error = caught.value
    assert error.response.status_code == status
    assert error.response.url is None
    assert error.response.request is None
    assert error.request is None
    assert all(secret not in str(error) for secret in secrets.values())


@pytest.mark.parametrize(
    ("error_type", "expected_type"),
    [
        (ConnectionError, APIConnectionError),
        (Timeout, APITimeoutError),
        (ConnectTimeout, APITimeoutError),
        (InvalidHeader, APIError),
        (RequestException, APIError),
    ],
)
def test_transport_errors_preserve_type_without_sensitive_context(
    transport: tuple[Session, Mock],
    error_type: type[RequestException],
    expected_type: type[APIError],
) -> None:
    session, send = transport
    query = "synthetic-private-query"
    header = "synthetic-private-header"
    raw_message = f"https://example.test/?key={query} {header}"
    send.side_effect = error_type(raw_message)
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(expected_type) as caught:
            client.get(
                params={"key": query},
                headers={"X-Api-Key": header},
                retry=False,
            )
    error = caught.value
    assert type(error) is expected_type
    assert error.original_error_type is error_type
    assert error.__context__ is None
    output = "".join(traceback.format_exception(error))
    assert query not in output
    assert header not in output
    send.assert_called_once()


def test_non_requests_input_error_is_also_sanitized(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    send.side_effect = ValueError("synthetic-private-data")
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(RequestException) as caught:
            client.post(data=b"request-body")
    assert "synthetic-private-data" not in str(caught.value)
    assert caught.value.__context__ is None


def test_owned_session_reused_and_closed_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = Mock(spec=Session)
    session.request.return_value = _reply(PreparedRequest())
    monkeypatch.setattr(requests, "Session", Mock(return_value=session))

    client = BaseClient(_BASE_URL)
    assert client.get("/first").status_code == 200
    assert client.get("/second").status_code == 200
    assert session.request.call_count == 2
    client.close()
    client.close()
    session.close.assert_called_once_with()
    with pytest.raises(RuntimeError, match="closed"):
        client.get("/third")


@pytest.mark.parametrize("fails", [False, True])
def test_context_manager_closes_owned_session(
    monkeypatch: pytest.MonkeyPatch, fails: bool
) -> None:
    session = Mock(spec=Session)
    monkeypatch.setattr(requests, "Session", Mock(return_value=session))

    if fails:
        session.request.side_effect = Timeout("transport detail")
        with pytest.raises(Timeout), BaseClient(_BASE_URL) as client:
            client.get(retry=False)
    else:
        with BaseClient(_BASE_URL) as client:
            assert client.session is session
            session.close.assert_not_called()
    session.close.assert_called_once_with()


def test_close_leaves_external_session_available() -> None:
    session = Mock(spec=Session)
    session.request.return_value = _reply(PreparedRequest())
    with BaseClient(_BASE_URL, session=session) as first:
        first.get()
    first.close()
    with BaseClient(_BASE_URL, session=session) as second:
        second.get()
    session.close.assert_not_called()
    assert session.request.call_count == 2


@pytest.fixture
def retry_sleep(monkeypatch: pytest.MonkeyPatch) -> Mock:
    sleep = Mock()
    monkeypatch.setattr(retry_module.time, "sleep", sleep)
    return sleep


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_get_retries_transient_status_then_returns_raw_response(
    transport: tuple[Session, Mock], status: int, retry_sleep: Mock
) -> None:
    session, send = transport

    def reply(request: PreparedRequest, **kwargs: object) -> Response:
        return _reply(request, status=status if send.call_count == 1 else 200)

    send.side_effect = reply
    with BaseClient(
        _BASE_URL, session=session,
        retry_policy=RetryPolicy(max_retries=2, jitter=False),
    ) as client:
        assert client.get().status_code == 200
    assert send.call_count == 2
    retry_sleep.assert_called_once_with(2)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422, 501])
def test_permanent_status_does_not_retry(
    transport: tuple[Session, Mock], status: int, retry_sleep: Mock
) -> None:
    session, send = transport
    send.side_effect = partial(_reply, status=status)
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(APIHTTPError) as caught:
            client.get()
    assert caught.value.status_code == status
    assert caught.value.attempt == 1 and not caught.value.retryable
    send.assert_called_once()
    retry_sleep.assert_not_called()


@pytest.mark.parametrize(
    "error_type", [ConnectionError, ConnectTimeout, ReadTimeout]
)
def test_transient_transport_failures_retry(
    transport: tuple[Session, Mock],
    error_type: type[RequestException],
    retry_sleep: Mock,
) -> None:
    session, send = transport

    def reply(request: PreparedRequest, **kwargs: object) -> Response:
        if send.call_count == 1:
            raise error_type("private transport detail")
        return _reply(request)

    send.side_effect = reply
    with BaseClient(
        _BASE_URL, session=session, retry_policy=RetryPolicy(jitter=False)
    ) as client:
        client.get()
    assert send.call_count == 2
    retry_sleep.assert_called_once_with(2)


@pytest.mark.parametrize(
    ("error_type", "expected"),
    [(SSLError, APIConnectionError), (InvalidURL, APIUnsafeURLError)],
)
def test_tls_and_bad_transport_url_do_not_retry(
    transport: tuple[Session, Mock],
    error_type: type[RequestException],
    expected: type[APIError],
    retry_sleep: Mock,
) -> None:
    session, send = transport
    send.side_effect = error_type("private transport detail")
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(expected) as caught:
            client.get()
    assert caught.value.original_error_type is error_type
    assert not caught.value.retryable
    assert "private detail" not in str(caught.value)
    send.assert_called_once()
    retry_sleep.assert_not_called()


def test_retry_after_throttles_and_releases_failed_response(
    transport: tuple[Session, Mock], retry_sleep: Mock
) -> None:
    session, send = transport
    raw = Mock(spec=["release_conn"])

    def reply(request: PreparedRequest, **kwargs: object) -> Response:
        if send.call_count == 1:
            response = _reply(
                request, status=429, headers={"Retry-After": "10"}
            )
            response.raw = raw
            return response
        return _reply(request)

    send.side_effect = reply
    with BaseClient(
        _BASE_URL, session=session, retry_policy=RetryPolicy(jitter=False),
    ) as client:
        assert client.get().status_code == 200
    retry_sleep.assert_called_once_with(10)
    raw.release_conn.assert_called_once_with()


def test_failed_release_keeps_status_without_retrying(
    transport: tuple[Session, Mock], retry_sleep: Mock
) -> None:
    session, send = transport
    secret = "synthetic-release-private"
    raw = Mock(spec=["release_conn"])
    raw.release_conn.side_effect = OSError(secret)

    def reply(request: PreparedRequest, **kwargs: object) -> Response:
        response = _reply(request, status=503)
        response.raw = raw
        return response

    send.side_effect = reply
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(APIHTTPError) as caught:
            client.get()
    assert caught.value.status_code == 503
    assert caught.value.error_code == "RESPONSE_CLOSE_ERROR"
    assert caught.value.original_error_type is OSError
    assert caught.value.__context__ is None
    assert secret not in str(caught.value)
    send.assert_called_once()
    retry_sleep.assert_not_called()


def test_retry_after_above_cap_stops_without_sending_again(
    transport: tuple[Session, Mock], retry_sleep: Mock
) -> None:
    session, send = transport
    send.side_effect = partial(
        _reply, status=503, headers={"Retry-After": "120"}
    )
    with BaseClient(
        _BASE_URL, session=session, source_name="Fixture",
    ) as client:
        with pytest.raises(APIRetryExhaustedError) as caught:
            client.get()
    assert caught.value.deferred and caught.value.attempt == 1
    assert caught.value.retry_after == 120
    assert caught.value.source_name == "Fixture"
    assert caught.value.last_error.status_code == 503
    send.assert_called_once()
    retry_sleep.assert_not_called()


@pytest.mark.parametrize("opt_in", [False, True])
def test_post_retries_only_when_explicitly_enabled(
    transport: tuple[Session, Mock], opt_in: bool, retry_sleep: Mock
) -> None:
    session, send = transport

    def reply(request: PreparedRequest, **kwargs: object) -> Response:
        assert request.body == "page=1"
        return _reply(request, status=503 if send.call_count == 1 else 201)

    send.side_effect = reply
    with BaseClient(
        _BASE_URL, session=session, retry_policy=RetryPolicy(jitter=False)
    ) as client:
        if opt_in:
            assert client.post(data={"page": 1}, retry=True).status_code == 201
        else:
            with pytest.raises(APIHTTPError) as caught:
                client.post(data={"page": 1})
            assert caught.value.max_attempts == 1
    assert send.call_count == (2 if opt_in else 1)
    assert retry_sleep.call_count == int(opt_in)


def test_opt_in_rejects_a_non_replayable_body(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(ConfigurationError, match="replayable"):
            client.post(data=iter([b"chunk"]), retry=True)
    send.assert_not_called()


def test_adapter_retries_are_rejected_before_request(
    transport: tuple[Session, Mock],
) -> None:
    session, send = transport
    with_retry = HTTPAdapter(max_retries=2)
    session.get_adapter(_BASE_URL).max_retries = with_retry.max_retries
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(ConfigurationError, match="zero retries"):
            client.get()
    send.assert_not_called()


def test_adapter_lookup_error_has_no_unsanitized_url() -> None:
    session = Mock(spec=Session)
    secret = "synthetic-lookup-secret"
    session.get_adapter.side_effect = InvalidURL(f"lookup failed: {secret}")
    with BaseClient(_BASE_URL, session=session) as client:
        with pytest.raises(APIUnsafeURLError) as caught:
            client.get(f"/items?token={secret}")
    assert caught.value.__context__ is None
    assert secret not in str(caught.value)
    session.request.assert_not_called()


def test_shared_rate_limiter_runs_before_all_attempts(
    transport: tuple[Session, Mock], retry_sleep: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, send = transport
    events = Mock()
    limiter = RateLimiter()
    monkeypatch.setattr(limiter, "acquire", events.acquire)

    def reply(request: PreparedRequest, **kwargs: object) -> Response:
        events.send()
        return _reply(request, status=503 if send.call_count == 1 else 200)

    send.side_effect = reply
    policy = RetryPolicy(jitter=False)
    with (
        BaseClient(
            _BASE_URL, session=session, source_name="Fixture",
            rate_limiter=limiter, retry_policy=policy,
        ) as first,
        BaseClient(
            _BASE_URL, session=session, source_name="Fixture",
            rate_limiter=limiter, retry_policy=policy,
        ) as second,
    ):
        first.get()
        second.get()
    assert [call[0] for call in events.mock_calls] == ["acquire", "send"] * 3
    retry_sleep.assert_called_once_with(2)


def test_retry_logs_one_warning_per_wait_and_one_final_error(
    transport: tuple[Session, Mock], retry_sleep: Mock,
) -> None:
    session, send = transport
    send.side_effect = partial(_reply, status=503, body=b"synthetic-body")
    with BaseClient(
        _BASE_URL, session=session, source_name="Fixture",
        retry_policy=RetryPolicy(max_retries=2, jitter=False),
    ) as client:
        client.logger = log = Mock()
        with pytest.raises(APIRetryExhaustedError) as caught:
            client.get(
                "/private-path?token=private-query",
                headers={"Authorization": "Bearer private-bearer"},
                data=b"private-request",
            )
    assert caught.value.attempt == caught.value.max_attempts == 3
    assert send.call_count == 3
    assert log.warning.call_count == 2
    log.error.assert_called_once()
    log.info.assert_not_called()
    assert log.error.call_args.kwargs["extra"]["source"] == "Fixture"
    assert [call.args[0] for call in retry_sleep.call_args_list] == [2, 4]
    output = str(log.mock_calls)
    assert "[REDACTED]" in output
    for secret in (
        "private-path", "private-query", "private-bearer", "private-request",
        "synthetic-body",
    ):
        assert secret not in output
