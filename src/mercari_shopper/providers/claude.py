"""Claude, through Anthropic's API. The default, and what the prompt is written for."""

import anthropic

from mercari_shopper.providers._messages_api import Hints, MessagesApiModel
from mercari_shopper.providers.base import ChatModel

DEFAULT_MODEL = "claude-sonnet-5-6"
KEY_VARIABLE = "ANTHROPIC_API_KEY"

_HINTS = Hints(
    unreachable="Check your internet connection.",
    rejected_key=f"Check {KEY_VARIABLE}.",
    unknown_model="Check MERCARI_SHOPPER_MODEL.",
)


def create(model: str, api_key: str | None) -> ChatModel:
    return MessagesApiModel(anthropic.Anthropic(api_key=api_key), model, _HINTS)
