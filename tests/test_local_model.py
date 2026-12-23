"""Spec 003 AC13: a real local model drives the loop. Run: pytest -m local

Needs Ollama with gemma4. Listings are fixed, so Mercari is not involved.
"""

import pytest

from conftest import FakeListingSource, make_listing
from mercari_shopper.agent import ShoppingAgent
from mercari_shopper.config import load_settings
from mercari_shopper.llm import MessagesApiModel
from mercari_shopper.tools import Toolbox

pytestmark = pytest.mark.local


def test_gemma_finishes_with_valid_picks() -> None:
    source = FakeListingSource(
        make_listing("m1", name="SONY WF-C510 ワイヤレスイヤホン", price_yen=6800),
        make_listing("m2", name="SONY LinkBuds S ワイヤレスイヤホン", price_yen=9800),
        make_listing("m3", name="SONY WF-1000XM4 ワイヤレスイヤホン", price_yen=9500),
        make_listing("m4", name="SONY WF-C700N ワイヤレスイヤホン", price_yen=7000),
    )
    model = MessagesApiModel.from_settings(load_settings({"MERCARI_SHOPPER_PROVIDER": "ollama"}))
    reply = ShoppingAgent(model, Toolbox.for_source(source)).ask(
        "Find me Sony wireless earbuds under 10,000 yen."
    )
    assert reply.recommendations is not None, reply.message
    assert reply.recommendations.budget_max_yen == 10_000
