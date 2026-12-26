"""Spec 004 AC20: Claude works with an API key or with an `ant auth login` sign-in."""

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from api_server import ApiServer, messages_api_reply, running_server
from mercari_shopper.errors import ConfigurationError, ModelUnavailableError
from mercari_shopper.providers import claude
from mercari_shopper.providers.base import UserText

HELLO = UserText("hello")


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[ApiServer]:
    with running_server() as server:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
        server.replies = [
            messages_api_reply({"type": "text", "text": "hi"}, stop="end_turn"),
        ]
        yield server


def sign_in(folder: Path, url: str, **credentials: Any) -> None:
    """Write the files that `ant auth login` leaves behind."""
    files = {
        "configs": {
            "base_url": url,
            "authentication": {"type": "user_oauth", "client_id": "test-client"},
        },
        "credentials": {"access_token": "sign-in-token", **credentials},
    }
    for name, content in files.items():
        (folder / name).mkdir(parents=True, mode=0o700)
        path = folder / name / "default.json"
        path.write_text(json.dumps(content), encoding="utf-8")
        path.chmod(0o600)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "anthropic"  # where conftest points the SDK


def in_an_hour() -> int:
    return int(time.time()) + 3600


def test_uses_the_sign_in_without_a_key(api: ApiServer, folder: Path) -> None:
    sign_in(folder, api.url, refresh_token="r", expires_at=in_an_hour())
    assert claude.create("claude-sonnet-5-6", None).reply("prompt", [], [HELLO]).text == "hi"
    assert api.headers["authorization"] == "Bearer sign-in-token"


def test_a_key_wins_over_the_sign_in(api: ApiServer, folder: Path) -> None:
    sign_in(folder, api.url, refresh_token="r", expires_at=in_an_hour())
    claude.create("claude-sonnet-5-6", "my-key").reply("prompt", [], [HELLO])
    assert "my-key" in json.dumps(api.headers)
    assert "sign-in-token" not in json.dumps(api.headers)


def test_no_key_and_no_sign_in(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("ANTHROPIC_CONFIG_DIR")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    with pytest.raises(ConfigurationError, match="ant auth login"):
        claude.create("claude-sonnet-5-6", None)


def test_broken_sign_in_files(folder: Path) -> None:
    (folder / "configs").mkdir(parents=True, mode=0o700)
    (folder / "configs" / "default.json").write_text("not json", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="ant auth login"):
        claude.create("claude-sonnet-5-6", None)


@pytest.mark.parametrize("refresh", [{}, {"refresh_token": "too-old"}])
def test_expired_sign_in(api: ApiServer, folder: Path, refresh: dict[str, str]) -> None:
    """With nothing to renew it, or when the server refuses to renew it."""
    sign_in(folder, api.url, expires_at=1, **refresh)
    api.status = 400
    with pytest.raises(ModelUnavailableError, match="ant auth login"):
        claude.create("claude-sonnet-5-6", None).reply("prompt", [], [HELLO])
