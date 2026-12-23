"""Spec 003 AC1 and AC9: the real SDK against a local stand-in for the API."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer
from typing import Any

import pytest

from conftest import make_reply, text
from mercari_shopper import llm
from mercari_shopper.config import Provider, Settings
from mercari_shopper.errors import AgentError, ModelReplyError, ModelUnavailableError
from mercari_shopper.llm import MessagesApiModel

CLAUDE = Settings(Provider.ANTHROPIC, "claude-sonnet-5-6", "real-key")
GEMMA = Settings(Provider.OLLAMA, "gemma4:latest")


class ApiServer(ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.status = 200
        self.headers: dict[str, str] = {}
        self.body: dict[str, Any] = {}

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


class _Handler(BaseHTTPRequestHandler):
    server: ApiServer

    def do_POST(self) -> None:
        self.server.headers = {k.lower(): v for k, v in self.headers.items()}
        self.server.body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        if self.server.status == 200:
            payload = make_reply(text("hi")).model_dump_json()
        else:
            payload = json.dumps({"type": "error", "error": {"type": "x", "message": "bad"}})
        self.send_response(self.server.status)
        self.send_header("content-type", "application/json")
        self.send_header("x-should-retry", "false")  # keeps the tests fast
        self.end_headers()
        self.wfile.write(payload.encode())

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[ApiServer]:
    with ApiServer() as server:
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
        monkeypatch.setattr(llm, "OLLAMA_URL", server.url)
        yield server
        server.shutdown()


def ask(settings: Settings) -> Any:
    model = MessagesApiModel.from_settings(settings)
    return model.reply("prompt", [], [{"role": "user", "content": "hello"}])


def test_claude_request(api: ApiServer) -> None:
    assert ask(CLAUDE).content[0].text == "hi"
    assert api.headers["authorization"] == "Bearer real-key"
    assert api.body["model"] == "claude-sonnet-5-6"
    assert api.body["system"][0]["cache_control"] == {"type": "ephemeral"}
    # These would be rejected by this model.
    assert not {"temperature", "tool_choice", "thinking"} & api.body.keys()


def test_local_model_never_receives_real_credentials(
    api: ApiServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "real-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "real-token")
    ask(GEMMA)
    assert api.body["model"] == "gemma4:latest"
    assert api.headers["authorization"] == "Bearer ollama"
    assert "real-" not in json.dumps(api.headers)


@pytest.mark.parametrize(
    ("status", "error", "hint"),
    [
        (400, ModelReplyError, "refused"),
        (401, ModelUnavailableError, "ANTHROPIC_API_KEY"),
        (404, ModelUnavailableError, "MERCARI_SHOPPER_MODEL"),
        (429, ModelUnavailableError, "Rate limit"),
        (500, ModelUnavailableError, "later"),
    ],
)
def test_api_errors_are_explained(
    api: ApiServer, status: int, error: type[AgentError], hint: str
) -> None:
    api.status = status
    with pytest.raises(error, match=hint):
        ask(CLAUDE)


def test_ollama_not_running(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "OLLAMA_URL", "http://127.0.0.1:9")  # nothing listens here
    with pytest.raises(ModelUnavailableError, match="Is Ollama running"):
        ask(GEMMA)
