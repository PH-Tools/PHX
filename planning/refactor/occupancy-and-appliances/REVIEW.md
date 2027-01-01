---
DATE: 2027-01-01
STATUS: In review
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Occupancy and appliances · review outline

[PHX #589](https://github.com/PH-Tools/PHX/issues/589) coordinates [19 open work items](STATUS.md#issue-map) across seven repositories. Planning is ready for review. Implementation and releases await authorization.

## What we are fixing

A Room can represent several apartments, one apartment, one floor of a house or a shared laundry. Counting copies of a Room load cannot tell us how many households, residents or machines it represents. Two failures follow.

- A household fact can disappear when someone replaces a People load. A copied appliance can turn into several installations. A PHX cleanup can fix the exported count while the energy model still runs several loads.
- Two correct inputs can describe the same use. A Program with 100 W of plugs and a complete 100 W MEL assignment, both always on, schedule 1,752 kWh/year. The PH writers can still show the intended 876. Checking just the PH file misses the error.

The design gives each input one owner. It keeps the annual energy simulation and PH calculations independent. **There is no second set of People, Lighting or ElectricEquipment objects in Honeybee-PH.**

| Where | Responsibility |
| --- | --- |
| Dwelling and Building Segment | Keep household facts and physical installations that survive Room edits. The Segment owns shared machines serving that Segment. Service, location and heat recipients can differ. |
| Honeybee Energy and Honeybee-PH | Keep native Room loads, schedules and thermal zoning. Use PH attributes and explicit links for the extra facts. Reuse the existing Dwelling identity. |
| Grasshopper and Composer | Resolve the owner and the intended recipients when assigning or exporting. Generate consistent loads once. Recheck when those supported operations run. |
| PHX | Check declarations before merging Rooms. Enforce consistency in the domain across imports, direct construction and edits. Derive each target's inputs from the validated model. |
| REVIVE | Make scenario changes on a copy. Preserve the annual loads and lifecycle data. |

A residential Case counts each Dwelling’s residents once. A gym can have scheduled People without adding residents. A separate finished retail Case uses its own participating Rooms, utilization groups and building count. Thermal zoning stays independent. See the [behavior contract](PRD.md) and [decision record](DECISIONS.md) for the details and limits.

## Three questions for review

Q1 is settled under [D2d](DECISIONS.md#d2d--residential-people-by-floor-area). Q2 is settled under [D7i](DECISIONS.md#d7i--explicit-room-overrides-in-residential-set). Q3 remains open.

| ID | Decision | Decision or recommendation | Check |
| --- | --- | --- | --- |
| Q1 | How should a new household total populate several Rooms? | **Approved 2027-01-01.** Automatically distribute design residents across all Dwelling member Rooms by Honeybee floor area. Three residents over 40 and 80 m² give one and two design people. A member basement receives its share. Defer exclusions and custom percentages. | A5d · GH #242 and Composer #1108 |
| Q2 | What should residential SET do with a user-entered Room override for the same demand? | **Approved 2027-01-01 · A.** Replace the covered override and warn without stopping. Use Add Process Equipment downstream for intentional extra equipment. Keep unrelated loads and independent supplements. | A9e · GH #242 |
| Q3 | For a new residential REVIVE outage, who is sheltering? | **Use an explicit scenario count first, otherwise count residents once per included Dwelling.** Exclude amenity use from this fallback. For ordinary Honeybee models retain the sum of effective People density × Room area. A four-resident house with six annual design people would default to four during an outage. This changes scenario assumptions, so preserve saved runs and verify the applicable REVIVE method before changing defaults. | A10b · GH REVIVE #5 and REVIVE #19 |

**Q3 evidence.** [Phius REVIVE 2024 v24.1.1, §§6.3.3 and 6.4.3](https://www.phius.org/sites/default/files/2024-09/Phius%20REVIVE%202024%20Standard%20v24.1.1%20%281%29.pdf#page=37) calls for full residential occupancy throughout the winter outage and carries that schedule into summer. These clauses do not choose a Honeybee source for the count. Distinguish an alternative sheltering scenario from the standard full-occupancy run. Test a case with independently authored People, since D2a already aligns the new generated annual design total with residents.

## What the coordinator can settle with evidence

1. **Baseline and target probes, phases 00–01.** Pin installed versions. Reproduce failures with synthetic examples. Trace the private PHPP discrepancy before changing expectations. Test each receiving program separately.
2. **Compatibility and readers, phases 02–03.** Prove that edits survive old and new readers. Start with read support and PHX validation. Keep unsafe writers disabled.
3. **Authoring and exports, phases 04–05.** Exercise both component orders and Composer's existing export path. Check the standalone annual model before REVIVE substitution. Test METr, WUFI and recalculated PHPP with matched controls.
4. **Installed acceptance, phase 06.** Check upgrades and real host outputs. Close each issue on its own evidence. Keep the umbrella open until the ledger is complete.

Prefer compatible minor releases by package. A standalone Room already lost an experimental field even with a higher format marker in the [A11 controls](STATUS.md). A major package bump alone cannot protect such files. Return for a breaking-change decision only if the [compatibility tests](DECISIONS.md#package-and-file-format-decision) require it.

[Delivery details](PLAN.md) · [Acceptance cases](ACCEPTANCE.md) · [Coordinator handoff](COORDINATOR.md)
