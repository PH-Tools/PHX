---
DATE: 2027-01-02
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

**Earlier canvas check.** The initial row had one 100 m² Room. Both count inputs on Set Res Occupancy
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

**Run, written.** The existing E.02-A row supplies 5 and 7 people explicitly, and 5 units again at Bldg Segment.
The Segment's Rooms gave 5 units, 7 bedrooms and 12 residents after HBJSON readback. Both PHX files
give 12 residents. EnergyPlus gave 16.65 at peak and 12 on average in the two apartment Rooms.
The corridor had zero and the laundry had a separate 2.15 people every hour. That load is outside
the 12 apartment residents. Whether that common Room represents extra people is still open.

## Automatic and manual multifamily loads

**Maintainer.** A residential Room can represent several apartments. Count the
units represented by each Room. Keep building totals for MEL and lighting separate
from appliance quantities. The [two supported ways of working](CONSTRAINTS.md#multifamily-walkthrough--2027-01-02)
are to calculate totals in Grasshopper or supply them directly from the workbook.
In the second case the Set inputs take the supplied values. The Get components'
numeric outputs can stay unwired.

**Read.** The [common-area Get worker](https://github.com/PH-Tools/honeybee_grasshopper_ph/blob/16754f8/honeybee_ph_rhino/gh_compo_io/program/get_phius_mf_nonres_data.py#L139-L145)
sums area-based MEL across Spaces. The [Space calculation](https://github.com/PH-Tools/honeybee_ph/blob/f7b38a5/honeybee_energy_ph/load/phius_mf.py#L417-L432)
does not supply a separate building elevator allowance to that sum. The reference
calculator v24.0.2 treats elevator energy separately. See Phius 2024 r2, N-7.

**Next check.** Compare like versions and distinguish the Space subtotal from the
building allowance. Use a synthetic multifamily example with elevator Spaces on
several floors. Check the automatic total and the manual override through PHX.
Keep the project-specific evidence in the project QA/QC record. No changes to components.

## Building Segment precedent

**Read.** The [maintainer's question](CONSTRAINTS.md#residential-walkthrough--2027-01-01)
concerns what a component can know while only Rooms are on the wire. The merged changes divide the work.

| Stage | What shipped |
| --- | --- |
| [Grasshopper #122](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/122) | Bldg Segment creates one read-only Segment and assigns it to each output Room copy. The current worker uses the component solve and sorted Room names for a stable identifier across recomputes. |
| [Honeybee-PH #205](https://github.com/PH-Tools/honeybee_ph/pull/205) | The Segment is on the Room's PH properties. Duplicating a Room retains the reference. Grouping the available Rooms by Segment works before HB Model exists. The Model derives membership from its Rooms. |
| [Honeybee-PH #228](https://github.com/PH-Tools/honeybee_ph/pull/228) and [#240](https://github.com/PH-Tools/honeybee_ph/pull/240) | Format 2 stores Segment definitions once in the Model and links abridged Rooms by identifier. Standalone Rooms can carry a full definition. Older files can have embedded definitions. |
| [PHX #280](https://github.com/PH-Tools/PHX/pull/280) | PHX groups by Segment for certification and refuses repeated Rooms or conflicting definitions under one identifier. |

**Read.** The existing Set Dwelling already creates one `PhDwellings` per branch. It holds the unit
count. The path to it runs through `room.properties.energy.people.properties.ph.dwellings`. Bedrooms
and residents are separate values on each Room's People load. [PHX counts units once per identifier
but sums bedrooms and residents across Rooms](../../../PHX/from_HBJSON/cleanup.py#L255).
The default unassigned state has no residential membership. Common Rooms in the apartment example
illustrate why the Segment's automatic default cannot simply be copied.

**Run.** Replayed the bench with Grasshopper workers at `16754f8`, Honeybee-PH at `f7b38a5` and
PHX at `0926631`. Used Rhino stand-ins and an in-memory JSON round trip through the PHX HBJSON reader.

- Before HB Model, all three house Rooms leaving Bldg Segment shared one Segment and one dwelling.
  The saved Model had one Segment definition. On reload, all three Rooms still shared one Segment.
  They had three separate dwelling objects with the same identifier. PHX counted one unit correctly.
- On a copy, clearing only the Bedrooms Room's People override restored Program People. The Room kept
  its Segment but lost its dwelling link. After reload PHX still found one unit through the other Rooms,
  with zero bedrooms and zero residents. This is a load replacement check, not a new modeling workflow.
- Set Residential Program already calculates the cooktop load before Bldg Segment. The four-resident
  input gave **400 kWh/year** summed over the three Rooms. Repeating four on every Room gave
  **1,200 kWh/year**. These are Process watts times scheduled hours, without a new simulation.
  [Grasshopper #237](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/237) and
  [PHX #587](https://github.com/PH-Tools/PHX/pull/587) address appliance quantity. Counting the device
  once at export cannot correct watts already assigned to Rooms.

## Open sketch for the house

**Maintainer preference.** Create a PhDwelling, then set it on Rooms through their People loads.
One record shared by the three loads could carry one unit and three bedrooms, giving four residents
under the ordinary Phius rule. The Room People loads still describe
where and when people contribute heat. A component with one Room could read the household count.
Dividing gains by floor area still takes the full set of participating Rooms. A Segment total needs
each distinct dwelling in its scope. The apartment check is two floor groups representing five units,
with the laundry and corridor outside those groups.

**Three-Room sketch.** The same object is accessible from any of the three output Rooms before HB Model.
The [live mock](#live-two-room-house) uses the two Rooms in the maintainer's updated row.

```text
1 unit + 3 bedrooms → Create Dwelling → PhDwelling ─┐
                         Kitchen, Living, Bedrooms ─┴→ Set Dwelling → 3 Rooms

Kitchen  → People → PH ───┐
Living   → People → PH ───┼→ one PhDwelling · 1 unit · 3 bedrooms · 4 residents
Bedrooms → People → PH ───┘
```

The shared identifier lets the components and PHX count this household once. In this sketch the
headcount belongs to the Dwelling. Copying four into each of today's per-Room resident fields would
still give twelve. The on-disk representation, peak versus mean, partial groups and apartment grouping
remain open.

## Keeping the link on People

**Read, run.** Inspected the installed Grasshopper components and replayed their Honeybee Energy
operations on copies of the bench house after Bldg Segment. These runs use today's `PhDwellings`
and per-Room counts. Each went through HBJSON and the PHX writers. METr JSON and WUFI-Passive XML
agreed. The canvas was unchanged.

| Operation on the Bedrooms Room | Rooms linked after reload | Residents in each file |
| --- | ---: | ---: |
| Original assignment | 3 | 4 |
| HB Apply Absolute Load Values with one person | 3 | 4 |
| HB Apply Room Schedules with an always-on occupancy schedule | 3 | 4 |
| HB Apply ProgramType keeping overrides | 3 | 4 |
| HB Apply ProgramType with `overwrite_` true | 2 | 0 |

The count and schedule edits duplicate the existing People including its PH properties. Setting
one person lowered the Bedrooms peak from two to one. The PH headcount stayed at four. The two
values do not synchronize automatically.

The full reset reverts to the Program's People. Today's Bedrooms Room held all the PH counts, so
discarding its override lost them. Resetting only the Kitchen also removed its link but left four
residents in both files. With a shared Dwelling the remaining links could still supply four, while
the reset Room would be outside the group. Resetting all three removed every link. In the apartment
example, resetting Level 1 left only Level 2's three units and seven residents.

**Run.** With no People to start, today's Set Dwelling created a zero-density People load. Its
dwelling link and zero density survived an HBJSON round trip.

**Maintainer.** [Clearing People ends this Room's membership](CONSTRAINTS.md#residential-walkthrough--2027-01-01).
Keeping membership through arbitrary replacement would require a link independent of the old load.
The first sketch keeps a single link on People and assumes the Program comes first.
The [interactive comparison](#replace-people-in-one-room) tests the alternative.

## Live two-Room house

The first sketch below tested a separate creation step. The [current P.01-A row](#one-workflow-across-three-models)
combines creation and assignment in Set Dwelling.

**Run in Grasshopper.** The current single-unit row has two stacked 100 m² Rooms. The existing
Set Res Occupancy inputs are 0, 1 bedrooms and 0, 2 people. The blue mock initially branched from
Create Spaces after HB Solve Adjacency. It now has its own copy of the geometry and Create Spaces.

```text
Create Spaces ──────────────────────────────┐
1 unit + 1 bedroom → Create Dwelling ───────┴→ Set Dwelling ─┬→ Get Occupancy → 1 bedroom, 2 people, 1 unit
                                                         └→ Set Residential Program → Bldg Segment
```

**Mock.** Create Dwelling and Set Dwelling are GhPython examples for these inputs only. Changing
the numbers does not run a calculator. The first sends one existing `PhDwellings` object with
temporary bedroom and resident values. The second assigns that same object to both copies' People
loads. For today's components, it also supplies the existing two lists internally to the current
Set Res Occupancy worker. This compatibility step makes the counts readable by the installed
components. It is not a decision about the new storage format.

**Verified.** Both Rooms shared the same object immediately after Set Dwelling and still shared it
after the installed Set Residential Program and Bldg Segment. Get Occupancy read one unit, one bedroom
and two residents. The assigned peak changed from 1.3873 to 1 per Room across the Program step.
After HBJSON readback PHX held one unit, one bedroom and two residents. METr JSON and WUFI-Passive
XML both contained two residents. The temporary fields are absent from HBJSON. The exported counts
came from the existing Room fields. No new EnergyPlus simulation for this row.

## Unit count on Bldg Segment

**Read.** [PHX change d59c4395 on 2023-02-03](https://github.com/PH-Tools/PHX/commit/d59c43954fb027dfba8a3cbf96fc6c0a1a227198)
switched the PH case unit count from `BldgSegment.num_dwelling_units` to the Room's People PH
properties. Today [cleanup](../../../PHX/from_HBJSON/cleanup.py#L255) totals units once per distinct
dwelling in the Rooms being merged, with a minimum of one. Both the [zone](../../../PHX/from_HBJSON/create_building.py#L434)
and the [case](../../../PHX/from_HBJSON/create_variant.py#L348) use that result. The floor count still comes
from the Segment. The [PHPP Verification writer](../../../PHX/PHPP/phpp_app.py#L436) uses the same PHX
case unit count. This last path was traced only.

**Run, written.** Used the bench component workers with Rhino stand-ins. With `num_dwelling_units_`
unwired, Bldg Segment stored 1 in HBJSON. With 77 supplied it stored 77. Both runs gave the following
counts in PHX and in the [METr](../../../PHX/to_METr_JSON/metr_schemas.py#L1655) and
[WUFI-Passive](../../../PHX/to_WUFI_XML/xml_schemas.py#L413) files read back from disk.

| Rooms | Unit count in both files |
| --- | ---: |
| House with a shared dwelling | 1 |
| Apartments with groups of 2 and 3 units | 5 |

Changing only the serialized Segment count to 1, 5 or 77 gave the same results. With no assigned
dwelling and a Segment count of 77, both files gave 1. The Segment count supplied no fallback.

**Compatibility.** The Grasshopper worker still validates and stores this input. Honeybee-PH copies
and serializes the field. The schema accepts it. In both examples, giving one Room a different count
under the same Segment identifier triggered a conflict when saving the Model to a dictionary.
Retiring a visible input and deleting the stored field are separate decisions. The apartment canvas
still has a wire to this pin. The house mock leaves it empty.

## Two units across three Rooms

**Run on the existing canvas.** Follow the [maintainer's unit labels](CONSTRAINTS.md#residential-walkthrough--2027-01-01).
The three stacked Rooms each have 100 m² of floor area. The index on Split List is 1.
The first output is the single Room. Room names below are from this solve.

| Unit | Split output | Rooms | Existing bedroom entries | Existing people entries | EnergyPlus peak per Room |
| --- | --- | --- | --- | --- | --- |
| A | List B | Room 14, Room 15 | 0, 1 | 0, 2 | 1, 1 |
| B | List A | Room 13 | 1 | 2 | 2 |

**Rule and calculator.** Each one-bedroom home has two residents under §1.4.4.8.
Recalculated the two unit types in a scratch copy of the official multifamily workbook in Excel.
It gave two units, two bedrooms and four residents. Only occupancy was checked.

**Run, written.** The live row has two Set Residential Program components feeding one Bldg Segment.
For comparison, passed both Set Res Occupancy results together through one call to the installed
Program worker in Grasshopper. It grouped the three Rooms by dwelling. Applied the same Segment
to the output copies. Both runs gave two units and four residents in METr JSON and WUFI-Passive XML.
METr had two dishwashers in each run. In EnergyPlus 24.1 all 26,280 hourly Room counts matched
between runs. The building had 25,258 person-hours, about 2.88 people on average. Both simulations
finished with 19 warnings and no severe errors. No PHPP run or application-level METr or WUFI check.

**Control.** Assigned the same existing dwelling to all three copies before the one Program call,
leaving the per-Room PH counts in place. PHX still had four residents, but both files now gave
one unit, METr had one dishwasher, and the Program distributed the peak equally across all three Rooms.
A correct resident total alone misses that error.

## Dwelling identity and Room branches

**Maintainer.** [One PhDwelling output means one dwelling](CONSTRAINTS.md#residential-walkthrough--2027-01-01)
even across two Set Dwelling components. Separate creations with identical inputs can represent
separate households. Creating and assigning in one step is also acceptable.

**Sketch only.** One Set Dwelling takes a tree of Rooms. Each branch supplies the inputs for
one new PhDwelling. The two Rooms on the first branch share the same reference on People.
This uses the branch grouping of today's component. Entering the bedrooms once per branch and
deriving the resident count are the new parts. No separate PhDwelling input in this sketch.

```text
{0} Unit A · 2 Rooms · 1 bedroom ─┐                ┌─ A · 2 residents
                                 ├─ Set Dwelling ─┤
{1} Unit B · 1 Room  · 1 bedroom ─┘                └─ B · 2 residents

All three assigned Rooms → Set Residential Program → Bldg Segment
```

**Run, written.** Recreated the three 100 m² Rooms with the component workers and Rhino stand-ins.
One call to today's Set Dwelling with two branches produced two distinct identifiers. The first
two Rooms shared the same dwelling. Used today's Set Res Occupancy with bedroom entries 0, 1, 1
and resident entries 0, 2, 2. Kept those Rooms fixed and varied which reached each Program call.

| Rooms per Set Residential Program call | Design people by Room | Scheduled cooking, kWh/year | METr dishwasher count |
| --- | --- | ---: | ---: |
| All three together | 1, 1, 2 | 400 | 2 |
| Both A Rooms together, B separately | 1, 1, 2 | 400 | 2 |
| First A Room alone, second A Room with B | 1, 2, 2 | 500 | 3 |

All three runs still gave two units and four residents in METr JSON and WUFI-Passive XML after
HBJSON readback. These design people and scheduled kWh are from the Room loads, without another
EnergyPlus run. The separate calls in the last row each saw only part of A. The result illustrates
why a shared identifier alone cannot distribute the loads. All Rooms of a household need to meet
when those loads are calculated. The test used the existing workers and left the canvas unchanged.

## Live two-unit mock

**Run in Grasshopper.** The blue row below TWO-UNITS | EXISTING has its own three stacked
100 m² solids. Split List at 1 and Entwine keep the existing order. The first branch holds
Unit B alone. The second holds Unit A lower and upper. The Rooms by dwelling panel shows both.

One Set Dwelling mock takes one unit and one bedroom per branch, fixed for this example.
Each branch gets a distinct dwelling shared by the copied People loads. The mock also
supplies the legacy counts to the installed occupancy worker. Get Occupancy and Set Residential
Program each receive all three Rooms flattened. Bldg Segment receives the Program output
with its unit input unwired.

**Verified.** Both A Rooms shared one object and B had a different identifier after assignment
and after Bldg Segment. No runtime messages. Get Occupancy read two units, two bedrooms and
four residents. Final peaks were two in Unit B and one in each Room of A. After HBJSON readback
both PHX files gave two units and four residents. METr JSON also held two dishwashers.
The hourly comparison follows below.

## One workflow across three models

**Run in Grasshopper.** P.01-A now uses the combined Set Dwelling from P.01-B. P.02-A is a
separate copy below E.02-A. Each branch supplies its Rooms, unit count and total bedrooms once.
The resident count is an output of the calculation. The unit input on Bldg Segment is unwired.

| Mock | Rooms grouped on each branch | Units | Bedrooms | Residents | Building totals (units, bedrooms, residents) |
| --- | --- | --- | --- | --- | --- |
| P.01-A | Both Rooms of the house | 1 | 1 | 2 | 1, 1, 2 |
| P.01-B | B alone / both Rooms of A | 1 / 1 | 1 / 1 | 2 / 2 | 2, 2, 4 |
| P.02-A | First apartment floor / second apartment floor | 2 / 3 | 3 / 4 | 5 / 7 | 5, 7, 12 |

**Sketch.** Each branch creates one record shared by its Rooms' People loads. In P.02-A that
record describes several units. Counting distinct records would give two units instead of five.
Count each record once and sum its unit count. Individual apartments cannot be recovered from
the floor totals. The choice of how to represent those groups in Honeybee-PH remains open.

**Wiring.** P.02-A grafts and simplifies all three inputs so the lists line up by floor.
Flatten the residential output into Get Occupancy and the existing multifamily residential load
component. Keep corridor and laundry on the non-residential load path until Bldg Segment.
Neither common Room acquired a dwelling. The house and two-unit rows feed all residential Rooms
to one Set Residential Program call. Splitting a household between calls can still duplicate
loads as shown in the [split household check](#dwelling-identity-and-room-branches).

**Mock limits.** The GhPython components use fixed examples. They attach an existing
`PhDwellings` object per branch and supply the counts on People for the installed workers.
The counts survive HBJSON through those existing fields. Shared identity after serialization
and calculation for arbitrary inputs remain untested.

**Verified.** Get Occupancy and PHX after HBJSON readback matched all three totals. METr JSON
and WUFI-Passive XML contained the matching unit and resident counts for each pair. The four
multifamily residential load outputs also matched E.02-A. EnergyPlus matched every hourly
Room occupant count in the three pairs, matching Rooms by geometry (9 Rooms × 8,760 hours).

**Open question.** What does the resident count mean for the schedule? In P.01-A and P.01-B
the final peaks are 2 and 4 with annual means of 1.44 and 2.88. In P.02-A the apartment Rooms
average 12 and peak at 16.65, excluding the laundry. The combined assignment preserves both
behaviors. The comparison establishes agreement with the existing rows only.

## Same Rooms, different People loads

**Read, run.** The difference begins in `honeybee_grasshopper_ph`, before HB Model or PHX.
The same presence schedule reaches 100% and averages 72.0833% in both paths. The change
is in the number of people present when the schedule reads 100%.

- [Set Res Occupancy](https://github.com/PH-Tools/honeybee_grasshopper_ph/blob/16754f8/honeybee_ph_rhino/gh_compo_io/program/set_res_occupancy.py#L105-L124)
  divides residents by mean presence and floor area. The combined mock calls this worker.
  Three residents divided by 0.720833 gives a peak of 4.16.
- [Set Residential Program](https://github.com/PH-Tools/honeybee_grasshopper_ph/blob/16754f8/honeybee_ph_rhino/gh_compo_io/program/set_res_program.py#L179-L200)
  sets People again, dividing residents by floor area alone. Three now means the peak.
  Mean presence times three gives 2.1625 people.
- [Set Phius MF Residential Room Loads](https://github.com/PH-Tools/honeybee_grasshopper_ph/blob/16754f8/honeybee_ph_rhino/gh_compo_io/program/set_phius_mf_res.py#L280-L295)
  copies the Rooms and adds appliances, lighting and miscellaneous loads. It preserves People.
  The two-unit model uses the first Program, so it follows the house even with multiple units.

**Rule.** Phius 2024 r2 §1.4.4.8 establishes residential headcount. The full-year assumption
in §1.4.4.4 concerns hot-water use. Neither section establishes a different EnergyPlus
presence calculation for these two residential paths.

**Controlled run.** On copies of the three 100 m² Rooms upstream of P.01-B, tested one
shared dwelling with two bedrooms and three residents. Used the installed Grasshopper
workers, then Bldg Segment, HBJSON reload, PHX writers and EnergyPlus 24.1. The combined
step uses one group and supplies legacy counts on the last Room. The separate steps use
the bedroom and people lists in [Grasshopper #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242).
The multifamily worker here tests the same home, outside its usual building context.

| Order | Peak | Annual mean | Person-hours/year | Dishwasher kWh/year |
| --- | ---: | ---: | ---: | ---: |
| Combined only | 4.16 | 3.00 | 26,280 | No appliance |
| Combined → single-family Program | 3.00 | 2.16 | 18,943.5 | 269 |
| Combined → multifamily loads | 4.16 | 3.00 | 26,280 | 269 |
| Either load component → combined | 4.16 | 3.00 | 26,280 | 807 |
| Occupancy → dwelling → single-family Program | 3.00 | 2.16 | 18,943.5 | 269 |
| Occupancy → single-family Program → dwelling | 3.00 | 2.16 | 18,943.5 | 807 |
| Dwelling → single-family Program → occupancy | 4.16 | 3.00 | 26,280 | 269 |

**Written.** Each file had one unit and three residents. Both writers counted one dishwasher
whenever one was assigned. Without a dwelling at load creation, the workers sized one dishwasher
per Room. Later grouping changed the exported count while leaving the assigned watts intact.
EnergyPlus electricity summed by dishwasher Process identifier matched the integrated schedules.

**Tested sketch.** The [maintainer](CONSTRAINTS.md#residential-walkthrough--2027-01-01) finds
this interpretation reasonable. The [Phius rule check](RULES.md#which-occupancy-number-goes-where)
separates the case headcount from this EnergyPlus choice. In the sketch, Set Dwelling alone
sets People. The test used three people at full presence and preserved that assignment
through either load component. The experiment restored copies of those People after running each installed worker.
Both paths then matched all 26,280 Room-hours of the single-family run, with 269 kWh/year for
the dishwasher. Choosing peak means three residents can all be home together. Choosing mean
instead requires more than three at full presence. Neither result establishes a certification rule.

## What the combined step covers

**Read, run.** Compared the current GitHub issue bodies with the mock and controlled runs.
The combined input removes a separate wiring step. The following behaviors remain distinct.

- [Grasshopper #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and
  [PHX #589](https://github.com/PH-Tools/PHX/issues/589) remain open. The tested sketch
  reconciles People when dwelling assignment comes first. Late assignment still triples
  dishwasher energy. Regrouping, partial households, independent kitchens, user equipment
  and a Room outside certification need separate checks.
- [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305) remains open.
  On copies of P.01-A after Bldg Segment, resetting the loads of the Room carrying the
  legacy counts to its Program removed its dwelling link. The other Room kept the unit,
  but both exports fell from two residents to zero. In P.01-B, resetting the single-Room
  unit left one of two units and two of four residents. Reversing the Room list before
  HBJSON gave the same results with and without resets. The reported order-dependent unit
  count did not reproduce here. A shared record on People alone cannot keep a reset Room
  linked when its People is replaced. The maintainer accepts that consequence.
  The [conflicting records test](#when-a-room-leaves-the-dwelling) reproduces the order problem separately.
- [PHX #596](https://github.com/PH-Tools/PHX/issues/596) concerns the receiving calculation.
  Both writers emitted three zero-count Space rows alongside three zone residents in the
  controlled example. The effect in the receiving applications remains unknown.
- [Grasshopper #74](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/74) and
  [PHX #112](https://github.com/PH-Tools/PHX/issues/112) name separate model checks.
  All ten controlled runs kept three EnergyPlus zones and three distinct ideal-loads systems.
  These synthetic runs do not cover the named acceptance models.

## Replace People in one Room

**Run in Grasshopper.** The [#305](https://github.com/PH-Tools/honeybee_ph/issues/305)
comparison takes copies of P.01-A after Bldg Segment. Room 1 keeps its override. Room 2 carries
the existing bedroom and resident counts. The installed HB Apply ProgramType assigns a new
Program to Room 2 with the same presence schedule. The replacement People has no dwelling.
The other Program loads match after HBJSON readback.

| Overwrite | Room 2 Program peak | Rooms linked today | PHX bedrooms | Residents in METr and WUFI files | EnergyPlus house peak / mean |
| --- | ---: | ---: | ---: | ---: | ---: |
| Off | 1 | 2 | 1 | 2 | 2 / 1.44 |
| On | 1 | 1 | 0 | 0 | 2 / 1.44 |
| On | 2 | 1 | 0 | 0 | 3 / 2.16 |

**Read, run.** Overwrite clears the Room's load overrides. Honeybee Energy then gets People
from the Program. The PH data on the old People are no longer reachable. The Building Segment
stayed on both Rooms. The first two runs matched all 17,520 hourly Room occupancy values.
In the third, only Room 2 changed. Each EnergyPlus 24.1 run finished with 14 warnings and
no severe errors. Both Room orders gave the same PHX totals and one unit in both files.
The reported unit-count change remains unreproduced in this example.

**Mock, run.** The two panels now separate where the link lives from where the counts live.
Both read one household record once by identifier. Neither changes the actual exports above.

- **A · People link (green).** The mock uses the temporary household counts on the shared
  dwelling created by Set Dwelling. With Overwrite off, both Rooms reach the same record.
  With Overwrite on, Room 2 loses its link. Room 1 still reaches one bedroom and two
  residents. A subsequent component grouping by dwelling sees only Room 1 in Home A.
  If the last link disappears, no Room carries that home forward. The temporary counts
  are absent from today's HBJSON.
- **B · Room link (blue).** A temporary marker in each copy's Room user data stands in for
  a link on Room PH. Both Rooms stayed in Home A in both toggle positions. Both copies
  retained the identifier after HBJSON reload in either order. PHX ignores the marker.

**Maintainer.** A matches the expected behavior. The Room leaves the dwelling. Clearing
the final link removes the household from the assigned Rooms. Keeping the data on the
shared record matters even when the Room that leaves held all of today's per-Room counts.

## When a Room leaves the dwelling

**Run, written.** Rechecked the issue bodies and tested P.01-A on copies in Grasshopper.
This time Room 1 leaves. Room 2 still holds both legacy PH residents. Used the same replacement
Program as the toggle above. Both Rooms remain wired into the building. The before-loads case
passes both Rooms to the installed single-family Program. The following are current worker
and writer results. The new household storage is still a sketch.

| Room 1 operation | EnergyPlus peak people | Dishwasher electricity, kWh/year | Dishwasher quantity in both files |
| --- | ---: | ---: | ---: |
| Keep both Rooms in the dwelling | 2.00 | 269 | 1 |
| Replace People via Program after loads | 2.00 | 269 | 2 |
| Replace People via Program before loads | 2.72 | 538 | 2 |
| Clear only the People override after loads | 6.27 | 269 | 2 |

All four exported one unit and two residents. EnergyPlus 24.1 gave identical hourly occupancy
in the first two runs. Checked annual electricity by dishwasher Process identifier and read
back METr JSON and WUFI-Passive XML. These tests establish file quantities only.

- **After loads** ([PHX #589](https://github.com/PH-Tools/PHX/issues/589)). Each Room retains
  134.5 kWh/year of the same dishwasher. [PHX groups Process loads by current dwelling](../../../PHX/from_HBJSON/cleanup.py#L610).
  Once Room 1 has no link, it forms a separate group. The shared appliance counts twice.
- **Before loads** ([Grasshopper #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242)).
  The [Program falls back to Honeybee People](https://github.com/PH-Tools/honeybee_grasshopper_ph/blob/16754f8/honeybee_ph_rhino/gh_compo_io/program/set_res_program.py#L143-L154)
  for the detached Room. It sizes a separate set of appliances there. Exclusion from Home A
  alone does not prevent a second set when both Rooms go through this component.
- **Clearing only People** restores the underlying Program. Here that is Generic Office.
  EnergyPlus still sees people in the Room. This is specific to the Program on this example.
- **Last link**. Overwriting both Rooms after loads left zero linked units and zero residents.
  [PHX's minimum of one](../../../PHX/from_HBJSON/cleanup.py#L258) still gave one unit in
  both files. The two dishwasher shares still totaled 269 kWh/year and exported as two.

**Separate reproduction of [#305](https://github.com/PH-Tools/honeybee_ph/issues/305).**
On a synthetic HBJSON copy only, gave the same dwelling identifier unit counts of one
and two on different Rooms. [The first definition wins](https://github.com/PH-Tools/honeybee_ph/blob/f7b38a5/honeybee_energy_ph/dwellings.py#L146-L159).
Reversing the Rooms changed both files from one unit to two. Ordinary overwrites did not
create conflicting records. Test disagreement explicitly when introducing shared definitions.

**Still open.** The People link decision does not resolve how to identify shared generated
loads after regrouping. A warning before export is one option. Independently entered
appliances can represent real separate kitchens. The temporary household totals disappear
on HBJSON reload. [Schema #2](https://github.com/PH-Tools/honeybee-ph-schema/issues/2)
and [PH-Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108) still
need version and producer round trips. [REVIVE #5](https://github.com/PH-Tools/honeybee_REVIVE_grasshopper/issues/5)
uses a separate outage count. No outage model or receiving application was run.

## Who added the dishwasher?

**Rule.** Phius 2024 r2 §1.4.4.8 (PDF pp. 97–100) uses a device list and references
case occupants for dishwashing. METr follows the same section (§1.4.6.9, p. 165).
That reference does not describe how to divide a dishwasher's EnergyPlus gains across
Rooms. The energy below comes from the installed Honeybee-PH default, not a certification
value. PHPP has its own dishwasher calculation (PHPP 10 manual §34.5, p. 364).

**Run, written.** P.01-A has one dwelling and two Rooms. Each path below starts at the
same Set Dwelling output with no appliances. The live canvas uses separate paths so the
manual component does not add to the Program's appliances. Get Occupancy supplies the
existing manual count inputs. The fixed comparison also ran the workers with one Room
wired and with separate calls. Bldg Segment and HBJSON reload preceded PHX conversion.

| Assignment | Room 1 and Room 2, kWh/year | EnergyPlus total, kWh/year | Dishwasher quantity in both files |
| --- | --- | ---: | ---: |
| Set Residential Program | 134.5 + 134.5 | 269 | 1 |
| Add Process Equipment once with both Rooms | 269 + 269 | 538 | 1 |
| Add Process Equipment on Room 1 only | 269 + 0 | 269 | 1 |
| Add Process Equipment separately on each Room | 269 + 269 | 538 | 2 |

**Run.** Repeated the first two cases after overwriting Room 2's People via Program.
Each annual total stayed unchanged. METr JSON and WUFI-Passive XML now counted two
dishwashers in both cases. EnergyPlus 24.1 completed all six runs with warnings and no
severe errors. Summed hourly dishwasher electricity by Process identifier. The first two
live component outputs also matched the worker runs for scheduled energy and file counts.
No PHPP export or receiving application calculation. The effect of reference quantity on
the receiving calculation remains open ([PHX #549](https://github.com/PH-Tools/PHX/issues/549)).

**Read, run.** The [Program](https://github.com/PH-Tools/honeybee_grasshopper_ph/blob/16754f8/honeybee_ph_rhino/gh_compo_io/program/set_res_program.py#L368-L423)
divides the appliance watts. [Add Process Equipment](https://github.com/PH-Tools/honeybee_grasshopper_ph/blob/16754f8/honeybee_ph_rhino/gh_compo_io/program/add_process_equip.py#L160-L216)
puts the full load on each Room. Both repeat the Process and equipment identifiers across
the two Rooms in a single call. Even distinct households in P.01-B and the two floor groups
in P.02-A shared identifiers within each model. [PHX](../../../PHX/from_HBJSON/cleanup.py#L610)
uses current dwelling membership to tell them apart. The identifiers alone do not tell
a shared appliance from two independent installations.

**Sketch only.** The component creating the load records the assignment on the Process PH
data. A household default gets one assignment per dwelling group with its quantity. Its
Room shares refer to that same assignment. A manual appliance gets a separate assignment
for each receiving Room. PHX can count each assignment once even after People changes.
No new modeler input in this sketch. With both Rooms still present, changing People alone
leaves the Program dishwasher at one and the manual pair at two. The split of gains is
a separate decision. Partial exports, copied Rooms, rerunning a Program, occupant-dependent
energy and old files without this information remain open.

## One Create output

**Run.** Repeated the one-home comparison with a single Create Electrical Equipment
worker output reused as input. Each Add below is one call to Add Process Equipment.
Used two equal Rooms in one Building Segment, a dishwasher set to 269 kWh/year and
quantity one unless noted. Ran the component workers, reloaded HBJSON and converted
to PHX. Room totals integrate the schedules. No new EnergyPlus or writer run here.

| Wiring | Equipment IDs | Process IDs | PHX rows × quantity | Room total, kWh/year |
| --- | ---: | ---: | --- | ---: |
| One Create, one Add with both Rooms | 1 | 1 | 1 × 1 | 538 |
| One Create, two Adds, one per Room | 1 | 2 | 1 × 2 | 538 |
| Two Creates, two Adds, one per Room | 2 | 2 | 2 × 1 | 538 |
| One Create with quantity two, one Add on Room 1 | 1 | 1 | 1 × 2 | 538 |
| Default dishwasher selected separately in two Adds | 1 | 2 | 1 × 2 | 538 |
| Phius default package, one Add with both Rooms | 1 | 1 | 1 × 1 | 538 |

**Read, run.** [Default copies](https://github.com/PH-Tools/honeybee_ph/blob/f7b38a5/honeybee_energy_ph/load/ph_equipment.py#L304-L329)
reuse an identifier within a session. [PHX](../../../PHX/from_HBJSON/cleanup.py#L586-L630)
merges rows by equipment ID within a Segment. Quantity also depends on the Process, dwelling
and stored counts. Two examples show why a shared ID alone cannot set quantity to one.

- P.01-B geometry, one Add with the default set across both homes. The dishwasher had one
  equipment ID and one Process ID. PHX counted two. The three Rooms scheduled 807 kWh/year.
  Sharing one dishwasher within each home gives 269 + 269 = 538 kWh/year in the sketch.
- E.02-A multifamily worker. The same dishwasher and Process IDs appear on both floors.
  One per unit gives two on one floor and three on the other. PHX counted five.

**Mock B.** One created dishwasher could describe one installation shared across Rooms.
Another Create gives independent placement. Quantity covers identical appliances in one
place. Residential defaults can create one per represented dwelling without five manual
Creates. A single Add sees all its Rooms and can split the watts. Separate Adds cannot see
each other's Rooms. Counting once in PHX leaves the full load on each Room in Honeybee.
A global ID rule also changes the earlier office expectation of one installation per Room.

## What the first Add can see

**Run.** One home, one created dishwasher. Repeated the worker and HBJSON check above
with only the kitchen connected, then with the living room on a second Add. The first
Add gets exactly the same appliance and kitchen in both cases. It schedules 269 kWh/year
both times. In the second case the other Add independently schedules another 269.
An automatic equal split would require the first Add to return 269 in the first case
and 134.5 in the second with identical inputs.

**Mock.** Feeding both Rooms to one Add gives it enough information to split the load
locally. Today that wiring still schedules 538 kWh/year, even though PHX counts one.
Only the separate-Add example needs another place to see both Rooms for an automatic split.

## Where the Rooms meet

**Maintainer.** Tentatively expects an equal split for two separate Adds fed by the
same Create in one home. Each Add sees only its own input Rooms. A wire count cannot
tell it which Rooms reach the final model.

**Read, run.** The three residential mock rows already flatten Rooms into Bldg Segment.
[That worker](https://github.com/PH-Tools/honeybee_grasshopper_ph/blob/16754f8/honeybee_ph_rhino/gh_compo_io/building_segment.py#L256-L287)
collects thermal bridges across the list and returns Room copies. It leaves appliance
loads alone. The two resulting Process objects still referenced their respective input
loads. Editing their watts in place also changed the upstream Rooms in a controlled test.

**Run.** Added a third Room without the appliance to the one-home worker example.
Gave the first two Rooms the same created dishwasher through separate Adds. Tested these
changes in memory on independent copies of the Process loads after Bldg Segment.
Integrated schedules after HBJSON reload and read the PHX device quantity.

| Test | Room 1, 2, 3 in kWh/year | PHX quantity |
| --- | --- | ---: |
| Today's two Adds | 269, 269, 0 | 2 |
| Divide watts equally, retain separate Process IDs | 134.5, 134.5, 0 | 2 |
| Divide watts equally, share the Process ID | 134.5, 134.5, 0 | 1 |

**Mock B.** Use Bldg Segment as the point where the two assignments meet. For this
one appliance, find the two distinct receiving Rooms by installation identity. Set each
copy from the original total divided by two, leaving the third Room alone. Send the
resulting Rooms to HB Model so EnergyPlus sees the shares too. The common Process ID
tested above exercises today's PHX merge within one dwelling. It does not establish
a general identity rule for reusable defaults.

**Open.** Is one Bldg Segment a reasonable boundary for sharing? A path that bypasses
it, adds equipment later or splits the appliance across Segments misses this step.
The sketch adds no component. No new EnergyPlus run or writer check.

## Final PHX quantity

**Maintainer.** The final PHX state is the test here. No real case was identified
for dividing one physical appliance across multiple Rooms. Set aside the Bldg Segment
sketch above. The Room wattage split answers a separate simulation question.

**Run, written.** One dwelling and one Segment. Reused the same created dishwasher
in the first three tests. Ran the workers through HBJSON reload and PHX conversion.
Read the dishwasher entries in the METr JSON and WUFI-Passive XML back from disk.

| Assignment | PHX rows × quantity | METr quantity | WUFI quantity |
| --- | --- | ---: | ---: |
| 1. Kitchen only | 1 × 1 | 1 | 1 |
| 2. Separate Adds on kitchen and living room | 1 × 2 | 2 | 2 |
| 3. One Add with both Rooms | 1 × 1 | 1 | 1 |
| Explicit quantity two in the kitchen | 1 × 2 | 2 | 2 |
| One Add with the Phius default set and both Rooms | 1 × 1 | 1 | 1 |

**Written.** In each format the complete dishwasher entry in step 2 matched the
explicit quantity-two entry. Steps 1 and 3 matched each other. Separate Creates
followed by separate Adds gave two rows of one. One default set gave eight device
entries of quantity one. These checks say nothing about how the receiving applications
calculate energy from the fields.

**Run, written.** As a control only, gave both Processes in step 2 the same Process
identifier after HBJSON reload, keeping both full Room loads. The resulting dishwasher
entry matched step 1 in both files. The PHX count can change independently of the
Room watts. That control is not a design for assigning identifiers.

**Open.** A manual appliance can go in its Room and a default set can cover a whole
dwelling. The remaining question is what one manual selection sent to multiple Rooms
in one Add means. Today its PHX count matches the household default in this example.

## One call or two

**Maintainer.** Only the first row below models the default set for this house.
The other rows are diagnostic controls. Do not design a way to share one physical
appliance across separate Adds or assign that task to Bldg Segment. The default
dishwasher count already matches the intended final PHX state.

**Run, written.** Held one synthetic dwelling, four Rooms, one Segment and the Phius
default set fixed. Changed only the Room grouping at Add Process Equipment. Read
the dishwasher after HBJSON reload, PHX conversion and both file writes. Letters
stand for distinct dishwasher Process IDs within a test.

| Rooms per call | Process IDs on Rooms 1–4 | PHX rows × quantity | METr quantity | WUFI quantity |
| --- | --- | --- | ---: | ---: |
| All four together | A A A A | 1 × 1 | 1 | 1 |
| First pair, second pair | A A B B | 1 × 2 | 2 | 2 |
| Each separately | A B C D | 1 × 4 | 4 | 4 |

All three tests had one dishwasher equipment ID. Each call created its own Process.
For this default dishwasher in a single dwelling, PHX counts one per distinct Process.
The distinction is the number of calls with the list split, independent of the number
of Rooms in each list. This describes current behavior only.

## Check limits

Read METr JSON and WUFI-Passive XML case counts from disk. Neither application was run for these
residential checks. Used EnergyPlus 24.1 with Chicago weather, design days and hourly zone occupant
counts for 8,760 hours in each run. The six paired building runs compared occupant counts. The ten
controlled runs also checked dishwasher electricity where present. All used HVAC template
expansion and finished with warnings and no severe errors.
The mocks are in memory only. The existing rows and production code are unchanged.
