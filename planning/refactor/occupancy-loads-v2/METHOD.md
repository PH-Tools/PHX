# How to work

The maintainer found one way of working that helps: draw the components on a real Grasshopper canvas, and show what
the data model holds after each one on a page beside it. This file says how, and what to use.

## The working rules

The first five are the maintainer's. The rest come from a private review of the earlier attempt, which he read before
asking for this restart. He has not confirmed each of them one by one.

1. **A design question comes with a picture.** Draw the components, the wires and the data for each option. Keep the
   words to what the picture cannot show.
2. **Show every design on the live canvas first.** Today's real components in one row. A design under discussion as a second row of mock
   components: nodes, pins, wires and a description, with no implementation.
3. **Three buildings.** A single-family house, an apartment building, a non-residential building.
4. **No edge cases of edge cases.** See rule 1 in the README.
5. **Write it down as you learn it.** Not at the end.
6. **Before a question goes to the maintainer, the example is worked.** The rule is read in the corpus. The calculator
   is run on the example. Its outputs are set beside what the canvas row produces, for every target. Anything
   missing is shown as missing.
7. **One question for each picture, three at most in a sitting.** Ask what he does and what he expects before
   offering options. Do not put your own reading first.
8. **Record his answer in his words, apart from your reading of it.** A click on an option covers only that option's
   literal text. A request to look into something is not an approval.
9. **The lead opens the decisive source.** A subagent may gather. The lead reads the section and runs the number
   before it is used.
10. **A new field, pin or check needs a real modeling case or a named rule behind it.**
11. **Finish one building before starting the next.**

## Project records

For a real example, start in the selected project's `11_QAQC/.index.md` or
`11 QAQC/.index.md` and look for the occupancy and appliance workflow. Keep the
record there and link it from the index. Keep names, paths, screenshots and measured project data out
of this public repository. The public bench uses synthetic examples.

Record the live Room order, tree paths, source panels, Program and overrides,
what each dwelling represents, which Rooms receive defaults and which receive
individual equipment. Follow those Rooms to HB Model. Distinguish live outputs,
saved HBJSON and PHX readback. Count device rows and their quantities separately.
Use actual residential and common-space branches for the multifamily comparison.

## The bench

In [bench/](bench/). Run the first four from the PHX repository root with `.venv/bin/python`.

| To do this | Run |
| --- | --- |
| Check that the bench is sound | `python -m pytest planning/refactor/occupancy-loads-v2 -q` |
| See the model after a component | `.../bench/board.py show <scenario> existing [component]`. Scenarios: `single-family`, `apartment`, `non-residential` |
| See what the two checks find | `.../bench/board.py flags` |
| Rebuild the page after a change | `.../bench/board.py build`, then open `bench/board.html` |
| Measure again after component code changes | From `bench/`: `../../../../../honeybee_grasshopper_ph/.venv/bin/python measure_existing.py <scenario>`. **Always name the scenario.** |
| Write the files PHX makes | From `bench/`, same interpreter: `write_targets.py <scenario> <folder outside the repository>` gives a WUFI-Passive XML and a METr JSON file |
| Draw a scenario's real row on the canvas | `.../bench/board.py canvas <scenario>` prints a script for the Rhino MCP tool `run_python`. Add a variant letter to draw a design row as mocks too. |
| Run the occupancy calculator | See [RULES.md](RULES.md) |

What the bench is:

- `measure_existing.py` runs the real component workers from the sibling checkouts, with the stand-ins for Rhino that
  the component repository's own tests use, and records the model after each one. It stamps each checkout's commit.
- `scenarios/*.json` describe each building's row. `measured/*.json` hold the measurements. `facts.json` names the
  facts shown.
- `board.py` builds `board.html`, prints text views, and runs two checks that only compare numbers: whether the
  targets received the units, bedrooms and occupants the model holds, and whether the People of the Rooms that share a
  Dwelling object add up to its occupants. They compare head counts only, not energy, and every one passes on rows that [PROBLEM.md](PROBLEM.md) lists
  observations about: a pass is not a verdict. The PHPP values they compare are typed in the scenario from a code
  reading, not measured. They are instruments left from earlier work. Change or drop them freely.
- A scenario can carry up to three design rows, named A, B and C, under `variants`. Only the office has a generated sketch. A design row lists
  its components, their pins, and what each writes. It may start from today's measured row or from nothing. The code
  for it is in `board.py`; read it before writing one, and change it to suit the design. To draw a design row on the canvas,
  name in the scenario's `existing.canvas.rooms` the objects of the real row that hand over the Rooms.
- `gh_canvas.py` is the part that runs inside Rhino.

Known limits:

- The stand-ins differ from Rhino. One had no `Branch` on its tree and Set Dwelling quietly used one unit; the
  workaround is commented in the script. Look for a quiet fallback like that when adding a component.
- The schedule files of Add Process Equipment load from the installed packages, not from the checkout.
- The part of `gh_canvas.py` that moves panels after a component renames its pins has not run in Rhino.
- `board.py canvas single-family` has nothing to draw: that row was placed on the canvas by hand.
- The bench's tests are not run by CI.

## The Grasshopper canvas

Load the `rhino-mcp` skill before the first call. The maintainer keeps Rhino open with the MCP server on port 10500.
An empty slot list means he has not started it.

- The document is his. He arranges the rows by hand. **Do not move his objects, and never save or close the
  document.**
- Each building has a row of today's real components, in a group, under a large title he or the script added.
- **`board.py canvas` replaces a row.** The script removes every member of the group whose name begins with the
  row's tag (`EXISTING <scenario> ·`) and draws the row again at the positions in the spec. The script now stops if
  that group exists, unless `REPLACE = True` is set in it by hand. That stop has not run in Rhino yet, so do not rely
  on it: read the canvas first.
- Before drawing, read the canvas: groups, bounds and titles. Draw a scenario once. If a row is there, add or change
  single objects, and do not draw it again.
- **The canvas as last read, 2027-01-01**, document `test.gh`. All three residential pairs checked in Grasshopper.
  Changes are in memory only.

  | Row title | Group name begins | Bounds (x, y) | How it got there |
  | --- | --- | --- | --- |
  | SINGLE-UNIT \| EXISTING | no name | (19, 31) to (2042, 460) | Updated by the maintainer. Two Rooms, one bedroom and two residents. |
  | P.01-A · SINGLE-UNIT \| MOCK A | `MOCK A single-family ·` | (24, 764) to (2032, 1188) | Own geometry and Create Spaces. One combined Set Dwelling for both Rooms. |
  | TWO-UNITS \| EXISTING | no name | (2111, 44) to (4346, 615) | Added by the maintainer. One Room above the split wire on List A, two below on List B. |
  | P.01-B · TWO-UNITS \| MOCK A | `MOCK A two-units ·` | (2114, 762) to (4346, 1295) | Own geometry. Entwine feeds one combined Set Dwelling mock. [Wiring](RESIDENTIAL.md#live-two-unit-mock) |
  | E.02-A · MULTI-UNIT \| EXISTING | `EXISTING apartment ·` | (28, 1455) to (2971, 2298) | Drawn by script, then arranged by the maintainer |
  | P.02-A · MULTI-UNIT \| MOCK A | `MOCK A apartment ·` | (35, 2415) to (2971, 3310) | Independent copy. [One branch per apartment floor](RESIDENTIAL.md#one-workflow-across-three-models). |
  | NON-RES \| EXISTING | `EXISTING non-residential ·` | (106, 3949) to (2671, 4542) | Drawn by script, arranged by the maintainer, then two equipment components added as single objects |

  To the right of E.02-A, `CHECK residential occupancy` (3085, 1495 to 4165, 2233) reads
  the three mock pairs through hidden wires. Each GhPython reader compares the residential
  Rooms at Set Dwelling and at the load component. It uses the installed schedule mean and
  the design density times area for peak, valid here because all Rooms reach full presence
  together. The gold panels and `TEST residential occupancy` (3090, 2285 to 4165, 2420)
  below are fixed [test results](RESIDENTIAL.md#same-rooms-different-people-loads).

  The fixed `PHIUS CHECK` below those tests (3085, 2495 to 4195, 3192) compares the
  [certification inputs](RULES.md#which-occupancy-number-goes-where) with the EnergyPlus
  assumptions. The house here is the two-bedroom control. The apartment mean uses the
  illustrated peak convention, excluding common Rooms.

  `CHECK #305` (4495, 1475 to 5926, 2125) is an [interactive comparison](RESIDENTIAL.md#replace-people-in-one-room)
  to the right of the live occupancy checks. The hidden input reads P.01-A after Bldg Segment.
  Only Room copies enter the test. Overwrite is on and the Room 2 Program peak is 1.
  Green reads a shared dwelling through People. Blue reads the Room marker. Yellow is
  current behavior. The last panel reports the Honeybee load shared by the comparison.

  Just below, `CHECK #305 / #242 / #589` (4495, 2205 to 5845, 2976) and the single
  panel (4500, 3000 to 5845, 3112) are [fixed test results](RESIDENTIAL.md#when-a-room-leaves-the-dwelling).
  They isolate Room 1 leaving, so Room 2 still has both legacy residents. The interactive
  toggle above replaces Room 2 instead.

  `MOCK A appliance ownership` (4495, 3215 to 6112, 3987) compares
  [two dishwasher assignments](RESIDENTIAL.md#who-added-the-dishwasher) on separate branches.
  The hidden input comes from P.01-A Set Dwelling. Both load components and Get Occupancy
  are installed components. The blue panels integrate their dishwasher schedules live.
  The green panels are static design examples. The yellow panel records file checks.

  `MOCK B equipment identity` (4500, 4095 to 6140, 4724) shows [fixed worker results
  and a sketch](RESIDENTIAL.md#one-create-output). `MOCK B wiring` (4500, 4790 to 6128, 5419)
  shows one Create output feeding one or two Adds. The components are locked placeholders.
  The two lower Adds share an equipment source and receive separate Room inputs.

  `MOCK B shared appliance` (4500, 5485 to 6161, 6138) continues that second case.
  The two Add outputs and an extra Room without the dishwasher enter a flattened Bldg
  Segment input. HB Model takes the Segment output. Locked sketches and [fixed
  results](RESIDENTIAL.md#where-the-rooms-meet) only.

  `WALKTHROUGH` (6245, 5425 to 7628, 6130) immediately to the right isolates
  the problem before Bldg Segment. Fixed examples in order: kitchen alone, same
  dishwasher in two Adds, both Rooms in one Add. The first Add in rows one and two
  has identical inputs. Compare today's results with the earlier hypothetical targets.

  `WALKTHROUGH | Final PHX state` (6245, 6235 to 7631, 6900) directly below it is
  the current comparison. It shows [fixed file results](RESIDENTIAL.md#final-phx-quantity)
  and the explicit quantity check. No shared-load step is assumed.

  `WALKTHROUGH | Four Rooms with default equipment` (6245, 6995 to 7618, 7272)
  is the current example. The locked Add takes all four Rooms together. The panels
  show the [fixed file result](RESIDENTIAL.md#one-call-or-two). The separate-Add
  and Bldg Segment sharing sketches above are historical only.

  The separate `WORKED OFFICE` group below the office row holds text only. It records one run, with no live wires.
  The `OFFICE CHECK` group below it (134, 5026 to 3168, 6151) uses real components to test custom Programs.
  The hourly data are internalized. The captions are static. See [OFFICE.md](OFFICE.md).
  The `MOCK A non-residential` group (146, 6291 to 4396, 7218) has since been rearranged. Split List sends
  the office to Set Phius People and the remaining Rooms to HB Apply Absolute Load Values with zero people.
  Merge feeds Bldg Segment. Phius Certification now has non-residential category and office use wired.
  Set Phius People retains the group preview and three Excel panels. The building panel is gone. The bench drawing
  still shows the earlier List Item branches. Preserve the live arrangement.
- Check every library name and pin name in a read-only script first. A wrong name stops a drawing halfway and leaves
  objects in no group.
- The script Rhino runs is Python 3.9. Compare Grasshopper objects by `InstanceGuid`, never with `is`.
- The MCP server cannot read a Honeybee Room: it shows only a name. To read values off the canvas, add a GhPython
  component for a moment, wire it to the end of the row, let it print, read its `out`, and remove it.
- End a script with prints that cannot fail.
- **Cleanup completed in memory.** The three original `MOCK` rows were removed by group membership without
  reading their contents. All 64 objects in the existing rows remained. The saved file can still contain the old
  rows. Do not read their contents or repeat the removal on new design work.

## The checkouts

Siblings of this repository under `00_PH_Tools/`.

| Repository | Holds | Python |
| --- | --- | --- |
| `honeybee_grasshopper_ph` | Component workers in `honeybee_ph_rhino/gh_compo_io/`, thin wrappers in `honeybee_grasshopper_ph/src/` | `.venv/bin/python`, 3.10 |
| `honeybee_ph` | `honeybee_ph`, `honeybee_energy_ph`, `honeybee_ph_standards` | its own `.venv` |
| `PHX` | `PHX/from_HBJSON/`, `PHX/to_WUFI_XML/`, `PHX/to_METr_JSON/`, `PHX/PHPP/`, `PHX/model/` | `.venv/bin/python` |
| `honeybee_REVIVE`, `honeybee_REVIVE_grasshopper` | REVIVE programs and components | their own |
| `ph-composer/ph-composer-skp` | PH-Composer and its export | see its instructions |
| `bldgtyp/phius-rules`, `bldgtyp/phi-rules` | The rules corpora, private | `.venv` at each root |

An edit under a package folder in these checkouts is copied into Rhino's packages at once. Do not edit component or
library code while exploring a design.

## Skills to load

`phius-rules` and `phi-rules` before any statement about a rule. `rhino-mcp` before the canvas.
`hbjson-serialization-contract` and `ironpython-27-compatibility` before any word about stored fields or component
code. `phx-model` for the PHX classes. `wufi-xml` to read a WUFI-Passive file. `planning-conventions` for this folder's
shape.

## Keeping the record

- Put what you learn in this folder as you learn it, with its mark from the README's table.
- Keep the maintainer's words in [CONSTRAINTS.md](CONSTRAINTS.md), with the question he was answering.
- Keep [STATUS.md](STATUS.md) current: where the work stands and the next step.
- Planning-only commits go straight to `main`, after checking that no release run is in flight.
- `test_base.py` allows only the new office sketch. The bench checks the preview wires and sample copy text.
