"""Spec 004 AC4 to AC7: what every provider adapter must do.

To test a new adapter, describe its wire format in a `Kit` and add it to KITS.
"""

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest

from api_server import ApiServer, messages_api_reply, running_server
from chatgpt_format import ChatGptFormatModel
from conftest import FakeListingSource, make_listing
from mercari_shopper.agent import ShoppingAgent
from mercari_shopper.errors import AgentError, ModelReplyError, ModelUnavailableError
from mercari_shopper.providers import PROVIDERS, claude, gemma
from mercari_shopper.providers.base import (
    ChatModel,
    StopReason,
    TokenUsage,
    ToolCall,
    ToolDefinition,
    ToolOutput,
    ToolResults,
    UserText,
)
from mercari_shopper.tools import Toolbox

Calls = list[tuple[str, str, Any]]  # call ID, tool name, arguments


@dataclass(frozen=True)
class Kit:
    """How to build one adapter, and how its provider writes things."""

    create: Callable[[], ChatModel]
    reply: Callable[[str, Calls, str], dict[str, Any]]  # text, calls, stop reason
    stops: dict[str, StopReason]
    sent_results: Callable[[dict[str, Any]], list[tuple[str, str]]]  # call ID, content


def messages_reply(text: str, calls: Calls, stop: str) -> dict[str, Any]:
    blocks = [{"type": "text", "text": text}] if text else []
    # This API always sends an object, so a broken call arrives as an empty one.
    tools = [
        {"type": "tool_use", "id": i, "name": n, "input": a if isinstance(a, dict) else {}}
        for i, n, a in calls
    ]
    return messages_api_reply(*blocks, *tools, stop=stop)


def messages_results(body: dict[str, Any]) -> list[tuple[str, str]]:
    return [(b["tool_use_id"], b["content"]) for b in body["messages"][-1]["content"]]


def chatgpt_reply(text: str, calls: Calls, stop: str) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": text or None}
    if calls:
        message["tool_calls"] = [
            {
                "id": call_id,
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": args if isinstance(args, str) else json.dumps(args),
                },
            }
            for call_id, name, args in calls
        ]
    return {
        "choices": [{"message": message, "finish_reason": stop}],
        "usage": {
            "prompt_tokens": 110,
            "completion_tokens": 5,
            "prompt_tokens_details": {"cached_tokens": 100},
        },
    }


def chatgpt_results(body: dict[str, Any]) -> list[tuple[str, str]]:
    return [(m["tool_call_id"], m["content"]) for m in body["messages"] if m["role"] == "tool"]


MESSAGES_API_STOPS = {
    "end_turn": StopReason.FINISHED,
    "tool_use": StopReason.TOOL_CALLS,
    "max_tokens": StopReason.CUT_OFF,
    "refusal": StopReason.REFUSED,
    "schema_enforcement_failed": StopReason.INVALID_TOOL_CALL,
    "model_context_window_exceeded": StopReason.CONTEXT_FULL,
    "pause_turn": StopReason.OTHER,
}


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[ApiServer]:
    with running_server() as server:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
        monkeypatch.setattr(gemma, "OLLAMA_URL", server.url)
        yield server


@pytest.fixture(params=["anthropic", "ollama", "chatgpt format"])
def kit(request: pytest.FixtureRequest, api: ApiServer) -> Kit:
    if request.param == "chatgpt format":
        stops = {
            "stop": StopReason.FINISHED,
            "tool_calls": StopReason.TOOL_CALLS,
            "length": StopReason.CUT_OFF,
            "content_filter": StopReason.REFUSED,
            "something_new": StopReason.OTHER,
        }
        return Kit(lambda: ChatGptFormatModel(api.url), chatgpt_reply, stops, chatgpt_results)
    provider = PROVIDERS[request.param]
    return Kit(
        lambda: provider.create("a-model", "real-key"),
        messages_reply,
        MESSAGES_API_STOPS,
        messages_results,
    )


def wire_stop(kit: Kit, reason: StopReason) -> str:
    return next(name for name, meaning in kit.stops.items() if meaning is reason)


TOOL = ToolDefinition("echo", "Repeat.", {"type": "object", "properties": {}})
HELLO = UserText("hello")


def test_text_reply_and_usage(kit: Kit, api: ApiServer) -> None:
    api.replies = [kit.reply(" Hi there ", [], wire_stop(kit, StopReason.FINISHED))]
    reply = kit.create().reply("prompt", [TOOL], [HELLO])
    assert (reply.text, reply.tool_calls, reply.stop) == ("Hi there", (), StopReason.FINISHED)
    assert reply.usage == TokenUsage(input=10, output=5, cache_read=100)
    assert "prompt" in json.dumps(api.bodies[0])
    assert "Repeat." in json.dumps(api.bodies[0])


def test_tool_calls_and_their_results(kit: Kit, api: ApiServer) -> None:
    api.replies = [
        kit.reply(
            "", [("a", "echo", {"x": 1}), ("b", "echo", {})], wire_stop(kit, StopReason.TOOL_CALLS)
        ),
        kit.reply("Done", [], wire_stop(kit, StopReason.FINISHED)),
    ]
    model = kit.create()
    asked = model.reply("prompt", [TOOL], [HELLO])
    assert asked.stop is StopReason.TOOL_CALLS
    assert asked.tool_calls == (ToolCall("a", "echo", {"x": 1}), ToolCall("b", "echo", {}))

    results = ToolResults((ToolOutput("a", "one"), ToolOutput("b", "bad size", is_error=True)))
    model.reply("prompt", [TOOL], [HELLO, asked, results])
    sent = kit.sent_results(api.bodies[1])
    assert [call_id for call_id, _ in sent] == ["a", "b"]
    assert sent[0][1] == "one"
    assert "bad size" in sent[1][1]
    # A failure must look different from a success with the same text.
    model_view = json.dumps(api.bodies[1]).lower()
    assert '"is_error": true' in model_view or "error: bad size" in model_view


def test_every_stop_reason(kit: Kit, api: ApiServer) -> None:
    model = kit.create()
    for name, meaning in kit.stops.items():
        api.replies = [kit.reply("x", [], name)]
        assert model.reply("prompt", [], [HELLO]).stop is meaning, name


def test_service_down(kit: Kit, api: ApiServer) -> None:
    model = kit.create()
    api.shutdown()
    api.server_close()
    with pytest.raises(ModelUnavailableError):
        model.reply("prompt", [], [HELLO])


def test_full_run_with_broken_arguments(kit: Kit, api: ApiServer) -> None:
    """The agent works the same with every provider, and survives a malformed call."""
    tools = wire_stop(kit, StopReason.TOOL_CALLS)
    pick = {"item_id": "m1", "reasons": ["fits"], "drawbacks": []}
    outcome = {"budget_max_yen": None, "picks": [pick], "shortfall_reason": "only one"}
    api.replies = [
        kit.reply("", [("1", "search_mercari", '{"keyword": ')], tools),
        kit.reply("", [("2", "search_mercari", {"keyword": "x"})], tools),
        kit.reply("", [("3", "get_item_details", {"item_id": "m1"})], tools),
        kit.reply("", [("4", "present_recommendations", outcome)], tools),
    ]
    source = FakeListingSource(make_listing("m1"))
    reply = ShoppingAgent(kit.create(), Toolbox.for_source(source)).ask("find x")
    assert reply.recommendations is not None
    assert reply.recommendations.picks[0].listing.id == "m1"
    assert "Invalid input" in kit.sent_results(api.bodies[1])[0][1]
    assert len(source.queries) == 1


# What is specific to Claude and Gemma


@pytest.mark.parametrize(
    ("status", "error", "hint"),
    [
        (400, ModelReplyError, "refused"),
        (401, ModelUnavailableError, "ANTHROPIC_API_KEY"),
        (404, ModelUnavailableError, "MERCARI_SHOPPER_MODEL"),
        (429, ModelUnavailableError, "Rate limit"),
        (500, ModelUnavailableError, "later"),
    ],
)
def test_claude_errors_are_explained(
    api: ApiServer, status: int, error: type[AgentError], hint: str
) -> None:
    api.status = status
    with pytest.raises(error, match=hint):
        claude.create("claude-sonnet-5-6", "real-key").reply("prompt", [], [HELLO])


def test_gemma_never_receives_real_credentials(
    api: ApiServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "real-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "real-token")
    api.replies = [messages_reply("hi", [], "end_turn")]
    gemma.create("gemma4:latest", "real-key").reply("prompt", [], [HELLO])
    assert api.headers["authorization"] == "Bearer ollama"
    assert "real-" not in json.dumps(api.headers)


def test_gemma_problems_say_what_to_run(api: ApiServer, monkeypatch: pytest.MonkeyPatch) -> None:
    api.status = 404
    with pytest.raises(ModelUnavailableError, match="ollama pull gemma4:latest"):
        gemma.create("gemma4:latest").reply("prompt", [], [HELLO])
    monkeypatch.setattr(gemma, "OLLAMA_URL", "http://127.0.0.1:9")  # nothing listens here
    with pytest.raises(ModelUnavailableError, match="ollama serve"):
        gemma.create("gemma4:latest").reply("prompt", [], [HELLO])
