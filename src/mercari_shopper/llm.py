"""The language model behind the agent.

Ollama accepts the same Messages API as Claude, so one client serves both, and
development with a local model exercises the code that ships.
"""

from collections.abc import Sequence
from typing import Protocol

import anthropic
from anthropic.types import Message, MessageParam, ToolParam

from mercari_shopper.config import Provider, Settings
from mercari_shopper.errors import ModelReplyError, ModelUnavailableError

OLLAMA_URL = "http://localhost:11434"

# Room for thinking plus three explained picks.
MAX_TOKENS = 8000


class ChatModel(Protocol):
    """Anything that can continue a conversation. Tests pass in scripted replies."""

    def reply(
        self, system: str, tools: Sequence[ToolParam], messages: Sequence[MessageParam]
    ) -> Message: ...


class MessagesApiModel:
    """A `ChatModel` that uses the official Anthropic SDK."""

    def __init__(self, client: anthropic.Anthropic, model: str, unreachable_hint: str) -> None:
        self._client = client
        self._model = model
        self._unreachable_hint = unreachable_hint

    @classmethod
    def from_settings(cls, settings: Settings) -> "MessagesApiModel":
        if settings.provider is Provider.OLLAMA:
            # Ollama ignores the key, but the SDK wants one. Passing a dummy also
            # stops the SDK from picking up a real key from the environment.
            client = anthropic.Anthropic(base_url=OLLAMA_URL, api_key="ollama")
            hint = f"Is Ollama running, and is {settings.model} installed? See `ollama list`."
        else:
            client = anthropic.Anthropic(api_key=settings.api_key)
            hint = "Check your internet connection."
        return cls(client, settings.model, hint)

    def reply(
        self, system: str, tools: Sequence[ToolParam], messages: Sequence[MessageParam]
    ) -> Message:
        """Send the conversation. The SDK already retries brief failures by itself."""
        try:
            return self._client.messages.create(
                model=self._model,
                max_tokens=MAX_TOKENS,
                # The first cache mark covers the tools and prompt, which every
                # conversation shares. The second covers this conversation so far.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                cache_control={"type": "ephemeral"},
                tools=list(tools),
                messages=list(messages),
                output_config={"effort": "medium"},
            )
        except anthropic.APIConnectionError as error:  # includes timeouts
            raise ModelUnavailableError(
                f"Could not reach the model. {self._unreachable_hint}"
            ) from error
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
            raise ModelUnavailableError(
                "The API key was rejected. Check ANTHROPIC_API_KEY."
            ) from error
        except anthropic.NotFoundError as error:
            raise ModelUnavailableError(
                f"Model {self._model!r} was not found. Check MERCARI_SHOPPER_MODEL."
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
