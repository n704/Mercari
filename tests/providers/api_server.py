"""A local stand-in for a model provider's HTTP API."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer
from typing import Any


class ApiServer(ThreadingTCPServer):
    """Replays `replies` in order and records every request."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.status = 200
        self.replies: list[dict[str, Any]] = []
        self.headers: dict[str, str] = {}  # of the last request
        self.bodies: list[dict[str, Any]] = []

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


class _Handler(BaseHTTPRequestHandler):
    server: ApiServer

    def do_POST(self) -> None:
        self.server.headers = {k.lower(): v for k, v in self.headers.items()}
        body = self.rfile.read(int(self.headers["content-length"]))
        self.server.bodies.append(json.loads(body))
        if self.server.status == 200:
            payload = self.server.replies.pop(0)
        else:
            payload = {"type": "error", "error": {"type": "x", "message": "bad"}}
        self.send_response(self.server.status)
        self.send_header("content-type", "application/json")
        self.send_header("x-should-retry", "false")  # keeps the tests fast
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def log_message(self, format: str, *args: Any) -> None:
        pass


@contextmanager
def running_server() -> Iterator[ApiServer]:
    with ApiServer() as server:
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        yield server
        server.shutdown()


def messages_api_reply(*blocks: dict[str, Any], stop: str) -> dict[str, Any]:
    """A reply in the format of the Messages API, used by Claude and Ollama."""
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "fake",
        "content": list(blocks),
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100},
    }
