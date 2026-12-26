"""Claude, through Anthropic's API. The default, and what the prompt is written for."""

import anthropic

from mercari_shopper.errors import ConfigurationError
from mercari_shopper.providers._messages_api import Hints, MessagesApiModel
from mercari_shopper.providers.base import ChatModel

DEFAULT_MODEL = "claude-sonnet-5-6"
KEY_VARIABLE = "ANTHROPIC_API_KEY"

_SIGN_IN = f"Run: ant auth login. Or set {KEY_VARIABLE} in .env."
_HINTS = Hints(
    unreachable="Check your internet connection.",
    rejected_key=f"Sign in again with: ant auth login. If you use a key, check {KEY_VARIABLE}.",
    unknown_model="Check MERCARI_SHOPPER_MODEL.",
)


def create(model: str, api_key: str | None) -> ChatModel:
    """Use the key if there is one, otherwise the sign-in saved by `ant auth login`.

    The SDK finds and renews that sign-in by itself, so `ant` is never run from here.
    """
    try:
        client = anthropic.Anthropic(api_key=api_key)
    except anthropic.CredentialsError as error:
        raise ConfigurationError(f"The saved Claude sign-in can't be used. {_SIGN_IN}") from error
    # Without credentials the SDK would only fail at the first request, after
    # the browser has started.
    if not (client.api_key or client.auth_token or client.credentials):
        raise ConfigurationError(f"Claude needs a sign-in or an API key. {_SIGN_IN}")
    return MessagesApiModel(client, model, _HINTS)
