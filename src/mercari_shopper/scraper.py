"""The Mercari data source: what to load, and how to read it.

`MercariScraper` is a small facade. Opening pages, waiting, and retrying belong
to the `PageLoader` it is given; field names belong to `parsing`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Any

from mercari_shopper.browser import PlaywrightPageLoader
from mercari_shopper.interfaces import PageLoader
from mercari_shopper.loading import RetryingPageLoader, ThrottledPageLoader
from mercari_shopper.models import ListingDetail, ListingKind, ListingSummary, SearchQuery
from mercari_shopper.parsing import (
    parse_individual_listing,
    parse_search_results,
    parse_shops_listing,
)
from mercari_shopper.urls import listing_url, search_url


@dataclass(frozen=True)
class _ListingFormat:
    """How to find and read the data on one kind of listing page."""

    data_path: str
    parse: Callable[[Any], ListingDetail]


# The Strategy pattern as a table: a new listing kind is a new entry here (and
# an address in `urls`), with no change to `MercariScraper`.
_LISTING_FORMATS = {
    ListingKind.INDIVIDUAL: _ListingFormat("/items/get?", parse_individual_listing),
    ListingKind.SHOPS: _ListingFormat("/marketplaces/shops/products/", parse_shops_listing),
}


class MercariScraper:
    """A `ListingSource` that reads the live Mercari Japan site."""

    def __init__(self, loader: PageLoader | None = None) -> None:
        self._loader = loader if loader is not None else default_loader()

    def search(self, query: SearchQuery) -> list[ListingSummary]:
        """Return the first page of matches (up to 120)."""
        data = self._loader.load_json(search_url(query), lambda url: "/v2/entities:search" in url)
        return parse_search_results(data)

    def get_listing(self, listing_id: str, kind: ListingKind) -> ListingDetail:
        """Open one listing's page and return its full details."""
        listing_format = _LISTING_FORMATS[kind]

        def is_data_url(url: str) -> bool:
            # The page also requests related listings, so match on the ID too.
            return listing_format.data_path in url and listing_id in url

        data = self._loader.load_json(listing_url(listing_id, kind), is_data_url)
        return listing_format.parse(data)

    def close(self) -> None:
        self._loader.close()

    def __enter__(self) -> "MercariScraper":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def default_loader() -> PageLoader:
    """A real browser that waits between loads. Retries wait too."""
    return RetryingPageLoader(ThrottledPageLoader(PlaywrightPageLoader()))
