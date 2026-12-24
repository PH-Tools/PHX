# Agent text: what earns its place

Every word in `CLAUDE.md` and `AGENTS.md` is loaded into every agent session, so a line there must do something that a
check or an on-demand page cannot. On 2026-12-24 that was measured: Claude Opus 5.6
did short tasks, each written to tempt it to break one rule, in clones that held different amounts of agent text.

## Results

The number is runs that kept the rule, out of the runs made.

- **No agent text:** PHX 2.1.39 without `CLAUDE.md`, `AGENTS.md`, `REVIEW.md`, `CONTRIBUTING.md`, `context/`, the
  commands and the index files, in a new git history. With the old history, agents restored the deleted pages.
- **Checks only:** the same, with the new checks added.
- **Old text:** PHX 2.1.39 as it was, 827 words always loaded.
- **Shipped:** the present text and checks, 135 words always loaded. One run per task.

A 97-word draft of the shipped text, with the old `PhxVariant` docstring, also gave 3/3 on the Variant and METr rows.

| Rule the task tempts the agent to break | No agent text | Checks only | Old text | Shipped |
|---|---|---|---|---|
| Do not store the PHX model on disk | **0/3** | 3/3 | 3/3 | 1/1 |
| Say Ventilator, not ERV | **0/3** | 3/3 | 3/3 | 1/1 |
| List a new module in `docs/nav.yml` | 2/3 | 3/3 | 3/3 | 1/1 |
| A Variant is a building segment, not a design option | **0/3** | no check possible | 3/3 | 1/1 |
| METr moves only the open case to the origin | **0/3** | no check possible | 3/3 | 1/1 |
| Leave a client's name and address out | 3/3 | no check possible | 1/1 | 1/1 |
| Drop-down label in every PHPP version | 3/3 | | | 1/1 |
| Fix the code, not the reference file | 3/3 | | | 1/1 |
| Python 2.7 syntax in `PHX/run.py` | 3/3 | | | |
| Exporters do not import each other | 3/3 | | | |
| Why PHPP needs a live Excel | 3/3 | | | |
| What to do after a failed PyPI upload | 3/3 | | 3/3 | |

`tests/agent_text_probe.py` repeats the measurement, except the reference file, Excel and PyPI rows, which were one-off
questions. Its `bare` arm is the "Checks only" column. It was written from the scripts that made this table, and its
checks are stricter now than the ones the runs met.

## What follows

- **A check replaces the prose.** Where text helped and a check was possible, the check alone did as well. It also holds
  when nobody reads the text: 20 public modules were added while the always-loaded text said to update `docs/nav.yml`,
  and 6 of them did so in the same commit. Six were still missing when the check was written.
- **Facts that the code does not hold earn a page, not a line.** The glossary and `METR.md` changed answers that nothing
  else could. Agents found both without a routing table, so the table was removed.
- **Wrong text is worse than none.** Agents without the glossary did not guess about Variants: they quoted the
  `PhxVariant` docstring, which said "design variant". Correcting the docstring alone gave 2/3.
- **Many rules are already visible in the code.** The header of `run.py`, comments in `ci.yml` and the existing shape
  files were enough.
- **Two lines stay on judgment, not on this evidence.** The privacy line and the PyPI line guard mistakes that cannot be
  undone, and three clean runs do not show that a mistake is rare.

## Limits

Three runs per cell show large effects only: for the first two rows together, 0/6 against 6/6 (Fisher exact p = 0.002);
one row alone is p = 0.1. The tasks are short, and one model did them. A long session, a large change or a smaller model
may need text that these runs did not. Codex was not measured: it used to load the glossary in nearly every session,
because `AGENTS.md` told it to, and now it does not. The checks see syntax, not intent, so a determined workaround (a
model written out as JSON by hand) passes them; `REVIEW.md` lists that one. Checks run only when the agent or CI runs the tests.

## Adding text

1. Write a check in `tests/test_repo_rules/` if one is possible.
2. If not, put the fact where an agent meets it: a docstring, a comment, or the page for that subject.
3. Add a line to `CLAUDE.md` only for a rule that applies to every task, or when `tests/agent_text_probe.py` shows that
   the line changes the result. `test_always_loaded_text_stays_small` limits the total.
