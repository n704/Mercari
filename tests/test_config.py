"""Spec 003 AC1 and AC2: settings."""

import pytest

from mercari_shopper.config import load_settings
from mercari_shopper.errors import ConfigurationError


def test_defaults_to_claude_sonnet() -> None:
    settings = load_settings({"ANTHROPIC_API_KEY": "secret"})
    assert settings.provider == "anthropic"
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
    assert settings.provider == "ollama"
    assert settings.model == "gemma4:latest"
    assert settings.api_key is None


def test_model_can_be_overridden() -> None:
    env = {"MERCARI_SHOPPER_PROVIDER": "ollama", "MERCARI_SHOPPER_MODEL": "other"}
    assert load_settings(env).model == "other"


@pytest.mark.parametrize("env", [{}, {"ANTHROPIC_API_KEY": ""}])
def test_the_key_is_optional(env: dict[str, str]) -> None:
    """The adapter then looks for an `ant` sign-in."""
    assert load_settings(env).api_key is None


def test_unknown_provider_lists_the_known_ones() -> None:
    with pytest.raises(ConfigurationError, match="anthropic or ollama"):
        load_settings({"MERCARI_SHOPPER_PROVIDER": "openai"})


def test_options_win_over_the_environment() -> None:
    env = {"MERCARI_SHOPPER_MODEL": "claude-opus-5-6", "ANTHROPIC_API_KEY": "secret"}
    assert load_settings(env, model="other").model == "other"
    # The model in the environment is a Claude model, so Gemma must not inherit it.
    local = load_settings(env, provider="ollama")
    assert (local.provider, local.model) == ("ollama", "gemma4:latest")
