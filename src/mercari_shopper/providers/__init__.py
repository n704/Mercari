"""The model providers. This table is the only place that lists them.

To add one, such as ChatGPT: write an adapter module with a `create` function
that returns a `ChatModel`, add it here, and run the shared tests in
`tests/providers/test_adapters.py` against it.
"""

from collections.abc import Callable
from dataclasses import dataclass

from mercari_shopper.providers import claude, gemma
from mercari_shopper.providers.base import ChatModel


@dataclass(frozen=True)
class Provider:
    default_model: str
    key_variable: str | None  # the environment variable with its API key, if it uses one
    # Takes the model name and API key. Raises `ConfigurationError` without usable credentials.
    create: Callable[[str, str | None], ChatModel]


DEFAULT_PROVIDER = "anthropic"

PROVIDERS = {
    "anthropic": Provider(claude.DEFAULT_MODEL, claude.KEY_VARIABLE, claude.create),
    "ollama": Provider(gemma.DEFAULT_MODEL, None, gemma.create),
}
