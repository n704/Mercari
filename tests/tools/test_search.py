"""AC2 to AC4: the search tool."""

import json
from typing import Any

from conftest import FakeListingSource, make_listing
from mercari_shopper.models import Condition, SearchQuery, SortOrder
from mercari_shopper.tools import Toolbox


def search(source: FakeListingSource, **tool_input: Any) -> dict[str, Any]:
    result = Toolbox.for_source(source).run("search_mercari", {"keyword": "x", **tool_input})
    assert not result.is_error, result.content
    data: dict[str, Any] = json.loads(result.content)
    return data


def test_input_becomes_the_matching_query() -> None:
    source = FakeListingSource()
    search(
        source,
        keyword="カメラ",
        price_min=1000,
        price_max=9000,
        conditions=["new", "like_new"],
        sort="price_low_to_high",
    )
    assert source.queries == [
        SearchQuery(
            keyword="カメラ",
            price_min=1000,
            price_max=9000,
            conditions=(Condition.NEW, Condition.LIKE_NEW),
            sort=SortOrder.PRICE_LOW_TO_HIGH,
        )
    ]


def test_shows_first_20_in_mercari_order() -> None:
    data = search(FakeListingSource(*(make_listing(f"m{n}") for n in range(25))))
    assert [item["item_id"] for item in data["listings"]] == [f"m{n}" for n in range(20)]
    assert data["matches_on_first_page"] == 25
    assert data["left_out"]["beyond_result_limit"] == 5


def test_listing_fields() -> None:
    data = search(FakeListingSource(make_listing(condition=Condition.LIKE_NEW)))
    assert data["listings"] == [
        {
            "item_id": "m1",
            "name": "テスト商品 m1",
            "price_yen": 5000,
            "condition": "like_new",
            "brand": None,
            "shipping_included": None,
            "seller_type": "individual",
        }
    ]


def test_auctions_and_out_of_range_prices_are_left_out_and_counted() -> None:
    source = FakeListingSource(
        make_listing("auction", is_auction=True),
        make_listing("cheap", price_yen=999),
        make_listing("lowest", price_yen=1000),
        make_listing("highest", price_yen=9000),
        make_listing("dear", price_yen=9001),
    )
    data = search(source, price_min=1000, price_max=9000)
    assert [item["item_id"] for item in data["listings"]] == ["lowest", "highest"]
    assert data["left_out"] == {
        "auctions": 1,
        "outside_price_range": 2,
        "beyond_result_limit": 0,
    }


def test_no_matches_is_a_success_with_advice() -> None:
    data = search(FakeListingSource())
    assert data["listings"] == []
    assert "Broaden" in data["advice"]
