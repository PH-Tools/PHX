---
DATE: 2027-01-02
STATUS: In progress
AUTHOR: Claude
ISSUE: none yet
---

# Status

**Resume here · 2027-01-02.** Planning only. Follow the [README](README.md) read order and exclusions.
**Show each design on the live Grasshopper canvas first. Keep chat brief.**
**Single-family and multifamily walkthroughs recorded.** See the respective project
QA/QC indexes and [project records](METHOD.md#project-records). Keep REVIVE separate.
Continue at [automatic and manual multifamily loads](RESIDENTIAL.md#automatic-and-manual-multifamily-loads).
Several apartments per HB Room and direct annual overrides are confirmed workflows.
The maintainer prefers automatic calculation. Check the separate elevator contribution
when comparing common MEL. Keep reference quantity separate from energy rating period.
The public [four-Room example](RESIDENTIAL.md#one-call-or-two) is synthetic.
One Add receives the entire dwelling's Room list and the residential
default set. PHX, METr and WUFI all give one dishwasher with quantity one.
The maintainer ruled out sharing an appliance across separate Adds as a design case.
Do not pursue the equal split or change Bldg Segment for it. The earlier comparisons
are controls only. No implementation.
The maintainer accepts the People link. Clearing People ends membership for that Room.
Other linked Rooms keep the shared household. [P.01-A exported two dishwashers after one
Room left](RESIDENTIAL.md#when-a-room-leaves-the-dwelling).
Conflicting unit counts under a single identifier reproduced the separate order issue.
See [which count goes where](RULES.md#which-occupancy-number-goes-where)
and the [live occupancy comparison](RESIDENTIAL.md#same-rooms-different-people-loads).
The [maintainer accepted](CONSTRAINTS.md#residential-walkthrough--2027-01-01) the combined Set
Dwelling workflow. The [three fixed examples](RESIDENTIAL.md#one-workflow-across-three-models)
match today's rows. The single-family Program resets People to a peak. Multifamily loads
retain the annual mean from Set Res Occupancy. A separate test preserved People sized to
peak through both paths. The maintainer finds three residents at full presence reasonable.
This is an EnergyPlus choice. Phius uses the same headcount method for ordinary houses
and apartments. The office uses a separate building average and group design count.
[Issue checks](RESIDENTIAL.md#what-the-combined-step-covers) still fail for late assignment
and Program resets. Shared household storage and load updates remain open.
The [Building Segment comparison](RESIDENTIAL.md#building-segment-precedent)
and [People replacement checks](RESIDENTIAL.md#keeping-the-link-on-people) are complete.
In the [single-unit mock](RESIDENTIAL.md#live-two-room-house), the installed downstream
components read one dwelling, one bedroom and two residents using the current Room fields.
The [Bldg Segment unit input](RESIDENTIAL.md#unit-count-on-bldg-segment) stopped supplying PHX's
case count in 2023. Its retirement, the new storage format and handling of the last link remain open.
Keep the existing canvas rows. See
[METHOD.md](METHOD.md) for their layout and check the open document before editing.

**[Residential occupancy](RESIDENTIAL.md).** In the separate three-Room bench house,
entering 3 bedrooms and 4 people as single values
gives 12 residents in both files. The lists give 4. Set Residential Program changes the hourly meaning
of 4 from mean to peak. For the five apartments Excel and both files agree on 12 residents.

[Office occupancy](OFFICE.md) now covers the library and custom Program rows.
The custom row matches 44,000 person-hours in EnergyPlus. Its PHX building count is 5 against 8 in Excel.
The maintainer wants to work in Grasshopper and copy the inputs to Excel for the certification record.
The modeler owns the wiring. The assignment overrides existing Program People. Two standard Honeybee
components achieved the same 44,000 person-hours and kept distinct lighting patterns with one schedule
per Room. In Mock A, Set Phius People now returns the open office with the example count and schedule
assigned. Its People load and hourly values matched the two standard components in Grasshopper.
The Excel row reads that Room's name. The group preview is a fixed example. The Room mock no longer
shows a building total. The live Segment now has non-residential category and office use wired.
The [merged canvas recheck](OFFICE.md#building-count-recheck-on-the-merged-mock-a-wire) found a residential
default on Bldg Segment. With office use alone the files still have 0. With non-residential category
they have 5, even with 250 explicit pattern days. The office group stays at 16. Excel confirmed 8 for the building.
The [45-week check](OFFICE.md#what-phx-can-calculate-from-the-room) preserved the Room hours and independent
pattern days in an existing ScheduleRuleset through HBJSON. This office needs no extra modeler input.
Shared patterns across Rooms and schedules without PH periods remain open. Planning only.

## What is here

- The problem, the issues reduced to their problems, today's behavior with three measured buildings, the rules and
  calculators with how far each is prepared, the maintainer's own words, and the working method.
- A bench that measures today's components, writes the files PHX makes, builds a page and draws rows on the canvas.
- [Office sketch](bench/board.html#non-residential/A/variant:people) and an Excel paste check for one occupied group.
- A test that keeps the earlier attempt out of this folder.

## What is not here

- No approved components, pins, fields or implementation plan.
- No worked calculator example for the other loads.
- No description of PH-Composer's export. A checkout exists at `ph-composer/ph-composer-skp`; one subagent saw that it
  writes the same dwelling and equipment objects, and traced no further.
- No full teardown of the multifamily, non-residential lighting, hot-water or criteria calculators. See
  [RULES.md](RULES.md).

## Waiting on the maintainer

1. **The goals, and what "done" means for the design.** The four below are a draft that the maintainer asked to have
   added on 2027-01-01, for him to edit. They are not agreed, and "done" is not defined.
   - A house, an apartment building and a non-residential building each arrive in EnergyPlus, METr, WUFI-Passive and
     PHPP as the same building.
   - Where Phius or PHI says how a number is determined, the number that arrives is what that method gives.
   - Existing canvases and files keep working, or the modeler is told what to update.
   - A modeler can follow the design from a picture of the canvas.
2. **The scope.** Whether each of these is in or out: REVIVE and its outage head count; hot water and ventilation
   that depend on people; mixed-use buildings; PHI and PHPP beside Phius; PH-Composer's export beside the Grasshopper
   components; the Programs library's own values; files saved by older versions.
3. **Whether the three bench rows are how he models.** He has confirmed the office's row in part. The house and the
   apartment building are not confirmed.
4. **The issues.** Settled and done 2027-01-01: 20 issue bodies were put back to their problem text, and the earlier
   attempt's text is kept in one marked comment on each. See [ISSUES.md](ISSUES.md). The titles were left as they are.
5. **The earlier attempt's folder.** Settled 2027-01-01: it stays where it is, marked Superseded in the planning
   index. Do not open it.
6. **The canvas.** Removed the three old mock rows in memory. All 64 existing objects retained their IDs. Added
   separate office annotations, a row for custom Programs and the office and three residential mocks. The document remains unsaved.
   See [METHOD.md](METHOD.md).
7. **A coordinating issue** for this restart, if he wants one.

## Not verified

- Most of [TODAY.md](TODAY.md) is traced by subagents and not checked line by line.
- The issue digests were written by a subagent from `gh`.
- Several of the maintainer's quotes came through a review of transcripts.
- WUFI-Passive application behavior, METr calculation and PHPP output remain unverified. The office check covers
  Excel, EnergyPlus occupant counts, METr load and XML readback only.

## Found outside this stage

2027-01-01 · The full PHX run reached the private PHPP replay failure tracked in
[#591](https://github.com/PH-Tools/PHX/issues/591). The failing test was
`test_aperture_export_replay_matches_golden_cell_state`. No cause investigated in this office walkthrough.
5,093 passed, 4 skipped, 1 deselected, 1 failed. Bench and repository rule checks passed separately.
