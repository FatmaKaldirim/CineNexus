"""Test process-local pacing without wall-clock delays."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from etl.utils.exceptions import ConfigurationError
from etl.utils.rate_limiter import RateLimiter


class FakeClock:
    """A clock with deterministic sleep advancement."""

    def __init__(self) -> None:
        self.now = 0.0
        self.waits: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, delay: float) -> None:
        self.waits.append(delay)
        self.now += delay


def test_one_request_per_second_and_first_free_slot() -> None:
    clock = FakeClock()
    limiter = RateLimiter(1, clock=clock.monotonic, sleep=clock.sleep)
    limiter.acquire()
    assert clock.waits == []
    clock.now = 0.25
    limiter.acquire()
    limiter.acquire()
    assert clock.waits == [0.75, 1.0]
    assert clock.now == 2


def test_minimum_interval_and_independent_limiters() -> None:
    clock = FakeClock()
    first = RateLimiter(
        10, minimum_interval=0.5, clock=clock.monotonic, sleep=clock.sleep
    )
    second = RateLimiter(1, clock=clock.monotonic, sleep=clock.sleep)
    first.acquire()
    second.acquire()
    first.acquire()
    assert clock.waits == [0.5]
    second.acquire()
    assert clock.waits == [0.5, 0.5]


def test_disabled_and_elapsed_interval_do_not_sleep() -> None:
    clock = FakeClock()
    disabled = RateLimiter(clock=clock.monotonic, sleep=clock.sleep)
    disabled.acquire()
    disabled.acquire()
    active = RateLimiter(1, clock=clock.monotonic, sleep=clock.sleep)
    active.acquire()
    clock.now = 3
    active.acquire()
    assert clock.waits == []


def test_shared_limiter_serializes_concurrent_slots() -> None:
    clock = FakeClock()
    limiter = RateLimiter(1, clock=clock.monotonic, sleep=clock.sleep)
    ready = Barrier(5, timeout=3)

    def worker() -> None:
        ready.wait()
        limiter.acquire()

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(worker) for _ in range(5)]
        for future in futures:
            future.result(timeout=3)
    assert clock.waits == [1.0] * 4
    assert clock.now == 4


@pytest.mark.parametrize(
    "options",
    [
        {"requests_per_second": 0}, {"requests_per_second": -1},
        {"requests_per_second": float("nan")}, {"requests_per_second": True},
        {"requests_per_second": 5e-324}, {"minimum_interval": -1},
        {"minimum_interval": float("inf")}, {"minimum_interval": "second"},
    ],
)
def test_invalid_limiter_values(options: dict[str, object]) -> None:
    with pytest.raises(ConfigurationError):
        RateLimiter(**options)
