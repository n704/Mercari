---
name: implement
description: Implement an approved spec from docs/specs/ task by task, with tests and verification after each task. Use when the user runs /implement or asks to build an approved spec.
---

# /implement — build an approved spec

`$ARGUMENTS` is a spec path or number (e.g. `003`). If empty, use the most recent spec with `Status: approved`; if none, tell the user to run `/spec` first.

For each unchecked task in the spec, in order:
1. Re-read the task and the files it touches.
2. Write or update the test first when practical; confirm it fails for the right reason.
3. Make the smallest change that satisfies the task. Match existing style.
4. Run the targeted test, then `/verify` scope for touched areas. Fix until green — never delete, skip, or loosen a test to pass.
5. Tick the task in the spec (`- [x]`) and add a one-line note if something deviated from plan.

Rules:
- If a task turns out wrong or much bigger than planned, **stop and propose a spec change** rather than improvising.
- Don't commit unless the user asked; when they have, one commit per task with a why-focused message.
- At the end: run full `/verify`, then delegate a review to the `code-reviewer` subagent, and report what changed, what's verified, and any open questions. Set the spec's `Status: done` only when all criteria are met.
