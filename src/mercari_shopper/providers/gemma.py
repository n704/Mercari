"""Gemma, running on this computer through Ollama. Free, and for development only.

Ollama accepts the same requests as Claude, so development exercises the code
that ships. It ignores what it doesn't support, such as strict tool schemas.
"""

import anthropic

from mercari_shopper.providers._messages_api import Hints, MessagesApiModel
from mercari_shopper.providers.base import ChatModel

DEFAULT_MODEL = "gemma4:latest"
OLLAMA_URL = "http://localhost:11434"


def create(model: str, api_key: str | None = None) -> ChatModel:
    # Ollama ignores the key, but the SDK wants one. Passing a dummy also stops
    # the SDK from picking up a real key from the environment.
    client = anthropic.Anthropic(base_url=OLLAMA_URL, api_key="ollama")
    hints = Hints(
        unreachable="Is Ollama running? Start the Ollama app, or run: ollama serve",
        rejected_key="Ollama should not need one, so check what is running on its port.",
        unknown_model=f"Install it with: ollama pull {model}",
    )
    return MessagesApiModel(client, model, hints)
