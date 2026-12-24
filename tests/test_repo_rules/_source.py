"""Read the repository's source as syntax trees, for the rule checks in this folder."""

from __future__ import annotations

import ast
import functools
import pathlib
import subprocess
from collections.abc import Iterator

REPO = pathlib.Path(__file__).resolve().parents[2]
PACKAGE = REPO / "PHX"
# -- What Rhino's IronPython 2.7 loads: the shim, and the one PHX module it imports.
SHIM = PACKAGE / "run.py"
IRONPYTHON_FILES = (SHIM, PACKAGE / "_phpp_messages.py")
NOT_SOURCE = {"_private", "plans", "build", "dist", "__pycache__"}


def _is_ignored(folder: str) -> bool:
    return folder in NOT_SOURCE or folder.endswith(".egg-info") or (folder.startswith(".") and folder != ".github")


@functools.cache
def tracked_files() -> tuple[str, ...]:
    """Every file git tracks, plus new files not yet added; without files deleted from the working copy.

    In a source archive, which has no git data, every file outside hidden and ignored folders.
    """
    if not (REPO / ".git").exists():
        found = (p.relative_to(REPO) for p in REPO.rglob("*") if p.is_file())
        return tuple(sorted(p.as_posix() for p in found if not any(_is_ignored(part) for part in p.parts[:-1])))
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


def imported_modules(path: pathlib.Path, module: ast.Module) -> Iterator[tuple[ast.AST, str]]:
    """Each imported dotted name: 'from PHX import xl' gives 'PHX.xl', and so does 'from .. import xl'.

    Includes imports inside functions.
    """
    folders = path.parent.parts
    package = folders[len(folders) - 1 - folders[::-1].index("PHX") :] if "PHX" in folders else ()
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node, alias.name
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else ()
            for alias in node.names:
                yield node, ".".join([*base, *([node.module] if node.module else []), alias.name])
