"""What every tool has in common, and what a tool returns."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from mercari_shopper.errors import MercariError
from mercari_shopper.models import ListingDetail


class ToolInput(BaseModel):
    """Base for tool inputs. The model writes these, so nothing extra is accepted."""

    model_config = ConfigDict(frozen=True, extra="forbid")


@dataclass(frozen=True)
class Recommendation:
    """One pick: facts from Mercari, opinions from the model."""

    listing: ListingDetail
    reasons: tuple[str, ...]
    drawbacks: tuple[str, ...]


@dataclass(frozen=True)
class RecommendationSet:
    """The checked outcome of a request, best pick first."""

    picks: tuple[Recommendation, ...]
    budget_max_yen: int | None
    shortfall_reason: str | None


@dataclass(frozen=True)
class ToolResult:
    """What goes back to the model, plus the outcome once the request is finished."""

    content: str
    is_error: bool = False
    recommendations: RecommendationSet | None = None

    @classmethod
    def data(cls, value: Mapping[str, Any]) -> "ToolResult":
        # JSON escapes quotes and newlines, so seller-written text can't break
        # out of its field and pose as part of the result.
        return cls(json.dumps(value, ensure_ascii=False))

    @classmethod
    def error(cls, message: str) -> "ToolResult":
        return cls(message, is_error=True)


InputT = TypeVar("InputT", bound=ToolInput)


class Tool(Protocol[InputT]):
    """One action the model can take (the Command pattern)."""

    name: str
    description: str
    input_model: type[InputT]
    # Data-layer errors the model can work around, each with advice on how.
    # Any other error ends the run, because no model action can fix it.
    recoverable: Mapping[type[MercariError], str]

    def run(self, tool_input: InputT) -> ToolResult: ...


def describe_invalid_input(error: ValidationError) -> str:
    """Turn a Pydantic error into short instructions for the model."""
    problems = []
    for item in error.errors(include_url=False):
        field = ".".join(str(part) for part in item["loc"])
        problems.append(f"{field}: {item['msg']}" if field else item["msg"])
    return "Invalid input. Fix this and call the tool again: " + "; ".join(problems)
