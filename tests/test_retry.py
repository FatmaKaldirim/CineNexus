"""Deterministic tests for bounded retry and Retry-After handling."""

from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from unittest.mock import Mock

import pytest

from etl.config import Config
from etl.utils import retry
from etl.utils.exceptions import (
    APIRetryExhaustedError,
    ConfigurationError,
    classify_http_error,
)
from etl.utils.retry import RetryPolicy, parse_retry_after, run_with_retry


@pytest.fixture
def sleep_mock(monkeypatch: pytest.MonkeyPatch) -> Mock:
    sleep = Mock()
    monkeypatch.setattr(retry.time, "sleep", sleep)
    return sleep


def test_default_policy_uses_current_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Config, "MAX_RETRIES", 2)
    monkeypatch.setattr(Config, "RETRY_DELAY", 0.5)
    monkeypatch.setattr(Config, "MAX_RETRY_DELAY", 12.0)
    monkeypatch.setattr(Config, "RETRY_JITTER", False)
    monkeypatch.setattr(Config, "RETRY_JITTER_MAX", 0.2)
    policy = RetryPolicy()
    assert policy == RetryPolicy(2, 0.5, 12.0, False, 0.2)


def test_first_success_does_not_sleep(sleep_mock: Mock) -> None:
    operation = Mock(return_value="success")
    assert run_with_retry(
        operation, policy=RetryPolicy(), enabled=True
    ) == "success"
    operation.assert_called_once_with(1, 4)
    sleep_mock.assert_not_called()


def test_backoff_exhaustion_includes_all_attempts(sleep_mock: Mock) -> None:
    operation = Mock(side_effect=[classify_http_error(503) for _ in range(4)])
    with pytest.raises(APIRetryExhaustedError) as caught:
        run_with_retry(
            operation, policy=RetryPolicy(jitter=False), enabled=True
        )
    assert [call.args for call in operation.call_args_list] == [
        (1, 4), (2, 4), (3, 4), (4, 4),
    ]
    assert [call.args[0] for call in sleep_mock.call_args_list] == [2, 4, 8]
    assert caught.value.attempt == 4
    assert caught.value.last_error.status_code == 503


def test_successful_retry_stops(sleep_mock: Mock) -> None:
    failure = classify_http_error(429, retry_after=7)
    operation = Mock(side_effect=[failure, "done"])
    on_retry = Mock()
    result = run_with_retry(
        operation, policy=RetryPolicy(jitter=False),
        enabled=True, on_retry=on_retry,
    )
    assert result == "done"
    assert operation.call_count == 2
    sleep_mock.assert_called_once_with(7)
    on_retry.assert_called_once_with(failure, 7)


@pytest.mark.parametrize(("enabled", "retries"), [(False, 3), (True, 0)])
def test_no_retry_keeps_classified_exception(
    enabled: bool, retries: int, sleep_mock: Mock
) -> None:
    failure = classify_http_error(503)
    operation = Mock(side_effect=failure)
    with pytest.raises(type(failure)) as caught:
        run_with_retry(
            operation, policy=RetryPolicy(max_retries=retries), enabled=enabled
        )
    assert caught.value is failure
    assert (failure.attempt, failure.max_attempts) == (1, 1)
    operation.assert_called_once_with(1, 1)
    sleep_mock.assert_not_called()


def test_excessive_retry_after_defers_without_sleep(sleep_mock: Mock) -> None:
    failure = classify_http_error(429, retry_after=120)
    operation = Mock(side_effect=failure)
    with pytest.raises(APIRetryExhaustedError) as caught:
        run_with_retry(operation, policy=RetryPolicy(), enabled=True)
    assert caught.value.deferred
    assert caught.value.retry_after == 120
    assert caught.value.attempt == 1
    operation.assert_called_once()
    sleep_mock.assert_not_called()


def test_exponential_delay_and_cap_without_jitter() -> None:
    policy = RetryPolicy(jitter=False, max_delay=6)
    assert [policy.delay_for(index) for index in range(4)] == [2, 4, 6, 6]
    assert policy.delay_for(30_000) == 6
    assert policy.delay_for(0, retry_after=5.5) == 5.5


def test_jitter_uses_the_server_minimum_before_capping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uniform = Mock(return_value=0.4)
    monkeypatch.setattr(retry.random, "uniform", uniform)
    policy = RetryPolicy(max_delay=6, jitter=True, jitter_max=0.7)
    assert policy.delay_for(1) == 4.4
    assert policy.delay_for(0, retry_after=5.9) == 6
    assert policy.delay_for(0, retry_after=6.1) is None
    uniform.assert_called_with(0, 0.7)


@pytest.mark.parametrize("value", [None, "", "invalid", "-3", "3.5", "10, 12"])
def test_invalid_retry_after(value: str | None) -> None:
    assert parse_retry_after(value) is None


def test_retry_after_seconds_and_dates() -> None:
    now = datetime(2026, 12, 13, tzinfo=UTC)
    future = format_datetime(now + timedelta(seconds=17), usegmt=True)
    past = format_datetime(now - timedelta(seconds=17), usegmt=True)
    assert parse_retry_after(" 10 ") == 10
    assert parse_retry_after(future, now=now) == 17
    assert parse_retry_after(past, now=now) == 0


def test_oversized_numeric_retry_after_never_allows_an_early_retry() -> None:
    assert RetryPolicy().delay_for(0, parse_retry_after("9" * 400)) is None


@pytest.mark.parametrize(
    "settings",
    [
        {"max_retries": -1}, {"max_retries": True}, {"base_delay": -1},
        {"base_delay": float("nan")}, {"max_delay": 0},
        {"max_delay": float("inf")}, {"jitter": "true"}, {"jitter_max": -0.5},
    ],
)
def test_invalid_policy_settings(settings: dict[str, object]) -> None:
    with pytest.raises(ConfigurationError):
        RetryPolicy(**settings)
