"""AC1: filters end up in the search address the way Mercari expects."""

from urllib.parse import parse_qs, urlsplit

import pytest

from mercari_shopper.models import Condition, ListingKind, SearchQuery, SortOrder
from mercari_shopper.urls import listing_url, search_url


def params(query: SearchQuery) -> dict[str, list[str]]:
    return parse_qs(urlsplit(search_url(query)).query)


def test_every_filter_is_sent() -> None:
    query = SearchQuery(
        keyword="ワイヤレス イヤホン&",
        price_min=3000,
        price_max=8000,
        conditions=(Condition.NEW, Condition.GOOD),
        sort=SortOrder.PRICE_LOW_TO_HIGH,
    )
    assert params(query) == {
        "keyword": ["ワイヤレス イヤホン&"],
        "status": ["on_sale"],
        "price_min": ["3000"],
        "price_max": ["8000"],
        "item_condition_id": ["1,3"],
        "sort": ["price"],
        "order": ["asc"],
    }


def test_unset_filters_are_omitted() -> None:
    assert params(SearchQuery(keyword="カメラ")) == {"keyword": ["カメラ"], "status": ["on_sale"]}


def test_zero_price_is_a_real_filter() -> None:
    assert params(SearchQuery(keyword="カメラ", price_min=0))["price_min"] == ["0"]


@pytest.mark.parametrize("order", SortOrder)
def test_every_sort_order_is_supported(order: SortOrder) -> None:
    assert search_url(SearchQuery(keyword="カメラ", sort=order))


def test_listing_addresses() -> None:
    assert listing_url("m1", ListingKind.INDIVIDUAL) == "https://jp.mercari.com/item/m1"
    assert listing_url("Ab1", ListingKind.SHOPS) == "https://jp.mercari.com/shops/product/Ab1"


@pytest.mark.parametrize("bad_id", ["", "../mypage", "m1?x=1", "m1\n"])
def test_listing_id_cannot_redirect_elsewhere(bad_id: str) -> None:
    with pytest.raises(ValueError, match="Invalid listing ID"):
        listing_url(bad_id, ListingKind.INDIVIDUAL)
