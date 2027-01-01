---
DATE: 2027-01-01
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Behavior contract

## Failure to prevent

A replaceable People load currently carries household data. Restoring inherited People can preserve the energy schedule while discarding bedrooms, residents and membership. A separate failure occurs when an authoring component calculates watts before it knows which Rooms share an appliance. PHX can deduplicate the exported device and still leave the EnergyPlus model wrong. See [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242).

## Boundaries

Under [D7f](DECISIONS.md#d7f--load-ownership-and-validation), assignment and data matching happen when supported authoring components run. Prefer the native Honeybee Energy load with PH attributes. The extension has no general host edit notification mechanism. Arbitrary edits by external scripts and automatic synchronization after those edits are outside this project. No second set of PH Room loads is required.

| Owner | Facts or behavior | Must survive |
| --- | --- | --- |
| Dwelling | Identity, represented units, bedroom facts, basis for residents and any intentional override, household installations | Program replacement, Room subdivision, reordering and HBJSON |
| Building Segment | PH calculation boundary, category, certification scope and shared installations serving that Segment alone | Multiple Cases, an unoccupied equipment room and multiple gain recipients |
| Honeybee Energy | People density, occupancy and activity schedules, equipment, Process and Lighting loads, heat fractions and Thermal Zones | Supported authoring operations and an independent EnergyPlus run |
| Honeybee-PH | Store PH-specific attributes and relationships and provide helpers that callers invoke explicitly | Supported copies, legacy reads and HBJSON round trips |
| GH PH and Composer | Match assignments, set native loads with PH attributes, validate their outputs and explain conflicts | Supported component order, recompute, Room edits and re-export |
| PHX | Validate imported facts and links at the HBJSON boundary (D9v), stop on a conflict and derive totals for target adapters | All supported imports and repeated exports |
| REVIVE | Scenario-specific substitutions on a copy | Original annual model, lifecycle metadata and ventilation behavior |

Under [D5a](DECISIONS.md#d5a--room-membership-in-a-dwelling), link participating Rooms to a shared read-only Dwelling through `Room.properties.ph`. Reuse `PhDwellings` identity. Membership must work before Model assembly and survive People replacement. Leave thermal zoning independent. Follow [D5c](DECISIONS.md#d5c--hbjson-dwelling-records) for HBJSON. Store each Dwelling once on the full Model and link Rooms by ID. In memory a Room holds the shared record before assembly. Under [D9i](DECISIONS.md#d9i--a-member-room-is-not-saved-alone) a member Room is not written alone, and the Model writes no per-Room compatibility counts. Consolidate matching records by identity during assembly. Keep one editable source per fact. Under [D4c](DECISIONS.md#d4c--conflicting-ph-declarations), keep inconsistent data available for correction and block the affected calculation or export. Identify both sources and values. Keep independent PH and EnergyPlus inputs distinct.

Under [D5d](DECISIONS.md#d5d--compatibility-with-older-readers), read existing files and preserve legacy output where it is lossless. For richer data, verify that unsupported readers stop on open with upgrade guidance. Hold any output that cannot meet this requirement. Check complete Models and standalone Rooms separately. Under D9i Models use format 3, and a member Room saved alone stops with a message to save the HB Model.

### Grasshopper interface

Under [D9b](DECISIONS.md#d9b--household-facts-on-set-dwelling), Set Dwelling takes units, bedrooms and an optional resident override per branch. It alone writes a Dwelling record, and it generates the residential People for that branch. Under D9g it calculates residents as bedrooms plus units when no override is wired. Under [D9e](DECISIONS.md#d9e--a-saved-set-res-occupancy-stops), a saved Set Res Occupancy stops and points there. Under [D9c](DECISIONS.md#d9c--equipment-assignments-on-add-process-equipment), Add Process Equipment takes the count basis, shares and private or shared ownership. The wired Rooms are the recipients, and each Room's Dwelling supplies the counts. Under [D9f](DECISIONS.md#d9f--served-rooms-for-shared-equipment), a second input names the Rooms whose households use shared equipment. Those Rooms are only read. Under [D9j](DECISIONS.md#d9j--typed-counts-give-way-to-the-dwelling), a typed count on a saved component gives way to the Dwelling with a warning, and a Room with no Dwelling still uses it. Under [D9k](DECISIONS.md#d9k--create-revive-residential-program-keeps-its-typed-inputs), Create REVIVE Residential Program keeps its typed inputs, because it receives no Rooms. Under [D9m](DECISIONS.md#d9m--default-count-basis-and-the-multifamily-equipment-inputs), Add Process Equipment defaults to Fixed Total, the Residential SET keeps its equipment as Per Dwelling Unit, and the new Non-Residential SET has no equipment input. Under [D9d](DECISIONS.md#d9d--final-check-and-enforced-component-order), components enforce their order and one report-only check covers the whole model. Under [D9n](DECISIONS.md#d9n--what-stops-a-component), a component stops on a short list of findings and warns on the rest. Under [D9w](DECISIONS.md#d9w--a-bedroom-list-is-the-unit-mix), a bedroom list on a branch is the unit mix. Under [D9x](DECISIONS.md#d9x--a-switch-on-set-dwelling-keeps-authored-people), a switch on Set Dwelling leaves authored People as they are. Under [D9y](DECISIONS.md#d9y--set-residential-program-leaves-people-to-set-dwelling), Set Residential Program leaves People to Set Dwelling. Under [D9u](DECISIONS.md#d9u--a-multiplied-room-cannot-be-a-dwelling-member), a Room with a multiplier above one cannot be a Dwelling member. Under [D9a](DECISIONS.md#d9a--saved-canvases-adopt-the-new-rules), a saved definition runs the new rules after an update, while stored files are read under their original rules. The [component inventory](PLAN.md#grasshopper-component-inventory) lists each component.

### Copies and edits

Under [D5b](DECISIONS.md#d5b--copying-rooms-and-dwellings), keep ordinary Room copies in their Dwelling. The authoring workflow preserves household totals and sizes generated shares when it processes added or subdivided Rooms. Under D9d a Room added after sizing is corrected by rerunning the upstream components, and the final check reports it until then. Creating an independent apartment requires a new Dwelling and independent private assignments. Preserve the shared Segment inventory. Editing a Model copy must leave the original unchanged.

### Aggregate Dwellings

One Dwelling record may represent unlike units in one HB Room. Accept aggregate counts and retain any known breakdown. Keep installed quantities independent of represented units. See [D1](DECISIONS.md#d1--aggregate-dwellings) and [A3](ACCEPTANCE.md).

### Residential and nonresidential cases

- Keep a resident-serving gym or corridor in its residential Segment without requiring a Dwelling. Keep its EnergyPlus loads. Calculate residential PH headcount once from the household facts. Under [D6a](DECISIONS.md#d6a--metr-occupancy-groups-by-building-segment), omit generated Space people rows for verified residential METr Cases. Keep nonresidential occupancy groups and all shared pattern references intact. Verify WUFI separately.
- Calculate residents from the Dwelling as bedrooms plus units unless an explicit override is present. Under [D9g](DECISIONS.md#d9g--one-generated-resident-rule) this is the only generated rule, Set Dwelling applies it, and no rule selector is stored. Zero is a valid override. Clearing it restores the calculation. Under [D9h](DECISIONS.md#d9h--a-resident-override-and-phpp) PHPP keeps its own calculation, and PHX warns when a Dwelling override is not passed to it. Keep legacy Room contributions separate from the override. See [D4b](DECISIONS.md#d4b--dwelling-resident-overrides).
- Generate new residential Honeybee Energy People using the resident count at full presence. Under [D2d](DECISIONS.md#d2d--residential-people-by-floor-area), apply one design density across all Dwelling member Rooms using their Honeybee floor areas. No Room exclusions or manual shares in this workflow. Preserve the distinction between that design input, scheduled presence and each target's certification count.
- On a schedule-only edit, keep design density and household facts fixed. Allow annual presence to change. D9a ends the separate sizing rule for saved definitions. Under D9e a saved Set Res Occupancy stops and points to Set Dwelling. See [D2c](DECISIONS.md#d2c--schedule-edits-and-legacy-sizing).
- Give independent retail its own nonresidential Segment when included. Do not infer building use from a Program name or an absent Dwelling.
- For finished nonresidential Cases, use the Room's own or inherited Honeybee Energy People and schedule. Preserve design people, space distribution and utilization patterns. PHX derives each target's building count. Where the schedule is insufficient, request missing assumptions or a supported explicit result. Flag conflicting legacy headcounts. See [D2b](DECISIONS.md#d2b--nonresidential-occupancy).
- Under [D6b](DECISIONS.md#d6b--nonresidential-room-participation) and [D9z](DECISIONS.md#d9z--nonresidential-occupancy-stays-on-the-program), a Room whose people are already counted elsewhere gets a Program with no People. There is no Room setting and no new component. Keep its area, lighting and ventilation. Preserve the main group’s intended utilization without linking Rooms or duplicating headcounts.
- Under [D6c](DECISIONS.md#d6c--nonresidential-utilization-inputs), use an explicit PH utilization pattern for PH calculations when available. Otherwise derive a pattern only from a clear schedule and identify missing inputs when ambiguous. Keep the EnergyPlus schedule unchanged. Count absence only within the operating window.
- Under [D6d](DECISIONS.md#d6d--phius-nonresidential-building-count), match the official estimator’s building count for supported finished Phius nonresidential Cases. Respect pattern days and round up once after summing. Keep design groups and annual presence separate.
- Under [D6e](DECISIONS.md#d6e--grouping-nonresidential-design-occupants), combine only compatible nonresidential profiles and activities. Geometric subdivision alone must preserve total design people. Keep separate activity groups even when they share a schedule.
- Under [D6f](DECISIONS.md#d6f--nonresidential-activity-categories) and D9z, the Program library carries an `activity` entry for the PH activity category, stored with the Program's People. Keep the EnergyPlus activity schedule unchanged. Preserve imported categories and verify each target mapping.
- Preserve source occupancy and lighting rows on import. A generated residential omission must never erase evidence from a file being round-tripped. Keep Room ventilation independent.
- EnergyPlus sizing must be correct before PHX runs. Under D9d components enforce their order and the final check reports a difference. Nothing regenerates another component's loads. Report unresolved order or conflicts before overwriting user work. Distinguish peak people, annual person-hours, PH residents and outage design occupants.

### Residential REVIVE outages

Under [D8](DECISIONS.md#d8--residential-revive-outage-population), use each included Dwelling's residents once at full presence for both outage periods. If there are no Dwellings, use annual Honeybee Energy design People. Warn and continue on a discrepancy or fallback. Keep annual inputs unchanged and provide no separate outage count control. Under [D9s](DECISIONS.md#d9s--outage-residents-go-to-member-rooms-from-dwellings-only), place the residents in each Dwelling's member Rooms by floor area. When the model has any Dwelling, a Room with none gets no outage residents.

### Equipment

Under [D3a](DECISIONS.md#d3a--shared-appliances-within-one-building-segment), assign private equipment to the Dwelling and local shared equipment to the Building Segment. Keep an explicit annual budget and its destinations distinct from the physical inventory.

Under [D7a](DECISIONS.md#d7a--refrigeration-rating-period), require a visible daily or yearly unit for each new custom refrigeration rating before sizing or export. Retain both the entered value and its unit. Keep presets intact. Flag an ambiguous value stored in an older file for review. Under D9a a saved definition follows the same rule, and under D9n a missing period stops the component.

Separate the product rating and units from the installation identity, count basis, use or service population, energy calculation and gain destinations. One appliance may serve several Dwellings. Two independent installations may use the same product. Under [D7b](DECISIONS.md#d7b--installed-appliance-counts), expose Per Dwelling Unit and Fixed Total on the assignment. Expand the former once against the final unit count. Preserve the latter when the unit count changes. Distributing loads across Rooms leaves both counts intact. For new assignments, omitted count means one. An explicit zero disables only that assignment across calculations. Keep legacy behavior for ambiguous stored zeros. See [D4a](DECISIONS.md#d4a--explicit-equipment-quantity-zero).

Under [D7c](DECISIONS.md#d7c--selecting-several-rooms), selecting multiple Rooms within one new assignment distributes its load once. Repeating the installation in each Room requires an explicit choice. Preserve separate installations across households. Under D9a a saved definition follows the same rule.

Under [D7d](DECISIONS.md#d7d--room-distribution-weights), weight multiple selected Rooms by their relative Honeybee floor areas unless the author supplies explicit shares totaling 100%. A single recipient receives the entire load. Neither the budget’s source area nor PH inventory changes with these weights.

Under [D7e](DECISIONS.md#d7e--annual-electricity-and-design-watts), allocate a generated annual electricity budget in kWh. Size each recipient’s design watts using its own equipment schedule. Report positive demand with zero scheduled hours. Preserve independently authored fixed wattages and outage substitutions.

Under [D7g](DECISIONS.md#d7g--set-and-add-components), both residential SET components replace the loads they supply on the selected Rooms, including matching inherited allowances. Under [D7i](DECISIONS.md#d7i--explicit-room-overrides-in-residential-set), a matching explicit Room override is replaced with a nonblocking warning identifying the Room and end use. Reapplying SET must not accumulate another copy. Add Process Equipment supplements existing loads. Preserve unrelated end uses, the shared Program and unselected Rooms. Under [D9o](DECISIONS.md#d9o--the-non-residential-set-replaces-program-loads), Set Phius MF Non-Residential Room Loads replaces the Program lighting and equipment on its Rooms in the same way. Under [D9p](DECISIONS.md#d9p--add-of-a-complete-budget-warns), an ADD of a complete MEL or interior lighting budget over an existing one warns and still adds.

Under [D7h](DECISIONS.md#d7h--residential-mel-in-grasshopper), represent each new residential MEL share in both GH SET components with one PH-tagged Process. Suppress matching inherited ElectricEquipment locally with a zero override when replacing the complete allowance. Under [D9q](DECISIONS.md#d9q--interior-lighting-is-native-lighting-in-both-residential-sets), both residential SETs write interior lighting as native Lighting with a PH device. Under [D9r](DECISIONS.md#d9r--exterior-and-garage-lighting-heat-no-room-unless-one-is-named), exterior and garage lighting are metered and give no heat to any Room unless one is named. Under [D9t](DECISIONS.md#d9t--service-hot-water-existing-generator-only), Set Residential Program sizes EnergyPlus hot water from the Dwelling's bedrooms, and the MF SET sets none. These choices leave Composer free to deliver equivalent results through its own export path.

An annual budget may include equipment already represented elsewhere. Reconcile the covered end uses, including existing Program loads, before assigning watts. Keep lighting, plug loads, equipment electricity, useful gains and external losses distinct. Check annual energy independently of heat distribution. Neither engine's computed demand is the input contract for the other.

## Limits

[D3b](DECISIONS.md#d3b--equipment-serving-several-building-segments) defers equipment serving several Segments. Keep independent Cases and within-Segment subset checks in scope.

No replacement for Honeybee Energy, new modeling standard, universal appliance multiplier, inferred kitchen from largest Room, or bulk rewrite of existing files. Keep authoring in Grasshopper and SketchUp independent. No new runtime dependency on the other authoring tool. Expand to another consumer only with a concrete failing contract or a pin that blocks delivery.
