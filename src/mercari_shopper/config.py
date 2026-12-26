"""Settings, read from environment variables or a `.env` file."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from dotenv import load_dotenv

from mercari_shopper.errors import ConfigurationError
from mercari_shopper.providers import DEFAULT_PROVIDER, PROVIDERS
from mercari_shopper.providers.base import ChatModel


@dataclass(frozen=True)
class Settings:
    provider: str  # a name in PROVIDERS
    model: str
    # Kept out of repr, so that printing settings can't leak the key.
    api_key: str | None = field(default=None, repr=False)


def load_settings(
    env: Mapping[str, str] | None = None, *, provider: str | None = None, model: str | None = None
) -> Settings:
    """Read the settings, or raise `ConfigurationError` saying what to fix.

    `provider` and `model` win over the environment, for command-line options.
    """
    if env is None:
        load_dotenv()  # real environment variables win over the file
        env = os.environ

    # `or` rather than a default: a variable left empty in .env counts as unset.
    env_provider = env.get("MERCARI_SHOPPER_PROVIDER") or DEFAULT_PROVIDER
    name = (provider or env_provider).strip().lower()
    chosen = PROVIDERS.get(name)
    if chosen is None:
        raise ConfigurationError(f"Unknown provider {name!r}. Use {' or '.join(PROVIDERS)}.")

    # A model set in the environment belongs to the provider set there.
    env_model = env.get("MERCARI_SHOPPER_MODEL") if name == env_provider.strip().lower() else None
    model = model or env_model or chosen.default_model

    # A missing key is not an error here: only the adapter knows if there is
    # another way to sign in.
    api_key = env.get(chosen.key_variable) if chosen.key_variable else None
    return Settings(name, model, api_key or None)


def create_model(settings: Settings) -> ChatModel:
    """Connect to the chosen model, or raise `ConfigurationError` if there are no credentials."""
    return PROVIDERS[settings.provider].create(settings.model, settings.api_key)
