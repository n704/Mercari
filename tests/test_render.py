"""Spec 004 AC11 to AC14: what the user sees."""

import io
from typing import Any

import pytest
from rich.console import Console
from rich.text import Text

from conftest import make_listing
from mercari_shopper.agent import AgentReply, ToolFinished, ToolStarted
from mercari_shopper.models import Condition, SellerRating
from mercari_shopper.render import ENGLISH, JAPANESE, Terminal, labels_for
from mercari_shopper.tools import ToolResult
from mercari_shopper.tools.base import Recommendation, RecommendationSet


class Screen:
    """A terminal whose output can be read back. Colours are on, as for a real user."""

    def __init__(self, width: int = 100) -> None:
        self.out, self.err = io.StringIO(), io.StringIO()
        self.terminal = Terminal(
            Console(file=self.out, width=width, highlight=False, force_terminal=True),
            Console(file=self.err, width=width, highlight=False, force_terminal=True),
        )

    def text(self) -> str:
        """The output without the colours that the app itself adds."""
        return Text.from_ansi(self.out.getvalue() + self.err.getvalue()).plain


def picks(shortfall: str | None = None, **changes: Any) -> AgentReply:
    pick = Recommendation(make_listing("m1", **changes), ("Fits well",), ("Small scratch",))
    return AgentReply(RecommendationSet((pick,), None, shortfall))


def shown(reply: AgentReply, request: str = "a camera", width: int = 100) -> str:
    screen = Screen(width)
    screen.terminal.use_language_of(request)
    screen.terminal.show_reply(reply)
    return screen.text()


def test_pick_shows_every_detail() -> None:
    text = shown(
        picks(
            name="カメラ",
            price_yen=12345,
            shipping_included=True,
            ships_within="1~2日で発送",
            seller_rating=SellerRating(stars=4.9, review_count=1200),
        )
    )
    for part in (
        "1. カメラ",
        "¥12,345",
        "no noticeable scratches",
        "included, ships in 1~2 days",
        "★ 4.9 (1,200 reviews)",
        "+ Fits well",
        "- Small scratch",
        "https://jp.mercari.com/item/m1",
    ):
        assert part in text


@pytest.mark.parametrize("dash", ["~", "\u301c", "\uff5e"])
def test_shipping_time_with_any_kind_of_dash(dash: str) -> None:
    assert f"ships in 4{dash}7 days" in shown(picks(ships_within=f"4{dash}7日で発送"))


def test_missing_values_are_unknown() -> None:
    text = shown(picks(condition=None, shipping_included=None, seller_rating=None))
    assert text.count("unknown") == 3
    no_stars = shown(picks(seller_rating=SellerRating(review_count=0)))
    assert "Seller: 0 reviews" in no_stars


def test_shortfall_reason_is_shown() -> None:
    assert "Only one was complete." in shown(picks(shortfall="Only one was complete."))


def test_labels_follow_the_request() -> None:
    assert labels_for("カメラ under 5000") is JAPANESE
    assert labels_for("a camera") is ENGLISH
    text = shown(picks(shipping_included=False), request="カメラが欲しい")
    assert "目立った傷や汚れなし" in text
    assert "着払い" in text
    assert "Condition" not in text


def test_every_condition_has_a_label() -> None:
    for labels in (ENGLISH, JAPANESE):
        assert set(labels.conditions) == set(Condition)


def test_link_is_never_broken_across_lines() -> None:
    url = "https://jp.mercari.com/shops/product/abcdefghijklmnopqrstuvwxyz"
    assert url in shown(picks(url=url), width=30)


def test_wrapped_reasons_stay_aligned() -> None:
    pick = Recommendation(make_listing("m1"), ("word " * 12,), ())
    text = shown(AgentReply(RecommendationSet((pick,), None, None)), width=40)
    lines = [line for line in text.splitlines() if "word" in line]
    assert len(lines) > 1
    assert {line.index("word") for line in lines} == {7}


def test_long_japanese_text_is_never_shortened() -> None:
    reason = "周辺機器が充実しているのですぐに遊べます" * 5  # no spaces to wrap at
    pick = Recommendation(make_listing("m1"), (reason,), ())
    text = shown(AgentReply(RecommendationSet((pick,), None, None)), width=40)
    assert reason in "".join(line.strip(" +") for line in text.splitlines())


ATTACKS = [
    "[red]sale[/red]",  # Rich markup
    "[link=https://evil.example]https://jp.mercari.com[/link]",
    "\x1b[31mred\x1b[0m",  # colour
    "\x1b[2J\x1b[H",  # clears the screen
    "\x1b]8;;https://evil.example\x07click\x1b]8;;\x07",  # a disguised link
    "\x9b31m",  # the one-character form of an escape code
    "gnp.\u202eexe",  # reversed writing direction
    "real\rfake",  # overwrites the line
]


@pytest.mark.parametrize("attack", ATTACKS)
def test_untrusted_text_is_only_text(attack: str) -> None:
    screen = Screen()
    pick = Recommendation(make_listing("m1", name=attack), (attack,), (attack,))
    screen.terminal.show_reply(AgentReply(RecommendationSet((pick,), None, attack)))
    screen.terminal.show_reply(AgentReply(message=attack))
    screen.terminal.show_event(ToolStarted("search_mercari", {"keyword": attack}))
    screen.terminal.show_error(attack)

    raw = screen.out.getvalue() + screen.err.getvalue()
    for code in ("\x1b]", "\x1b[2J", "\x1b[H", "\x07", "\x9b", "\u202e", "\r"):
        assert code not in raw
    if attack.startswith("["):  # shown exactly as written
        assert attack in screen.text().replace("\n", "")


def test_progress() -> None:
    screen = Screen()
    show = screen.terminal.show_event
    show(ToolStarted("search_mercari", {"keyword": "カメラ"}))
    show(ToolFinished("search_mercari", ToolResult.data({"listings": [{}, {}]})))
    show(ToolFinished("get_item_details", ToolResult.data({"name": "Canon", "price_yen": 5000})))
    show(ToolFinished("get_item_details", ToolResult.error("gone")))
    show(ToolStarted("search_mercari", "not an object"))  # the model can send anything
    text = screen.text()
    assert "Searching: カメラ" in text
    assert "2 results" in text
    assert "Checked: Canon (¥5,000)" in text
    assert "Trying again" in text
    assert screen.out.getvalue() == ""  # so results can be saved to a file on their own
