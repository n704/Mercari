"""AC11: fixtures must not identify real people, shops, or listings."""

import json
from collections.abc import Iterator
from typing import Any

import pytest

from conftest import FIXTURES

FILES = sorted(FIXTURES.glob("*.json"))
FAKE_PREFIXES = ("m000000", "FakeShopsProduct", "テスト")
IDENTIFYING_KEYS = {"sellerId", "seller_id", "buyerId", "shopId", "shopName", "photos", "comments"}


def walk(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


def test_fixtures_exist() -> None:
    assert FILES


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.stem)
def test_fixture_is_anonymous(path: Any) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    for node in walk(data):
        assert not IDENTIFYING_KEYS & node.keys()
        assert set(node.get("seller", {})) <= {"star_rating_score", "num_ratings", "ratings"}
        assert set(node.get("shop", {}) or {}) <= {"shopStats"}
    # Listings themselves (as opposed to nested brands and areas) use fake names and IDs.
    for listing in data.get("items") or [data.get("data", data)]:
        for key in ("id", "name", "displayName", "description"):
            assert key not in listing or listing[key].startswith(FAKE_PREFIXES)
