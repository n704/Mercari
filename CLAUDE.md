@AGENTS.md

## Claude Code specifics
- Project skills: `/spec`, `/implement`, `/verify` (in `.claude/skills/`). Built-ins worth using: `/code-review`, `/simplify`, `/security-review`.
- Subagents: `code-reviewer` (read-only review of a diff), `test-writer` (adds tests for a change).
- Edits are auto-formatted by `.claude/hooks/format.sh`.
- Personal, uncommitted notes go in `CLAUDE.local.md`.
