"""Spec 003 AC1 and AC2: settings."""

import pytest

from mercari_shopper.config import Provider, load_settings
from mercari_shopper.errors import ConfigurationError


def test_defaults_to_claude_sonnet() -> None:
    settings = load_settings({"ANTHROPIC_API_KEY": "secret"})
    assert settings.provider is Provider.ANTHROPIC
    assert settings.model == "claude-sonnet-5-6"
    assert settings.api_key == "secret"
    assert "secret" not in repr(settings)


def test_empty_values_count_as_unset() -> None:
    env = {
        "ANTHROPIC_API_KEY": "secret",
        "MERCARI_SHOPPER_PROVIDER": "",
        "MERCARI_SHOPPER_MODEL": "",
    }
    assert load_settings(env) == load_settings({"ANTHROPIC_API_KEY": "secret"})


def test_ollama_uses_gemma_and_drops_the_key() -> None:
    settings = load_settings({"MERCARI_SHOPPER_PROVIDER": "Ollama", "ANTHROPIC_API_KEY": "secret"})
    assert settings.provider is Provider.OLLAMA
    assert settings.model == "gemma4:latest"
    assert settings.api_key is None


def test_model_can_be_overridden() -> None:
    env = {"MERCARI_SHOPPER_PROVIDER": "ollama", "MERCARI_SHOPPER_MODEL": "other"}
    assert load_settings(env).model == "other"


@pytest.mark.parametrize(
    ("env", "hint"),
    [
        ({}, "ANTHROPIC_API_KEY"),
        ({"ANTHROPIC_API_KEY": ""}, "ANTHROPIC_API_KEY"),
        ({"MERCARI_SHOPPER_PROVIDER": "openai"}, "anthropic or ollama"),
    ],
)
def test_wrong_settings_say_what_to_set(env: dict[str, str], hint: str) -> None:
    with pytest.raises(ConfigurationError, match=hint):
        load_settings(env)
