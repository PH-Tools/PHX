# Design board

> **Stopped 2027-01-01. Do not build on anything here.** The maintainer stopped the design work. He no longer trusts
> the design in the packet or on this board, and he has asked for an independent review of why these sessions keep
> failing. His main point: across four sessions he told the agents to use the Phius Non-Residential Occupancy
> Estimator and the rules corpus, and the design was still worked out without them. No agent in session 4 opened the
> calculator itself. Treat every decision, variant and recorded answer as unreviewed until he says otherwise. The
> review's report is private, in `~/.claude/retrospectives/phx-589-design-sessions/`.

**Two rules come before anything on this board.**

1. **The Grasshopper components are the design.** They, and PH-Composer's export, are the only supported way to set this data. The data model sits on honeybee-energy and will never be perfect. The components enforce alignment, so the model does not have to. What a script does to the objects is not a design case. Do not look for edge cases of edge cases.
2. **Look the rule up.** Before any question about what Phius or PHI requires, load the rules corpus (`phius-rules` or `phi-rules`). Never design from memory. Cite the section on the fact in `facts.json`. This repository is public: cite the section and say it in your own words. Never paste a Guidebook sentence, a table value or a calculator's contents.

The board replaces long text as the place where this design is worked out. The [packet beside it](../README.md) is frozen. Nothing on the board is approved until the maintainer says so.

**Read [NOTES.md](NOTES.md) next.** It holds everything learned so far, how each item is known, what the maintainer said, and where the last session stopped. Add to it as you learn, not at the end of a session.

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

**The maintainer has arranged the canvas by hand. Do not run `canvas` for the house or the apartment again:** a run removes that scenario's rows and draws them at the script's positions. Draw a scenario once, and after that change single objects. NOTES.md has the canvas rules and where each row sits.

The office shows the current form of `existing.canvas`:

- `front` lists the real components that a variant leaves as they are: the solids, the Program finder, the Rooms, Phius Certification. The variant row gets its own copy of them, so it stands alone with no wire to the Existing row. A variant component with `drawn` names the front component that stands for it, and gets no mock.
- `label` puts a title in large text on each row, like the ones the maintainer added.
- `origin`, `row_height` and `variant_height` place the rows. Without them a scenario goes 1600 below the one before.
- A pin's `width` makes its panel wider.
- A pin with `late` exists only after its component has solved once, as the pins of Create PH Equipment do once `_type` is set. It is wired after the first solution.

To draw one row and leave the other alone, load the script's text, cut the plan's `rows` down to the row you want, and run that. The office's variant row was redrawn that way after the maintainer had rearranged its Existing row. The two equipment components were then added to the Existing row as single objects.

The Rhino MCP server cannot read a Room: it shows only `Room: Open office`. To compare the canvas with the measurement, add a GhPython component for a moment, wire it to the end of the real row, let it print the Room's values, read its `out`, and remove it. For the office every value equals the measurement.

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

All four checks are about the household, so for the office they read "there is no Dwelling". No check looks at a non-residential Case yet. What such a check should compare is the maintainer's to decide: see the open items.

## What is measured and what is not

- **Measured:** every value in the Existing row, except the PHPP output and the activity code. The code is the sibling checkouts of the PH-Tools repositories. Their commits are at the foot of the page.
- **Measured for the office only:** the yearly hours of each Room's schedules, the PH pattern each schedule carries, and the rows of the non-residential Case in the PHX model: the building count, the people rows, the lighting rows and the process loads. A WUFI XML file and a METr JSON file were then written with PHX's writers and parsed: both carry the same values. Neither was loaded in WUFI Passive or METr.
- **Not shown yet:** the appliance energy that METr and WUFI receive. Targets are compared on units, bedrooms and residents only.
- **Read from code:** the PHPP output. No workbook was run.
- **Written by hand:** every variant. A dotted underline marks a value that was typed into the spec.

Scenarios use invented buildings. Never put a client's project here.

## Open items

- **Common laundry.** In the apartment, variant A has an Add Process Equipment step for a shared washer and dryer, as the packet decided. Phius 1.4.4.8 says a common laundry does not change the laundry quantity. The maintainer has to say whether that step has anything to do.
- **Energy in variant A.** The apartment's lighting, equipment and Process energy reads "not worked out yet". Only the household, the People and the devices are typed.
- **Program of an apartment Room.** The measured apartments keep the generic office Program, whose lighting and equipment stay in EnergyPlus beside the Phius loads. Confirm what Program a real apartment Room has.
- The house's Existing row on the canvas was placed by hand and has one Room. The spec's house has three.
- **The office's Existing row follows the maintainer's answer of 2027-01-01:** the library Programs for people and lighting, plus Create PH Equipment items through Add Process Equipment for plug loads. The item on the board is invented: one custom electric item of 1,000 kWh a year, wired to all four Rooms, with bedrooms 0, occupants 0 and dwellings 1. He has not yet said which items he adds, which Rooms he wires, or what he types into the three counts.
- **The office, measured against the Phius rules.** These are findings to look at, and none is decided:
  - *Design people.* 32.83, of which 21.53 are the meeting room's. The Guidebook gives a conference room no occupancy entry (1.4.4.10, p. 108).
  - *Building count.* PHX sends 6.93, written as 7. The Occupancy Estimator's method, applied by hand to the same Programs, gives 10.11, rounded up to 11, or 6 without the meeting room. PHX multiplies by 250 / 365 and rounds to the nearest. The estimator does neither.
  - *Absence.* The open office Program says factor 1, which is no absence. PHX writes an absence of 0.542. The pattern keeps the 7–18 window and the factor also carries 11 / 24. The lighting hours have the same cause: NOTES.md, "One cause for the absence and the lighting hours". **Asked on 2027-01-01 which pattern WUFI and METr should get, the maintainer clicked the Program's own: absence 0 and 2,750 h.** PHX #596 already records the same fault from the A7c probe, and D6c is the decision. Nothing is changed in PHX yet.
  - *Lighting hours.* One Program gives three totals: 4,015 h in EnergyPlus (8,358 kWh), 1,260 full-load h in the PHX rows (2,624 kWh), and 11 h × 250 d = 2,750 h by the pattern itself (5,725 kWh, worked out by hand). PHX sets the full-load hours on purpose: its comments say that follows discussions with Phius. The Guidebook enters no full-load hours. The maintainer's answer above settles the value for WUFI and METr. Still to ask: whether PHX should write full-load hours at all, and whether the EnergyPlus schedule, one constant value with no window and no days, is good enough.
  - *Plug loads.* The Programs' own W / m² give 7,811 kWh in EnergyPlus and in PHX alike. Phius enters plug loads as counted devices or as annual kWh, and asks for no W / m².
  - *The equipment item.* One item of 1,000 kWh wired to four Rooms arrives four times: 4,000 kWh in EnergyPlus and in PHX, on an Always On schedule, beside the Programs' 7,811 kWh. PHX ends with seven process-load rows and 11,811 kWh. The name "Workstations" is not in the rows. PHX logs that the item is not exported as an appliance. No component warns.
- **The maintainer on the office's plug loads, 2027-01-01:** an item wired to each Room should count on each Room, and a modeler who wants it on one Room splits that Room out (typed in his own words). The Programs' own plug loads stay beside the items (a click). So today's result for the office, 11,811 kWh, is what he wants. That is the opposite of variant A, which shares the item once by floor area (D7c, D7d). He was asked about a non-residential model only: ask before applying it to the house or the apartment.
- **Variant A for the office** holds only what the packet decided. Add Process Equipment loses its three counts and shares the item once over its Rooms by floor area. It says "the packet is silent" for the lighting rows, the process-load rows, who owns equipment where there is no Dwelling, and PHPP.
- **People are sized by two rules today.** In the house the peak equals the residents (4 at the peak, 2.88 on average). In the apartment the average does (16.65 at the peak, 12 on average). Variant A uses the peak in both, so the apartment's average falls to 8.65. Nobody has asked the maintainer which is right.
- CI does not run the board's tests. That needs a change outside `planning/`.
