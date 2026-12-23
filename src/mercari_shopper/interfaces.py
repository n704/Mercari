"""Interfaces that keep the agent, the Mercari logic, and the browser independent.

High-level code depends on these protocols, never on Playwright, so tests can
pass in a simple fake.
"""

from collections.abc import Callable
from typing import Any, Protocol

from mercari_shopper.models import ListingDetail, ListingKind, ListingSummary, SearchQuery


class ListingSource(Protocol):
    """Where listings come from. This is what the agent's tools depend on."""

    def search(self, query: SearchQuery) -> list[ListingSummary]: ...

    def get_listing(self, listing_id: str, kind: ListingKind) -> ListingDetail: ...


class PageLoader(Protocol):
    """Opens a page and returns the JSON it requests."""

    def load_json(self, page_url: str, is_data_url: Callable[[str], bool]) -> Any: ...

    def close(self) -> None: ...
