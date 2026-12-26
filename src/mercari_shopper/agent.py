"""The agent: a hand-written loop between the model and its tools.

    ask -> model -> tool calls -> results -> model -> ... -> outcome

The model decides what to do next. This loop decides when to stop. Only picks that
the tools have checked count as recommendations; any other text is just a message.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from mercari_shopper.errors import ModelReplyError, TurnLimitError
from mercari_shopper.prompts import FINISH_REMINDER, SYSTEM_PROMPT
from mercari_shopper.providers.base import (
    ChatModel,
    Message,
    ModelReply,
    StopReason,
    TokenUsage,
    ToolOutput,
    ToolResults,
    UserText,
)
from mercari_shopper.tools import Toolbox, ToolResult
from mercari_shopper.tools.base import RecommendationSet

# A normal run takes 5 to 8 turns. This leaves room for a few extra searches.
MAX_TURNS = 15


@dataclass(frozen=True)
class AgentReply:
    """The outcome of one request: checked picks, or a message such as a question."""

    recommendations: RecommendationSet | None = None
    message: str | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)


@dataclass(frozen=True)
class ModelReplied:
    turn: int
    reply: ModelReply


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
        self._messages: list[Message] = []

    def ask(self, request: str) -> AgentReply:
        """Handle one user message. Later messages continue the conversation."""
        length_before = len(self._messages)
        self._toolbox.start_request()
        self._messages.append(UserText(request))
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
            reply = self._model.reply(SYSTEM_PROMPT, self._tools, self._messages)
            usage += reply.usage
            self._on_event(ModelReplied(turn, reply))

            if reply.stop is StopReason.INVALID_TOOL_CALL and not resent:
                # The provider says the call broke the tool's schema. The reply must
                # be thrown away, and asking again often works.
                resent = True
                continue
            if reply.stop not in (StopReason.TOOL_CALLS, StopReason.FINISHED):
                raise ModelReplyError(_STOP_EXPLANATIONS[reply.stop])

            self._messages.append(reply)

            if reply.stop is StopReason.TOOL_CALLS:
                recommendations = self._run_tools(reply)
                if recommendations is not None:
                    return AgentReply(recommendations=recommendations, usage=usage)
                continue

            # Text after finding items may be picks that skipped the checks.
            needs_reminder = self._toolbox.has_candidates or not reply.text
            if needs_reminder and not reminded:
                reminded = True
                self._messages.append(UserText(FINISH_REMINDER))
                continue
            if not reply.text:
                raise ModelReplyError("The model sent an empty reply. Please try again.")
            return AgentReply(message=reply.text, usage=usage)

        raise TurnLimitError(
            f"No result after {self._max_turns} steps. Try a more specific request."
        )

    def _run_tools(self, reply: ModelReply) -> RecommendationSet | None:
        """Run every tool call in the reply, and return the outcome if one finished."""
        if not reply.tool_calls:
            raise ModelReplyError("The model asked for a tool without naming one.")
        outputs: list[ToolOutput] = []
        outcome: RecommendationSet | None = None
        for call in reply.tool_calls:
            self._on_event(ToolStarted(call.name, call.arguments))
            result = self._toolbox.run(call.name, call.arguments)
            self._on_event(ToolFinished(call.name, result))
            outcome = result.recommendations or outcome
            outputs.append(ToolOutput(call.id, result.content, result.is_error))
        self._messages.append(ToolResults(tuple(outputs)))
        return outcome


_STOP_EXPLANATIONS = {
    StopReason.CUT_OFF: "The model's reply was cut off because it was too long. Please try again.",
    StopReason.REFUSED: "The model declined this request. Try wording it differently.",
    StopReason.CONTEXT_FULL: "This conversation is too long. Start a new one.",
    StopReason.INVALID_TOOL_CALL: "The model could not produce a valid reply. Please try again.",
    StopReason.OTHER: "The model stopped unexpectedly. Please try again.",
}
