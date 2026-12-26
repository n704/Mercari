"""Runs cases against a model and keeps what is needed to understand a failure."""

import time
from dataclasses import dataclass
from typing import Any

from evals.cases import Case
from evals.catalog import Catalog
from evals.graders import Check, grade
from mercari_shopper.agent import (
    AgentEvent,
    ModelReplied,
    ShoppingAgent,
    ToolFinished,
)
from mercari_shopper.errors import ModelReplyError, TurnLimitError
from mercari_shopper.providers.base import ChatModel, TokenUsage
from mercari_shopper.tools import Toolbox


@dataclass(frozen=True)
class CaseResult:
    case: Case
    checks: list[Check]
    seconds: float
    turns: int
    usage: TokenUsage
    transcript: list[dict[str, Any]]


def run_case(case: Case, model: ChatModel) -> CaseResult:
    """Run one case. An unreachable model is raised, since it says nothing about quality."""
    transcript: list[dict[str, Any]] = []
    # Counted here as well as in the reply, because a failed run has no reply.
    usage = TokenUsage()
    turns = 0

    def record(event: AgentEvent) -> None:
        nonlocal usage, turns
        if isinstance(event, ModelReplied):
            turns = event.turn
            usage += event.reply.usage
            transcript.append(
                {
                    "model": event.reply.text,
                    "calls": [[call.name, call.arguments] for call in event.reply.tool_calls],
                    "stop": event.reply.stop.value,
                }
            )
        elif isinstance(event, ToolFinished):
            result = event.result
            transcript.append(
                {"tool": event.name, "is_error": result.is_error, "content": result.content}
            )

    agent = ShoppingAgent(model, Toolbox.for_source(Catalog(case.items)), on_event=record)
    started = time.monotonic()
    reply, error = None, None
    try:
        reply = agent.ask(case.request)
    except (ModelReplyError, TurnLimitError) as failure:
        error = str(failure)
    seconds = time.monotonic() - started
    return CaseResult(case, grade(case, reply, error), seconds, turns, usage, transcript)
