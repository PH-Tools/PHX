---
DATE: 2027-01-01
STATUS: In progress
AUTHOR: Codex
ISSUE: none yet
---

# Residential occupancy · one dwelling across Rooms

**Read.** Phius 2024 r2, Guidebook v26.1.2 §§1.4.4.8 and 1.4.6.9. For the ordinary homes in this
example, add the number of bedrooms to the number of homes. This gives a case headcount. These
sections alone do not settle how to scale an hourly Honeybee schedule. PHI criteria 10c §2.5.4 uses
PHPP's own residential occupancy method for these homes. PHPP output was not tested.

## One house

**Run on the existing canvas.** The live row is one 100 m² Room. Both count inputs on Set Res Occupancy
are blank. Set Residential Program warns that it used the Honeybee load. The resulting HBJSON gives
one unit, zero recorded bedrooms and zero recorded residents. Both PHX files give zero residents.
EnergyPlus still has a People load, with 1.63 at peak and 1.18 on average. This row has no bedroom
input from which to check a Phius result.

**Worked example.** The [bench house](bench/board.html#single-family/existing/set_res_occupancy)
has one home, three bedrooms and three Rooms. The Phius calculation gives 3 + 1 = **4 residents**.
Room order is Kitchen (20 m²), Living (40 m²), Bedrooms (60 m²). All share one Dwelling.

```text
Create Spaces → Set Dwelling → Set Res Occupancy → Set Residential Program → Bldg Segment
                    1 unit        bedrooms, people
```

**Run, written.** Ran the component workers with the bench's Rhino stand-ins. In the second run only
the two count inputs changed. Read each final model back through HBJSON and both PHX writers.

| Inputs for the same three Rooms | Bedrooms stored on Rooms | Residents stored on Rooms | METr and WUFI-Passive case |
| --- | --- | --- | --- |
| Lists of 0, 0, 3 and 0, 0, 4 | 0, 0, 3 | 0, 0, 4 | 4 residents |
| Single values 3 and 4 | 3, 3, 3 | 4, 4, 4 | 12 residents |

The single value repeats for each Room in `program/set_res_occupancy.py` (`_one_value_per_room`).
Set Dwelling already links the Rooms. That link permits a shared density but does not change how
the inputs repeat. Placing the counts on Bedrooms in this test does not put all the heat gains there.

**Run in EnergyPlus.** With the lists, the recorded four residents stay the same at both steps.
The first component sizes density to the yearly mean. The next resets density using the peak
(`program/set_res_program.py`, `set_people`). Both spread people by area.

| House step | Peak people | Mean people | Person-hours/year |
| --- | ---: | ---: | ---: |
| After Set Res Occupancy | 5.55 | 4.00 | 35,040 |
| After Set Residential Program through Bldg Segment | 4.00 | 2.88 | 25,258 |

## Five apartments

**Run.** Recalculated a scratch copy of the official [Phius Multifamily Lighting & Misc Load Calculator v24.0.2](https://www.phius.org/phius-multifamily-lighting-misc-load-calculator)
in Excel. The two residential Rooms on the canvas each represent a floor. Level 1 has 2 units and
3 bedrooms, giving 5 residents. Level 2 has 3 units and 4 bedrooms, giving 7. Excel gave **12 residents**.
As a cross-check, three one-bedroom and two two-bedroom units gave the same result by unit type.
That mix is a test assumption. Only occupancy was checked.

**Run, written.** The live row supplies 5 and 7 people explicitly, and 5 units again at Bldg Segment.
The Segment's Rooms gave 5 units, 7 bedrooms and 12 residents after HBJSON readback. Both PHX files
give 12 residents. EnergyPlus gave 16.65 at peak and 12 on average in the two apartment Rooms.
The corridor had zero and the laundry had a separate 2.15 people every hour. That load is outside
the 12 apartment residents. Whether that common Room represents extra people is still open.

## Check limits

Read METr JSON and WUFI-Passive XML case counts from disk. Neither application was run for these
residential checks. Used EnergyPlus 24.1 with Chicago weather, design days and hourly zone occupant
counts for 8,760 hours in each run. The two live rows required HVAC template expansion. The four
completed runs had warnings and no severe errors. Only occupant counts were checked. No change to
the residential canvas rows or production code.
