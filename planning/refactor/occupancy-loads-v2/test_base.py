"""The starting base holds the problem and no design, and carries nothing of the earlier attempt.

Run it from the repository root:  python -m pytest planning/refactor/occupancy-loads-v2

A failure names the file, the line and the word. Reword the line to state a fact about today, or remove it. When the
design work begins this test has to change: say so in the commit that changes it.
"""

from __future__ import annotations

import json
import pathlib
import re

BASE = pathlib.Path(__file__).resolve().parent
DOCS = sorted(BASE.glob("*.md"))
SPECS = sorted((BASE / "bench" / "scenarios").glob("*.json")) + [BASE / "bench" / "facts.json"]

# -- Words of the earlier attempt's design. Today's component names ("Set Dwelling", "Add Process Equipment") pass.
EARLIER_DESIGN = [
    r"count[ _]basis",
    r"served[ _]rooms",
    r"\bSET\b",
    r"\bADD\b",
    r"one holder",
    r"one writer",
    r"format 3",
    r"\bregistry\b",
    r"participation",
    r"activity category",
    r"generate_people",
    r"resident[ _]override",
    r"unit[ _]mix",
    r"\bDECISIONS\b|\bACCEPTANCE\b",
    r"\bvariant [ABC]\b",
    r"\bfrozen\b",
]
# -- Ids of the earlier attempt's decisions, cases, questions and findings. Checked in the documents only: the bench
# -- names its dwellings D1 and D2.
EARLIER_IDS = [r"\b[DA]\d{1,2}[a-z]?\b", r"\b[RF]\d{1,2}\b"]
# -- Words that turn a statement of the problem into advice.
ADVICE = [r"\bshould\b", r"\brecommend\w*", r"\bpropos\w*", r"\bought to\b", r"\bthe fix\b", r"\bwe will\b"]
OLD_FOLDER = "occupancy-and-appliances"


def _lines(path: pathlib.Path) -> list[tuple[int, str]]:
    """The lines to check. A quoted line is the maintainer's own words, so it is left alone."""
    kept = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.lstrip().startswith(">"):
            kept.append((number, line))
    return kept


def _hits(paths: list[pathlib.Path], patterns: list[str], ignore_case: bool) -> list[str]:
    flags = re.IGNORECASE if ignore_case else 0
    found = []
    for path in paths:
        for number, line in _lines(path):
            for pattern in patterns:
                match = re.search(pattern, line, flags)
                if match:
                    found.append(f"{path.relative_to(BASE)}:{number} '{match.group(0)}'")
    return found


def test_no_word_of_the_earlier_design():
    found = _hits(DOCS + SPECS, EARLIER_DESIGN, ignore_case=False) + _hits(DOCS, EARLIER_IDS, ignore_case=False)
    assert not found, "These lines use the earlier attempt's design terms. State today's fact instead:\n" + "\n".join(
        found
    )


def test_the_documents_give_no_advice():
    found = _hits(DOCS, ADVICE, ignore_case=True)
    assert not found, "These lines advise a remedy. This folder states the problem only:\n" + "\n".join(found)


def test_nothing_points_into_the_earlier_folder():
    """Only the README's 'Do not read' list and ISSUES.md's warning may name it, and neither may link into it."""
    found = []
    for path in DOCS + SPECS + sorted((BASE / "bench").glob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if OLD_FOLDER not in line:
                continue
            allowed = path.name == "README.md" and "Do not open" in line and "](" not in line
            if not allowed:
                found.append(f"{path.relative_to(BASE)}:{number}")
    assert not found, "These lines point into the earlier attempt's folder. Remove the pointer:\n" + "\n".join(found)


def test_no_design_row_is_carried_over():
    for path in sorted((BASE / "bench" / "scenarios").glob("*.json")):
        spec = json.loads(path.read_text(encoding="utf-8"))
        assert all(value is None for value in spec["variants"].values()), f"{path.name} holds a design row."
