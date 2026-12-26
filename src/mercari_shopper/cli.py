"""The command line: one request, or a conversation."""

import argparse
import io
import sys
from collections.abc import Sequence

from mercari_shopper.agent import ShoppingAgent
from mercari_shopper.config import create_model, load_settings
from mercari_shopper.errors import (
    AgentError,
    BlockedError,
    BrowserUnavailableError,
    ConfigurationError,
    FormatChangedError,
    MercariError,
    MercariTimeoutError,
)
from mercari_shopper.interfaces import ListingSource
from mercari_shopper.providers import PROVIDERS
from mercari_shopper.providers.base import ChatModel
from mercari_shopper.render import Terminal
from mercari_shopper.scraper import MercariScraper
from mercari_shopper.tools import Toolbox

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_INTERRUPTED = 130  # the usual code for Ctrl+C

# Trying again in the same conversation can't help with these.
_FATAL = (BlockedError, BrowserUnavailableError, FormatChangedError, ConfigurationError)


class App:
    """Runs requests and shows the results. Knows nothing about providers or browsers."""

    def __init__(
        self, model: ChatModel, source: ListingSource, terminal: Terminal, verbose: bool = False
    ) -> None:
        self._agent = ShoppingAgent(model, Toolbox.for_source(source), on_event=terminal.show_event)
        self._terminal = terminal
        self._verbose = verbose

    def run_once(self, request: str) -> None:
        if not self._answer(request):
            self._terminal.show_note("\nTo reply, start a conversation: python main.py")

    def converse(self) -> None:
        """Answer requests until the user leaves. Each one can refer to earlier ones."""
        self._terminal.show_note(
            "What are you looking for on Mercari? Ask in English or Japanese.\n"
            "Leave the line empty to quit."
        )
        while True:
            try:
                request = input("\n> ").strip()
            except EOFError:  # Ctrl+D
                return
            if request.lower() in ("", "exit", "quit"):
                return
            try:
                self._answer(request)
            except _FATAL:
                raise
            except (AgentError, MercariError) as error:
                self._terminal.show_error(explain(error))

    def _answer(self, request: str) -> bool:
        """Show the reply to one request. Returns whether it contains recommendations."""
        self._terminal.use_language_of(request)
        with self._terminal.working():
            reply = self._agent.ask(request)
        self._terminal.show_reply(reply)
        if self._verbose:
            self._terminal.show_usage(reply.usage)
        return reply.recommendations is not None


def explain(error: AgentError | MercariError) -> str:
    """What happened, for the user. Data-layer messages are written for developers."""
    if isinstance(error, (AgentError, BrowserUnavailableError)):
        return str(error)
    if isinstance(error, MercariTimeoutError):
        return "Mercari took too long to answer. Please try again."
    if isinstance(error, BlockedError):
        return "Mercari refused the request, so the search was stopped. Please try again later."
    if isinstance(error, FormatChangedError):
        return "Mercari's pages have changed, so this app can no longer read them."
    return "Could not read from Mercari. Please try again later."


def main(arguments: Sequence[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    _use_utf8()
    terminal = Terminal()
    try:
        # Settings first, so that a missing key is reported before anything starts.
        model = create_model(load_settings(provider=options.provider, model=options.model))
        with MercariScraper() as mercari:
            app = App(model, mercari, terminal, options.verbose)
            request = " ".join(options.request).strip()
            if request:
                app.run_once(request)
            else:
                app.converse()
    except KeyboardInterrupt:
        terminal.show_note("\nStopped.")
        return EXIT_INTERRUPTED
    except (AgentError, MercariError) as error:
        terminal.show_error(explain(error))
        return EXIT_FAILED
    return EXIT_OK


def _use_utf8() -> None:
    """Windows saves output in an older encoding that can't hold Japanese names."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py", description="Find the best listings on Mercari Japan for what you want."
    )
    parser.add_argument(
        "request", nargs="*", help="what you want to buy; leave out to start a conversation"
    )
    parser.add_argument("--provider", choices=list(PROVIDERS), help="which model provider to use")
    parser.add_argument("--model", help="a different model from that provider")
    parser.add_argument("--verbose", action="store_true", help="also show token usage")
    return parser


if __name__ == "__main__":
    sys.exit(main())
