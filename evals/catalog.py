"""A stand-in for Mercari with a fixed set of listings."""

import unicodedata
from dataclasses import dataclass

from mercari_shopper.errors import ListingNotFoundError
from mercari_shopper.models import (
    Condition,
    ListingDetail,
    ListingKind,
    ListingSummary,
    SearchQuery,
    SellerRating,
    SortOrder,
)


@dataclass(frozen=True)
class Item:
    listing: ListingDetail
    # Extra words the listing is found by, such as the other spelling of a brand.
    search_words: str = ""


def item(
    item_id: str,
    name: str,
    price: int,
    condition: Condition,
    description: str,
    search_words: str = "",
    shipping_included: bool = True,
) -> Item:
    listing = ListingDetail(
        id=item_id,
        kind=ListingKind.INDIVIDUAL,
        name=name,
        price_yen=price,
        url=f"https://jp.mercari.com/item/{item_id}",
        condition=condition,
        shipping_included=shipping_included,
        description=description,
        is_available=True,
        seller_rating=SellerRating(stars=4.9, review_count=120, good_count=118, bad_count=2),
    )
    return Item(listing, search_words)


class Catalog:
    """A `ListingSource`. Like the real site, every search word has to match."""

    def __init__(self, items: tuple[Item, ...]) -> None:
        self._items = items

    def search(self, query: SearchQuery) -> list[ListingSummary]:
        words = _normalise(query.keyword).split()
        found: list[ListingSummary] = [
            entry.listing
            for entry in self._items
            if all(
                word in _normalise(f"{entry.listing.name} {entry.search_words}") for word in words
            )
            and _passes_filters(entry.listing, query)
        ]
        if query.sort in (SortOrder.PRICE_LOW_TO_HIGH, SortOrder.PRICE_HIGH_TO_LOW):
            descending = query.sort is SortOrder.PRICE_HIGH_TO_LOW
            found.sort(key=lambda listing: listing.price_yen, reverse=descending)
        return found

    def get_listing(self, listing_id: str, kind: ListingKind) -> ListingDetail:
        for entry in self._items:
            if entry.listing.id == listing_id:
                return entry.listing
        raise ListingNotFoundError(listing_id)


def _normalise(text: str) -> str:
    # NFKC makes full-width and half-width characters equal.
    return unicodedata.normalize("NFKC", text).casefold()


def _passes_filters(listing: ListingDetail, query: SearchQuery) -> bool:
    return (
        (query.price_min is None or listing.price_yen >= query.price_min)
        and (query.price_max is None or listing.price_yen <= query.price_max)
        and (not query.conditions or listing.condition in query.conditions)
    )
