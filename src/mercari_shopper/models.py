"""Typed, immutable data passed between the Mercari layer and the agent.

Nothing here knows about Mercari's JSON or the browser.
"""

from enum import Enum, IntEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class ListingKind(str, Enum):
    """Who is selling. Each kind has its own page address and data format."""

    INDIVIDUAL = "individual"
    SHOPS = "shops"  # Mercari Shops: business sellers


class Condition(IntEnum):
    """Mercari's condition scale. Values are Mercari's own IDs; lower is better."""

    NEW = 1
    LIKE_NEW = 2
    GOOD = 3
    FAIR = 4
    WORN = 5
    POOR = 6

    @property
    def label(self) -> str:
        """The wording shown on Mercari."""
        return _CONDITION_LABELS[self]


_CONDITION_LABELS = {
    Condition.NEW: "新品、未使用",
    Condition.LIKE_NEW: "未使用に近い",
    Condition.GOOD: "目立った傷や汚れなし",
    Condition.FAIR: "やや傷や汚れあり",
    Condition.WORN: "傷や汚れあり",
    Condition.POOR: "全体的に状態が悪い",
}


class SortOrder(str, Enum):
    RELEVANCE = "relevance"
    NEWEST = "newest"
    PRICE_LOW_TO_HIGH = "price_low_to_high"
    PRICE_HIGH_TO_LOW = "price_high_to_low"


Yen = Annotated[int, Field(ge=0)]


class _Model(BaseModel):
    # extra="forbid" turns a misspelled filter into an error instead of ignoring it.
    model_config = ConfigDict(frozen=True, extra="forbid")


class SearchQuery(_Model):
    """What to search for. Only items currently on sale are ever returned."""

    keyword: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    price_min: Yen | None = None
    price_max: Yen | None = None
    conditions: tuple[Condition, ...] = ()  # empty means any condition
    sort: SortOrder = SortOrder.RELEVANCE

    @model_validator(mode="after")
    def _price_range_is_ordered(self) -> "SearchQuery":
        if (
            self.price_min is not None
            and self.price_max is not None
            and self.price_min > self.price_max
        ):
            raise ValueError("price_min must not be greater than price_max")
        return self


class SellerRating(_Model):
    stars: Annotated[float, Field(ge=0, le=5)] | None = None
    review_count: Annotated[int, Field(ge=0)]
    # Mercari publishes this breakdown for individual sellers only.
    good_count: int | None = None
    bad_count: int | None = None


class ListingSummary(_Model):
    """One search result."""

    id: str
    kind: ListingKind
    name: str
    price_yen: Yen
    url: str
    condition: Condition | None = None
    brand: str | None = None
    # None means unknown: search results don't say for Shops listings.
    shipping_included: bool | None = None
    # For auctions, price_yen is the current bid, not a purchase price.
    is_auction: bool = False


class ListingDetail(ListingSummary):
    """Everything known about one listing after opening its page."""

    description: str
    is_available: bool
    ships_within: str | None = None
    ships_from: str | None = None
    like_count: int | None = None
    seller_rating: SellerRating | None = None
