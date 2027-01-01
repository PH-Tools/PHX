---
DATE: 2027-01-01
STATUS: Requested
AUTHOR: Claude
ISSUE: none yet. The maintainer has not opened a coordinating issue for this restart.
---

# Occupancy and loads · the starting base

This folder is the starting point for a new design of how occupancy and loads are authored in the Honeybee-PH
Grasshopper components and carried by PHX to EnergyPlus, METr, WUFI-Passive and PHPP.

**It holds the problem, today's behavior, the rules and the tools. It holds no design.** Nothing here says what to
build. The design is the work of the session that starts from this folder, done with the maintainer.

## Three rules before anything else

1. **The Grasshopper components are the design.** They, and PH-Composer's export, are the only supported way to set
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
- Do not read the bodies or comments of the issues that [ISSUES.md](ISSUES.md) marks as carrying the earlier attempt.
  Use the problem text in that file.
- Do not open the private notes `_project-notes/dwelling-ownership.md`, `occupancy-and-appliances.md`,
  `current-occupancy.html` or `occupancy-comparison.html` beside the repositories.
- If a search result, a link or a commit message leads there, stop and go back.

Everything of that attempt that is a fact about today's code, a measurement, a rule or the maintainer's own words has
been carried into this folder. What it decided has not.

## Read in this order

1. [PROBLEM.md](PROBLEM.md) — what is wrong or missing today, and the goals in draft.
2. [ISSUES.md](ISSUES.md) — the GitHub issues, each reduced to its problem.
3. [TODAY.md](TODAY.md) — what the components, the model, PHX and the writers do now, with three measured buildings.
4. [RULES.md](RULES.md) — the Phius and PHI sections and calculators, where they are, and how far each is prepared.
5. [CONSTRAINTS.md](CONSTRAINTS.md) — what the maintainer has said in his own words, and the fixed limits of the work.
6. [METHOD.md](METHOD.md) — how to work: the Grasshopper canvas, the board page, the tools, the checkouts.
7. [STATUS.md](STATUS.md) — the state of this folder and what waits on the maintainer.

[bench/](bench/) holds the tools. [test_base.py](test_base.py) keeps this folder free of the earlier attempt.

## How each statement is known

Every fact in these files carries one of these marks. Do not build on a weaker mark as if it were a stronger one.

| Mark | Meaning |
| --- | --- |
| **measured** | In `bench/measured/`, produced by running today's component code on the sibling checkouts |
| **written** | Read back from a WUFI-Passive XML or METr JSON file that PHX wrote |
| **read** | Read in the source code by the author of this folder. Not run. |
| **traced** | Read in the source code by a subagent and reported. Not checked by the author. |
| **reported** | Stated in a GitHub issue, with the evidence the issue gives |
| **rule** | Read in the rules corpus by the author of this folder, with the section |
| **maintainer** | Typed by the maintainer in his own words |

No statement here comes from loading a file in WUFI-Passive, METr, Excel or EnergyPlus. What those programs calculate
from the files has not been seen.
