"""Turns Mercari's JSON into our models.

This is the only module that knows Mercari's field names, so a change on their
side is fixed here. Required fields are read directly and fail loudly; optional
ones go through `_get` and become None when absent.
"""

import logging
from typing import Any

from mercari_shopper.errors import FormatChangedError
from mercari_shopper.models import (
    Condition,
    ListingDetail,
    ListingKind,
    ListingSummary,
    SellerRating,
)
from mercari_shopper.urls import listing_url

logger = logging.getLogger(__name__)

# What reading an unexpected shape can raise. Pydantic's ValidationError is a ValueError.
_SHAPE_ERRORS = (KeyError, TypeError, ValueError, AttributeError)

_KINDS = {
    "ITEM_TYPE_MERCARI": ListingKind.INDIVIDUAL,
    "ITEM_TYPE_BEYOND": ListingKind.SHOPS,
}

# Search results only. Item pages number these differently per listing kind,
# so there we read the text code instead. Shops results send "0", i.e. unknown.
_SEARCH_SHIPPING_INCLUDED = {"1": False, "2": True}

_CONDITIONS_BY_LABEL = {condition.label: condition for condition in Condition}


def parse_search_results(data: Any) -> list[ListingSummary]:
    """Parse a search response, skipping individual listings that make no sense."""
    try:
        items = list(data["items"])
    except _SHAPE_ERRORS as error:
        raise FormatChangedError("Search response has no list of items") from error

    listings = []
    for item in items:
        try:
            listings.append(_parse_summary(item))
        except _SHAPE_ERRORS as error:
            logger.warning("Skipped an unreadable search result: %r", error)
    # One bad listing is noise; all of them bad means the format changed.
    if items and not listings:
        raise FormatChangedError("None of the search results could be read")
    return listings


def parse_individual_listing(data: Any) -> ListingDetail:
    """Parse the data behind an individual seller's `/item/` page."""
    try:
        item = data["data"]
        return ListingDetail(
            id=item["id"],
            kind=ListingKind.INDIVIDUAL,
            name=item["name"],
            price_yen=int(item["price"]),
            url=listing_url(item["id"], ListingKind.INDIVIDUAL),
            condition=_condition(_get(item, "item_condition", "id")),
            brand=_get(item, "item_brand", "name"),
            shipping_included=_shipping_included(_get(item, "shipping_payer", "code")),
            is_auction=bool(item.get("auction_info")),
            description=item["description"],
            is_available=item["status"] == "on_sale",
            ships_within=_get(item, "shipping_duration", "name"),
            ships_from=_get(item, "shipping_from_area", "name"),
            like_count=item.get("num_likes"),
            seller_rating=_rating(
                stars=_get(item, "seller", "star_rating_score"),
                review_count=_get(item, "seller", "num_ratings"),
                good_count=_get(item, "seller", "ratings", "good"),
                bad_count=_get(item, "seller", "ratings", "bad"),
            ),
        )
    except _SHAPE_ERRORS as error:
        raise FormatChangedError(f"Could not read the listing: {error!r}") from error


def parse_shops_listing(data: Any) -> ListingDetail:
    """Parse the data behind a Mercari Shops `/shops/product/` page."""
    try:
        detail = data["productDetail"]
        variants = detail["variants"]
        return ListingDetail(
            id=data["name"],  # Shops calls the ID "name" and the name "displayName"
            kind=ListingKind.SHOPS,
            name=data["displayName"],
            price_yen=int(data["price"]),
            url=listing_url(data["name"], ListingKind.SHOPS),
            condition=_CONDITIONS_BY_LABEL.get(_get(detail, "condition", "displayName") or ""),
            brand=_get(detail, "brand", "displayName"),
            shipping_included=_shipping_included(_get(detail, "shippingPayer", "code")),
            is_auction=bool(detail.get("auction")),
            description=detail["description"],
            # A product may come in several variants; one in stock is enough.
            is_available=any(not variant["soldOut"] for variant in variants),
            ships_within=_get(detail, "shippingDuration", "displayName"),
            ships_from=_get(detail, "shippingFromArea", "displayName"),
            like_count=_get(detail, "productStats", "likesCount"),
            seller_rating=_rating(
                stars=_get(detail, "shop", "shopStats", "score"),
                review_count=_get(detail, "shop", "shopStats", "reviewCount"),
            ),
        )
    except _SHAPE_ERRORS as error:
        raise FormatChangedError(f"Could not read the Shops listing: {error!r}") from error


def _parse_summary(item: Any) -> ListingSummary:
    kind = _KINDS[item["itemType"]]
    return ListingSummary(
        id=item["id"],
        kind=kind,
        name=item["name"],
        price_yen=int(item["price"]),
        url=listing_url(item["id"], kind),
        condition=_condition(item.get("itemConditionId")),
        brand=_get(item, "itemBrand", "name"),
        shipping_included=_SEARCH_SHIPPING_INCLUDED.get(item.get("shippingPayerId", "")),
        is_auction=bool(item.get("auction")),
    )


def _get(data: Any, *path: str) -> Any:
    """Follow nested keys, returning None as soon as one is missing or null."""
    for key in path:
        if data is None:
            return None
        data = data.get(key)
    return data


def _condition(condition_id: Any) -> Condition | None:
    try:
        return Condition(int(condition_id))
    except (TypeError, ValueError):
        return None  # absent, or a level Mercari added since


def _shipping_included(payer_code: str | None) -> bool | None:
    return None if payer_code is None else payer_code.lower() == "seller"


def _rating(
    *,
    stars: Any,
    review_count: Any,
    good_count: Any = None,
    bad_count: Any = None,
) -> SellerRating | None:
    if review_count is None:
        return None
    rating = SellerRating(
        stars=stars, review_count=review_count, good_count=good_count, bad_count=bad_count
    )
    # A score without reviews is not a bad score, so don't let it look like one.
    return rating if rating.review_count else rating.model_copy(update={"stars": None})
