"""Command line for the evals. Run: .venv/bin/python -m evals --help"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from evals.cases import CASES
from evals.report import describe, meets_bar, save, summarise
from evals.runner import CaseResult, run_case
from mercari_shopper.config import load_settings
from mercari_shopper.errors import AgentError
from mercari_shopper.llm import MessagesApiModel


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the shopping agent on fixed listings.")
    parser.add_argument("--case", action="append", choices=[case.name for case in CASES])
    parser.add_argument("--trials", type=int, default=1, help="runs per case (default: 1)")
    args = parser.parse_args()
    cases = [case for case in CASES if not args.case or case.name in args.case]

    results: list[CaseResult] = []
    try:
        settings = load_settings()
        model = MessagesApiModel.from_settings(settings)
        for case in cases:
            for _ in range(args.trials):
                results.append(run_case(case, model))
                print(describe(results[-1]), flush=True)
    except AgentError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 2
    finally:
        # Keep finished runs even if a later one fails: they took time or money.
        if results:
            print(f"\n{summarise(settings.model, results)}")
            print(f"Saved:   {save(settings.model, results)}")
    return 0 if meets_bar(results) else 1


if __name__ == "__main__":
    sys.exit(main())
