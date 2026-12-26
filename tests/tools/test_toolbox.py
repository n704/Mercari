"""AC1 and AC12 to AC14: definitions, and which failures reach the model."""

import json
from typing import Any

import pytest

from conftest import FakeListingSource, make_listing
from mercari_shopper.errors import (
    BlockedError,
    BrowserUnavailableError,
    FormatChangedError,
    ListingNotFoundError,
    MercariError,
    MercariTimeoutError,
    PageLoadError,
)
from mercari_shopper.tools import Toolbox

SEARCH = ("search_mercari", {"keyword": "x"})
DETAILS = ("get_item_details", {"item_id": "m1"})


def object_schemas(schema: Any) -> list[dict[str, Any]]:
    """Every object schema inside `schema`, however deeply nested."""
    if isinstance(schema, list):
        return [found for part in schema for found in object_schemas(part)]
    if not isinstance(schema, dict):
        return []
    nested = [found for part in schema.values() for found in object_schemas(part)]
    return [schema, *nested] if schema.get("type") == "object" else nested


def test_definitions() -> None:
    definitions = Toolbox.for_source(FakeListingSource()).definitions()
    assert [d.name for d in definitions] == [
        "search_mercari",
        "get_item_details",
        "present_recommendations",
    ]
    for definition in definitions:
        assert definition.description
        schemas = object_schemas(definition.input_schema)
        assert schemas
        assert all(schema["additionalProperties"] is False for schema in schemas)


def test_definitions_have_no_references() -> None:
    definitions = Toolbox.for_source(FakeListingSource()).definitions()
    text = json.dumps([d.input_schema for d in definitions])
    assert "$ref" not in text
    assert "$defs" not in text
    assert '"drawbacks"' in text  # the nested part is still there


def test_definitions_are_identical_every_time() -> None:
    # Compared as text, because dicts are equal even if their order differs.
    first, second = (str(Toolbox.for_source(FakeListingSource()).definitions()) for _ in range(2))
    assert first == second


@pytest.mark.parametrize(
    ("name", "tool_input", "hint"),
    [
        ("buy_item", {}, "search_mercari"),
        ("search_mercari", {}, "keyword"),
        ("search_mercari", {"keyword": "  "}, "keyword"),
        ("search_mercari", {"keyword": "x", "price_min": 2, "price_max": 1}, "price_min"),
        ("search_mercari", {"keyword": "x", "price_max": -1}, "price_max"),
        ("search_mercari", {"keyword": "x", "conditions": ["mint"]}, "conditions"),
        ("search_mercari", {"keyword": "x", "color": "red"}, "color"),
        ("search_mercari", "not an object", "Invalid input"),
        ("get_item_details", {}, "item_id"),
        ("present_recommendations", {"picks": []}, "budget_max_yen"),
    ],
)
def test_invalid_calls_say_what_to_fix(name: str, tool_input: object, hint: str) -> None:
    source = FakeListingSource()
    result = Toolbox.for_source(source).run(name, tool_input)
    assert result.is_error
    assert hint in result.content
    assert source.queries == []


def run_with_failure(call: tuple[str, dict[str, str]], error: MercariError) -> Any:
    source = FakeListingSource(make_listing())
    toolbox = Toolbox.for_source(source)
    toolbox.run(*SEARCH)
    source.error = error
    return toolbox.run(*call)


@pytest.mark.parametrize(
    ("call", "error"),
    [
        (SEARCH, MercariTimeoutError()),
        (DETAILS, MercariTimeoutError()),
        (DETAILS, PageLoadError()),
        (DETAILS, ListingNotFoundError()),
        (DETAILS, FormatChangedError()),
    ],
)
def test_recoverable_failures_give_a_next_step(
    call: tuple[str, dict[str, str]], error: MercariError
) -> None:
    result = run_with_failure(call, error)
    assert result.is_error
    assert "Try" in result.content or "Open a different one" in result.content


@pytest.mark.parametrize(
    ("call", "error"),
    [
        (SEARCH, BlockedError()),
        (DETAILS, BlockedError()),
        (SEARCH, BrowserUnavailableError()),
        (DETAILS, BrowserUnavailableError()),
        (SEARCH, FormatChangedError()),
        (SEARCH, PageLoadError()),
    ],
)
def test_other_failures_stop_the_run(call: tuple[str, dict[str, str]], error: MercariError) -> None:
    with pytest.raises(type(error)):
        run_with_failure(call, error)
