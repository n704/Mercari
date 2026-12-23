"""AC9 and AC10: retry timeouts once, and keep a polite distance between loads."""

import pytest

from conftest import FakePageLoader
from mercari_shopper.errors import (
    BlockedError,
    FormatChangedError,
    ListingNotFoundError,
    MercariError,
    MercariTimeoutError,
)
from mercari_shopper.loading import RetryingPageLoader, ThrottledPageLoader


def any_url(_: str) -> bool:
    return True


class FakeClock:
    """Time that moves only when someone sleeps or a test says so."""

    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def throttled(loader: FakePageLoader, clock: FakeClock) -> ThrottledPageLoader:
    return ThrottledPageLoader(loader, 1.5, clock=clock, sleep=clock.sleep)


def test_first_load_does_not_wait() -> None:
    clock = FakeClock()
    throttled(FakePageLoader("a"), clock).load_json("u", any_url)
    assert clock.slept == []


def test_second_load_waits_only_for_the_remaining_time() -> None:
    clock = FakeClock()
    loader = throttled(FakePageLoader("a", "b"), clock)
    loader.load_json("u", any_url)
    clock.now += 0.5
    loader.load_json("u", any_url)
    assert clock.slept == [1.0]


def test_no_wait_when_enough_time_has_passed() -> None:
    clock = FakeClock()
    loader = throttled(FakePageLoader("a", "b"), clock)
    loader.load_json("u", any_url)
    clock.now += 60
    loader.load_json("u", any_url)
    assert clock.slept == []


def test_retry_after_timeout_also_waits() -> None:
    clock = FakeClock()
    inner = FakePageLoader(MercariTimeoutError(), "data")
    assert RetryingPageLoader(throttled(inner, clock)).load_json("u", any_url) == "data"
    assert clock.slept == [1.5]


def test_gives_up_after_one_retry() -> None:
    inner = FakePageLoader(MercariTimeoutError(), MercariTimeoutError(), "never reached")
    with pytest.raises(MercariTimeoutError):
        RetryingPageLoader(inner).load_json("u", any_url)
    assert len(inner.loaded) == 2


@pytest.mark.parametrize(
    "error", [BlockedError(), ListingNotFoundError(), FormatChangedError(), MercariError()]
)
def test_other_errors_are_not_retried(error: MercariError) -> None:
    inner = FakePageLoader(error, "never reached")
    with pytest.raises(type(error)):
        RetryingPageLoader(inner).load_json("u", any_url)
    assert len(inner.loaded) == 1


def test_close_reaches_the_browser() -> None:
    inner = FakePageLoader()
    RetryingPageLoader(ThrottledPageLoader(inner)).close()
    assert inner.closed
