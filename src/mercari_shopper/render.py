"""Shows progress and results in the terminal.

Sellers and the model write most of this text, so none of it is trusted: it is
never read as Rich markup, and control codes are removed (see `_clean`).
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from rich.console import Console
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from mercari_shopper.agent import AgentEvent, AgentReply, ToolFinished, ToolStarted
from mercari_shopper.models import Condition, ListingDetail, SellerRating
from mercari_shopper.providers.base import TokenUsage
from mercari_shopper.tools.base import Recommendation, RecommendationSet


@dataclass(frozen=True)
class Labels:
    """The app's own words in one language. The model writes the rest."""

    title: str
    condition: str
    shipping: str
    shipping_included: str
    shipping_extra: str
    ships_within: str  # takes a number of days, such as 1~2
    seller: str
    reviews: str
    unknown: str
    why: str
    drawbacks: str
    searching: str
    found: str
    opened: str
    retrying: str
    thinking: str
    conditions: dict[Condition, str]


ENGLISH = Labels(
    title="Top picks",
    condition="Condition",
    shipping="Shipping",
    shipping_included="included",
    shipping_extra="paid by the buyer",
    ships_within="ships in {} days",
    seller="Seller",
    reviews="{} reviews",
    unknown="unknown",
    why="Why it fits",
    drawbacks="Keep in mind",
    searching="Searching: {}",
    found="{} results",
    opened="Checked: {}",
    retrying="Trying again",
    thinking="Working...",
    conditions={
        Condition.NEW: "new, unused",
        Condition.LIKE_NEW: "almost unused",
        Condition.GOOD: "no noticeable scratches or stains",
        Condition.FAIR: "some scratches or stains",
        Condition.WORN: "scratches and stains",
        Condition.POOR: "poor overall",
    },
)

JAPANESE = Labels(
    title="おすすめ",
    condition="状態",
    shipping="送料",
    shipping_included="込み",
    shipping_extra="着払い",
    ships_within="{}日で発送",
    seller="出品者",
    reviews="評価{}件",
    unknown="不明",
    why="おすすめの理由",
    drawbacks="注意点",
    searching="検索中: {}",
    found="{}件",
    opened="確認済み: {}",
    retrying="再試行中",
    thinking="処理中...",
    # Mercari's own wording.
    conditions={
        Condition.NEW: "新品、未使用",
        Condition.LIKE_NEW: "未使用に近い",
        Condition.GOOD: "目立った傷や汚れなし",
        Condition.FAIR: "やや傷や汚れあり",
        Condition.WORN: "傷や汚れあり",
        Condition.POOR: "全体的に状態が悪い",
    },
)


def labels_for(request: str) -> Labels:
    """Japanese labels if the request contains any Japanese writing."""
    # Hiragana, katakana, and kanji.
    is_japanese = any("\u3040" <= c <= "\u30ff" or "\u4e00" <= c <= "\u9fff" for c in request)
    return JAPANESE if is_japanese else ENGLISH


class Terminal:
    """Results go to `out`, and everything else to `err`, so results can be saved to a file."""

    def __init__(self, out: Console | None = None, err: Console | None = None) -> None:
        self._out = out or Console(highlight=False)
        self._err = err or Console(stderr=True, highlight=False)
        self._labels = ENGLISH

    def use_language_of(self, request: str) -> None:
        self._labels = labels_for(request)

    def working(self) -> Any:
        """A spinner to show while the agent runs. Hidden when not in a terminal."""
        return self._err.status(self._labels.thinking)

    def show_event(self, event: AgentEvent) -> None:
        """One line per step, because a run takes a minute or more."""
        line = _describe_event(event, self._labels)
        if line:
            self._err.print(Text(f"  {line}", "dim"))

    def show_reply(self, reply: AgentReply) -> None:
        if reply.recommendations is not None:
            self._show_recommendations(reply.recommendations)
        else:
            self._out.print()
            self._out.print(Text(_clean(reply.message or "", keep_lines=True)))

    def show_usage(self, usage: TokenUsage) -> None:
        self._err.print(
            Text(
                f"Tokens: {usage.input:,} input, {usage.cache_read:,} read from cache, "
                f"{usage.cache_write:,} written to cache, {usage.output:,} output",
                "dim",
            )
        )

    def show_note(self, message: str) -> None:
        """Only for the app's own words, which are not cleaned."""
        self._err.print(Text(message, "dim"))

    def show_error(self, message: str) -> None:
        self._err.print(Text(_clean(message), "red"))

    def _show_recommendations(self, result: RecommendationSet) -> None:
        self._out.print()
        self._out.print(Text(self._labels.title, "bold"))
        for number, pick in enumerate(result.picks, start=1):
            self._show_pick(number, pick)
        if result.shortfall_reason:
            self._out.print()
            self._out.print(Text(_clean(result.shortfall_reason)))

    def _show_pick(self, number: int, pick: Recommendation) -> None:
        listing, labels = pick.listing, self._labels
        condition = labels.conditions[listing.condition] if listing.condition else labels.unknown
        self._out.print()
        self._out.print(Text(f"{number}. {_clean(listing.name)}", "bold"))
        self._line(Text(f"¥{listing.price_yen:,}", "bold green"))
        self._line(Text(f"{labels.condition}: {condition}"))
        self._line(Text(f"{labels.shipping}: {_shipping(listing, labels)}"))
        self._line(Text(f"{labels.seller}: {_rating(listing.seller_rating, labels)}"))
        self._points(labels.why, "+", pick.reasons)
        self._points(labels.drawbacks, "-", pick.drawbacks)
        # Never wrapped, so that it can always be clicked or copied.
        self._out.print(Text(f"   {_clean(listing.url)}", "cyan"), soft_wrap=True)

    def _points(self, heading: str, bullet: str, points: tuple[str, ...]) -> None:
        if points:
            self._line(Text(f"{heading}:"))
        for point in points:
            # A grid keeps wrapped lines aligned with the text, not the bullet.
            grid = Table.grid(padding=(0, 1))
            grid.add_column()
            # Japanese has no spaces to wrap at, and by default Rich would cut it short.
            grid.add_column(overflow="fold")
            grid.add_row(bullet, Text(_clean(point)))
            self._line(grid, indent=5)

    def _line(self, content: Text | Table, indent: int = 3) -> None:
        self._out.print(Padding(content, (0, 0, 0, indent), expand=False))


def _describe_event(event: AgentEvent, labels: Labels) -> str | None:
    if isinstance(event, ToolStarted) and event.name == "search_mercari":
        keyword = event.tool_input.get("keyword") if isinstance(event.tool_input, dict) else None
        return labels.searching.format(_clean(str(keyword))) if keyword else None
    if not isinstance(event, ToolFinished):
        return None
    if event.result.is_error:
        return labels.retrying
    if event.name == "search_mercari":
        return "  " + labels.found.format(len(json.loads(event.result.content)["listings"]))
    if event.name == "get_item_details":
        item = json.loads(event.result.content)
        return labels.opened.format(f"{_clean(item['name'])} (¥{item['price_yen']:,})")
    return None


def _shipping(listing: ListingDetail, labels: Labels) -> str:
    if listing.shipping_included is None:
        cost = labels.unknown
    else:
        cost = labels.shipping_included if listing.shipping_included else labels.shipping_extra
    # Mercari gives this in Japanese only, such as "1~2日で発送".
    # Shops listings use a wave dash instead of the tilde.
    days = re.match(r"([\d~\u301c\uff5e]+)日", listing.ships_within or "")
    return f"{cost}, {labels.ships_within.format(days[1])}" if days else cost


def _rating(rating: SellerRating | None, labels: Labels) -> str:
    if rating is None:
        return labels.unknown
    reviews = labels.reviews.format(f"{rating.review_count:,}")
    return reviews if rating.stars is None else f"★ {rating.stars:.1f} ({reviews})"


# Characters that reverse the writing direction, which can disguise a link or price.
_DIRECTION_CODES = frozenset(
    "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)


def _clean(text: str, keep_lines: bool = False) -> str:
    """Remove codes that a terminal would obey, such as colours, hidden text, and links."""
    kept = []
    for char in text:
        if char == "\n" and keep_lines:
            kept.append(char)
        elif char in "\n\r\t":
            kept.append(" ")
        elif unicodedata.category(char) != "Cc" and char not in _DIRECTION_CODES:
            kept.append(char)
    return "".join(kept)
