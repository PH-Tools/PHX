"""Read the repository's source as syntax trees, for the rule checks in this folder."""

from __future__ import annotations

import ast
import functools
import pathlib
import subprocess
from collections.abc import Iterator

REPO = pathlib.Path(__file__).resolve().parents[2]
PACKAGE = REPO / "PHX"
SHIM = PACKAGE / "run.py"


@functools.cache
def tracked_files() -> tuple[str, ...]:
    """Every file git tracks, plus new files not yet added; without files deleted from the working copy."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split("\0")
    return tuple(sorted({name for name in listed if name and (REPO / name).is_file()}))


def modules(folder: pathlib.Path = PACKAGE) -> list[pathlib.Path]:
    return sorted(p for p in folder.rglob("*.py") if "__pycache__" not in p.parts)


@functools.cache
def tree(path: pathlib.Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def where(path: pathlib.Path, node: ast.AST) -> str:
    shown = path.relative_to(REPO) if path.is_relative_to(REPO) else path.name
    return f"{shown}:{getattr(node, 'lineno', 1)}"


def imported_modules(module: ast.Module) -> Iterator[tuple[ast.AST, str]]:
    """Each imported dotted name; 'from PHX import xl' gives 'PHX.xl'. Includes imports inside functions."""
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node, alias.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                yield node, f"{node.module}.{alias.name}"
