"""Spec 004 AC2 and AC3: exactly what Claude is sent.

The expected request was recorded before the loop was separated from the SDK.
Claude rejects many small mistakes here, so change the file only on purpose.
"""

import json
from collections.abc import Mapping
from enum import Enum
from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import Field

from api_server import messages_api_reply, running_server
from mercari_shopper.agent import ShoppingAgent
from mercari_shopper.config import Settings, create_model
from mercari_shopper.errors import MercariError
from mercari_shopper.prompts import SYSTEM_PROMPT
from mercari_shopper.tools import Toolbox, ToolResult
from mercari_shopper.tools.base import ToolInput
from mercari_shopper.tools.session import ShoppingSession

EXPECTED = Path(__file__).parent / "claude_request.json"


class Colour(str, Enum):
    RED = "red"
    BLUE = "blue"


class Part(ToolInput):
    size: Annotated[int, Field(ge=1, description="Size in cm.")]
    tags: Annotated[list[str], Field(min_length=1, max_length=3)]


class EchoInput(ToolInput):
    parts: Annotated[list[Part], Field(min_length=1, max_length=2, description="The parts.")]
    colour: Annotated[Colour, Field(description="Its colour.")] = Colour.RED
    note: str | None = None


class EchoTool:
    """Covers the schema features our real tools use, without their wording."""

    name = "echo"
    description = "Repeat the input."
    input_model = EchoInput
    recoverable: Mapping[type[MercariError], str] = {}

    def run(self, tool_input: EchoInput) -> ToolResult:
        return ToolResult(f"{len(tool_input.parts)} part")


THINKING = {"type": "thinking", "thinking": "", "signature": "signed"}
GOOD_INPUT = {"parts": [{"size": 1, "tags": ["a"]}]}


def test_request_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    with running_server() as api:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", api.url)
        api.replies = [
            messages_api_reply(
                THINKING,
                {"type": "text", "text": "Looking."},
                {"type": "tool_use", "id": "a", "name": "echo", "input": GOOD_INPUT},
                {"type": "tool_use", "id": "b", "name": "echo", "input": {}},
                stop="tool_use",
            ),
            messages_api_reply(THINKING, {"type": "text", "text": "Which?"}, stop="end_turn"),
            messages_api_reply({"type": "text", "text": "Bye."}, stop="end_turn"),
        ]
        model = create_model(Settings("anthropic", "claude-sonnet-5-6", "real-key"))
        agent = ShoppingAgent(model, Toolbox([EchoTool()], ShoppingSession()))
        agent.ask("hello")
        agent.ask("the red one")

    sent: dict[str, Any] = api.bodies[-1]
    assert sent["system"][0].pop("text") == SYSTEM_PROMPT
    assert sent == json.loads(EXPECTED.read_text(encoding="utf-8"))
    assert api.headers["authorization"] == "Bearer real-key"
