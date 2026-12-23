"""Shared test helpers."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def load_fixture() -> Callable[[str], Any]:
    """Return a fresh copy each time, so tests can modify it freely."""
    return lambda name: json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


class FakePageLoader:
    """A `PageLoader` that replays outcomes: data to return, or errors to raise."""

    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.loaded: list[tuple[str, Callable[[str], bool]]] = []
        self.closed = False

    def load_json(self, page_url: str, is_data_url: Callable[[str], bool]) -> Any:
        self.loaded.append((page_url, is_data_url))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def close(self) -> None:
        self.closed = True
