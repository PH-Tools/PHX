---
DATE: 2026-12-31
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Shared acceptance cases

Use these IDs in each repository's tests and evidence. All numbers here are synthetic. Freeze inputs, expected outputs by target, units and tolerances before changing behavior. A pending expectation requires a decision or a measurement. It cannot pass by matching a new export to itself.

## Core examples

| ID | Change one thing | Required observation |
| --- | --- | --- |
| A1 | One household, three Rooms, three bedrooms, four stated residents. Replace the Room People override carrying the facts with inherited People of equal scheduled presence. Then replace the Program. | Membership, one unit, three bedrooms and four residents survive both. Check each member and exported fields. A fallback minimum of one unit can hide lost membership. |
| A2 | Three equal Rooms, one shared dishwasher rated at 269 kWh/year in the GH example. Reverse Set Dwelling, residential loads and Segment order. Repeat with unequal areas, an excluded recipient and a distinct second installation. | One shared assignment integrates to 269 across Rooms in either order. Three independent assignments give 807. Preserve the intended recipient shares, independent kitchens and product reuse. Exercise Add Process Equipment separately. |
| A3 | One Room, one Dwelling record, three units, three bedrooms, six stated residents and two installed dishwashers. Test totals alone, then supply a studio, a one-bedroom and a two-bedroom unit. Split or reorder Rooms, save and reload. | Both inputs keep totals of 3 units, 3 bedrooms, 6 residents and 2 machines. The first has no inferred mix. The second retains the supplied mix. Neither assigns a machine to a particular unit without evidence. |
| A4 | One 100 kWh/year per-unit load, three units. Try omitted, numeric and text 0, 1, 2, integral decimal text, malformed, negative and fractional counts. Include Lighting and Process paths. | Enabled counts 1 and 2 integrate to 300 and 600. New explicit off gives zero. Compare legacy defaults separately. Report invalid inputs at the owning boundary. Test direct and merged conversions. |
| A5 | Three residents, constant half presence, 8,760 hours. Compare new generation with a saved annual-mean definition. Then edit the schedule. | New generation gives three design people, 1.5 mean and 13,140 person-hours. A saved mean target of three gives six design people and 26,280 person-hours. Preserve it pending explicit migration. Test zero hours, different calendars and schedule edits under D2c. |
| A6 | Residential Segment with an unassigned gym, corridor and shared laundry. Independent shop in a second Segment. Toggle its certification scope. | No extra residents. Preserve EnergyPlus programs, references and separate PH Cases. Excluded Rooms contribute no assignments to the certified Case. Check shared surfaces and lighting references. |
| A7 | Compare a year-round Room at half presence with a classroom at full presence for 8 h on 220 days. Repeat with 20 and 24 design people. Split the Room into unequal Spaces. | Check group design, occupied-day average, annual person-hours, building count and rounding independently. The classroom has 1,760 full-load hours. Compare both writers to the relevant target method. Cover mixed calendars, transient spaces, missing People, zero density and conflicting legacy counts. |
| A8 | Two shared appliances serving multiple households with one gain destination plus a separate in-unit installation of the same product. Copy a member, clone a household, delete a recipient and export a subset. | Membership copy and independent copy differ. Retain installation identity, a declared service basis independent of local occupancy and actionable unresolved references. No accidental multiplication or loss. |
| A9 | Multifamily plug and lighting budgets with inherited loads, explicit overrides and exterior lighting. Change largest Room and reorder recipients. | Each budget once. Check scheduled electricity, heat fractions and lost heat separately. Preserve deliberate overrides and prevent unintended overlap with inherited equipment. |
| A10 | Normal model, winter outage and summer outage copies, with and without PH extensions. | Preserve original schedules, costs, service life and household data. Check scenario headcounts, ventilation, active devices, ADORB inputs, Thermal Zones and ideal loads. Cover zero occupancy without division by zero. |

## Evidence by boundary

- **Serialization** — follow D5. Exercise duplicate, standalone Room before Model, model-wide links, subset, missing reference, conflicting ID, replacement, save, load and re-export. Verify the installed distributions in fresh processes. Validate schema and actual reader separately.
- **Annual EnergyPlus** — integrate watts × scheduled hours / 1,000 by fuel, end use and recipient. Apply multipliers exactly once. Compare generated IDF schedules, zones and systems with actual SQL end uses and occupancy. Document calendar, losses and any tolerances. PHX fixes cannot repair an incorrect standalone EnergyPlus run.
- **METr and WUFI** — record versions and program. Use independent copies of A6. Hold shading, patterns, ventilation inputs, lighting and appliances fixed. Compare original, zero and absent people rows. Change just the Zone count as a positive control. Clear old results. Read heating and cooling People gains, annual demand, loads, source and site energy. Separately vary each appliance's quantity, units, people and bedrooms one at a time for references 1, 4 and 5 plus legacy 2. Compare saved fields and actual end-use reports. Test both shared and in-unit laundry. Record explicit-zero validation messages.
- **PHPP and import** — use both supported templates named by #580, fresh and populated. Change, disable, delete and write twice with both clear-stale settings. Recalculate in Excel and inspect formulas, overrides, retained rows and warnings. For #591 prove the intended value by tracing inputs before touching a golden. For #105 preserve two occupancy and four lighting rows, unequal shares, unmatched names, zero areas and absent rows through both writers. Follow the issue's agreed failure behavior for unsupported methods.
- **Authoring** — run the actual installed GH workers, save/reopen, recompute and check both component orders. Verify the packaged SketchUp extension with undo, copy and save/reopen. Follow Composer #785 MF01–MF06. Mark every skipped native dependency pending.

Each result names the case, exact input revision, expected and observed values with units, tool versions, dependency set and artifact or test location. Public results must be synthetic. A restricted check can be recorded by its status and owner without copying data.
