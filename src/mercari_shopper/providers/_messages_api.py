"""Translates between our types and the Messages API.

Claude and Ollama both accept this format, so they share this code. What differs
between them is in `claude.py` and `gemma.py`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import anthropic
from anthropic import transform_schema
from anthropic.lib.credentials import WorkloadIdentityError
from anthropic.types import Message as ApiMessage
from anthropic.types import MessageParam, ToolParam

from mercari_shopper.errors import ModelReplyError, ModelUnavailableError
from mercari_shopper.providers.base import (
    Message,
    ModelReply,
    StopReason,
    TokenUsage,
    ToolCall,
    ToolDefinition,
    UserText,
)

# Room for thinking plus three explained picks.
MAX_TOKENS = 8000

_STOP_REASONS = {
    "tool_use": StopReason.TOOL_CALLS,
    "end_turn": StopReason.FINISHED,
    "max_tokens": StopReason.CUT_OFF,
    "refusal": StopReason.REFUSED,
    "schema_enforcement_failed": StopReason.INVALID_TOOL_CALL,
    "model_context_window_exceeded": StopReason.CONTEXT_FULL,
}


@dataclass(frozen=True)
class Hints:
    """What the user should do about a problem, which depends on the provider."""

    unreachable: str
    rejected_key: str
    unknown_model: str


class MessagesApiModel:
    """A `ChatModel` that uses the official Anthropic SDK."""

    def __init__(self, client: anthropic.Anthropic, model: str, hints: Hints) -> None:
        self._client = client
        self._model = model
        self._hints = hints

    def reply(
        self, system: str, tools: Sequence[ToolDefinition], messages: Sequence[Message]
    ) -> ModelReply:
        """Send the conversation. The SDK already retries brief failures by itself."""
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=MAX_TOKENS,
                # The first cache mark covers the tools and prompt, which every
                # conversation shares. The second covers this conversation so far.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                cache_control={"type": "ephemeral"},
                tools=[_to_api_tool(tool) for tool in tools],
                messages=[_to_api_message(message) for message in messages],
                output_config={"effort": "medium"},
            )
        except anthropic.APIConnectionError as error:  # includes timeouts
            raise ModelUnavailableError(
                f"Could not reach the model. {self._hints.unreachable}"
            ) from error
        except (
            anthropic.AuthenticationError,
            anthropic.PermissionDeniedError,
            # A saved sign-in that is unreadable, or has expired and can't be renewed.
            anthropic.CredentialsError,
            WorkloadIdentityError,
        ) as error:
            raise ModelUnavailableError(
                f"The API key or sign-in was rejected. {self._hints.rejected_key}"
            ) from error
        except anthropic.NotFoundError as error:
            raise ModelUnavailableError(
                f"Model {self._model!r} was not found. {self._hints.unknown_model}"
            ) from error
        except anthropic.RateLimitError as error:
            raise ModelUnavailableError(
                "Rate limit reached. Wait a minute and try again."
            ) from error
        except anthropic.APIStatusError as error:
            if error.status_code >= 500:
                raise ModelUnavailableError(
                    "The model service is having problems. Try again later."
                ) from error
            raise ModelReplyError(
                f"The model service refused the request: {error.message}"
            ) from error
        return _from_api_reply(response)


def _to_api_tool(tool: ToolDefinition) -> ToolParam:
    return {
        "name": tool.name,
        "description": tool.description,
        # Strict mode supports only part of JSON Schema. This moves limits such as
        # `maxItems` into the descriptions, and our own validation enforces them.
        "input_schema": transform_schema(tool.input_schema),
        "strict": True,
    }


def _to_api_message(message: Message) -> MessageParam:
    if isinstance(message, UserText):
        return {"role": "user", "content": message.text}
    if isinstance(message, ModelReply):
        if not isinstance(message.raw, ApiMessage):
            raise TypeError("This reply came from a different provider.")
        # Unchanged, thinking blocks included, as Claude requires.
        return {"role": "assistant", "content": message.raw.content}
    # All together: the API expects one answer per call, in one message.
    return {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": output.call_id,
                "content": output.content,
                "is_error": output.is_error,
            }
            for output in message.outputs
        ],
    }


def _from_api_reply(response: ApiMessage) -> ModelReply:
    usage = response.usage
    return ModelReply(
        text="\n\n".join(b.text for b in response.content if b.type == "text").strip(),
        tool_calls=tuple(
            ToolCall(b.id, b.name, b.input) for b in response.content if b.type == "tool_use"
        ),
        stop=_STOP_REASONS.get(response.stop_reason or "", StopReason.OTHER),
        usage=TokenUsage(
            usage.input_tokens,
            usage.output_tokens,
            usage.cache_read_input_tokens or 0,
            usage.cache_creation_input_tokens or 0,
        ),
        raw=response,
    )
