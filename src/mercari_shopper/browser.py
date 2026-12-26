"""Loads Mercari pages in headless Chromium and returns the JSON they request.

Mercari renders listings client-side, so the HTML holds no data. We open the
public page like any visitor and read the response the page itself asked for.
See docs/decisions/0001-mercari-data-access.md.
"""

from collections.abc import Callable
from contextlib import suppress
from types import TracebackType
from typing import Any

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    Response,
    Route,
    sync_playwright,
)
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from mercari_shopper.errors import (
    BlockedError,
    BrowserUnavailableError,
    FormatChangedError,
    ListingNotFoundError,
    MercariTimeoutError,
    PageLoadError,
)

# We only need JSON, so skipping these saves time and Mercari's bandwidth.
_SKIPPED_RESOURCES = frozenset({"image", "media", "font"})


def raise_for_status(status: int, url: str) -> None:
    """Translate an HTTP status into the matching data-layer error."""
    if status in (403, 429):
        raise BlockedError(f"Mercari refused the request (HTTP {status}): {url}")
    if status in (404, 410):
        raise ListingNotFoundError(f"Page not found: {url}")
    if status >= 400:
        raise PageLoadError(f"Mercari returned HTTP {status}: {url}")


class PlaywrightPageLoader:
    """A `PageLoader` backed by one browser, started on first use."""

    def __init__(self, timeout_seconds: float = 20.0) -> None:
        self._timeout_ms = timeout_seconds * 1000
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None

    def load_json(self, page_url: str, is_data_url: Callable[[str], bool]) -> Any:
        """Open `page_url` and return the first JSON response whose URL matches."""

        def is_data(response: Response) -> bool:
            # The browser sends a CORS preflight to the same URL; it has no body.
            return response.request.method != "OPTIONS" and is_data_url(response.url)

        page: Page | None = None
        try:
            page = self._new_page()
            with page.expect_response(is_data) as data:
                document = page.goto(page_url, wait_until="commit")
                # Checked here so a 404 fails at once instead of waiting for data.
                if document is not None:
                    raise_for_status(document.status, page_url)
            response = data.value
            raise_for_status(response.status, page_url)
            return response.json()
        except PlaywrightTimeoutError as error:
            raise MercariTimeoutError(f"Timed out loading {page_url}") from error
        except PlaywrightError as error:
            self._discard_dead_browser()
            raise PageLoadError(f"Could not load {page_url}: {error.message}") from error
        except ValueError as error:  # includes JSON and text decoding errors
            raise FormatChangedError(f"Expected JSON data from {page_url}") from error
        finally:
            if page is not None:
                # Closing fails if the browser crashed, which would hide the real error.
                with suppress(PlaywrightError):
                    page.close()

    def close(self) -> None:
        """Shut the browser down. Safe to call more than once."""
        browser, self._browser = self._browser, None
        playwright, self._playwright = self._playwright, None
        self._context = None
        try:
            if browser is not None:
                with suppress(PlaywrightError):  # it may have crashed already
                    browser.close()
        finally:
            if playwright is not None:
                playwright.stop()

    def __enter__(self) -> "PlaywrightPageLoader":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _new_page(self) -> Page:
        if self._context is None:
            self._context = self._start()
        return self._context.new_page()

    def _discard_dead_browser(self) -> None:
        """After a crash or a failed start, let the next load begin with a new browser."""
        if self._context is None or self._browser is None or not self._browser.is_connected():
            self.close()

    def _start(self) -> BrowserContext:
        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(headless=True)
        except PlaywrightError as error:
            self.close()
            raise BrowserUnavailableError(
                "Could not start Chromium. Run: playwright install --only-shell chromium"
            ) from error
        context = self._browser.new_context(locale="ja-JP")
        context.set_default_timeout(self._timeout_ms)
        context.route("**/*", _skip_heavy_resources)
        return context


def _skip_heavy_resources(route: Route) -> None:
    if route.request.resource_type in _SKIPPED_RESOURCES:
        route.abort()
    else:
        route.continue_()
