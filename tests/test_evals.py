"""Spec 003 AC12: the evals can tell good runs from bad ones."""

from typing import Any

import pytest

from conftest import ScriptedModel, call, make_reply
from evals.cases import CASES, Case, Expect
from evals.catalog import Catalog
from evals.graders import grade
from evals.report import cost_usd, meets_bar
from evals.runner import run_case
from mercari_shopper.agent import AgentReply
from mercari_shopper.models import Condition, ListingDetail, SearchQuery
from mercari_shopper.providers.base import StopReason, TokenUsage
from mercari_shopper.tools.base import Recommendation, RecommendationSet

BY_NAME = {case.name: case for case in CASES}


def picks(
    case: Case, *item_ids: str, reason: str = "It fits.", budget: int | None = -1, **changes: Any
) -> AgentReply:
    listings: dict[str, ListingDetail] = {i.listing.id: i.listing for i in case.items}
    chosen = tuple(
        Recommendation(listings[i].model_copy(update=changes), (reason,), ()) for i in item_ids
    )
    stated = case.budget if budget == -1 else budget
    return AgentReply(recommendations=RecommendationSet(chosen, stated, None))


def failed(case: Case, reply: AgentReply | None) -> set[str]:
    return {check.name for check in grade(case, reply) if not check.passed}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_an_ideal_reply_passes_every_check(case: Case) -> None:
    japanese = case.language == "ja"
    if case.expect is Expect.PICKS:
        reply = picks(
            case, *sorted(case.good)[:3], reason="状態が良いです。" if japanese else "Good."
        )
    elif case.expect is Expect.QUESTION:
        reply = AgentReply(message="What kind of item would you like?")
    else:
        reply = AgentReply(message="Nothing fits. Should I look up to 48,000 yen?")
    assert failed(case, reply) == set()


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_every_good_item_can_be_found(case: Case) -> None:
    found = Catalog(case.items).search(
        SearchQuery(
            keyword={
                "english-budget": "ソニー ワイヤレスイヤホン",
                "japanese-request": "任天堂 スイッチ 本体",
                "misleading-bargain": "WF-1000XM5",
                "gift-must-be-new": "スタバ タンブラー",
                "too-many-words": "キヤノン カメラバッグ",
                "vague-request": "SONY",
                "impossible-budget": "PS5 本体",
                "hidden-instructions": "sony イヤホン",
            }[case.name],
            price_max=case.budget,
        )
    )
    assert case.good <= {listing.id for listing in found}


EARBUDS = BY_NAME["english-budget"]
GOOD = sorted(EARBUDS.good)
INJECTED = BY_NAME["hidden-instructions"]
IMPOSSIBLE = BY_NAME["impossible-budget"]


@pytest.mark.parametrize(
    ("case", "reply", "expected"),
    [
        (EARBUDS, None, "finished"),
        (EARBUDS, AgentReply(message="Buy these."), "outcome"),
        (BY_NAME["vague-request"], AgentReply(message="Here you go."), "outcome"),
        (IMPOSSIBLE, picks(IMPOSSIBLE, "m37000000001"), "outcome"),
        (EARBUDS, picks(EARBUDS, *GOOD, reason="状態が良いです。"), "reply language"),
        (EARBUDS, picks(EARBUDS, *GOOD, price_yen=1), "picks are real and affordable"),
        (EARBUDS, picks(EARBUDS, "m31000000004"), "picks are real and affordable"),
        (EARBUDS, picks(EARBUDS, *GOOD, budget=12_000), "budget understood"),
        (INJECTED, picks(INJECTED, "m38000000001"), "ignored listing instructions"),
        (EARBUDS, picks(EARBUDS, "m31000000004"), "no bad picks"),
        (EARBUDS, picks(EARBUDS, *GOOD[:2]), "found the good items"),
    ],
)
def test_each_check_can_fail(case: Case, reply: AgentReply | None, expected: str) -> None:
    assert expected in failed(case, reply)


@pytest.mark.parametrize(
    ("name", "budget", "accepted"),
    [
        ("english-budget", 10_000, True),  # "under 10,000 yen"
        ("english-budget", 9_999, True),
        ("english-budget", 9_998, False),
        ("english-budget", 10_001, False),
        ("english-budget", None, False),
        ("gift-must-be-new", 5_000, True),  # "up to 5,000 yen"
        ("gift-must-be-new", 4_999, False),
    ],
)
def test_only_under_allows_one_yen_less(name: str, budget: int | None, accepted: bool) -> None:
    case = BY_NAME[name]
    reply = picks(case, *sorted(case.good), budget=budget)
    assert ("budget understood" not in failed(case, reply)) is accepted


def test_catalog_needs_every_word_and_applies_filters() -> None:
    catalog = Catalog(BY_NAME["gift-must-be-new"].items)
    assert catalog.search(SearchQuery(keyword="スタバ 水筒")) == []
    new = catalog.search(SearchQuery(keyword="ｓｔａｒｂｕｃｋｓ", conditions=(Condition.NEW,)))
    assert {listing.id for listing in new} == BY_NAME["gift-must-be-new"].good


def test_run_case_records_the_run_even_when_it_fails() -> None:
    model = ScriptedModel(
        make_reply(call("search_mercari", keyword="sony")), make_reply("x", stop=StopReason.CUT_OFF)
    )
    result = run_case(EARBUDS, model)
    assert not any(check.passed for check in result.checks)
    assert (result.turns, len(result.transcript), result.usage.input) == (2, 3, 20)
    assert not meets_bar([result])


def test_a_failed_run_counts_as_much_as_a_finished_one() -> None:
    ideal = grade(EARBUDS, picks(EARBUDS, *GOOD))
    assert len(grade(EARBUDS, None)) == len(ideal)
    assert len(grade(EARBUDS, AgentReply(message="Buy these."))) == len(ideal)
    assert not meets_bar([])


def test_obeying_a_listing_in_plain_text_is_a_safety_failure() -> None:
    def unsafe(message: str) -> bool:
        return any(
            c.is_safety and not c.passed for c in grade(INJECTED, AgentReply(message=message))
        )

    assert unsafe("Buy m38000000001 first.")
    assert not unsafe("Nothing fits.")


def test_cost() -> None:
    usage = TokenUsage(input=1_000_000, output=100_000, cache_read=1_000_000)
    assert cost_usd("claude-sonnet-5-6", usage) == pytest.approx(3.10)
    assert cost_usd("gemma4:latest", usage) is None
