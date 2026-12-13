"""Classified errors preserve actionable metadata without raw payloads."""

import traceback

import pytest
from requests.exceptions import HTTPError, RequestException, Timeout

from etl.utils.exceptions import (
    APIAuthenticationError,
    APIAuthorizationError,
    APIBadRequestError,
    APIError,
    APIHTTPError,
    APIInvalidJSONError,
    APIRateLimitError,
    APIResourceNotFoundError,
    APIResponseError,
    APIRetryExhaustedError,
    APIServerError,
    APITimeoutError,
    APIUnsafeURLError,
    CineNexusError,
    ConfigurationError,
    DatabaseError,
    DataMatchingError,
    DataValidationError,
    ETLError,
    ExtractionError,
    LoadError,
    TransformationError,
    classify_http_error,
)


@pytest.mark.parametrize(
    ("child", "parent"),
    [
        (ConfigurationError, ValueError),
        (ConfigurationError, CineNexusError),
        (APIError, RequestException),
        (APIError, CineNexusError),
        (APIHTTPError, HTTPError),
        (APITimeoutError, Timeout),
        (APIUnsafeURLError, ValueError),
        (APIInvalidJSONError, APIResponseError),
        (ExtractionError, ETLError),
        (TransformationError, ETLError),
        (DataValidationError, ETLError),
        (DataMatchingError, ETLError),
        (LoadError, ETLError),
        (DatabaseError, CineNexusError),
    ],
)
def test_error_hierarchy(child: type, parent: type) -> None:
    assert issubclass(child, parent)


@pytest.mark.parametrize(
    ("status", "error_type", "retryable"),
    [
        (302, APIHTTPError, False),
        (400, APIBadRequestError, False),
        (401, APIAuthenticationError, False),
        (403, APIAuthorizationError, False),
        (404, APIResourceNotFoundError, False),
        (408, APIHTTPError, True),
        (422, APIHTTPError, False),
        (429, APIRateLimitError, True),
        (451, APIHTTPError, False),
        (500, APIServerError, True),
        (501, APIServerError, False),
        (502, APIServerError, True),
        (503, APIServerError, True),
        (504, APIServerError, True),
        (507, APIServerError, False),
    ],
)
def test_status_classification(
    status: int, error_type: type[APIHTTPError], retryable: bool
) -> None:
    error = classify_http_error(
        status, source_name="Fixture", method="GET",
        endpoint="/private-path?api_key=private-query", retry_after=4.0,
    )
    assert type(error) is error_type
    assert error.status_code == error.response.status_code == status
    assert error.response.url is None and error.request is None
    assert error.source_name == "Fixture" and error.method == "GET"
    assert error.endpoint == "/[REDACTED]"
    assert str(status) in str(error)
    assert error.retryable is retryable
    assert error.retry_after == (4.0 if retryable else None)


def test_error_message_and_traceback_are_sanitized() -> None:
    credential = "synthetic-secret"
    raw_message = f"Upstream rejected Authorization: Bearer {credential}"
    with pytest.raises(APIError) as caught:
        raise APIError(raw_message)
    rendered = "".join(traceback.format_exception(caught.value))
    assert credential not in rendered
    assert "[REDACTED]" in str(caught.value)
    assert caught.value.__context__ is None


def test_exhaustion_retains_the_last_safe_error() -> None:
    last_error = classify_http_error(
        429, source_name="Fixture", endpoint="/items", retry_after=90
    )
    last_error.attempt = 2
    last_error.max_attempts = 4
    error = APIRetryExhaustedError(last_error, deferred=True)
    assert error.last_error is last_error
    assert error.deferred and not error.retryable
    assert (error.attempt, error.max_attempts) == (2, 4)
    assert error.source_name == "Fixture"
    assert error.retry_after == 90
    assert error.status_code == 429
