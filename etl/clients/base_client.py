"""Synchronous HTTP transport shared by the ETL source clients."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import partial
from math import isfinite
from time import monotonic
from types import TracebackType
from typing import BinaryIO, NoReturn, Self, TypedDict, Unpack
from urllib.parse import SplitResult, unquote, urlsplit

import requests
from requests import PreparedRequest, Response, Session
from requests.adapters import HTTPAdapter
from requests.exceptions import (
    ConnectionError,
    HTTPError,
    InvalidSchema,
    InvalidURL,
    JSONDecodeError,
    MissingSchema,
    ProxyError,
    RequestException,
    SSLError,
    Timeout,
)
from requests.structures import CaseInsensitiveDict

from etl.config import Config
from etl.utils.exceptions import (
    APIConnectionError,
    APIError,
    APIHTTPError,
    APIInvalidJSONError,
    APITimeoutError,
    APIUnsafeURLError,
    ConfigurationError,
    classify_http_error,
)
from etl.utils.logger import get_logger
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy, parse_retry_after, run_with_retry
from etl.utils.security import safe_endpoint, safe_label

type JSONValue = (
    dict[str, JSONValue] | list[JSONValue] | str | int | float | bool | None
)
type _Auth = tuple[str, str] | Callable[[PreparedRequest], PreparedRequest]
type _Timeout = int | float | tuple[int | float, int | float]
type _Field = str | bytes | int | float | bool | None
type _FieldValue = _Field | Sequence[_Field]
type _Fields = Mapping[str, _FieldValue] | Sequence[tuple[str, _FieldValue]]
type _Params = _Fields | str | bytes
type _Body = _Fields | str | bytes | BinaryIO | Iterable[bytes]

_HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
_DEFAULT_RETRY_METHODS = {"GET", "HEAD"}


class _RequestOptions(TypedDict, total=False):
    params: _Params | None
    headers: Mapping[str, str] | None
    data: _Body | None
    json: JSONValue
    auth: _Auth | None
    timeout: _Timeout | None
    retry: bool | None


def _split_url(value: str, name: str) -> SplitResult:
    if (
        isinstance(value, str)
        and "\\" not in value
        and "#" not in value
        and not any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value)
    ):
        try:
            return urlsplit(value)
        except ValueError:
            pass
    raise APIUnsafeURLError(f"{name} has invalid URL syntax.")


def _validate_base_url(base_url: str) -> None:
    parts = _split_url(base_url, "base_url")
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or "?" in base_url
    ):
        raise APIUnsafeURLError(
            "base_url must use HTTP or HTTPS without credentials or query."
        )
    try:
        PreparedRequest().prepare_url(base_url, None)
    except (RequestException, ValueError):
        pass
    else:
        return
    raise APIUnsafeURLError("base_url has an invalid host or port.")


def _validate_timeout(timeout: _Timeout) -> None:
    values = timeout if isinstance(timeout, tuple) else (timeout, timeout)
    try:
        if len(values) == 2 and all(
            type(value) in {int, float} and value > 0 and isfinite(value)
            for value in values
        ):
            return
    except OverflowError:
        pass
    raise ConfigurationError(
        "timeout must be positive and finite, as a number or a "
        "(connect, read) pair."
    )


def _reject_json_constant(_: str) -> NoReturn:
    raise ValueError("Non-standard JSON numeric constant.")


def _keep_authorization_header(request: PreparedRequest) -> PreparedRequest:
    """Keep Requests from replacing an explicit header with ambient auth."""
    return request


class BaseClient:
    """Send HTTP requests to a source using one reusable session.

    The client closes sessions it creates. Callers retain ownership of sessions
    they pass in. Use the client as a context manager for automatic cleanup.

    Example usage

        with BaseClient("https://example.com/api") as client:
            response = client.get("/items")
            items = client.get_json("/items", params={"q": "film festival"})
            client.post_json("/items", json={"title": "Example"})
            client.post("/token", data={"grant_type": "client_credentials"},
                        auth=("example-client", "example-secret"))

        with BaseClient(
            "https://example.com/api",
            headers={"Authorization": "Bearer example-token"},
        ) as client:
            items = client.get_json("/items")
    """

    def __init__(
        self,
        base_url: str,
        headers: Mapping[str, str] | None = None,
        timeout: _Timeout | None = None,
        auth: _Auth | None = None,
        session: Session | None = None,
        *,
        source_name: str = "API",
        retry_policy: RetryPolicy | None = None,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        """Set the source URL and request defaults without network I/O."""
        _validate_base_url(base_url)
        timeout = Config.REQUEST_TIMEOUT if timeout is None else timeout
        _validate_timeout(timeout)

        self.base_url = base_url
        self.timeout = timeout
        self.auth = auth
        self.source_name = safe_label(source_name)
        self.retry_policy = (
            RetryPolicy() if retry_policy is None else retry_policy
        )
        self.rate_limiter = rate_limiter
        self.logger = get_logger(__name__)
        self.headers = CaseInsensitiveDict({"Accept": "application/json"})
        if headers is not None:
            self.headers.update(headers)

        self.session = requests.Session() if session is None else session
        self._owns_session = session is None
        self._closed = False

    def build_url(self, endpoint: str = "") -> str:
        """Join a relative endpoint to the source URL, preserving its path."""
        parts = _split_url(endpoint, "endpoint")
        if parts.scheme or parts.netloc or endpoint.startswith("//"):
            raise APIUnsafeURLError(
                "endpoint must be a relative URL.",
                source_name=self.source_name,
            )
        path = unquote(parts.path).replace("\\", "/")
        if any(segment in {".", ".."} for segment in path.split("/")):
            raise APIUnsafeURLError(
                "endpoint cannot contain dot path segments.",
                source_name=self.source_name,
            )
        if not parts.path:
            return self.base_url + endpoint
        return f"{self.base_url.rstrip('/')}/{endpoint.lstrip('/')}"

    def request(
        self,
        method: str,
        endpoint: str = "",
        *,
        params: _Params | None = None,
        headers: Mapping[str, str] | None = None,
        data: _Body | None = None,
        json: JSONValue = None,
        auth: _Auth | None = None,
        timeout: _Timeout | None = None,
        retry: bool | None = None,
        stream: bool = False,
    ) -> Response:
        """Send a request and return its 2xx response.

        Requests encodes params and form data. Per-request headers and timeout
        override client defaults. Explicit request auth takes priority over
        the Authorization header, which takes priority over default auth.
        GET and HEAD retry transient failures by default. Pass retry=False
        to disable retries or retry=True to opt in for a replayable request.
        Redirects raise an APIHTTPError and are never followed.
        """
        if self._closed:
            raise RuntimeError("The HTTP client is closed.")
        if not isinstance(method, str) or method.upper() not in _HTTP_METHODS:
            raise ConfigurationError("Unsupported HTTP method.")
        method = method.upper()

        url = self.build_url(endpoint)
        request_headers = self.headers.copy()
        if headers is not None:
            request_headers.update(headers)

        request_auth = auth
        if request_auth is None:
            request_auth = (
                _keep_authorization_header
                if "Authorization" in request_headers
                else self.auth
            )

        request_timeout = self.timeout if timeout is None else timeout
        _validate_timeout(request_timeout)

        self._check_adapter(url, method, endpoint)
        if retry is not None and type(retry) is not bool:
            raise ConfigurationError("retry must be a bool.")
        retry_enabled = (
            method in _DEFAULT_RETRY_METHODS if retry is None else retry
        )
        if data is not None and not isinstance(
            data, (str, bytes, Mapping, Sequence)
        ):
            if retry is True:
                raise ConfigurationError("Retry requires a replayable body.")
            retry_enabled = False

        send = partial(
            self.session.request,
            method,
            url,
            params=params,
            headers=request_headers,
            data=data,
            json=json,
            auth=request_auth,
            timeout=request_timeout,
            allow_redirects=False,
            verify=True,
            stream=stream,
        )
        route = safe_endpoint(endpoint)
        extra = {"source": self.source_name, "operation": "http"}
        duration_ms = 0.0

        def attempt_request(attempt: int, max_attempts: int) -> Response:
            nonlocal duration_ms
            if self.rate_limiter is not None:
                self.rate_limiter.acquire()
            started = monotonic()
            try:
                response = self._send_once(send, method, endpoint)
            finally:
                duration_ms = (monotonic() - started) * 1000
            self.logger.info(
                "method=%s endpoint=%s status=%s "
                "attempt=%d/%d duration_ms=%.0f",
                method, route, response.status_code, attempt, max_attempts,
                duration_ms, extra=extra,
            )
            return response

        def log_retry(error: APIError, delay: float) -> None:
            self.logger.warning(
                "method=%s endpoint=%s status=%s error=%s attempt=%d/%d "
                "duration_ms=%.0f retry_delay=%.3f",
                method, route, error.status_code, error.error_code,
                error.attempt, error.max_attempts, duration_ms, delay,
                extra=extra,
            )

        try:
            return run_with_retry(
                attempt_request,
                policy=self.retry_policy,
                enabled=retry_enabled,
                on_retry=log_retry,
            )
        except APIError as error:
            self.logger.error(
                "method=%s endpoint=%s status=%s error=%s attempt=%d/%d "
                "duration_ms=%.0f outcome=failed",
                method, route, error.status_code, error.error_code,
                error.attempt, error.max_attempts, duration_ms, extra=extra,
            )
            raise

    def _check_adapter(self, url: str, method: str, endpoint: str) -> None:
        try:
            adapter = self.session.get_adapter(url)
        except RequestException as error:
            failure = self._transport_error(
                error, source_name=self.source_name,
                method=method, endpoint=endpoint,
            )
        else:
            if (
                isinstance(adapter, HTTPAdapter)
                and adapter.max_retries.total != 0
            ):
                raise ConfigurationError(
                    "The session's HTTP adapter must use zero retries."
                )
            return
        raise failure

    def _response_error(
        self,
        response: Response,
        method: str,
        endpoint: str,
        original_type: type[BaseException] | None = None,
    ) -> APIHTTPError:
        failure = classify_http_error(
            response.status_code,
            source_name=self.source_name,
            method=method,
            endpoint=endpoint,
            retry_after=parse_retry_after(response.headers.get("Retry-After")),
            original_error_type=original_type,
        )
        if response.raw is not None:
            try:
                response.close()
            except OSError as error:
                failure.original_error_type = original_type or type(error)
                failure.error_code = "RESPONSE_CLOSE_ERROR"
                failure.retryable = False
        return failure

    def _send_once(
        self, send: Callable[[], Response], method: str, endpoint: str
    ) -> Response:
        context = {
            "source_name": self.source_name,
            "method": method,
            "endpoint": endpoint,
        }
        failure: APIError
        try:
            response = send()
        except HTTPError as error:
            failure = (
                APIHTTPError(**context, original_error_type=type(error))
                if error.response is None
                else self._response_error(
                    error.response, method, endpoint, type(error)
                )
            )
        except (
            RequestException, TypeError, ValueError, OverflowError
        ) as error:
            failure = self._transport_error(error, **context)
        else:
            if 200 <= response.status_code < 300:
                return response
            failure = self._response_error(response, method, endpoint)

        # Raise outside the Requests handler to discard sensitive context.
        raise failure

    @staticmethod
    def _transport_error(error: Exception, **context: str) -> APIError:
        details = {"original_error_type": type(error), **context}
        if isinstance(error, SSLError):
            return APIConnectionError(
                "TLS connection failed.", error_code="TLS_ERROR", **details
            )
        if isinstance(error, ProxyError):
            return APIConnectionError(error_code="PROXY_ERROR", **details)
        if isinstance(error, Timeout):
            return APITimeoutError(retryable=True, **details)
        if isinstance(error, ConnectionError):
            return APIConnectionError(retryable=True, **details)
        if isinstance(error, (InvalidURL, InvalidSchema, MissingSchema)):
            return APIUnsafeURLError("Invalid request URL.", **details)
        if isinstance(error, JSONDecodeError):
            return APIInvalidJSONError(**details)
        return APIError(**details)

    def get(
        self, endpoint: str = "", **options: Unpack[_RequestOptions]
    ) -> Response:
        """Send GET with the given request options and return its response."""
        return self.request("GET", endpoint, **options)

    def post(
        self, endpoint: str = "", **options: Unpack[_RequestOptions]
    ) -> Response:
        """Send POST with the given request options and return its response."""
        return self.request("POST", endpoint, **options)

    @staticmethod
    def parse_json(
        response: Response,
        *,
        source_name: str | None = None,
        method: str | None = None,
        endpoint: str | None = None,
    ) -> JSONValue:
        """Decode an HTTP response as JSON.

        Return None for HTTP 204, a zero-length body, or a JSON null. An
        invalid JSON payload raises APIInvalidJSONError without the raw body.
        """
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json(parse_constant=_reject_json_constant)
        except (ValueError, RecursionError) as error:
            original_type = type(error)
        raise APIInvalidJSONError(
            source_name=source_name,
            status_code=response.status_code,
            method=method,
            endpoint=endpoint,
            original_error_type=original_type,
        )

    def _decode(
        self, response: Response, method: str, endpoint: str
    ) -> JSONValue:
        try:
            return self.parse_json(
                response, source_name=self.source_name,
                method=method, endpoint=endpoint,
            )
        except APIInvalidJSONError as error:
            self.logger.error(
                "method=%s endpoint=%s status=%s error=%s outcome=failed",
                method, error.endpoint, error.status_code, error.error_code,
                extra={"source": self.source_name, "operation": "json_decode"},
            )
            raise

    def get_json(
        self, endpoint: str = "", **options: Unpack[_RequestOptions]
    ) -> JSONValue:
        """Decode GET as JSON, with None for 204, no body or null."""
        return self._decode(self.get(endpoint, **options), "GET", endpoint)

    def post_json(
        self, endpoint: str = "", **options: Unpack[_RequestOptions]
    ) -> JSONValue:
        """Decode POST as JSON, with None for 204, no body or null."""
        return self._decode(self.post(endpoint, **options), "POST", endpoint)

    def close(self) -> None:
        """Close an owned session once and retire this client."""
        if not self._closed:
            self._closed = True
            if self._owns_session:
                self.session.close()

    def __enter__(self) -> Self:
        """Return this client for use in a with block."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the client while allowing any exception to propagate."""
        self.close()
