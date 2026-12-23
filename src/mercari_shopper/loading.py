"""Politeness and resilience, added to any `PageLoader` by wrapping it.

Each wrapper is itself a `PageLoader` (the Decorator pattern), so the browser
code stays unaware of both and either can be tested or changed alone.
"""

import time
from collections.abc import Callable
from typing import Any

from mercari_shopper.errors import MercariTimeoutError
from mercari_shopper.interfaces import PageLoader


class ThrottledPageLoader:
    """Waits between page loads so we never hammer Mercari."""

    def __init__(
        self,
        inner: PageLoader,
        min_delay_seconds: float = 1.5,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._inner = inner
        self._min_delay = min_delay_seconds
        self._clock = clock
        self._sleep = sleep
        self._last_finished: float | None = None

    def load_json(self, page_url: str, is_data_url: Callable[[str], bool]) -> Any:
        if self._last_finished is not None:
            remaining = self._min_delay - (self._clock() - self._last_finished)
            if remaining > 0:
                self._sleep(remaining)
        try:
            return self._inner.load_json(page_url, is_data_url)
        finally:
            # Failed loads count too: errors are the worst time to speed up.
            self._last_finished = self._clock()

    def close(self) -> None:
        self._inner.close()


class RetryingPageLoader:
    """Retries timeouts only. Any other error would just fail again, or annoy Mercari."""

    def __init__(self, inner: PageLoader, max_retries: int = 1) -> None:
        self._inner = inner
        self._max_retries = max_retries

    def load_json(self, page_url: str, is_data_url: Callable[[str], bool]) -> Any:
        for _ in range(self._max_retries):
            try:
                return self._inner.load_json(page_url, is_data_url)
            except MercariTimeoutError:
                continue
        return self._inner.load_json(page_url, is_data_url)

    def close(self) -> None:
        self._inner.close()
