"""How listings look to the model: only useful fields, with names instead of codes."""

from typing import Any, Literal

from mercari_shopper.models import Condition, ListingDetail, ListingSummary

# Long descriptions cost tokens and mostly repeat shop boilerplate near the end.
DESCRIPTION_LIMIT = 1000

# Names, not Mercari's 1 to 6, because a model could easily read 6 as the best.
ConditionName = Literal["new", "like_new", "good", "fair", "worn", "poor"]


def to_condition(name: ConditionName) -> Condition:
    return Condition[name.upper()]


def summary_view(listing: ListingSummary) -> dict[str, Any]:
    return {
        "item_id": listing.id,
        "name": listing.name,
        "price_yen": listing.price_yen,
        "condition": listing.condition.name.lower() if listing.condition else None,
        "brand": listing.brand,
        "shipping_included": listing.shipping_included,
        "seller_type": listing.kind.value,
    }


def detail_view(listing: ListingDetail) -> dict[str, Any]:
    rating = listing.seller_rating
    return {
        **summary_view(listing),
        "is_available": listing.is_available,
        "is_auction": listing.is_auction,
        "ships_within": listing.ships_within,
        "ships_from": listing.ships_from,
        "like_count": listing.like_count,
        "seller_rating": rating.model_dump() if rating else None,
        "description": listing.description[:DESCRIPTION_LIMIT],
        "description_was_cut": len(listing.description) > DESCRIPTION_LIMIT,
    }
