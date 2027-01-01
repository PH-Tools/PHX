# Design board

**Two rules come before anything on this board.**

1. **The Grasshopper components are the design.** They, and PH-Composer's export, are the only supported way to set this data. The data model sits on honeybee-energy and will never be perfect. The components enforce alignment, so the model does not have to. What a script does to the objects is not a design case. Do not look for edge cases of edge cases.
2. **Look the rule up.** Before any question about what Phius or PHI requires, load the rules corpus (`phius-rules` or `phi-rules`). Never design from memory. Cite the section on the fact in `facts.json`.

The board replaces long text as the place where this design is worked out. The [packet beside it](../README.md) is frozen. Nothing on the board is approved until the maintainer says so.

## What it shows

Open `board.html` in a browser. It is one file and needs no server.

- **A tab for each scenario:** single-family home, multi-unit apartment, non-residential.
- **Existing row.** Today's components, left to right. It is measured: `measure_existing.py` runs the real component code and records the model after each one.
- **Proposed row.** One variant, A, B or C. A variant is written by hand in the scenario's spec.
- **Data model.** Click a component to see every Dwelling, Room, Segment and output after it. The other view compares the end of the two rows.
- **Checks.** Four checks run on each row and list what they find under it.

A link can open one view: `board.html#single-family/A/existing:set_res_program`.

## Read it without a browser

Run these with the PHX environment, from this folder.

```
python board.py flags                                  what the checks find in every row
python board.py show single-family existing            the model at the end of the Existing row
python board.py show single-family A set_dwelling      the model after one component of variant A
python board.py check                                  the specs are well formed and board.html is current
```

## Change it

| To do this | Edit | Then run |
| --- | --- | --- |
| Try another design | Add or change a variant in `scenarios/<scenario>.json` | `python board.py build` |
| Add a fact to the model | `facts.json` | `python board.py build` |
| Measure another component or scenario | `measure_existing.py` | it, with the honeybee_grasshopper_ph environment, then `build` |

A variant lists its components from left to right. Each one names its inputs and what it writes:

- `writes` holds values typed into the spec. `room:*` means every Room.
- `as_today` copies the values that one of today's components gave in the measurement. Use it where the rule does not change, so that no number is typed twice.
- `start` is the measured state that the variant begins from.

After a change, run the board's tests from the repository root. They fail when a spec does not build or the page is out of date. CI does not run them yet.

```
python -m pytest planning/refactor/occupancy-and-appliances/board
```

## The checks

| Check | It flags |
| --- | --- |
| One writer per fact | A fact that two components write |
| Household on the Dwelling | Units, bedrooms or residents that are held by a Room or a Segment, or by nothing |
| Targets agree | EnergyPlus, METr / WUFI and PHPP receiving different units, bedrooms or residents |
| Rooms add up to the Dwelling | Design people of a Dwelling's Rooms that do not equal its residents |

A flag is a finding to look at. It does not fail `check`.

## What is measured and what is not

- **Measured:** every value in the Existing row, except the PHPP output. The versions are at the foot of the page.
- **Read from code:** the PHPP output. No workbook was run.
- **Written by hand:** every variant. A dotted underline marks a value that was typed into the spec.

Scenarios use invented buildings. Never put a client's project here.
