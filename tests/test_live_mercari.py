"""AC12 to AC14: the real site still behaves as expected. Run: pytest -m live

These check properties, never specific listings, because results change constantly.
"""

from collections.abc import Iterator

import pytest

from mercari_shopper.models import Condition, ListingKind, SearchQuery
from mercari_shopper.scraper import MercariScraper

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def mercari() -> Iterator[MercariScraper]:
    with MercariScraper() as scraper:
        yield scraper


def test_filters_are_respected_and_listing_opens(mercari: MercariScraper) -> None:
    conditions = (Condition.NEW, Condition.LIKE_NEW)
    results = mercari.search(
        SearchQuery(
            keyword="ワイヤレスイヤホン", price_min=3000, price_max=8000, conditions=conditions
        )
    )
    assert results
    assert all(3000 <= r.price_yen <= 8000 for r in results)
    assert all(r.condition in conditions for r in results)

    summary = next(r for r in results if r.kind is ListingKind.INDIVIDUAL)
    detail = mercari.get_listing(summary.id, summary.kind)
    assert detail.id == summary.id
    assert detail.description
    assert detail.seller_rating is not None


def test_shops_listing_opens(mercari: MercariScraper) -> None:
    results = mercari.search(SearchQuery(keyword="コーヒー豆"))
    summary = next(r for r in results if r.kind is ListingKind.SHOPS)
    detail = mercari.get_listing(summary.id, summary.kind)
    assert detail.id == summary.id
    assert detail.description
