---
DATE: 2027-01-01
STATUS: In progress
AUTHOR: Claude
ISSUE: none yet. The maintainer has not opened a coordinating issue for this restart.
---

# Occupancy and loads · the starting base

This folder is the starting point for a new design of how occupancy and loads are authored in the Honeybee-PH
Grasshopper components and carried by PHX to EnergyPlus, METr, WUFI-Passive and PHPP.

**The walkthrough has moved from office to residential occupancy.** The starting evidence, rules and bench are separate from
the new mock. See [STATUS.md](STATUS.md) for what the maintainer has confirmed and what remains open.

## Three rules before anything else

1. **The Grasshopper components are the design** (the maintainer's rule). They, and PH-Composer's export, are the only supported way to set
   this data. The data model sits on honeybee-energy and will never be perfect. The components keep it aligned, so the
   model does not have to. What a script does to the objects is not a design case. Do not look for edge cases of edge
   cases.
2. **Read the rule and run the calculator before you design.** Phius and PHI publish rules and calculators for every
   number in this work. [RULES.md](RULES.md) lists them. Open the section yourself. Run the calculator on your example
   yourself. A summary from another agent is not a reading.
3. **This repository is public.** No client or project names. No Guidebook sentences, table values, workbook contents
   or PHPP cell values. Cite the section and say it in your own words.

## Do not read

An earlier attempt at this design exists. The maintainer set it aside on 2027-01-01 and wants this work done without
it, so that a new design is not steered by the old one.

- Do not open `../occupancy-and-appliances/` or anything in it.
- On the GitHub issues, do not read a comment headed "Version 1 design". The issue bodies were put back to their
  problem text on 2027-01-01 and are safe to read. [ISSUES.md](ISSUES.md) explains.
- Do not open the private `_project-notes/` folder beside the repositories.
- Two other plans in this repository link into it: `planning/bug-fix/wufi-import-space-reconciliation/STATUS.md` and
  `planning/refactor/dwelling-zone-decoupling.md`. They are earlier, separate work. Do not follow those links.
- If a search result, a link or a commit message leads there, stop and go back.

What that attempt measured, what it found in today's code, and what the maintainer typed in his own words have been
carried into this folder. What it decided has not, and neither have his clicks on its multiple-choice cards.

## Read in this order

1. [STATUS.md](STATUS.md) — the state of this folder, and what only the maintainer can settle: goals and scope.
2. [CONSTRAINTS.md](CONSTRAINTS.md) — what the maintainer has said in his own words, and the fixed limits of the work.
3. [TODAY.md](TODAY.md) — the words used, the data flow, and what the components, the model, PHX and the writers do
   now, with three measured buildings.
4. [PROBLEM.md](PROBLEM.md) — what has been observed, by where it shows up.
5. [ISSUES.md](ISSUES.md) — the GitHub issues, each reduced to what it reports.
6. [RULES.md](RULES.md) — the Phius and PHI sections and calculators, where they are, and how far each is prepared.
7. [METHOD.md](METHOD.md) — how to work: the Grasshopper canvas, the board page, the tools, the checkouts.
8. [OFFICE.md](OFFICE.md) — the first worked example, including the assumptions that the current row lacks.
9. [RESIDENTIAL.md](RESIDENTIAL.md) — the house and apartment counts, Room inputs, hourly results,
   Building Segment PRs and the open Dwelling sketch.

[bench/](bench/) holds the tools. [test_base.py](test_base.py) keeps this folder free of the earlier attempt.

## How each statement is known

Facts in these files carry one of these marks. A file or section that gives one mark at its top applies it to
every line under it. Do not build on a weaker mark as if it were a stronger one.

| Mark | Meaning |
| --- | --- |
| **measured** | In `bench/measured/`, produced by running today's component code on the sibling checkouts |
| **written** | Read back from a WUFI-Passive XML or METr JSON file that PHX wrote |
| **read** | Read in the source code by the author of this folder. Not run. |
| **traced** | Read in the source code by a subagent, which in places also ran small pieces in memory, and reported. Not checked by the author. |
| **reported** | Stated in a GitHub issue, with the evidence the issue gives |
| **rule** | Read in the rules corpus by the author of this folder, with the section |
| **maintainer** | Typed by the maintainer in his own words |
| **run** | Observed in the named application on the synthetic example |
| **assumed** | An input chosen for the example, pending the maintainer's review |
| **mock** | Static example under discussion. No component behavior implemented. |

The bench measurements describe inputs and files. [OFFICE.md](OFFICE.md) distinguishes them from host results.
