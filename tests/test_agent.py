"""Spec 003 AC3 to AC10: the loop, with a scripted model."""

from typing import Any

import pytest
from anthropic.types import Message

from conftest import FakeListingSource, ScriptedModel, call, make_listing, make_reply, text
from mercari_shopper.agent import (
    AgentEvent,
    ModelReplied,
    ShoppingAgent,
    TokenUsage,
    ToolFinished,
    ToolStarted,
)
from mercari_shopper.errors import (
    BlockedError,
    ModelReplyError,
    ModelUnavailableError,
    TurnLimitError,
)
from mercari_shopper.prompts import FINISH_REMINDER
from mercari_shopper.tools import Toolbox

SEARCH = make_reply(call("search_mercari", keyword="x"))
OPEN = make_reply(*(call("get_item_details", f"open_{n}", item_id=f"m{n}") for n in (1, 2, 3)))


def present(*item_ids: str) -> Message:
    picks = [{"item_id": i, "reasons": ["fits"], "drawbacks": []} for i in item_ids]
    return make_reply(call("present_recommendations", budget_max_yen=None, picks=picks))


def make_agent(
    *replies: Message | Exception, **options: Any
) -> tuple[ShoppingAgent, ScriptedModel, FakeListingSource]:
    model = ScriptedModel(*replies)
    source = FakeListingSource(*(make_listing(f"m{n}") for n in (1, 2, 3)))
    return ShoppingAgent(model, Toolbox.for_source(source), **options), model, source


def test_normal_run_ends_with_checked_picks() -> None:
    agent, model, _ = make_agent(SEARCH, OPEN, present("m2", "m1", "m3"))
    reply = agent.ask("find x")

    assert reply.recommendations is not None
    assert [p.listing.id for p in reply.recommendations.picks] == ["m2", "m1", "m3"]
    assert reply.message is None

    history: list[Any] = model.seen[-1]
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant", "user"]
    assert history[3]["content"] is OPEN.content  # returned unchanged
    results = history[4]["content"]  # three calls, answered in one message
    assert [r["tool_use_id"] for r in results] == ["open_1", "open_2", "open_3"]


def test_recovers_from_tool_error_and_rejected_picks() -> None:
    agent, model, _ = make_agent(
        make_reply(call("search_mercari")),  # no keyword
        SEARCH,
        present("m1", "m2", "m3"),  # nothing opened yet
        OPEN,
        present("m1", "m2", "m3"),
    )
    assert agent.ask("find x").recommendations is not None
    last: list[Any] = model.seen[-1]
    results = [m["content"][0] for m in last if m["role"] == "user" and m is not last[0]]
    assert [r["is_error"] for r in results] == [True, False, True, False]


def test_question_then_follow_up() -> None:
    agent, model, _ = make_agent(
        make_reply(text("What kind?")), SEARCH, OPEN, present("m1", "m2", "m3")
    )
    first = agent.ask("something nice")
    assert first.message == "What kind?"
    assert first.recommendations is None

    assert agent.ask("a camera").recommendations is not None
    assert [m["content"] for m in model.seen[1] if m["role"] == "user"] == [
        "something nice",
        "a camera",
    ]


def test_text_after_opening_items_is_sent_back_once() -> None:
    agent, model, _ = make_agent(
        SEARCH, OPEN, make_reply(text("Buy m1!")), present("m1", "m2", "m3")
    )
    assert agent.ask("find x").recommendations is not None
    assert model.seen[-1][-1]["content"] == FINISH_REMINDER


def test_repeated_text_is_a_message_never_recommendations() -> None:
    agent, _, _ = make_agent(SEARCH, OPEN, make_reply(text("a")), make_reply(text("Nothing fits.")))
    reply = agent.ask("find x")
    assert reply.recommendations is None
    assert reply.message == "Nothing fits."


def test_empty_replies_are_an_error() -> None:
    agent, _, _ = make_agent(make_reply(), make_reply())
    with pytest.raises(ModelReplyError, match="empty"):
        agent.ask("find x")


def test_turn_limit() -> None:
    agent, model, _ = make_agent(*[SEARCH] * 20)
    with pytest.raises(TurnLimitError, match="15"):
        agent.ask("find x")
    assert len(model.seen) == 15


@pytest.mark.parametrize(
    ("stop", "hint"),
    [("max_tokens", "cut off"), ("refusal", "declined"), ("pause_turn", "unexpectedly")],
)
def test_other_stop_reasons_run_no_tools(stop: str, hint: str) -> None:
    agent, _, source = make_agent(make_reply(call("search_mercari", keyword="x"), stop=stop))
    with pytest.raises(ModelReplyError, match=hint):
        agent.ask("find x")
    assert source.queries == []


BROKEN = make_reply(call("search_mercari", keyword="x"), stop="schema_enforcement_failed")


def test_broken_schema_is_discarded_and_resent_once() -> None:
    agent, model, source = make_agent(BROKEN, make_reply(text("What kind?")))
    assert agent.ask("find x").message == "What kind?"
    assert model.seen[0] == model.seen[1]
    assert source.queries == []

    agent, _, _ = make_agent(BROKEN, BROKEN)
    with pytest.raises(ModelReplyError, match="valid reply"):
        agent.ask("find x")


def test_failed_request_leaves_no_trace() -> None:
    agent, model, _ = make_agent(
        make_reply(text("What kind?")),
        SEARCH,
        ModelUnavailableError("down"),
        make_reply(text("Hello again")),
    )
    agent.ask("hi")
    with pytest.raises(ModelUnavailableError):
        agent.ask("find x")
    agent.ask("find y")
    assert [m["content"] for m in model.seen[-1] if m["role"] == "user"] == ["hi", "find y"]


def test_being_blocked_stops_the_run() -> None:
    agent, model, source = make_agent(SEARCH, SEARCH)
    source.error = BlockedError("blocked")
    with pytest.raises(BlockedError):
        agent.ask("find x")
    assert len(model.seen) == 1


def test_usage_is_added_up_and_steps_are_reported() -> None:
    events: list[AgentEvent] = []
    agent, _, _ = make_agent(SEARCH, OPEN, present("m1", "m2", "m3"), on_event=events.append)
    reply = agent.ask("find x")
    assert reply.usage == TokenUsage(input=30, output=15, cache_read=300)
    assert [type(e) for e in events[:3]] == [ModelReplied, ToolStarted, ToolFinished]
    assert sum(isinstance(e, ToolFinished) for e in events) == 5
