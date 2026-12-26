"""Spec 003 AC1 and AC2: settings."""

import json
from pathlib import Path

import anthropic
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


def test_a_saved_sign_in_does_not_replace_the_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The SDK would use the files left by `ant auth login`, and bill that account."""
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    for folder, content in {
        "configs": {"authentication": {"type": "user_oauth"}},
        "credentials": {"access_token": "sign-in-token"},
    }.items():
        (tmp_path / folder).mkdir(mode=0o700)
        path = tmp_path / folder / "default.json"
        path.write_text(json.dumps(content), encoding="utf-8")
        path.chmod(0o600)
    assert anthropic.Anthropic().credentials is not None  # the SDK does find it
    with pytest.raises(ConfigurationError, match="ANTHROPIC_API_KEY"):
        load_settings({})


def test_options_win_over_the_environment() -> None:
    env = {"MERCARI_SHOPPER_MODEL": "claude-opus-5-6", "ANTHROPIC_API_KEY": "secret"}
    assert load_settings(env, model="other").model == "other"
    # The model in the environment is a Claude model, so Gemma must not inherit it.
    local = load_settings(env, provider="ollama")
    assert (local.provider, local.model) == ("ollama", "gemma4:latest")
