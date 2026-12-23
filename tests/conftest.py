"""Shared test helpers."""

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from anthropic.types import Message, MessageParam, ToolParam

from mercari_shopper.models import (
    Condition,
    ListingDetail,
    ListingKind,
    ListingSummary,
    SearchQuery,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def load_fixture() -> Callable[[str], Any]:
    """Return a fresh copy each time, so tests can modify it freely."""
    return lambda name: json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


class FakePageLoader:
    """A `PageLoader` that replays outcomes: data to return, or errors to raise."""

    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.loaded: list[tuple[str, Callable[[str], bool]]] = []
        self.closed = False

    def load_json(self, page_url: str, is_data_url: Callable[[str], bool]) -> Any:
        self.loaded.append((page_url, is_data_url))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def close(self) -> None:
        self.closed = True


def make_listing(item_id: str = "m1", **changes: Any) -> ListingDetail:
    """An ordinary listing that every rule accepts, unless `changes` says otherwise."""
    fields: dict[str, Any] = {
        "id": item_id,
        "kind": ListingKind.INDIVIDUAL,
        "name": f"テスト商品 {item_id}",
        "price_yen": 5000,
        "url": f"https://jp.mercari.com/item/{item_id}",
        "condition": Condition.GOOD,
        "description": "テスト用の説明文です。",
        "is_available": True,
    }
    return ListingDetail(**{**fields, **changes})


class FakeListingSource:
    """A `ListingSource` holding fixed listings. Set `error` to make every call fail."""

    def __init__(self, *listings: ListingDetail) -> None:
        self.listings = list(listings)
        self.error: Exception | None = None
        self.queries: list[SearchQuery] = []
        self.opened: list[tuple[str, ListingKind]] = []

    def search(self, query: SearchQuery) -> list[ListingSummary]:
        self.queries.append(query)
        if self.error:
            raise self.error
        return list(self.listings)

    def get_listing(self, listing_id: str, kind: ListingKind) -> ListingDetail:
        self.opened.append((listing_id, kind))
        if self.error:
            raise self.error
        return next(listing for listing in self.listings if listing.id == listing_id)


def make_reply(*blocks: dict[str, Any], stop: str | None = None) -> Message:
    """A model reply. The stop reason follows from the blocks unless given."""
    has_tool = any(block["type"] == "tool_use" for block in blocks)
    return Message.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "fake",
            "content": list(blocks),
            "stop_reason": stop or ("tool_use" if has_tool else "end_turn"),
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100},
        }
    )


def text(value: str) -> dict[str, Any]:
    return {"type": "text", "text": value}


def call(name: str, call_id: str = "call_1", **tool_input: Any) -> dict[str, Any]:
    return {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}


class ScriptedModel:
    """A `ChatModel` that replays fixed replies, or raises errors, in order."""

    def __init__(self, *replies: Message | Exception) -> None:
        self.replies = list(replies)
        self.seen: list[list[MessageParam]] = []  # the conversation at each call

    def reply(
        self, system: str, tools: Sequence[ToolParam], messages: Sequence[MessageParam]
    ) -> Message:
        self.seen.append(list(messages))
        outcome = self.replies.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
