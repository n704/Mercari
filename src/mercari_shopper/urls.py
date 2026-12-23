"""Builds the addresses of Mercari's public pages."""

import re
from urllib.parse import urlencode

from mercari_shopper.models import ListingKind, SearchQuery, SortOrder

BASE_URL = "https://jp.mercari.com"

_LISTING_PATHS = {
    ListingKind.INDIVIDUAL: "/item/",
    ListingKind.SHOPS: "/shops/product/",
}

_SORT_PARAMS = {
    SortOrder.RELEVANCE: {},  # Mercari's default
    SortOrder.NEWEST: {"sort": "created_time", "order": "desc"},
    SortOrder.PRICE_LOW_TO_HIGH: {"sort": "price", "order": "asc"},
    SortOrder.PRICE_HIGH_TO_LOW: {"sort": "price", "order": "desc"},
}

_LISTING_ID = re.compile(r"[A-Za-z0-9]+")


def search_url(query: SearchQuery) -> str:
    params: dict[str, str] = {"keyword": query.keyword, "status": "on_sale"}
    if query.price_min is not None:
        params["price_min"] = str(query.price_min)
    if query.price_max is not None:
        params["price_max"] = str(query.price_max)
    if query.conditions:
        params["item_condition_id"] = ",".join(str(int(c)) for c in query.conditions)
    params.update(_SORT_PARAMS[query.sort])
    return f"{BASE_URL}/search?{urlencode(params)}"


def listing_url(listing_id: str, kind: ListingKind) -> str:
    # IDs can come from a model, so make sure one can't point at another page.
    if not _LISTING_ID.fullmatch(listing_id):
        raise ValueError(f"Invalid listing ID: {listing_id!r}")
    return f"{BASE_URL}{_LISTING_PATHS[kind]}{listing_id}"
