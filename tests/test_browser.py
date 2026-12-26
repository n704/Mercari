"""AC9: the real browser loader, run against a local server instead of Mercari."""

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer
from typing import ClassVar

import pytest

from mercari_shopper.browser import PlaywrightPageLoader
from mercari_shopper.errors import (
    BlockedError,
    FormatChangedError,
    ListingNotFoundError,
    MercariError,
    MercariTimeoutError,
    PageLoadError,
)


class Site(BaseHTTPRequestHandler):
    """`/page/X` is a page whose script requests `/data/X`, like Mercari's pages."""

    STATUS: ClassVar = {"/page/404": 404, "/page/403": 403, "/page/500": 500, "/data/429": 429}

    def do_GET(self) -> None:
        body = '{"answer": 42}'
        if self.path.startswith("/page/"):
            name = self.path.removeprefix("/page/")
            script = "" if name == "silent" else f"fetch('/data/{name}')"
            body = f"<script>{script}</script>"
        elif self.path == "/data/html":
            body = "<html>not json</html>"
        self.send_response(self.STATUS.get(self.path, 200))
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, format: str, *args: object) -> None:
        pass  # keep test output quiet


@pytest.fixture(scope="module")
def site() -> Iterator[str]:
    # Not HTTPServer: it does a reverse DNS lookup on start, which can hang for 20+ seconds.
    server = ThreadingTCPServer(("127.0.0.1", 0), Site)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def loader() -> Iterator[PlaywrightPageLoader]:
    with PlaywrightPageLoader(timeout_seconds=10) as loader:
        yield loader


def is_data(url: str) -> bool:
    return "/data/" in url


def test_returns_the_json_the_page_requested(loader: PlaywrightPageLoader, site: str) -> None:
    assert loader.load_json(f"{site}/page/ok", is_data) == {"answer": 42}


@pytest.mark.parametrize(
    ("page", "error"),
    [
        ("404", ListingNotFoundError),
        ("403", BlockedError),
        ("429", BlockedError),  # the page loads, but its data request is refused
        ("500", PageLoadError),
        ("html", FormatChangedError),
    ],
)
def test_failures_become_specific_errors(
    loader: PlaywrightPageLoader, site: str, page: str, error: type[MercariError]
) -> None:
    with pytest.raises(MercariError) as caught:
        loader.load_json(f"{site}/page/{page}", is_data)
    assert type(caught.value) is error


def test_unreachable_site(loader: PlaywrightPageLoader) -> None:
    with pytest.raises(PageLoadError, match="Could not load"):
        loader.load_json("http://127.0.0.1:1/", is_data)


def test_recovers_after_the_browser_dies(loader: PlaywrightPageLoader, site: str) -> None:
    assert loader.load_json(f"{site}/page/ok", is_data) == {"answer": 42}
    assert loader._browser is not None
    loader._browser.close()
    with pytest.raises(PageLoadError):
        loader.load_json(f"{site}/page/ok", is_data)
    assert loader.load_json(f"{site}/page/ok", is_data) == {"answer": 42}


def test_timeout_when_data_never_arrives(site: str, loader: PlaywrightPageLoader) -> None:
    # Reuse the running browser with a short timeout; Playwright allows one per thread.
    assert loader._context is not None
    loader._context.set_default_timeout(500)
    with pytest.raises(MercariTimeoutError):
        loader.load_json(f"{site}/page/silent", is_data)
    loader._context.set_default_timeout(10_000)
