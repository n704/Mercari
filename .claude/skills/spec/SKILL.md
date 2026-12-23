---
name: spec
description: Turn a feature idea, bug report, or ticket into a written spec with testable acceptance criteria and an implementation task list, saved to docs/specs/. Use before any non-trivial change, or when the user runs /spec.
---

# /spec — write a spec before code

`$ARGUMENTS` is the idea, ticket text, or issue link. If empty, ask what we're building.

1. **Understand.** Read the code the change touches (search, don't guess). Read `AGENTS.md` and related specs/ADRs in `docs/`.
2. **Clarify.** Ask only questions whose answers change the design (max ~4). State remaining assumptions explicitly.
3. **Write** `docs/specs/NNN-<slug>.md` from `docs/specs/_template.md` (NNN = next number, zero-padded).
   - Acceptance criteria must be checkable by a test or a command.
   - Tasks: small, ordered, each independently verifiable, each names the files it touches and the test that proves it.
   - Call out risks, migrations, and anything irreversible.
4. **Stop for approval.** Show the summary + task list and ask the user to approve or edit. Don't write code in this skill.
