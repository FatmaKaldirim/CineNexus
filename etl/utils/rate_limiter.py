"""Monotonic rate limiting for synchronous requests in one process."""

import time
from collections.abc import Callable
from math import isfinite
from threading import Lock

from etl.utils.exceptions import ConfigurationError


class RateLimiter:
    """Space request starts across callers sharing this instance."""

    def __init__(
        self,
        requests_per_second: float | None = None,
        *,
        minimum_interval: float = 0.0,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        for name, value in (
            ("minimum_interval", minimum_interval),
            ("requests_per_second", requests_per_second),
        ):
            is_rate = name == "requests_per_second"
            if is_rate and value is None:
                continue
            try:
                valid = type(value) in {int, float} and isfinite(value)
            except OverflowError:
                valid = False
            if not valid or value < 0 or (is_rate and value == 0):
                raise ConfigurationError(f"Invalid rate setting {name}.")

        period = (
            0.0 if requests_per_second is None else 1 / requests_per_second
        )
        if not isfinite(period):
            raise ConfigurationError("requests_per_second is too small.")
        self._interval = max(minimum_interval, period)
        self._clock = time.monotonic if clock is None else clock
        self._sleep = time.sleep if sleep is None else sleep
        self._lock = Lock()
        self._next_start: float | None = None

    def acquire(self) -> None:
        """Wait for the next slot. The first slot is immediately available."""
        if not self._interval:
            return
        with self._lock:
            now = self._clock()
            if self._next_start is not None and self._next_start > now:
                self._sleep(self._next_start - now)
                now = max(self._clock(), self._next_start)
            self._next_start = now + self._interval
