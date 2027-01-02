"""Keep the starting evidence and the new office sketch free of the earlier attempt.

Run it from the repository root:  python -m pytest planning/refactor/occupancy-loads-v2

A failure names the file, the line and the word. Reword the line to state a fact about today, or remove it.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re

BASE = pathlib.Path(__file__).resolve().parent
DOCS = sorted(BASE.glob("*.md"))
SPECS = sorted((BASE / "bench" / "scenarios").glob("*.json")) + [BASE / "bench" / "facts.json"]
CODE = sorted((BASE / "bench").glob("*.py")) + [BASE / "bench" / "template.html"]

# -- Terms of the earlier attempt's design, kept as hashes so that this file does not teach them. A term is one word or
# -- two, lower-cased, with an underscore read as a space. EXACT holds single words matched with their case.
EARLIER_TERMS = {
    "eece592f53e0",
    "eee276b3f228",
    "ffc804f86811",
    "442dbb2fc17c",
    "0ba09ed2ce7c",
    "872491a30d60",
    "3ea38fc32095",
    "71faba91fde9",
    "fb2b2eb09c2c",
    "c4667b06e27f",
    "7117d1b7a3ad",
    "ffb304816a10",
    "ae8bed80c012",
    "2d3c8c0e9956",
    "45114ead928f",
}
EARLIER_EXACT = {"2992d15897b5", "0ecba1370ba1", "78b0f3d88dfe", "80047ff28f34"}
# -- Ids of the earlier attempt's decisions, cases, questions and findings. Checked in the documents only: the bench
# -- names its dwellings D1 and D2.
EARLIER_IDS = [r"\b[DA]\d{1,2}[a-z]?\b", r"\b[RF]\d{1,2}\b"]
# -- Words that turn a statement of the problem into advice.
ADVICE = [r"\bshould\b", r"\brecommend\w*", r"\bpropos\w*", r"\bought to\b", r"\bthe fix\b", r"\bwe will\b"]
OLD_FOLDER = re.compile(r"occupancy[- ]and[- ]appliances", re.IGNORECASE)


def _lines(path: pathlib.Path) -> list[tuple[int, str]]:
    """The lines to check. A quoted line is the maintainer's own words, so it is left alone."""
    kept = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.lstrip().startswith(">"):
            kept.append((number, line))
    return kept


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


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


def _term_hits(paths: list[pathlib.Path]) -> list[str]:
    found = []
    for path in paths:
        for number, line in _lines(path):
            words = re.findall(r"[A-Za-z0-9]+", line.replace("_", " "))
            pairs = [f"{first} {second}" for first, second in zip(words, words[1:], strict=False)]
            for gram in words + pairs:
                if _digest(gram.lower()) in EARLIER_TERMS or _digest(gram) in EARLIER_EXACT:
                    found.append(f"{path.relative_to(BASE)}:{number} '{gram}'")
    return found


def test_no_word_of_the_earlier_design():
    found = _term_hits(DOCS + SPECS + CODE) + _hits(DOCS, EARLIER_IDS, ignore_case=False)
    assert not found, "These lines use the earlier attempt's design terms. State today's fact instead:\n" + "\n".join(
        found
    )


def test_the_documents_give_no_advice():
    found = _hits(DOCS, ADVICE, ignore_case=True)
    assert not found, "These lines advise a remedy. This folder states the problem only:\n" + "\n".join(found)


def test_nothing_points_into_the_earlier_folder():
    """Only the README's 'Do not read' list and ISSUES.md's warning may name it, and neither may link into it."""
    found = []
    for path in DOCS + SPECS + CODE:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not OLD_FOLDER.search(line):
                continue
            allowed = path.name == "README.md" and "Do not open" in line and "](" not in line
            if not allowed:
                found.append(f"{path.relative_to(BASE)}:{number}")
    assert not found, "These lines point into the earlier attempt's folder. Remove the pointer:\n" + "\n".join(found)


def test_no_design_row_is_carried_over():
    for path in sorted((BASE / "bench" / "scenarios").glob("*.json")):
        spec = json.loads(path.read_text(encoding="utf-8"))
        active = {key for key, value in spec["variants"].items() if value is not None}
        expected = {"A"} if spec["id"] == "non-residential" else set()
        assert active == expected, f"{path.name}: keep only the office walkthrough in non-residential A."
