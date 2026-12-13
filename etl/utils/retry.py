"""Bounded synchronous retry policies for classified API failures."""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import isfinite, ldexp

from etl.config import Config
from etl.utils.exceptions import APIError, APIRetryExhaustedError
from etl.utils.exceptions import ConfigurationError


@dataclass(frozen=True)
class RetryPolicy:
    """A bounded retry budget and delay settings for one client."""

    max_retries: int = field(default_factory=lambda: Config.MAX_RETRIES)
    base_delay: float = field(default_factory=lambda: Config.RETRY_DELAY)
    max_delay: float = field(default_factory=lambda: Config.MAX_RETRY_DELAY)
    jitter: bool = field(default_factory=lambda: Config.RETRY_JITTER)
    jitter_max: float = field(default_factory=lambda: Config.RETRY_JITTER_MAX)

    def __post_init__(self) -> None:
        if type(self.max_retries) is not int or self.max_retries < 0:
            raise ConfigurationError("max_retries must be a nonnegative int.")
        for name in ("base_delay", "max_delay", "jitter_max"):
            value = getattr(self, name)
            try:
                valid = type(value) in {int, float} and isfinite(value)
            except OverflowError:
                valid = False
            if not valid or value < 0 or (name == "max_delay" and value == 0):
                raise ConfigurationError(f"Invalid retry setting {name}.")
        if type(self.jitter) is not bool:
            raise ConfigurationError("jitter must be a bool.")

    def delay_for(
        self, retry_index: int, retry_after: float | None = None
    ) -> float | None:
        """Return a capped delay or None if the server requires deferral."""
        if retry_after is not None and retry_after > self.max_delay:
            return None
        try:
            delay = ldexp(self.base_delay, retry_index)
        except OverflowError:
            delay = self.max_delay
        delay = max(delay, retry_after or 0.0)
        if self.jitter and delay < self.max_delay:
            delay += random.uniform(0, self.jitter_max)
        return min(delay, self.max_delay)


def parse_retry_after(
    value: str | None, *, now: datetime | None = None
) -> float | None:
    """Read delta-seconds or an HTTP date as a nonnegative delay."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if value.isascii() and value.isdigit():
        # Oversized numbers become infinity and force deferral, never retry.
        return float(value)
    try:
        timestamp = parsedate_to_datetime(value)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        current = datetime.now(UTC) if now is None else now
        return max(0.0, (timestamp - current).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def run_with_retry[Result](
    operation: Callable[[int, int], Result],
    *,
    policy: RetryPolicy,
    enabled: bool,
    on_retry: Callable[[APIError, float], None] | None = None,
) -> Result:
    """Run an operation with one-based attempt metadata and a retry budget."""
    max_attempts = policy.max_retries + 1 if enabled else 1
    for attempt in range(1, max_attempts + 1):
        try:
            return operation(attempt, max_attempts)
        except APIError as error:
            error.attempt = attempt
            error.max_attempts = max_attempts
            if max_attempts == 1 or not error.retryable:
                raise
            if attempt == max_attempts:
                raise APIRetryExhaustedError(error) from None
            delay = policy.delay_for(attempt - 1, error.retry_after)
            if delay is None:
                raise APIRetryExhaustedError(error, deferred=True) from None
            if on_retry is not None:
                on_retry(error, delay)
            if delay > 0:
                time.sleep(delay)
    raise AssertionError("Unreachable retry state.")
