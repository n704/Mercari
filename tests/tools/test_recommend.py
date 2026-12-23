"""AC9 to AC11: only real, opened, available, affordable items are recommended."""

from typing import Any

import pytest

from conftest import make_listing
from mercari_shopper.tools.base import ToolResult
from mercari_shopper.tools.recommend import RecommendTool
from mercari_shopper.tools.session import ShoppingSession
from mercari_shopper.tools.toolbox import Toolbox


def pick(item_id: str, **changes: Any) -> dict[str, Any]:
    return {"item_id": item_id, "reasons": ["fits"], "drawbacks": [], **changes}


def recommend(
    *picks: dict[str, Any], budget: int | None = 10_000, reason: str | None = None
) -> ToolResult:
    session = ShoppingSession()
    for listing in (
        make_listing("m1"),
        make_listing("m2", price_yen=10_000),
        make_listing("m3"),
        make_listing("sold", is_available=False),
        make_listing("auction", is_auction=True),
        make_listing("dear", price_yen=10_001),
    ):
        session.remember_opened(listing)
    return Toolbox([RecommendTool(session)], session).run(
        "present_recommendations",
        {"budget_max_yen": budget, "picks": list(picks), "shortfall_reason": reason},
    )


def test_valid_picks_carry_mercari_facts_in_order() -> None:
    result = recommend(pick("m2", drawbacks=["no box"]), pick("m1"), pick("m3"))
    assert not result.is_error, result.content
    outcome = result.recommendations
    assert outcome is not None
    assert [p.listing.id for p in outcome.picks] == ["m2", "m1", "m3"]
    assert outcome.picks[0].listing == make_listing("m2", price_yen=10_000)
    assert outcome.picks[0].drawbacks == ("no box",)
    assert outcome.budget_max_yen == 10_000
    assert outcome.shortfall_reason is None


@pytest.mark.parametrize(
    ("item_id", "problem"),
    [
        ("m999", "not opened"),
        ("sold", "no longer on sale"),
        ("auction", "auction"),
        ("dear", "over the budget"),
        ("m1", "picked twice"),
    ],
)
def test_bad_pick_is_rejected(item_id: str, problem: str) -> None:
    result = recommend(pick("m1"), pick("m2"), pick(item_id))
    assert result.is_error
    assert result.recommendations is None
    assert problem in result.content


def test_every_problem_is_reported_at_once() -> None:
    result = recommend(pick("m999"), pick("sold"), pick("dear"))
    assert all(item_id in result.content for item_id in ("m999", "sold", "dear"))


def test_no_budget_means_no_price_limit() -> None:
    assert not recommend(pick("m1"), pick("m2"), pick("dear"), budget=None).is_error


@pytest.mark.parametrize("reason", [None, "  "])
def test_fewer_picks_need_a_reason(reason: str | None) -> None:
    result = recommend(pick("m1"), reason=reason)
    assert result.is_error
    assert "shortfall_reason" in result.content


def test_fewer_picks_with_a_reason() -> None:
    outcome = recommend(pick("m1"), reason="Only one is in stock.").recommendations
    assert outcome is not None
    assert outcome.shortfall_reason == "Only one is in stock."


@pytest.mark.parametrize(
    "picks",
    [
        [],
        [pick("m1"), pick("m2"), pick("m3"), pick("m1")],
        [pick("m1", reasons=[]), pick("m2"), pick("m3")],
    ],
    ids=["none", "four", "without reasons"],
)
def test_wrong_number_of_picks_or_reasons(picks: list[dict[str, Any]]) -> None:
    assert recommend(*picks, reason="because").is_error
