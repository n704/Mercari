"""The memory shared by the tools: what counts as found, opened, and still allowed."""

from conftest import make_listing
from mercari_shopper.tools.session import ShoppingSession


def test_opens_are_limited_per_request() -> None:
    session = ShoppingSession(max_opens=2)
    assert [session.use_open() for _ in range(3)] == [True, True, False]

    session.start_request()
    assert session.use_open()


def test_new_request_keeps_found_items_but_forgets_opened_ones() -> None:
    session = ShoppingSession()
    listing = make_listing()
    session.remember_found([listing])
    session.remember_opened(listing)

    session.start_request()

    assert session.found("m1") == listing
    assert session.opened("m1") is None  # it may have sold since
