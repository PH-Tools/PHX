---
DATE: 2027-01-01
STATUS: In progress
AUTHOR: Codex
ISSUE: none yet. The restart has no coordinating issue.
---

# Office occupancy · who uses the meeting room?

**Assumed.** The 300 m² office has 16 staff. They occupy the building from 07:00 to 18:00 Monday through Friday
for 50 weeks, with no absence during that window. Meetings draw from those same 16 people. No outside visitors.
The staff count and shared use are test inputs. The existing row contains neither fact.

## Worked calculation

**Rule.** `phius-2024-r2`, Guidebook v26.1.2, §1.4.4.10 (PDF pp. 106–114), §1.4.6.9 (p. 165) and N-8
(pp. 279–281). Count this staff once for people gains. Moving to the meeting room adds no people. The meeting
room still has lighting and equipment. The separate building entry affects DHW and person-based supply air.

**Run.** Recalculated a scratch copy of the official [Non-Residential Occupancy Estimator v25.1.0](https://www.phius.org/non-residential-occupancy-estimator-v2510)
in Excel 16.118.1. Replaced the sample inputs with one office pattern and one occupied group. The corpus port agreed.

- One group of **16**. The group spends 16 × 11 = 176 person-hours in the building per operating day.
- Over that day's 24 hours, 176 ÷ 24 = 7.33 people. The estimator rounds up to **8** for the building.
- Over the year the assumption gives 176 × 250 = **44,000 person-hours**. It says nothing about which hours
  individual people spend in the meeting room.

## Building count recheck on the merged Mock A wire

**Run, written.** The live sketch now uses Split List. The open office gets the fixed staff load, the
other three Rooms get explicit zeros, and Merge feeds Bldg Segment. Captured copies of all four Rooms
after that component. At first `phius_certification_` was unwired. A second live capture included
Phius Certification with `4-Office` wired to `building_use_type_` and `building_category_type_` empty.
The former **8** panel displayed a fixed sample. Removing that output and panel left the office Room
connected to Merge. A fresh capture with both non-residential category and office use wired gave **16**
for the group, zero in the other Rooms and **5** for the building in both files. The estimator still gives **8**.

Converted this HBJSON with PHX at `316ae1a` and read the files back. Both writers took the same
single zone's [occupant quantity](../../../PHX/model/building.py#L167). The controls changed only
the named Phius certification fields in copies of the same HBJSON. All runs retained the office
group of **16** and three zero rows.

| Phius category and use | PHX non-residential average | [METr loadsZ.nOcc](../../../PHX/to_METr_JSON/metr_schemas.py#L1009) | [WUFI-Passive OccupantQuantityUserDef](../../../PHX/to_WUFI_XML/xml_schemas.py#L295) |
| --- | --- | --- | --- |
| No certification wire · residential, residential | Skipped | 0 | 0 |
| Office use alone · residential, office | Skipped | 0 | 0 |
| Category alone changed to non-residential · diagnostic only | 5.02283 | 5 | 5 |
| Non-residential, office | 5.02283 | 5 | 5 |

**Read, run.** The [category check](../../../PHX/from_HBJSON/create_process_loads.py#L30) controls
[whether PHX derives the average](../../../PHX/from_HBJSON/create_building.py#L663). In the residential
case there is no dwelling headcount, so the zone reports zero. In the office case the hourly schedule
has 2,750 occupied hours over 250 days. The [documented annual average](../../../docs/reference/phx-model-reference.md#L414)
uses 44,000 ÷ 8,760 = 5.02283 and rounds to the nearest whole person. Both files also describe a
full-year pattern with 68.61% absence. The mock passes no detailed PH periods with the hourly schedule.

**Run.** Re-entered the mock's one pattern and one space row into a fresh copy of the official estimator
in Excel. The unrounded building result was 7.33333 over 250 operating days, rounded up to **8**.
The group was **16**. The difference is already present in PHX before either writer runs.
This check covers file values only. The separate [library row](#follow-the-existing-wire) still writes 7.

### Where the 365 days come from

**Read.** The building count and the utilization pattern have separate calculations.
For the [building count](../../../PHX/from_HBJSON/create_building.py#L578), PHX divides full-load
hours by 8,760 for an hourly schedule. With detailed PH periods it multiplies the average fraction
on an operating day by operating days ÷ 365. Neither denominator comes from a certification input.
For the [pattern](../../../PHX/from_HBJSON/create_schedules.py#L341), an hourly schedule without PH
periods uses the [365-day default](../../../PHX/model/schedules/occupancy.py#L76).

**Run, written.** In a copy of the office case, replaced the fixed interval schedule with a ruleset
carrying explicit PH periods (07–18, five days a week for 50 weeks, full presence). All 8,760 values
matched after an HBJSON round trip. Both files then showed 07–18 and **250 days**. The building count
remained **5**. The pattern still had 54.17% absence instead of zero, consistent with the separate
[library schedule observation](#follow-the-existing-wire).

### What PHX can calculate from the Room

**Read, run.** The single office with an explicit 250-day pattern already gives PHX enough information
for the estimator average. Its 44,000 person-hours divided by 250 × 24 give 7.33. The estimator sums
the unrounded contributions across rows and rounds the building total up once. The 16-person design
load and the hourly schedule stay the same.

**Run.** Tested the limit of an hourly schedule alone. Kept the same 16 staff and 11-hour weekdays
but used 45 weeks. Sent one fixed interval schedule through HBJSON and the PHX average and rounding
functions. Used the same staffing row twice in the estimator port, changing only the pattern days.

| Room schedule | Annual person-hours | Pattern days in estimator | Estimator building count | PHX from hours alone |
| --- | --- | --- | --- | --- |
| 45 weeks | 39,600 | 225 | 7.33 → 8 | 4.52 → 5 |
| Same 45 weeks | 39,600 | 250 | 6.60 → 7 | 4.52 → 5 |

The hourly values alone cannot distinguish these inputs. Counting occupied dates would give 225 in
both cases. The 45-week check used the calculator port. Only the original example was verified in Excel.

**Run.** Repeated with Honeybee ScheduleRulesets. In both, the date rule supplied the same 45 weeks.
The PH operating period used five days per week for 45 or 50 weeks respectively. After HBJSON round
trips all 8,760 hourly values matched the fixed schedule and the PHX pattern retained 225 or 250 days.
Dividing the Room's annual person-hours by the corresponding pattern hours (days × 24) reproduced
both estimator results. Today's PHX building calculation gave 5 for both. This demonstrates that the
existing fields can carry both quantities for this office. The mock currently emits a fixed interval
schedule without those PH fields. Multiple groups and legacy schedules remain open.

## Follow the existing wire

**Run.** Read the real row in Grasshopper. Captured duplicates of the four Rooms after Bldg Segment as a Honeybee
model with a temporary probe, then removed it. Used that HBJSON for both PHX writers and the Honeybee IDF.
This compares two descriptions of the same office. The Program densities are the current defaults. The estimator
uses the assumed staffing, which was never entered on this wire.

```text
Phius Program Finder → HB Room from Solid → Create Spaces → Add Process Equipment → Bldg Segment
                       │
                       ├─ 200 m² open office     11.30 people from the Program
                       ├─  40 m² meeting room    21.53 additional people from its own Program
                       ├─  40 m² corridor         0
                       └─  20 m² restroom         0
```

| Destination | What arrived | Evidence |
| --- | --- | --- |
| EnergyPlus 24.1 | Office 5.18 plus meeting 4.93 every hour, including nights. 88,595 person-hours per year. | **Run** · All 8,760 hourly zone occupant counts. One distinct set of values. |
| METr | Building 7. Office 11.30 and meeting 21.53 with 54.17% and 77.08% absence. Two zero rows. | **Written, run** · JSON readback and the same values in METr after local load. |
| WUFI-Passive | Same building, group counts and absences as METr. | **Written** · XML readback only. |
| PHPP | No non-residential occupancy groups written by these methods. | **Read** · [PHPP writers](../../../PHX/PHPP/phpp_app.py#L1856). No workbook run. PHI 10c §2.5.4 (p. 62) ties occupancy to the project use profile. |

**Read.** Two effects overlap. The Programs give each Room its own density. They also spread the operating hours
across a full day. For the open office, 11 ÷ 24 gives a constant 45.83% presence. EnergyPlus uses that fraction
all year. PHX keeps the 11-hour window and writes its complement as absence inside that window. For the building
entry PHX weights the two Rooms by days per year, giving 10.1136 × 250 ÷ 365 = 6.93, rounded to 7.
The difference between 7 and 8 alone hides both the different populations and the different averaging periods.

Sources inspected at PHX `13add70` and Honeybee-PH `f7b38a5`. See
[building average](../../../PHX/from_HBJSON/create_building.py#L560),
[pattern](../../../PHX/from_HBJSON/create_schedules.py#L370), [rounding](../../../PHX/model/building.py#L178),
`honeybee_energy_ph/library/programtypes.py` and `honeybee_energy_ph/properties/ruleset.py`.

**Run limits.** EnergyPlus used its Chicago weather and heating and cooling design days for this schedule check.
The first attempt without sizing failed during HVAC initialization. The sized run finished with 29 warnings and
no severe errors. No thermal results were evaluated. METr flagged missing envelope and climate inputs.
No energy calculation in METr or WUFI-Passive was verified.

## Same office with custom Programs

**Maintainer.** [Program workflow](CONSTRAINTS.md#office-walkthrough--2027-01-01). The following wiring is a
test of today's components. The choice to keep people gains in the open office throughout the day is an
assumption for this check.

**Run.** Tried a meeting Program with the library meeting room as its base and a zero density on HB People.
The result still held 21.53 people for 40 m². No warning. **Read.** The installed HB People component returns
no People object at zero. HB ProgramType duplicates its base and replaces People only when it receives an object.

**Run.** In a separate Grasshopper row, used the same four solids, Room names, equipment and Phius case.

```text
Office base ─────────────────────────────────┐
2,750 occupied hours → HB People, 0.08/m² ───┴→ HB ProgramType → 200 m² office

Meeting base → HB Deconstruct ProgramType ─────→ HB ProgramType → 40 m² meeting
               All loads except People           No base

Hallway + restroom Programs ───────────────────────────────────→ remaining Rooms
```

HB Fixed Interval Schedule takes 8,760 hourly values stored in the Number parameter. The first 50 Monday–Friday
weeks start on January 2 in the simulation year. The People load represents 16 ÷ 200 = 0.08 people/m².
The meeting Program kept its lighting, equipment, ventilation, infiltration, hot water and setpoints. Comparing
the HBJSON also showed that rebuilding the Program left out the library source tag.

| Destination | Result on the same inputs as the estimator |
| --- | --- |
| EnergyPlus 24.1 · **run** | 16 people for 2,750 hours and zero for 6,010. No meeting People load. Exactly 44,000 person-hours. |
| METr · **written, run** | Building **5**, office 16, other Rooms zero. Office pattern spans the full year with 68.61% absence. Confirmed after loading. |
| WUFI-Passive · **written** | Same count and pattern in XML. No application run. |
| PHPP · **read** | Same missing group export as above. |

**Read, run.** With matching staff and hours the discrepancy remains. PHX converts an hourly schedule without
PH periods to [an annual mean](../../../PHX/from_HBJSON/create_schedules.py#L341). The building count is
44,000 ÷ (365 × 24) = 5.02, rounded to **5**. The estimator uses 44,000 ÷ (250 × 24) = 7.33 and rounds up
to **8**. A change to rounding alone would give 6. A custom Program can match the hourly people while the PH
case still loses the operating window and days.

## Two Rooms on one pattern

**Run.** Split the 16 desks between two occupied offices with 10 and 6 staff and the same Office pattern.
The estimator port returned one group of 16 and a building count of 8. Both space rows displayed the
same group total. Adding those two displayed quantities would count the group twice. The one-Room
sketch leaves grouping across Rooms open. This check used the port only.

## Grasshopper to Excel · Mock A

**Maintainer.** [Workflow in his words](CONSTRAINTS.md#office-walkthrough--2027-01-01). Author the inputs and
calculate in Grasshopper. For certification, transfer inputs to Excel and keep the recalculated workbook.

**Mock.** The [board sketch](bench/board.html#non-residential/A/variant:people) predates the
[merged canvas wire](#building-count-recheck-on-the-merged-mock-a-wire). Set Phius People takes one Room.
It puts the fixed example count and schedule on a Room copy and reads the Room name for Excel.
Changing the estimator panels does not recalculate the example.

```text
List Item 0 → open office ───────┐
Pattern name and annual days ────┼─→ Set Phius People → open office with 16 people and staff schedule
Hours, weeks, absence ───────────┤          └─────────→ group and Excel panels
Daily maxima, Monday to Sunday ──┘

List Item 1 → meeting room + 0 ───→ HB Apply Absolute Load Values → meeting room
```

**Read, run.** The former Occupied Space mock represented one estimator row. Its output held only the text
`Open office`. Honeybee-PH's existing Space accounts for floor area and volume inside a Room.
The merged sketch sends the selected Honeybee Room directly to `_room`.

**Run.** The same component takes `_pattern_name` (Office), `_weeks_per_year` (50 weeks of occupancy)
and `_days_per_year` (250 operating days for the pattern). The estimator uses the two time inputs separately.
In the calculator port, changing only the weeks to 45 gave a building count of 7. Changing the pattern days
to 225 as well gave 8 again. The group stayed at 16. The canvas retains the original 50 weeks and 250 days.

**Read.** Honeybee Energy can create People from a density without a Room. Its `absolute_people`
method converts a headcount to density using the Honeybee Room floor area in m². Here the calculation is
16 ÷ 200 m² = 0.08 people/m². Reusing that density in 40 m² would give 3.2 people. The hourly schedule
can be created separately.

**Run.** Compared the combined example with the two standard components before removing them from the
office branch. The People dictionaries and all 8,760 hourly values matched. The original office kept its
Program and 11.30 design occupants. The `room_` copy has 16 people and 2,750 occupied hours.
The separate meeting room output has zero people and keeps its original occupancy schedule.
The corridor and restroom retain their Programs. The two branches end separately on the canvas.
The [board](bench/board.html#non-residential/A/variant:people) shows the separate four-Room export test below.

**Run.** Tested the same plain text by hand in Excel 16.118.1 on a disposable copy of the official v25.1.0
estimator after clearing the sample inputs. The original file's hash was unchanged.

| Copy output | Result for this office |
| --- | --- |
| Pattern name | Pasting into the formula bar preserved the merged name cell. A direct paste prompted about the selection size. Padding the name with an extra tab broke the merge. |
| Annual days | Pasted separately. The intervening calculated hours stayed intact. |
| Occupied spaces | One tab-separated line filled all 13 inputs. The pattern dropdown remained and the calculated hours and absence matched. |

Excel recalculated **16** for the group and **8** for the building. Checked the mock panel's text separately.
Multiple patterns, repeated pastes on a populated project and direct clipboard transfer from Grasshopper remain
untested.

**Maintainer.** For a Room-specific assignment, the modeler passes in that Room. No inference or correction
of an omission.

**Read, run.** Applying 16 to the office alone leaves the meeting room's Program People in place
(21.53 design occupants). The meeting room's own wire supplies zero on `person_count_`.
The corridor and restroom already have zero people.

**Mock.** The one estimator row accounts for all staff in the four connected Rooms.
The open office contributes 16 and the other three Rooms contribute no extra people. If a separate visitor
group were left out, it would simply be absent.

## Standard Honeybee components

**Maintainer.** The assignment overrides existing Program People. Check whether standard components can apply it.

**Run.** Before updating Mock A, added a temporary branch to the live office row after Create Spaces. Passed its output through
Add Process Equipment and Bldg Segment. Removed the branch after capture. All pre-existing objects kept
their IDs and positions during the test.

In Room order (open office, meeting room, corridor, restroom), a single 16 on `person_count_` repeated four
times, giving 64 design occupants. **[16, 0, 0, 0]** set all four Room overrides, including an explicit zero
in the meeting room. The original Programs retained their densities. No meeting Program rebuild was needed.

| Input to HB Apply Absolute Load Values and then HB Apply Room Schedules | EnergyPlus 24.1 · all 8,760 hours | METr and WUFI-Passive files · lighting pattern references |
| --- | --- | --- |
| Counts only, no schedule component | 7⅓ every hour, 64,240 person-hours | Four distinct patterns |
| Counts and one staff schedule for all Rooms | 16 for 2,750 hours, zero otherwise, 44,000 person-hours | One shared pattern |
| Counts and four schedules, changing only the office entry | Same 44,000 person-hours | Four distinct patterns |

The third run used HB Deconstruct ProgramType, HB Deconstruct People and Replace Items to change the first
schedule. Both [METr](../../../PHX/to_METr_JSON/metr_schemas.py#L1437) and
[WUFI-Passive](../../../PHX/to_WUFI_XML/xml_schemas.py#L1978) use occupancy pattern references for lighting.
The changed references alone do not establish a change in lighting energy.

**Written, run.** With four schedules both files still gave **5** for the building and **16** for the office.
The office pattern became 24 hours a day, 365 days a year with 68.61% absence. METr retained these values
on load. WUFI-Passive was checked by XML readback. The annual averaging above still applies.

**Read.** PHX already [reads detailed PH operating periods](../../../PHX/from_HBJSON/create_schedules.py#L357)
when present. Even that path [averages building occupants over the year](../../../PHX/from_HBJSON/create_building.py#L560).
The fixed interval schedule tested here carried only hourly values.

**Mock.** Set Phius People returns the selected Room with the example People load already assigned.
The estimator's **8** is a separate building result.
How the operating period, group and building result reach PHX through HBJSON remains open.
