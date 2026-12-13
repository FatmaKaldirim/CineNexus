"""CineNexus exceptions and HTTP status classification."""

from requests import Response
from requests.exceptions import ConnectionError, HTTPError, InvalidURL
from requests.exceptions import RequestException, Timeout

from etl.utils.security import safe_endpoint, safe_label


class CineNexusError(Exception):
    """Base error for the CineNexus project."""


class ConfigurationError(CineNexusError, ValueError):
    """An application or client setting is invalid."""


class APIError(CineNexusError, RequestException):
    """A safe API error with structured request and retry metadata."""

    default_message = "HTTP request failed."

    def __init__(
        self,
        message: str | None = None,
        *,
        source_name: str | None = None,
        status_code: int | None = None,
        method: str | None = None,
        endpoint: str | None = None,
        error_code: str | None = None,
        retryable: bool = False,
        retry_after: float | None = None,
        attempt: int | None = None,
        max_attempts: int | None = None,
        original_error_type: type[BaseException] | None = None,
    ) -> None:
        self.message = safe_label(message or self.default_message)
        self.source_name = safe_label(source_name) if source_name else None
        self.status_code = status_code
        self.method = safe_label(method) if method else None
        self.endpoint = (
            safe_endpoint(endpoint) if endpoint is not None else None
        )
        self.error_code = safe_label(error_code or type(self).__name__)
        self.retryable = retryable
        self.retry_after = retry_after
        self.attempt = attempt
        self.max_attempts = max_attempts
        self.original_error_type = original_error_type
        response = None
        if status_code is not None:
            # Preserve the Requests status interface without the raw response.
            response = Response()
            response.status_code = status_code
        super().__init__(self.message, response=response)


class APIConnectionError(APIError, ConnectionError):
    """The underlying connection failed."""

    default_message = "HTTP connection failed."


class APITimeoutError(APIError, Timeout):
    """The connection or response exceeded its timeout."""

    default_message = "HTTP request timed out."


class APIHTTPError(APIError, HTTPError):
    """The server returned a non-2xx status."""


class APIAuthenticationError(APIHTTPError):
    """HTTP 401 authentication failure."""


class APIAuthorizationError(APIHTTPError):
    """HTTP 403 authorization failure."""


class APIBadRequestError(APIHTTPError):
    """HTTP 400 invalid request."""


class APIResourceNotFoundError(APIHTTPError):
    """HTTP 404 missing resource."""


class APIRateLimitError(APIHTTPError):
    """HTTP 429 rate limit response."""


class APIServerError(APIHTTPError):
    """HTTP 5xx response from the server or gateway."""


class APIResponseError(APIError):
    """The response could not be interpreted as expected."""


class APIInvalidJSONError(APIResponseError):
    """The response body is not valid JSON."""

    default_message = "Invalid JSON response."


class APIRetryExhaustedError(APIError):
    """The retry budget was spent or the server requested a longer wait."""

    def __init__(
        self, last_error: APIError, *, deferred: bool = False
    ) -> None:
        self.last_error = last_error
        self.deferred = deferred
        message = (
            "HTTP retry deferred because Retry-After exceeds the limit."
            if deferred else "HTTP retry budget exhausted."
        )
        super().__init__(
            message,
            source_name=last_error.source_name,
            status_code=last_error.status_code,
            method=last_error.method,
            endpoint=last_error.endpoint,
            retry_after=last_error.retry_after,
            attempt=last_error.attempt,
            max_attempts=last_error.max_attempts,
            original_error_type=last_error.original_error_type,
        )


class APIUnsafeURLError(APIError, InvalidURL):
    """An invalid or disallowed source URL or endpoint was supplied."""


class ETLError(CineNexusError):
    """A failure in an ETL operation."""


class ExtractionError(ETLError):
    """A data extraction failure."""


class TransformationError(ETLError):
    """A data transformation failure."""


class DataValidationError(ETLError):
    """The data failed validation."""


class DataMatchingError(ETLError):
    """A data matching failure."""


class LoadError(ETLError):
    """A data loading failure."""


class DatabaseError(CineNexusError):
    """A database connection or operation failure."""


_RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
_HTTP_ERRORS = {
    400: APIBadRequestError,
    401: APIAuthenticationError,
    403: APIAuthorizationError,
    404: APIResourceNotFoundError,
    429: APIRateLimitError,
}


def classify_http_error(
    status_code: int,
    *,
    source_name: str | None = None,
    method: str | None = None,
    endpoint: str | None = None,
    retry_after: float | None = None,
    original_error_type: type[BaseException] | None = None,
) -> APIHTTPError:
    """Classify a non-2xx status and keep only safe response metadata."""
    error = _HTTP_ERRORS.get(status_code)
    if error is None:
        error = APIServerError if 500 <= status_code < 600 else APIHTTPError
    retryable = status_code in _RETRYABLE_STATUSES
    return error(
        f"HTTP request failed with status {status_code}.",
        source_name=source_name,
        status_code=status_code,
        method=method,
        endpoint=endpoint,
        retryable=retryable,
        retry_after=retry_after if retryable else None,
        original_error_type=original_error_type,
    )
