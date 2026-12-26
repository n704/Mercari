"""Spec 004 AC9, AC10, and AC15 to AC17: the command line."""

import io
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from conftest import FakeListingSource, ScriptedModel, call, make_listing, make_reply
from mercari_shopper import cli
from mercari_shopper.config import Settings
from mercari_shopper.errors import (
    BlockedError,
    BrowserUnavailableError,
    FormatChangedError,
    MercariError,
    MercariTimeoutError,
    ModelUnavailableError,
)
from mercari_shopper.providers.base import ModelReply, UserText

SEARCH = make_reply(call("search_mercari", keyword="x"))
OPEN = make_reply(call("get_item_details", item_id="m1"))
PRESENT = make_reply(
    call(
        "present_recommendations",
        budget_max_yen=None,
        picks=[{"item_id": "m1", "reasons": ["fits"], "drawbacks": []}],
        shortfall_reason="only one",
    )
)
PICKS = (SEARCH, OPEN, PRESENT)


class FakeMercari(FakeListingSource):
    closed = False

    def __enter__(self) -> "FakeMercari":
        return self

    def __exit__(self, *details: object) -> None:
        self.closed = True


class Setup:
    """`main` with a scripted model, made-up listings, and typed input."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.model = ScriptedModel()
        self.mercari = FakeMercari(make_listing("m1", name="Canon"))
        self.settings: list[Settings] = []
        self.typed: Iterator[str] = iter(())
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
        monkeypatch.setenv("MERCARI_SHOPPER_PROVIDER", "")
        monkeypatch.setenv("MERCARI_SHOPPER_MODEL", "")
        monkeypatch.setattr(cli, "MercariScraper", lambda: self.mercari)
        monkeypatch.setattr(cli, "create_model", self._create_model)
        monkeypatch.setattr("builtins.input", self._input)

    def _create_model(self, settings: Settings) -> ScriptedModel:
        self.settings.append(settings)
        return self.model

    def _input(self, prompt: str) -> str:
        try:
            return next(self.typed)
        except StopIteration:
            raise EOFError from None

    def replies(self, *replies: ModelReply | BaseException) -> None:
        self.model.replies = list(replies)


@pytest.fixture
def setup(monkeypatch: pytest.MonkeyPatch) -> Setup:
    return Setup(monkeypatch)


Capture = pytest.CaptureFixture[str]


def test_results_can_be_saved_on_windows(setup: Setup, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(saved, encoding="cp1252"))
    setup.mercari.listings = [make_listing("m1", name="カメラ")]
    setup.replies(*PICKS)
    assert cli.main(["a camera"]) == 0
    sys.stdout.flush()
    assert "カメラ" in saved.getvalue().decode("utf-8")


def test_one_request(setup: Setup, capsys: Capture) -> None:
    setup.replies(*PICKS)
    assert cli.main(["find", "x"]) == 0  # quotes are optional
    assert setup.model.seen[0] == [UserText("find x")]
    output = capsys.readouterr()
    assert "1. Canon" in output.out
    assert "Searching: x" in output.err
    assert "Tokens" not in output.err
    assert setup.mercari.closed


def test_question_says_how_to_reply(setup: Setup, capsys: Capture) -> None:
    setup.replies(make_reply("What kind?"))
    assert cli.main(["something nice"]) == 0
    output = capsys.readouterr()
    assert "What kind?" in output.out
    assert "python main.py" in output.err


@pytest.mark.parametrize("ending", [["exit"], [""], []], ids=["exit", "empty line", "Ctrl+D"])
def test_conversation(setup: Setup, capsys: Capture, ending: list[str]) -> None:
    setup.replies(make_reply("What kind?"), *PICKS)
    setup.typed = iter(["something nice", "a camera", *ending])
    assert cli.main([]) == 0
    asked = [m for m in setup.model.seen[1] if isinstance(m, UserText)]
    assert asked == [UserText("something nice"), UserText("a camera")]
    output = capsys.readouterr()
    assert "1. Canon" in output.out
    assert "Leave the line empty to quit." in output.err.splitlines()


def test_verbose_shows_tokens(setup: Setup, capsys: Capture) -> None:
    setup.replies(*PICKS)
    cli.main(["--verbose", "x"])
    assert "30 input, 300 read from cache" in capsys.readouterr().err


ERRORS: list[tuple[Exception, str]] = [
    (BlockedError("HTTP 403"), "refused"),
    (BrowserUnavailableError("Run: playwright install"), "playwright install"),
    (FormatChangedError("no field"), "have changed"),
    (MercariTimeoutError("https://..."), "too long"),
    (MercariError("HTTP 500"), "Could not read"),
]


def fail_mercari(setup: Setup, error: Exception) -> None:
    setup.mercari.error = error
    # A search timeout goes back to the model first, so it must fail outside a tool.
    if isinstance(error, MercariTimeoutError):
        setup.replies(error)
    else:
        setup.replies(SEARCH, make_reply("Hello"))


@pytest.mark.parametrize(("error", "hint"), ERRORS)
def test_failures_are_explained(setup: Setup, capsys: Capture, error: Exception, hint: str) -> None:
    fail_mercari(setup, error)
    assert cli.main(["x"]) == 1
    output = capsys.readouterr()
    assert hint in output.err
    assert "Traceback" not in output.err
    assert setup.mercari.closed


def test_missing_key_is_reported_first(
    setup: Setup, capsys: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert cli.main(["x"]) == 1
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().err
    assert setup.settings == []


def test_conversation_survives_a_passing_problem(setup: Setup, capsys: Capture) -> None:
    setup.replies(ModelUnavailableError("Rate limit reached."), *PICKS)
    setup.typed = iter(["x", "x again"])
    assert cli.main([]) == 0
    output = capsys.readouterr()
    assert "Rate limit reached." in output.err
    assert "1. Canon" in output.out


def test_conversation_stops_when_blocked(setup: Setup) -> None:
    setup.replies(SEARCH)
    setup.mercari.error = BlockedError("HTTP 403")
    setup.typed = iter(["x", "y"])
    assert cli.main([]) == 1
    assert next(setup.typed) == "y"  # never asked


def test_ctrl_c(setup: Setup, capsys: Capture) -> None:
    setup.replies(KeyboardInterrupt())
    assert cli.main(["x"]) == 130
    assert setup.mercari.closed
    assert "Stopped." in capsys.readouterr().err


def test_options_override_settings(setup: Setup) -> None:
    setup.replies(*PICKS)
    cli.main(["--provider", "ollama", "--model", "other", "x"])
    assert (setup.settings[0].provider, setup.settings[0].model) == ("ollama", "other")


def test_main_file_starts_from_any_folder(tmp_path: Path) -> None:
    main = Path(__file__).parents[1] / "main.py"
    result = subprocess.run(
        [sys.executable, str(main), "--help"], cwd=tmp_path, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert "--provider" in result.stdout
