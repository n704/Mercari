"""Errors raised by the Mercari data layer.

Each class is a situation a caller handles differently, so later phases can
explain the failure without inspecting message text.
"""


class MercariError(Exception):
    """Base class: catch this to handle any data-layer failure."""


class MercariTimeoutError(MercariError):
    """The page or its data did not arrive in time. The only error worth retrying."""


class ListingNotFoundError(MercariError):
    """The listing does not exist or was removed."""


class BlockedError(MercariError):
    """Mercari refused the request. Callers must stop, not work around it."""


class FormatChangedError(MercariError):
    """Mercari's undocumented JSON no longer looks the way we expect."""


class BrowserUnavailableError(MercariError):
    """Chromium could not start, usually because it was never installed."""
