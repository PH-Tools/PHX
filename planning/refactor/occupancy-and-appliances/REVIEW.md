---
DATE: 2027-01-01
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Occupancy and appliances · review outline

[PHX #589](https://github.com/PH-Tools/PHX/issues/589) coordinates [19 open work items](STATUS.md#issue-map) across seven repositories. Q1, Q2 and Q3 are settled. A [second review](#second-review--2027-01-01) found that the Grasshopper authoring interface was undefined. The maintainer answered R1–R5, R7, R9, R12, R14, R17 and the first part of R16 the same day as [D9a–D9n](DECISIONS.md#d9a--saved-canvases-adopt-the-new-rules). R6, R8, R10, R11, R13, R15 and the rest of R16 remain open. No open question gates the phase 02 prototype any more. Implementation and releases await authorization.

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

Q1 is settled under [D2d](DECISIONS.md#d2d--residential-people-by-floor-area). Q2 is settled under [D7i](DECISIONS.md#d7i--explicit-room-overrides-in-residential-set). Q3 is settled under [D8](DECISIONS.md#d8--residential-revive-outage-population).

| ID | Decision | Decision | Check |
| --- | --- | --- | --- |
| Q1 | How should a new household total populate several Rooms? | **Approved 2027-01-01.** Automatically distribute design residents across all Dwelling member Rooms by Honeybee floor area. Three residents over 40 and 80 m² give one and two design people. A member basement receives its share. Defer exclusions and custom percentages. | A5d · GH #242 and Composer #1108 |
| Q2 | What should residential SET do with a user-entered Room override for the same demand? | **Approved 2027-01-01 · A.** Replace the covered override and warn without stopping. Use Add Process Equipment downstream for intentional extra equipment. Keep unrelated loads and independent supplements. | A9e · GH #242 |
| Q3 | For a new residential REVIVE outage, who is sheltering? | **Approved 2027-01-01.** Use each Dwelling’s residents once at full presence in both outages. Without Dwellings, use annual design People. Warn and continue when the counts differ or the fallback is used. Keep the annual model unchanged. No extra outage override. | A10b · GH REVIVE #5 and REVIVE #19 |

**Q3 evidence.** [Phius REVIVE 2024 v24.1.1, §§6.3.3 and 6.4.3](https://www.phius.org/sites/default/files/2024-09/Phius%20REVIVE%202024%20Standard%20v24.1.1%20%281%29.pdf#page=37) calls for full residential occupancy throughout the winter outage and carries that schedule into summer. These clauses do not choose a Honeybee source for the count. Distinguish an alternative sheltering scenario from the standard full-occupancy run. Test a case with independently authored People, since D2a already aligns the new generated annual design total with residents.

## What the coordinator can settle with evidence

1. **Baseline and target probes, phases 00–01.** Pin installed versions. Reproduce failures with synthetic examples. Trace the private PHPP discrepancy before changing expectations. Test each receiving program separately.
2. **Compatibility and readers, phases 02–03.** Prove that edits survive old and new readers. Start with read support and PHX validation. Keep unsafe writers disabled.
3. **Authoring and exports, phases 04–05.** Exercise both component orders and Composer's existing export path. Check the standalone annual model before REVIVE substitution. Test METr, WUFI and recalculated PHPP with matched controls.
4. **Installed acceptance, phase 06.** Check upgrades and real host outputs. Close each issue on its own evidence. Keep the umbrella open until the ledger is complete.

Prefer compatible minor releases by package. A standalone Room already lost an experimental field even with a higher format marker in the [A11 controls](STATUS.md). A major package bump alone cannot protect such files. Return for a breaking-change decision only if the [compatibility tests](DECISIONS.md#package-and-file-format-decision) require it.

## Second review · 2027-01-01

An independent pass over this packet, the 19 mapped issues and six related ones, the private field audits, and the component source at GH PH 16754f8, Honeybee-PH f7b38a5, PHX 9fe233e and GH REVIVE bde3e8f, with honeybee-core and PH-Navigator as readers. No probe was rerun and no code changed. Evidence labels: **code** was read in source, **field** comes from the private audits, **logged** is already in [Status](STATUS.md), **inferred** follows from those.

The owner split holds. D5a has a working precedent. Building Segments and Foundations already travel on `Room.properties.ph` as shared read-only records with one copy in the Model, and Foundations already refuse two different records under one identifier. Because a Room will carry its household facts, a component wired to a single Room can size a load correctly. That is the strongest part of the design.

**The weak point is the Grasshopper canvas.** A component sees only the Rooms wired to it and can only replace records on those Rooms. The decisions say who owns each fact. They do not say which component the modeler types it into, which component sees a whole Dwelling or Segment, or what a saved definition does after an update. F1–F6 follow from that.

### Authoring interface

| ID | Finding | Evidence | Effect |
| --- | --- | --- | --- |
| F1 | **No approved component interface.** Set Dwelling takes a unit count only. Bedrooms and people are per-Room lists on Set Res Occupancy. No component accepts a resident override, a unit mix, a count basis, shares, a shared owner, or the nonresidential Room settings in D6b, D6c and D6f. PLAN prototypes storage in phase 02 and defines authoring in phase 04, but the inputs decide the fields. See the [component inventory](PLAN.md#grasshopper-component-inventory). | code | Sequence. D9a–D9n set the interface. R15 and R16 finish it |
| F2 | **"Legacy definition" has no mechanism.** A component is a short script saved inside each `.gh` file. It calls a shared worker in the installed package. After an update every saved canvas runs the new worker on its next recompute. D2c, D7a, D7b, D7c and D7d each promise unchanged results until an explicit migration. None says what marks a legacy call or what migration means on a canvas. | code | Decided as D9a. Test A13 |
| F3 | **One fact has up to five inputs.** Units: Set Dwelling, Add Process Equipment, Bldg Segment (`num_dwelling_units`, which PHX never reads), Create REVIVE Residential Program and Set Resiliency Program (33 W per unit in an outage). Bedrooms: Set Res Occupancy, Add Process Equipment and Create REVIVE Residential Program. People: Set Res Occupancy and Add Process Equipment. Floor area: the REVIVE iCFA input, PH Spaces and Honeybee floor area. Two audited single-family canvases fed the bedroom count into the appliance occupant input with no warning. "One editable source" is decided for storage. The fate of each duplicate input is not. Correction, 2027-01-01: Create REVIVE Residential Program receives no Rooms, so it cannot read a Dwelling. No equipment type reads the unit count on Add Process Equipment. | code, field | Decided as D9j and D9k. Test A2h |
| F4 | **A shared record cannot be edited from one branch.** Add Process Equipment tells the modeler to wire only the recipient Room. If the installation is written into the Dwelling or Segment record, that Room then holds a different record under the same identifier and D4c blocks the export. The installation has to travel on the load with an owner link and be consolidated at assembly, or be entered where the whole group is wired. The same holds for any component that edits a Dwelling for some of its Rooms. | inferred | Constrains the phase 02 shape. D9c adopts it. Test A2g |
| F5 | **Nothing sees the whole group last.** D2d density, D7d shares, D7b's final unit count, D7e sizing and a shared laundry's service population all need every member. D3a makes the Segment the owner, yet Bldg Segment runs last and GH #242 keeps its order free. After the last HBPH component, core HB Model to OSM runs no Honeybee-PH code, and the REVIVE route never reaches PHX. "Supported operations" is listed nowhere. Core Apply Load Values and Apply Room Schedules run downstream of HBPH components on the audited canvases, and a core Program replacement is the A1 failure. | code, field | Decided as D9d. List the supported operations. Tests A1b, A14 |
| F6 | **No component generates new multifamily People.** The MF SET never touches People. The audited multifamily canvases get them from Set Res Occupancy, which D2c treats as the legacy mean-based path. Set Residential Program uses the design count but sizes one unit and warns on more. | code, field | Decided as D9b |

### Coverage of the decisions

| ID | Finding | Evidence | Effect |
| --- | --- | --- | --- |
| F7 | **D7g–D7i stop at the two residential SETs.** (a) Set Phius MF Non-Residential Room Loads adds equal always-on MEL and lighting Processes to common Rooms that keep their Program lighting and equipment. An audited multifamily canvas shows the overlap. (b) Add Process Equipment with the "100" default set adds complete MEL and lighting budgets. Both audited single-family canvases use it over an annual Program that already supplies them, and "ADD supplements" leaves that doubled. (c) Interior lighting is a native Lighting load in one SET and a Process in the other. D7g's replacement rule depends on the choice. (d) A9f tests exterior and garage lighting, but no decision says where their gains go. | code, field | Decision R6. Tests A9h, A9i |
| F8 | **Service hot water is outside the packet.** Set Residential Program sizes EnergyPlus hot water from bedrooms and spreads it by floor area. The MF SET sets none. A copied or subdivided Room changes it the way A8c changes the dishwasher. | code | Scope decision R10. Test A5e |
| F9 | **D3a has no entry point and no default service basis.** A common laundry goes in through the MF Non-Residential SET today. That worker sizes the dryer from the PH occupants of the Rooms it receives, which is zero for common Rooms. "Whom the equipment serves" lists no choices and no default. | code | Decided as D9f |
| F10 | **D8 leaves three gaps.** The existing dwelling-count input still sets the outage equipment allowance. The worker spreads occupants over every Room it receives, corridors included, while D2d places them in member Rooms. A model with Dwellings on some residential Rooms and none on others has no rule. | code | Decision R8. Test A10c |
| F11 | **Nobody selects the "applicable residential rule".** D4b and the PRD name it. No input chooses it and no record stores it, and SET runs before Bldg Segment sets the certification. What PHX writes to PHPP for residents on a PHI project is unverified. Correction, 2027-01-01: one selector exists, the occupancy type on the PHI Certification component, for PHPP 9 settings only. PHX writes units and no resident count to PHPP (code, not run). | code, inferred | Decided as D9g and D9h. Test A5b |
| F12 | **The area basis depends on where Add Spaces sits.** The single-family SET reads PH Space net area and falls back to gross Room area without a message when no Space exists. The lighting budget changes with the order. An audited canvas also carried a REVIVE iCFA input a quarter of the Honeybee area. | code, field | Test A14. Warn on the fallback |
| F13 | **No rule for a Room multiplier above one in a Dwelling.** The packet says to check multipliers in five places and decides nothing. | inferred | Decision R11. Test A5f |
| F14 | **"Stable identifier" is undefined.** Set Dwelling issues a new identifier on every solve. Identity holds within one solution and within a saved file. It does not hold across recomputes. | code | State this under D5c evidence. No new behavior unless a later feature links by identifier across runs |
| F15 | **Area weights collide with today's PH encoding of a budget.** The MF builders store `total / number_of_rooms` on one device shared by identifier, and PHX sums the Rooms (Honeybee-PH decision 0008). Unequal shares cannot be stored that way. Storing the total once changes partial exports. Today the PH total follows the exported Rooms, and PLAN says never renormalize. | code | Phase 02 scope. Test A8d |

### Compatibility, PHX and the plan

| ID | Finding | Evidence | Effect |
| --- | --- | --- | --- |
| F16 | **D5d's result is mostly known already.** honeybee-core catches `KeyError` from an extension's `from_dict`, so a standalone Room that lacks an expected key loads with default PH properties and no error. The type check is an `assert`. A Room that inherits People from a shared ProgramType has no per-Room place for legacy fields, so the A1 case has no lossless legacy form. Models can move to format 3, which released readers refuse. Standalone Rooms cannot refuse, and D5d then disables that output. | code, logged | Decided as D9i. Test A11b |
| F17 | **PH-Navigator is a reader and is missing from the matrix.** Its backend loads uploaded HBJSON with `honeybee-ph>=2.0.3,<3`. A format 3 Model fails there until that pin moves. HBPH+ reads none of the dwelling or occupancy fields. | code | Sequence. Added to phase 03 |
| F18 | **PHX has no Dwelling in its model.** `PhxZone` holds three totals. A12 asks PHX to enforce the rules across direct construction and edits, but no object holds them, and a WUFI import has totals with no identities. | code | Decision R13 |
| F19 | **Errors and warnings follow no stated policy.** D4c blocks. D7i and D8 warn and continue. In Grasshopper a block turns the component red, returns nothing and stops everything downstream. Correction, 2027-01-01: that holds for a raise. `IGH.error` turns the component red and still passes its output. | inferred | Decided as D9n |
| F20 | **Provenance of generated loads is assumed and never specified.** D7g reapplication, D7i's "a prior SET is not an override", D2c's edit versus regeneration and D4c's "unchanged derived copy" all need a stored mark for the producer, the assignment and the inputs. Both producers must use one vocabulary. Composer emits a zero-watt tagged Process with native plug gains. Grasshopper emits an active Process with a zero override. A Composer file taken into Grasshopper can end with two tagged MEL devices. | code, inferred | Phase 02 scope. Test A9g |
| F21 | **The phases are too serial.** The native METr, WUFI-Passive and Excel probes in phase 01 gate phases 02–04, which do not use them. Crash guards and warnings that need no new data wait for phase 04. | inferred | [Gates](PLAN.md#gates-from-the-second-review) |
| F22 | **Three issues are too large to assign.** GH #242 holds about twenty criteria on six topics. Honeybee-PH #305 and Composer #1108 hold fourteen or more each. No issue covers the nonresidential Room settings, Bldg Segment or Create PH Equipment. | logged | Phase 00 splits them into stage issues |
| F23 | **The handoff log files evidence under the neighboring label.** Each entry names the decision just approved and then reports the probe for the next one. | logged | Note added to [Status](STATUS.md#handoffs-and-verification) |

### Open questions

These need the maintainer. The first option is the reviewer's recommendation. R1–R5, R7, R9, R12, R14, R17 and the first part of R16 were answered on 2027-01-01. The rest are open and none is approved. R9 and R12 gated phase 02, because each decides a stored field, and both are now decided. The maintainer's rule in D9a applies to the rest: requiring a component update is acceptable, though not preferred.

| ID | Question | Options | Follows from |
| --- | --- | --- | --- |
| R1 | What does a saved canvas do after an update? | **Answered · option c · [D9a](DECISIONS.md#d9a--saved-canvases-adopt-the-new-rules).** No legacy mode. Every canvas runs the new rules on its next recompute, and release notes list the result changes. Stored files are read as before. | F2 |
| R2 | Where does the modeler enter units, bedrooms and a resident override, and which component generates People? | **Answered · option a · [D9b](DECISIONS.md#d9b--household-facts-on-set-dwelling).** All on Set Dwelling, one value per branch. It is the only writer of a Dwelling record and it generates People. | F1, F4, F6 |
| R3 | Where does the modeler enter count basis, shares, recipients and private or shared ownership? | **Answered · option a · [D9c](DECISIONS.md#d9c--equipment-assignments-on-add-process-equipment).** On Add Process Equipment. The wired Rooms are the recipients and each Room's Dwelling supplies the counts. | F1, F4, F9 |
| R4 | What sees the whole model last, and is component order enforced or repaired? | **Answered · option a · [D9d](DECISIONS.md#d9d--final-check-and-enforced-component-order).** A report-only check, also run by the PH writers and Set Resiliency Program. Components enforce their order. Nothing regenerates silently. | F5 |
| R5 | What happens to each duplicate count input that D9b and D9c leave? | **Answered · option a · [D9j](DECISIONS.md#d9j--typed-counts-give-way-to-the-dwelling) and [D9k](DECISIONS.md#d9k--create-revive-residential-program-keeps-its-typed-inputs).** The Dwelling wins. A typed count on a saved Add Process Equipment, Bldg Segment or Set Resiliency Program is ignored where the Room has a Dwelling, with a warning on a difference. A Room with no Dwelling still uses it. Create REVIVE Residential Program receives no Rooms and keeps its typed inputs. | F3, D9b |
| R6 | How far do SET and ADD reach? | Four choices. Does the MF Non-Residential SET replace Program lighting and equipment the way D7g does? Does ADD of a complete MEL or lighting budget replace, warn or refuse? Is interior lighting a native Lighting load or a Process in both SETs? Do exterior and garage lighting give no heat to any Room unless one is named? | F7 |
| R7 | How is shared equipment sized on the canvas, and whom does it serve? | **Answered · option a · [D9f](DECISIONS.md#d9f--served-rooms-for-shared-equipment).** A second Rooms input on Add Process Equipment names the served Rooms. It is only read, and it is required only for a shared dryer or cooktop. The help text must make the two Rooms inputs clear. | F9, D9c |
| R8 | What completes D8? | Take the unit count from the Dwellings, with the existing input as the fallback. Place outage residents in member Rooms by floor area. For a partly tagged model, use Dwelling residents for tagged Rooms and design People for the rest, and warn once. | F10 |
| R9 | Which residential rule applies, and where is it chosen? | **Answered · option a · [D9g](DECISIONS.md#d9g--one-generated-resident-rule) and [D9h](DECISIONS.md#d9h--a-resident-override-and-phpp).** Bedrooms plus units is the only generated rule, calculated on Set Dwelling unless the override is wired. No rule selector is stored. PHPP keeps its own calculation, and PHX warns when a Dwelling override is not passed to it. | F11 |
| R10 | Is EnergyPlus service hot water in this batch? | (a) Yes, under the same generation and copy rules. (b) No, with the limit recorded. | F8 |
| R11 | What does a Room multiplier above one mean for a Dwelling member? | (a) Refuse it in this batch and name the Room. (b) Define units and residents as entered values times the multiplier. | F13 |
| R12 | What do standalone Rooms do if older readers cannot refuse them? | **Answered · option b · [D9i](DECISIONS.md#d9i--a-member-room-is-not-saved-alone).** Format 3 for Models. A member Room saved alone stops with a message to save the HB Model. No per-Room legacy counts are written. The reviewer's first option was (a). A source check found that older readers sum per-Room counts, so (a) needed a per-Room share that goes stale. | F16 |
| R13 | Where does PHX enforce A12? | (a) On the raw declarations at the HBJSON boundary. The PHX model keeps its totals and the list of sources, and A12 drops direct construction. (b) Add Dwelling and installation objects to the PHX model. | F18 |
| R14 | Which findings stop a Grasshopper component? | **Answered · option a · [D9n](DECISIONS.md#d9n--what-stops-a-component).** Stop on conflicting Dwelling records, a missing upstream step, a mismatched tree, a custom rating with no period, a positive budget with zero hours, and invalid shares or counts. Warn and continue on everything else. No grace release. | F19, D9a, D9d |
| R15 | Which component sets the nonresidential Room choices in D6b, D6c and D6f? | (a) One new component that writes all three to the Room's PH properties. (b) New inputs on existing components. | F1 |
| R16 | What completes Set Dwelling under D9b? | **First part answered · [D9e](DECISIONS.md#d9e--a-saved-set-res-occupancy-stops).** A saved Set Res Occupancy stops and points to Set Dwelling. Still open: (a) A list of bedroom counts on one branch gives the unit mix under D1. A switch on Set Dwelling leaves independently authored People untouched. Set Residential Program leaves People to Set Dwelling. | D9a, D9b |
| R17 | What count basis applies when none is given, and do the two MF SETs keep their equipment inputs? | **Answered · [D9m](DECISIONS.md#d9m--default-count-basis-and-the-multifamily-equipment-inputs).** Defaults stay as today: Add Process Equipment is Fixed Total and the Residential SET is Per Dwelling Unit. The Residential SET keeps its equipment input. The new Non-Residential SET has none, because its Rooms have no Dwelling. A saved one applies what it is given as one Fixed Total assignment and warns. | D7b, D9a, D9c |

[Delivery details](PLAN.md) · [Acceptance cases](ACCEPTANCE.md) · [Coordinator handoff](COORDINATOR.md)
