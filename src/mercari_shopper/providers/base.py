"""What the agent needs from any language model, in our own types.

Only the adapters in this package know a provider's SDK. The loop, the tools,
and the evals use these types, so supporting another provider changes none of them.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol


class StopReason(Enum):
    """Why the model stopped writing."""

    TOOL_CALLS = "tool_calls"  # it wants tools to be run
    FINISHED = "finished"
    CUT_OFF = "cut_off"  # the reply reached its length limit
    REFUSED = "refused"
    INVALID_TOOL_CALL = "invalid_tool_call"  # the provider rejected its own model's call
    CONTEXT_FULL = "context_full"
    OTHER = "other"


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    # Plain JSON Schema without `$ref`. Adapters adjust it to their provider's rules.
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    # Untrusted. Normally a dict, or the original text if it was not valid JSON;
    # `Toolbox` checks it and tells the model what to fix.
    arguments: object


@dataclass(frozen=True)
class TokenUsage:
    input: int = 0  # not counting cached tokens
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            self.input + other.input,
            self.output + other.output,
            self.cache_read + other.cache_read,
            self.cache_write + other.cache_write,
        )


@dataclass(frozen=True)
class UserText:
    text: str


@dataclass(frozen=True)
class ToolOutput:
    call_id: str
    content: str
    is_error: bool = False


@dataclass(frozen=True)
class ToolResults:
    """The results of every tool call in one reply, in the same order."""

    outputs: tuple[ToolOutput, ...]


@dataclass(frozen=True)
class ModelReply:
    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    stop: StopReason = StopReason.FINISHED
    usage: TokenUsage = field(default_factory=TokenUsage)
    # The provider's own reply, for sending back later. Claude needs its thinking
    # blocks returned unchanged, for example. Only the adapter that made it reads it.
    raw: object = field(default=None, repr=False)


Message = UserText | ModelReply | ToolResults


class ChatModel(Protocol):
    """Anything that can continue a conversation. Tests pass in scripted replies.

    Raises `ModelUnavailableError` or `ModelReplyError`, never an SDK's own errors.
    """

    def reply(
        self, system: str, tools: Sequence[ToolDefinition], messages: Sequence[Message]
    ) -> ModelReply: ...
