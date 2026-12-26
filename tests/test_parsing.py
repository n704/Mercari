"""AC3 to AC8: Mercari's JSON becomes our models, or a clear error."""

import logging
from collections.abc import Callable
from typing import Any

import pytest

from mercari_shopper.errors import FormatChangedError
from mercari_shopper.models import Condition, ListingKind, SellerRating
from mercari_shopper.parsing import (
    parse_individual_listing,
    parse_search_results,
    parse_shops_listing,
)

Load = Callable[[str], Any]


def test_search_with_both_listing_kinds(load_fixture: Load) -> None:
    individual, shops, auction = parse_search_results(load_fixture("search_mixed"))

    assert individual.kind is ListingKind.INDIVIDUAL
    assert individual.price_yen == 1899
    assert individual.condition is Condition.NEW
    assert individual.brand == "Starbucks"
    assert individual.shipping_included is True
    assert individual.url == "https://jp.mercari.com/item/m00000000001"
    assert not individual.is_auction

    assert shops.kind is ListingKind.SHOPS
    assert shops.price_yen == 1499
    assert shops.brand is None
    assert shops.shipping_included is None  # search results don't say
    assert shops.url == "https://jp.mercari.com/shops/product/FakeShopsProduct000002"

    assert auction.is_auction


def test_search_with_no_matches() -> None:
    assert parse_search_results({"items": []}) == []


@pytest.mark.parametrize("damage", [{"price": "abc"}, {"itemType": "NEW_TYPE"}, {"id": "../x"}])
def test_one_bad_result_is_skipped(
    load_fixture: Load, caplog: pytest.LogCaptureFixture, damage: dict[str, str]
) -> None:
    data = load_fixture("search_mixed")
    data["items"][0].update(damage)
    with caplog.at_level(logging.WARNING):
        assert len(parse_search_results(data)) == 2
    assert "Skipped" in caplog.text


@pytest.mark.parametrize("data", [{}, None, [], {"items": None}, {"items": [{}, None]}])
def test_unrecognisable_search_response(data: Any) -> None:
    with pytest.raises(FormatChangedError):
        parse_search_results(data)


def test_individual_listing(load_fixture: Load) -> None:
    listing = parse_individual_listing(load_fixture("individual_auction"))
    assert listing.kind is ListingKind.INDIVIDUAL
    assert listing.price_yen == 4300
    assert listing.condition is Condition.GOOD
    assert listing.description
    assert listing.shipping_included is True
    assert listing.ships_from == "愛知県"
    assert listing.like_count == 70
    assert listing.is_auction
    assert listing.is_available
    assert listing.seller_rating == SellerRating(
        stars=4.5, review_count=51, good_count=46, bad_count=1
    )


def test_shops_listing(load_fixture: Load) -> None:
    listing = parse_shops_listing(load_fixture("shops_on_sale"))
    assert listing.kind is ListingKind.SHOPS
    assert listing.price_yen == 1499
    assert listing.condition is Condition.NEW
    assert listing.description
    # Shops numbers payers differently from individual listings; this guards the mix-up.
    assert listing.shipping_included is True
    assert listing.is_available
    assert not listing.is_auction
    assert listing.seller_rating is not None
    assert listing.seller_rating.stars == 5


def test_no_reviews_means_no_stars(load_fixture: Load) -> None:
    data = load_fixture("individual_auction")
    data["data"]["seller"].update(star_rating_score=0, num_ratings=0)
    rating = parse_individual_listing(data).seller_rating
    assert rating is not None
    assert (rating.stars, rating.review_count) == (None, 0)


def test_buyer_pays_shipping(load_fixture: Load) -> None:
    data = load_fixture("individual_on_sale")
    data["data"]["shipping_payer"]["code"] = "buyer"
    assert parse_individual_listing(data).shipping_included is False


def test_sold_listings_are_unavailable(load_fixture: Load) -> None:
    assert not parse_individual_listing(load_fixture("individual_sold")).is_available
    assert not parse_shops_listing(load_fixture("shops_sold")).is_available


@pytest.mark.parametrize("status", ["trading", "stop", "something_new"])
def test_only_on_sale_counts_as_available(load_fixture: Load, status: str) -> None:
    data = load_fixture("individual_on_sale")
    data["data"]["status"] = status
    assert not parse_individual_listing(data).is_available


def test_shops_product_is_available_if_any_variant_is(load_fixture: Load) -> None:
    data = load_fixture("shops_sold")
    data["productDetail"]["variants"].append({"quantity": "1", "soldOut": False})
    assert parse_shops_listing(data).is_available


def test_individual_listing_without_optional_fields() -> None:
    required = {"id": "m1", "name": "n", "price": 1, "description": "", "status": "on_sale"}
    listing = parse_individual_listing({"data": required})
    assert listing.seller_rating is None
    assert listing.condition is None
    assert listing.brand is None
    assert listing.shipping_included is None


def test_shops_listing_without_optional_fields() -> None:
    detail = {"description": "", "variants": [{"soldOut": False}]}
    listing = parse_shops_listing(
        {"name": "A1", "displayName": "n", "price": "1", "productDetail": detail}
    )
    assert listing.seller_rating is None
    assert listing.condition is None


@pytest.mark.parametrize("parse", [parse_individual_listing, parse_shops_listing])
@pytest.mark.parametrize("data", [None, {}, [], {"data": {}}, {"productDetail": {}}])
def test_unrecognisable_listing(parse: Callable[[Any], Any], data: Any) -> None:
    with pytest.raises(FormatChangedError):
        parse(data)
