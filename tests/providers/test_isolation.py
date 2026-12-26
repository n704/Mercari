"""Spec 004 AC1: only the adapters may know a provider's SDK."""

import ast
from pathlib import Path

ROOT = Path(__file__).parents[2]
SDKS = {"anthropic", "openai", "ollama"}


def imported_packages(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found


def test_only_adapters_import_an_sdk() -> None:
    files = [*(ROOT / "src").rglob("*.py"), *(ROOT / "evals").rglob("*.py"), *ROOT.glob("*.py")]
    users = {path for path in files if imported_packages(path) & SDKS}
    assert users
    assert {path.parent.name for path in users} == {"providers"}
