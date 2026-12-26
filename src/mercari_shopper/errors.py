"""Errors raised by the Mercari data layer and by the agent.

Each class is a situation a caller handles differently, so later phases can
explain the failure without inspecting message text.
"""


class MercariError(Exception):
    """Base class: catch this to handle any data-layer failure."""


class MercariTimeoutError(MercariError):
    """The page or its data did not arrive in time. The only error worth retrying."""


class ListingNotFoundError(MercariError):
    """The listing does not exist or was removed."""


class PageLoadError(MercariError):
    """One page failed to load: a server error, a dropped connection, or a browser crash."""


class BlockedError(MercariError):
    """Mercari refused the request. Callers must stop, not work around it."""


class FormatChangedError(MercariError):
    """Mercari's undocumented JSON no longer looks the way we expect."""


class BrowserUnavailableError(MercariError):
    """Chromium could not start, usually because it was never installed."""


class AgentError(Exception):
    """Base class for failures of the agent itself. Messages are written for the user."""


class ConfigurationError(AgentError):
    """A setting is missing or wrong."""


class ModelUnavailableError(AgentError):
    """The model can't be reached or refuses all requests, such as a rejected API key."""


class ModelReplyError(AgentError):
    """The model answered, but the reply can't be used, such as one that was cut off."""


class TurnLimitError(AgentError):
    """The model kept calling tools without reaching an outcome."""
