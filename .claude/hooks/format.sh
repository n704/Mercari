#!/usr/bin/env bash
# PostToolUse hook: format the Python file Claude just edited.
# Never blocks: always exits 0 so a missing formatter can't break the agent loop.
input="$(cat)"
file="$(printf '%s' "$input" | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("tool_input",{}).get("file_path",""))' 2>/dev/null)"
[ -n "$file" ] && [ -f "$file" ] || exit 0
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
case "$file" in
  *.py) [ -x .venv/bin/ruff ] && .venv/bin/ruff format "$file" >/dev/null 2>&1 ;;
esac
exit 0
