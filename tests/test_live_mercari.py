"""The real site still behaves as expected (spec 001 AC12 to AC14, spec 002 AC15).

Run: pytest -m live

These check properties, never specific listings, because results change constantly.
"""

import json
from collections.abc import Iterator

import pytest

from mercari_shopper.models import Condition, ListingKind, SearchQuery
from mercari_shopper.scraper import MercariScraper
from mercari_shopper.tools import Toolbox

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


def test_tools_produce_a_recommendation(mercari: MercariScraper) -> None:
    budget = 8000
    toolbox = Toolbox.for_source(mercari)
    found = toolbox.run("search_mercari", {"keyword": "ワイヤレスイヤホン", "price_max": budget})
    item_id = json.loads(found.content)["listings"][0]["item_id"]
    assert not toolbox.run("get_item_details", {"item_id": item_id}).is_error

    result = toolbox.run(
        "present_recommendations",
        {
            "budget_max_yen": budget,
            "picks": [{"item_id": item_id, "reasons": ["test"], "drawbacks": []}],
            "shortfall_reason": "test",
        },
    )
    assert result.recommendations is not None, result.content
    listing = result.recommendations.picks[0].listing
    assert listing.id == item_id
    assert listing.price_yen <= budget
