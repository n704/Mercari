"""AC2: invalid searches are rejected before reaching Mercari."""

from typing import Any

import pytest
from pydantic import ValidationError

from mercari_shopper.models import SearchQuery


@pytest.mark.parametrize(
    "fields",
    [
        {"keyword": ""},
        {"keyword": "   "},
        {"keyword": "カメラ", "price_min": -1},
        {"keyword": "カメラ", "price_max": -1},
        {"keyword": "カメラ", "price_min": 2000, "price_max": 1000},
        {"keyword": "カメラ", "conditions": [7]},
        {"keyword": "カメラ", "max_price": 1000},  # misspelled filter
    ],
)
def test_invalid_query_is_rejected(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SearchQuery(**fields)


def test_equal_price_bounds_are_allowed() -> None:
    assert SearchQuery(keyword=" カメラ ", price_min=1000, price_max=1000).keyword == "カメラ"
