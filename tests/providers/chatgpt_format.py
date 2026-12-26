"""A test-only adapter for ChatGPT's message format (Chat Completions).

It proves that `ChatModel` fits a provider that works differently from Claude:
the system prompt is a message, tool arguments arrive as JSON text, every tool
result is its own message, and there is no error flag on results. It is not used
by the app. A real adapter would use the `openai` SDK and needs its own evals.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

from mercari_shopper.errors import ModelUnavailableError
from mercari_shopper.providers.base import (
    Message,
    ModelReply,
    StopReason,
    TokenUsage,
    ToolCall,
    ToolDefinition,
    UserText,
)

_STOP_REASONS = {
    "stop": StopReason.FINISHED,
    "tool_calls": StopReason.TOOL_CALLS,
    "length": StopReason.CUT_OFF,
    "content_filter": StopReason.REFUSED,
}


class ChatGptFormatModel:
    def __init__(self, url: str) -> None:
        self._url = url

    def reply(
        self, system: str, tools: Sequence[ToolDefinition], messages: Sequence[Message]
    ) -> ModelReply:
        body = {
            "messages": [
                {"role": "system", "content": system},
                *(part for message in messages for part in _to_wire(message)),
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.input_schema,
                    },
                }
                for tool in tools
            ],
        }
        request = urllib.request.Request(
            self._url, json.dumps(body).encode(), {"content-type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                data = json.load(response)
        except urllib.error.URLError as error:
            raise ModelUnavailableError("Could not reach the model.") from error

        choice = data["choices"][0]
        message = choice["message"]
        cached = data["usage"]["prompt_tokens_details"]["cached_tokens"]
        return ModelReply(
            text=(message.get("content") or "").strip(),
            tool_calls=tuple(
                ToolCall(
                    call["id"],
                    call["function"]["name"],
                    _parse_arguments(call["function"]["arguments"]),
                )
                for call in message.get("tool_calls", ())
            ),
            stop=_STOP_REASONS.get(choice["finish_reason"], StopReason.OTHER),
            usage=TokenUsage(
                data["usage"]["prompt_tokens"] - cached, data["usage"]["completion_tokens"], cached
            ),
            raw=message,
        )


def _parse_arguments(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError:
        return text  # `Toolbox` turns this into an error the model can fix


def _to_wire(message: Message) -> list[Any]:
    if isinstance(message, UserText):
        return [{"role": "user", "content": message.text}]
    if isinstance(message, ModelReply):
        return [message.raw]
    return [
        {
            "role": "tool",
            "tool_call_id": output.call_id,
            "content": f"Error: {output.content}" if output.is_error else output.content,
        }
        for output in message.outputs
    ]
