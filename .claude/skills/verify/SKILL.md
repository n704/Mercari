---
name: verify
description: Run the project's format check, lint, typecheck, and tests, and fix failures caused by the current change. Use before declaring any change done, before commits, or when the user runs /verify.
---

# /verify — prove the change works

Run in order, stopping to fix at the first failure (commands from `AGENTS.md` → Commands):

1. `.venv/bin/ruff format --check .`
2. `.venv/bin/ruff check .`
3. `.venv/bin/mypy`
4. `.venv/bin/pytest` (offline; live tests are excluded by default)

If the change touches `scraper` code, also run `.venv/bin/pytest -m live` (hits the real Mercari site; run it once, not in a loop).

Then:
- Fix failures caused by the current change. For pre-existing failures, report them; don't silently fix unrelated code.
- Never make a check pass by skipping, deleting, or loosening it (`skip`, `xfail`, `@ts-ignore`, `# noqa`, lowered thresholds) without the user's explicit OK.
- If the change has user-visible behaviour, also exercise it for real (run the app / call the endpoint / use the `run` skill) — tests passing is not the same as the feature working.
- Report: each check → pass/fail, plus anything not verified.
