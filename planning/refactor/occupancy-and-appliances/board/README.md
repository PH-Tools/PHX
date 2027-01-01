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

## See it in Grasshopper

Grasshopper is the picture of the components: real pins, real wires and the components' own warnings. This page shows the data model after each one. The spec stays the record, because an agent cannot read, compare or test a `.gh` file without a running Rhino.

`python board.py canvas <scenario> <variant>` prints a script for the Rhino MCP tool `run_python`. Save it and pass `exec(open(path).read())`. It draws two rows on the open canvas:

- **Existing row:** today's real components, placed from the component library and wired as `existing.canvas` in the spec says. Typed values are panels. The Rooms are boxes held in a Brep parameter.
- **Variant row:** mock components with the variant's pins, a panel for each typed value, wires and a description. A mock has no implementation and passes its Rooms through. Each mock sits in a group that carries its name.

Running the script again replaces that scenario's rows and touches nothing else. The canvas is generated, so do not track a `.gh` file here, and never save the maintainer's document.

After drawing, compare the real row with the measurement: the script prints each component's warnings, and the calculator totals on the canvas must equal those in `measured/`. For the apartment they do, to every digit.

With a fourth argument, the id of a canvas object that holds Rooms, the script draws the variant only, fed by that object. The house was drawn that way, under a row the maintainer placed by hand.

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
| Measure another component or scenario, or measure again after the component code changes | `measure_existing.py` | it, with the honeybee_grasshopper_ph environment, then `build` |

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
| One holder per fact | Units, bedrooms or residents that are held in more than one place, or nowhere |
| Targets agree | EnergyPlus, METr / WUFI and PHPP receiving units, bedrooms or residents that differ from the model's |
| People add up to the residents | Design people of a Dwelling's Rooms that do not equal its residents |

A flag is a finding to look at. It does not fail `check`. The checks favor no design: they do not say where a fact should live.

The checks carry weight on the Existing row, because it is measured. On a variant they only show that the typed values agree with each other. A variant with no flags is not a proven design.

## What is measured and what is not

- **Measured:** every value in the Existing row, except the PHPP output. The code is the sibling checkouts of the PH-Tools repositories. Their commits are at the foot of the page.
- **Not shown yet:** the appliance energy that METr and WUFI receive. Targets are compared on units, bedrooms and residents only.
- **Read from code:** the PHPP output. No workbook was run.
- **Written by hand:** every variant. A dotted underline marks a value that was typed into the spec.

Scenarios use invented buildings. Never put a client's project here.

## Open items

- **Common laundry.** In the apartment, variant A has an Add Process Equipment step for a shared washer and dryer, as the packet decided. Phius 1.4.4.8 says a common laundry does not change the laundry quantity. The maintainer has to say whether that step has anything to do.
- **Energy in variant A.** The apartment's lighting, equipment and Process energy reads "not worked out yet". Only the household, the People and the devices are typed.
- **Program of an apartment Room.** The measured apartments keep the generic office Program, whose lighting and equipment stay in EnergyPlus beside the Phius loads. Confirm what Program a real apartment Room has.
- The house's Existing row on the canvas was placed by hand and has one Room. The spec's house has three.
- The non-residential scenario is not drawn.
- CI does not run the board's tests. That needs a change outside `planning/`.
