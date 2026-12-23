"""The scraper opens the right page, picks the right response, and parses it."""

from collections.abc import Callable
from typing import Any

import pytest

from conftest import FakePageLoader
from mercari_shopper.interfaces import ListingSource
from mercari_shopper.models import ListingKind, SearchQuery
from mercari_shopper.scraper import MercariScraper

Load = Callable[[str], Any]
API = "https://api.mercari.jp"


def test_search(load_fixture: Load) -> None:
    loader = FakePageLoader(load_fixture("search_mixed"))
    source: ListingSource = MercariScraper(loader)  # also type-checks the interface

    assert len(source.search(SearchQuery(keyword="coffee", price_max=5000))) == 3

    page_url, is_data_url = loader.loaded[0]
    assert "keyword=coffee" in page_url
    assert is_data_url(f"{API}/v2/entities:search")
    assert not is_data_url(f"{API}/v2/facets:suggest")


@pytest.mark.parametrize(
    ("kind", "fixture", "listing_id", "page_path", "data_path", "other_path"),
    [
        (
            ListingKind.INDIVIDUAL,
            "individual_on_sale",
            "m00000000001",
            "/item/m00000000001",
            "/items/get?id=m00000000001",
            "/items/get_items?seller_id=1",
        ),
        (
            ListingKind.SHOPS,
            "shops_on_sale",
            "FakeShopsProduct000001",
            "/shops/product/FakeShopsProduct000001",
            "/v1/marketplaces/shops/products/FakeShopsProduct000001?view=FULL",
            "/v1/marketplaces/shops/products/SomeOtherProduct",
        ),
    ],
)
def test_get_listing(
    load_fixture: Load,
    kind: ListingKind,
    fixture: str,
    listing_id: str,
    page_path: str,
    data_path: str,
    other_path: str,
) -> None:
    loader = FakePageLoader(load_fixture(fixture))
    listing = MercariScraper(loader).get_listing(listing_id, kind)

    assert (listing.id, listing.kind) == (listing_id, kind)
    page_url, is_data_url = loader.loaded[0]
    assert page_url.endswith(page_path)
    assert is_data_url(API + data_path)
    assert not is_data_url(API + other_path)


def test_leaving_the_context_closes_the_loader() -> None:
    loader = FakePageLoader()
    with MercariScraper(loader):
        pass
    assert loader.closed
