"""The agent loop's single entry point to the tools."""

from collections.abc import Sequence
from typing import Any

from anthropic import transform_schema
from anthropic.types import ToolParam
from pydantic import BaseModel, ValidationError

from mercari_shopper.errors import MercariError
from mercari_shopper.interfaces import ListingSource
from mercari_shopper.tools.base import Tool, ToolResult, describe_invalid_input
from mercari_shopper.tools.details import DetailsTool
from mercari_shopper.tools.recommend import RecommendTool
from mercari_shopper.tools.search import SearchTool
from mercari_shopper.tools.session import ShoppingSession


class Toolbox:
    """Describes the tools to Claude, and runs the ones it calls."""

    def __init__(self, tools: Sequence[Tool[Any]], session: ShoppingSession) -> None:
        self._tools = {tool.name: tool for tool in tools}
        self._session = session

    @classmethod
    def for_source(cls, source: ListingSource) -> "Toolbox":
        """The standard set of tools. Add a new tool here."""
        session = ShoppingSession()
        tools: list[Tool[Any]] = [
            SearchTool(source, session),
            DetailsTool(source, session),
            RecommendTool(session),
        ]
        return cls(tools, session)

    def start_request(self) -> None:
        """Call before each new user message."""
        self._session.start_request()

    @property
    def has_opened_items(self) -> bool:
        """Whether any listing was opened for the current request."""
        return self._session.has_opened_items

    def definitions(self) -> list[ToolParam]:
        """The tools in the format of the Messages API.

        The order never changes, because a different prefix would miss the prompt cache.
        """
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": _input_schema(tool.input_model),
                "strict": True,
            }
            for tool in self._tools.values()
        ]

    def run(self, name: str, raw_input: object) -> ToolResult:
        """Run one tool call.

        Mistakes the model can correct come back as error results. Errors it can
        do nothing about, such as being blocked by Mercari, are raised.
        """
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult.error(f"Unknown tool {name!r}. Available: {', '.join(self._tools)}.")

        # Strict mode doesn't enforce limits such as "at most 3", so check here too.
        try:
            tool_input = tool.input_model.model_validate(raw_input)
        except ValidationError as error:
            return ToolResult.error(describe_invalid_input(error))

        try:
            return tool.run(tool_input)
        except MercariError as error:
            for error_type, advice in tool.recoverable.items():
                if isinstance(error, error_type):
                    return ToolResult.error(advice)
            raise


def _input_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The strict JSON schema for a tool input, with every `$ref` expanded in place.

    Claude understands `$ref`, but Gemma through Ollama never saw the fields behind
    it. Our models are not recursive, so expanding always ends.
    """
    schema = transform_schema(model)
    definitions = schema.pop("$defs", {})

    def expand(node: Any) -> Any:
        if isinstance(node, list):
            return [expand(part) for part in node]
        if not isinstance(node, dict):
            return node
        siblings = {key: expand(value) for key, value in node.items() if key != "$ref"}
        if "$ref" not in node:
            return siblings
        target = definitions[node["$ref"].removeprefix("#/$defs/")]
        return {**expand(target), **siblings}

    expanded: dict[str, Any] = expand(schema)
    return expanded
