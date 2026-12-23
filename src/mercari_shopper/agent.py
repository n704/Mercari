"""The agent: a hand-written loop between the model and its tools.

    ask -> model -> tool calls -> results -> model -> ... -> outcome

The model decides what to do next. This loop decides when to stop, and never
passes on recommendations that the tools have not checked.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from anthropic.types import Message, MessageParam, ToolResultBlockParam, Usage

from mercari_shopper.errors import ModelReplyError, TurnLimitError
from mercari_shopper.llm import ChatModel
from mercari_shopper.prompts import FINISH_REMINDER, SYSTEM_PROMPT
from mercari_shopper.tools import Toolbox, ToolResult
from mercari_shopper.tools.base import RecommendationSet

# A normal run takes 5 to 8 turns. This leaves room for a few extra searches.
MAX_TURNS = 15


@dataclass(frozen=True)
class TokenUsage:
    input: int = 0  # not counting cached tokens
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0

    def plus(self, usage: Usage) -> "TokenUsage":
        return TokenUsage(
            self.input + usage.input_tokens,
            self.output + usage.output_tokens,
            self.cache_read + (usage.cache_read_input_tokens or 0),
            self.cache_write + (usage.cache_creation_input_tokens or 0),
        )


@dataclass(frozen=True)
class AgentReply:
    """The outcome of one request: checked picks, or a message such as a question."""

    recommendations: RecommendationSet | None = None
    message: str | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)


@dataclass(frozen=True)
class ModelReplied:
    turn: int
    response: Message


@dataclass(frozen=True)
class ToolStarted:
    name: str
    tool_input: object


@dataclass(frozen=True)
class ToolFinished:
    name: str
    result: ToolResult


AgentEvent = ModelReplied | ToolStarted | ToolFinished


def _ignore(event: AgentEvent) -> None:
    pass


class ShoppingAgent:
    """One conversation with a user."""

    def __init__(
        self,
        model: ChatModel,
        toolbox: Toolbox,
        on_event: Callable[[AgentEvent], None] = _ignore,
        max_turns: int = MAX_TURNS,
    ) -> None:
        self._model = model
        self._toolbox = toolbox
        self._on_event = on_event
        self._max_turns = max_turns
        self._tools = toolbox.definitions()
        # Only ever added to: Claude rejects a history whose earlier turns changed.
        self._messages: list[MessageParam] = []

    def ask(self, request: str) -> AgentReply:
        """Handle one user message. Later messages continue the conversation."""
        length_before = len(self._messages)
        self._toolbox.start_request()
        self._messages.append({"role": "user", "content": request})
        try:
            return self._run()
        except BaseException:  # including Ctrl+C
            # A half-finished exchange would make the next request invalid.
            del self._messages[length_before:]
            raise

    def _run(self) -> AgentReply:
        usage = TokenUsage()
        reminded = False
        resent = False

        for turn in range(1, self._max_turns + 1):
            response = self._model.reply(SYSTEM_PROMPT, self._tools, self._messages)
            usage = usage.plus(response.usage)
            self._on_event(ModelReplied(turn, response))

            if response.stop_reason == "schema_enforcement_failed" and not resent:
                # Claude broke a strict tool schema. The reply must be thrown away,
                # and asking again often works.
                resent = True
                continue
            if response.stop_reason not in ("tool_use", "end_turn"):
                raise ModelReplyError(_explain_stop(response.stop_reason))

            # Unchanged, thinking blocks included, as the API requires.
            self._messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "tool_use":
                recommendations = self._run_tools(response)
                if recommendations is not None:
                    return AgentReply(recommendations=recommendations, usage=usage)
                continue

            text = "\n\n".join(b.text for b in response.content if b.type == "text").strip()
            # Text after opening items is probably picks that skipped the checks.
            needs_reminder = self._toolbox.has_opened_items or not text
            if needs_reminder and not reminded:
                reminded = True
                self._messages.append({"role": "user", "content": FINISH_REMINDER})
                continue
            if not text:
                raise ModelReplyError("The model sent an empty reply. Please try again.")
            return AgentReply(message=text, usage=usage)

        raise TurnLimitError(
            f"No result after {self._max_turns} steps. Try a more specific request."
        )

    def _run_tools(self, response: Message) -> RecommendationSet | None:
        """Run every tool call in the response, and return the outcome if one finished."""
        results: list[ToolResultBlockParam] = []
        outcome: RecommendationSet | None = None
        for block in response.content:
            if block.type != "tool_use":
                continue
            self._on_event(ToolStarted(block.name, block.input))
            result = self._toolbox.run(block.name, block.input)
            self._on_event(ToolFinished(block.name, result))
            outcome = result.recommendations or outcome
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result.content,
                    "is_error": result.is_error,
                }
            )
        if not results:
            raise ModelReplyError("The model asked for a tool without naming one.")
        # All results go back together: the API expects one answer per call, in one message.
        self._messages.append({"role": "user", "content": results})
        return outcome


def _explain_stop(stop_reason: str | None) -> str:
    explanations = {
        "max_tokens": "The model's reply was cut off because it was too long. Please try again.",
        "refusal": "The model declined this request. Try wording it differently.",
        "model_context_window_exceeded": "This conversation is too long. Start a new one.",
        "schema_enforcement_failed": "The model could not produce a valid reply. Please try again.",
    }
    return explanations.get(
        stop_reason or "", f"The model stopped unexpectedly ({stop_reason}). Please try again."
    )
