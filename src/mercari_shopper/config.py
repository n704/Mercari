"""Settings, read from environment variables or a `.env` file."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

from dotenv import load_dotenv

from mercari_shopper.errors import ConfigurationError


class Provider(str, Enum):
    ANTHROPIC = "anthropic"
    OLLAMA = "ollama"  # a local model, for development only


_DEFAULT_MODELS = {
    Provider.ANTHROPIC: "claude-sonnet-5-6",
    Provider.OLLAMA: "gemma4:latest",
}


@dataclass(frozen=True)
class Settings:
    provider: Provider
    model: str
    # Kept out of repr, so that printing settings can't leak the key.
    api_key: str | None = field(default=None, repr=False)


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Read the settings, or raise `ConfigurationError` saying what to fix."""
    if env is None:
        load_dotenv()  # real environment variables win over the file
        env = os.environ

    # `or` rather than a default: a variable left empty in .env counts as unset.
    provider_name = env.get("MERCARI_SHOPPER_PROVIDER") or Provider.ANTHROPIC.value
    try:
        provider = Provider(provider_name.strip().lower())
    except ValueError:
        choices = " or ".join(p.value for p in Provider)
        raise ConfigurationError(
            f"Unknown MERCARI_SHOPPER_PROVIDER {provider_name!r}. Use {choices}."
        ) from None

    model = env.get("MERCARI_SHOPPER_MODEL") or _DEFAULT_MODELS[provider]
    if provider is Provider.OLLAMA:
        return Settings(provider, model)

    api_key = env.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ConfigurationError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return Settings(provider, model, api_key)
