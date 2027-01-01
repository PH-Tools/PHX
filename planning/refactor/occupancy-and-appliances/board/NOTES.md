# Board notes

> **Stopped 2027-01-01. Do not build on anything here.** The maintainer stopped the design work. He no longer trusts
> the design in the packet or on this board, and he has asked for an independent review of why these sessions keep
> failing. His main point: across four sessions he told the agents to use the Phius Non-Residential Occupancy
> Estimator and the rules corpus, and the design was still worked out without them. No agent in session 4 opened the
> calculator itself. Treat every decision, variant and recorded answer as unreviewed until he says otherwise. The
> review's report is private, in `~/.claude/retrospectives/phx-589-design-sessions/`.

Everything learned while working on the board, written down as it is learned. A new session reads this file after
[README.md](README.md) and continues from "Resume here". Add to it during the session, not at the end.

Each item says how it is known:

- **packet** — read from the frozen packet beside the board. An archive of earlier answers, not a decision.
- **code** — read from the source of the sibling checkouts. Not run.
- **ran** — run by a subagent on an installed package, not on the checkouts. Unconfirmed until the board measures it.
- **measured** — in `measured/`, from `measure_existing.py` on the checkouts.
- **rule** — read from the rules corpus, with the section.
- **maintainer** — said by the maintainer in a session.

## Resume here

_Updated 2027-01-01, session 4._

- Done: the non-residential scenario (a small office) is on the board, measured, and drawn on the Grasshopper canvas
  (Rhino on port 10500, document `test.gh`, not saved by an agent) as an Existing row and a variant A row.
- Next: work through the office's design with the maintainer, one question per picture.
- **How to read the four answers below.** Three were clicks on an option that an agent wrote. One was typed in his
  own words: the "each Room" answer. An earlier retrospective found that he mostly clicks the option listed first, so
  a click is weaker evidence than his own words. Each answer says which it was. On the next cards, do not list the
  agent's own reading first.
- **maintainer, 2027-01-01, first question answered (a click, the third of four options, multi-select).** Asked which row he builds on a real non-residential project
  for people, lighting and plug loads, with four choices he could combine (Programs only; override the loads with
  Ladybug Tools components; add equipment; other tools outside Grasshopper), he chose one: **add equipment**. Create
  PH Equipment items go in through Add Process Equipment. He did not choose "Programs only", and he did not choose
  overriding people or W / m² with Ladybug Tools components. Read: the Programs stay as the base for people and
  lighting, and the plug loads he counts come in as PH equipment. Not yet asked: which items, what he types into the
  three count pins of Add Process Equipment, and whether the Program's own equipment W / m² is meant to stay beside
  them.
- Done after that answer: one PH equipment item added to the office's Existing row and to variant A, measured, and
  drawn on the canvas. See "The office with a PH equipment item" below.
- **maintainer, 2027-01-01, second and third questions answered.** Shown that one item of 1,000 kWh wired to four
  Rooms arrives as 4,000 kWh beside the Programs' 7,811 kWh:
  - On which Rooms he wires, **typed in his own words** in place of the three options: "a piece of equipment, added to EACH room like that should come
    through on EACH room. So yes, should get added that many times. If the user only wants to add equipment to ONE
    room, they need to split out the room".
  - On the Programs' own plug loads from W / m² (a click, the first of three options): **keep both.** The Program
    is the base and the equipment items are extras on top.
  - So for plug loads in a non-residential model, **today's behavior is what he wants**: once for each Room wired,
    and the Program's equipment beside it. 11,811 kWh is the intended result for the board's office.
  - **This goes against the frozen packet for this case.** D7c and D7d share one assignment once, by floor area, and
    variant A shows that (667, 133, 133 and 67 kWh). He was asked about a non-residential model only. Do not carry
    his answer over to the house or the apartment without asking him: the packet's shared washer in the apartment
    rests on the same two decisions.
  - Not asked yet: the Always On schedule of the item, the lost name, and the three count pins that a
    non-residential item does not read.
- **maintainer, 2027-01-01, fourth question answered (a click, the first of three options).** Shown the three
  readings of one library pattern (the Program's own 2,750 h and absence 0; EnergyPlus's 4,015 h; the 1,260 h and
  absence 0.54 that WUFI and METr get), and asked which one WUFI and METr should receive, he clicked **"Row 1:
  2,750 h"**, the Program's own pattern. The words "today's 1,260 h and 0.54 are wrong" were the agent's description
  of that option, not his. He did not click "that is what Phius asked for" or "not sure, check first".
  - What the click settles: the value. WUFI and METr should get the factor of the pattern's own window, not the
    whole-day average. The cause is in "One cause for the absence and the lighting hours".
  - What it does not settle: whether PHX should write full-load hours on the lighting rows at all. The current
    Guidebook enters none, and PHX's comments say the override follows discussions with Phius. Still to ask.
  - **This was already known.** PHX #596 records the same thing from the A7c probe of 2026-12-31: a classroom with an
    8–16 window at full presence wrote 66.67% absence, because "the explicit conversion uses a 24-hour mean within
    the shorter operating period". STATUS has the same entry, and D6c is the decision. What this session adds: every
    library Program is affected, since each carries a window; the lighting full-load hours have the same cause; and
    both are now on the board as measured values.
  - It affects real models today: for a library Program, the lighting hours and the people present in the files are
    46% of what the Program's pattern says. Nothing has been changed in PHX. Whether to fix it ahead of the rest of
    this work is his to say, because a merge that touches shipped code publishes to PyPI.
- **The fifth question below is withdrawn.** It was asked without reading the Phius Non-Residential Occupancy
  Estimator. The maintainer asked whether the calculator had been checked, was told it had not, and stopped the work.
- **Fifth question, put to him on 2027-01-01, withdrawn.** He said: "lets talk about Non-Res people
  next. My instinct is that we should jsut use the Program. Why isn't that right?" He was shown that a library
  Program joins Phius's pattern with an ASHRAE headcount (see "Where a library Program's people come from"), and
  asked in plain text, with no click card, what should set the people of a non-residential Room: (1) the Program as
  it is, 32.8 people for the office; (2) the Program with no People in auxiliary rooms such as the meeting room, 11.3;
  (3) the Program as the default, with a Ladybug People override on a Room where the modeler knows the count. Options
  2 and 3 can go together. Option 3's claim that PHX reads a Room's own People for a non-residential Case is from the
  code and is not measured: measure it before building on it.
- **Still to ask about the office, one picture each, in this order unless he says otherwise:**
  1. *People.* Should the library's meeting room Program keep its People (21.5 of the office's 32.8 design people)?
     And the building count: 7 today, 11 by the estimator's method, 6 with no meeting room (D6d, D9z).
  2. *The EnergyPlus schedule of a library Program.* It is one constant value for all 8,760 hours, with no window
     and no days (4,015 h for lighting). Is that good enough for EnergyPlus and REVIVE, or should the library build
     an hourly schedule from the window and the days?
  3. *The equipment item.* Its Always On schedule, its lost name, and the three count pins that a non-residential
     item does not read.
- **Then:** variant B for the office. From his answers so far it keeps every component as it is today, and changes
  only what PHX and the Program library do. Do not write it before questions 1 to 3 are answered, and do not start a
  variant alone.
- **Questions for the other two scenarios that this session raised:**
  - Does "an item wired to each Room counts on each Room" hold for a home and an apartment too? The packet's shared
    washer rests on the opposite rule (D7c, D7d).
  - People are sized by the peak in the house and by the average in the apartment. Which is right?
- Read "Questions still open from the earlier sessions" below before asking him anything: some are years old in
  session terms and were never answered.

## Canvas rules

- **maintainer** · The maintainer arranged the components on the canvas by hand. Do not move them.
- Never run `board.py canvas` for `single-family` or `apartment` again. Their rows were rearranged by hand, and a rerun
  deletes every member of those groups and draws them again at the script's positions.
- After the maintainer moves a new row, do not redraw that whole scenario either. Change single objects.
- Before drawing, check every library name and pin name in a read-only script. `gh_canvas.py` raises in the middle of
  a row on a wrong name and leaves objects that belong to no group, which a rerun cannot find.
- The canvas on 2027-01-01, by group and bounds (x, y):
  - unnamed group, the house's Existing row placed by hand: (42, 33) to (1848, 462)
  - `MOCK A single-family`: (50, 518) to (1819, 736)
  - `EXISTING apartment`: (48, 996) to (2993, 1839)
  - `MOCK A apartment`: (54, 1873) to (2693, 2642). It holds its own solids, Program finders and Room components.
  - `EXISTING non-residential`, drawn in session 4: (72, 2718) to (2639, 3312). **The maintainer rearranged this
    row by hand** soon after it was drawn. Never redraw it. Its two equipment components were added as single
    objects, and Bldg Segment with its name panel was moved 780 px right to make room for them.
  - `MOCK A non-residential`, drawn in session 4: (55, 3355) to (2186, 3981). It stands alone too. The maintainer had
    not touched it when it was last redrawn.
- The maintainer titles each row with a Scribble in Microsoft Sans Serif 25: "SINGLE-UNIT | EXISTING",
  "MULTI-UNIT | PROPOSED". The script now adds one to a row whose spec has a `label`.

## Non-residential · what the frozen packet says

Source: a subagent read DECISIONS, PRD, ACCEPTANCE, REVIEW and PLAN on 2027-01-01. All of it is **packet**.

The packet has no new name for the replacement of Set Phius MF Non-Residential Room Loads. "Non-Residential SET" is
shorthand for a new version of that component (D9m, D9o).

### Decisions that apply

| ID | Rule for non-residential | Not yet confirmed, or amended |
| --- | --- | --- |
| D2b | Use the Honeybee People and schedule from the Room override or the Program. PHX derives each target's values. No second population or schedule. | |
| D3a | The Segment owns shared installations "serving households". | |
| D6a | The Segment's classification sets each METr Case. A finished non-residential Case needs occupancy groups, patterns and a separate building count. | |
| D6b | Design people = People density × Room floor area. A pattern alone supplies no headcount. | Amended by D9z: no Room setting. |
| D6c | An explicit PH pattern drives PH. The hourly schedule drives EnergyPlus. Derive a pattern from the schedule only if it is unambiguous. Absence applies within operating hours. | |
| D6d | The METr / WUFI building count follows the Phius estimator v25.1.0: sum unrounded, round up once. PHPP is separate. | |
| D6e | Subdividing never changes design people. Different profiles or activities stay separate groups. | |
| D6f | An explicit PH activity category, independent of W / person. | Amended by D9z: it comes from the Program library, not the Room. |
| D7c–e | One assignment spreads once, by floor area. Watts = annual Wh ÷ full-load hours. | D7c, D7d amended by D9a. |
| D7f | Each input has one editable source. PHX works without a Grasshopper check. | Amended by D9d, D9v. |
| D7g | SET replaces. Add Process Equipment supplements. | Amended by D9o, D9p, D9q. |
| D9j | A Room with no Dwelling still uses typed counts. The new Add Process Equipment and Bldg Segment have no count inputs. | "With neither, an item that needs them gives a message." |
| D9k | Create REVIVE Residential Program is unchanged. Residential only. | |
| D9m | The new Non-Residential SET has no equipment input. A saved one applies equipment as one Fixed Total assignment and warns. | A saved dryer or cooktop "keeps today's result, which is zero occupants". |
| D9o | The SET owns MEL and interior lighting on its Rooms. It replaces the Program allowance, and Room overrides with a warning. | MEL = one PH-tagged Process, ElectricEquipment zeroed. Lighting = native Lighting with a PH device. "People, ventilation, setpoints and schedules stay." Budgets shared by floor area. |
| D9p | ADD of a complete MEL or lighting budget over an existing one warns and still adds. | An appliance or "a single workstation, gives no warning". |
| D9z | Occupancy stays on the Program: density, schedule, PH pattern. The library gains an `activity` entry. No new component and no Room inputs. | Stored on the PH extension of People. PHX writes 3 when unset. A conference room gets "a Program with no People". The finder "needs no new input". |

Others that apply: D4a (an omitted count is one, an explicit zero disables the item). D9i (a Room with no Dwelling can
still be saved alone; not yet confirmed that format 3 applies to every Model). D9n (the stop and warn list). D9r
(exterior and garage lighting heat no Room unless one is named). D9u, not yet confirmed (a Room with no Dwelling keeps
its multiplier, which PHX ignores). D8 and D9s (with no Dwellings, outages use annual design People, with a warning).

### Component by component, under the packet

The packet names only these pins: `_hb_rooms`, `served_rooms_`, `generate_people_`, `num_dwelling_units`. It describes
other inputs without naming them.

| Component | Today or new | Inputs | Writes |
| --- | --- | --- | --- |
| Phius Program Finder | Today | Keeps the name, protocol and base Program. Adds none (D9z). | A Program with People density, PH pattern and, new, the activity category |
| HB Apply ProgramType | Today, Ladybug Tools | Packet is silent | Packet is silent |
| Create Spaces, Add Spaces | Today | Packet is silent on pins | Space area. Falling back to gross Room area warns (D9n, F12). |
| Get Phius MF Room Loads, non-residential | Today | Rooms | Calculator totals, copied by hand into the SET |
| Set Phius MF Non-Residential Room Loads | Today, new version | Removes equipment. Keeps the two annual totals and Rooms. | A MEL Process and native Lighting (D9o). Never People. |
| Create PH Equipment | Today | Keeps type, quantity, rating, rating period | One PH device. Custom refrigeration with no period stops (D9n). |
| Add Process Equipment | Today | Keeps equipment and `_hb_rooms`. Adds count basis (default Fixed Total), shares, private or shared, `served_rooms_`. Removes bedrooms, occupants, units. | Process loads on the recipient Rooms. The assignment travelling on the load is "Proposed". |
| Bldg Segment | Today | Removes the unit count (`num_dwelling_units`, F3). Keeps certification settings and Rooms. | The Segment on each Room. Its classification selects the Case (D6a). |
| Phius Certification | Packet is silent as a component | Only "certification settings" on Bldg Segment | Packet is silent |
| Check component | New | Rooms or Model | Nothing. It reports only (D9d). |

Set Dwelling is not needed: Rooms outside a Dwelling need no link (D5a).

### Acceptance cases

No case gives a PHPP number for a non-residential building.

| Case | Inputs | Expected |
| --- | --- | --- |
| A6 | A residential Segment plus a finished shop in a second Segment | The shop keeps its groups, patterns and separate count. No numbers. |
| A7 | Classroom, full presence, 8 h × 220 days against 10 h × 176 days; 20 and 24 people | Both 1,760 full-load hours. No building count stated. |
| A7b | 20 staff, 09:00–17:00 daily. 8 move to the meeting room for 2 h, or 8 visitors come. | Scheduled presence 160 / 176 / 160 person-hours a day (transfer / visitors / no meeting). Staff only: 20 design people, one people row with a count, no EnergyPlus people in the meeting Room. Control with the library meeting Program: 28. |
| A7c | 20 people, 08:00–16:00, 220 days; then half presence | 0 absence and 1,760 h / yr; then 50% absence and 880 h. EnergyPlus schedules unchanged. |
| A7d | 20 people: 8 h × 220 against 10 h × 176 | METr / WUFI count 7 and 9 with matching patterns; 7 and 7 with both at 220 days. 19 people: 7. Two groups of ten: 7, or 8 with distinct calendars. |
| A7e | 20 people × 8 h plus 5 × 4 h; 5 days a week, 44 weeks, 220 pattern days | 25 design people and both profiles, before and after splits |
| A7f | Two 100 m² Rooms, 20 people each, 100 and 160 W / person | Both EnergyPlus schedules preserved. The category survives copy and reload. Unset gives 3 in both writers. |
| A9h | A corridor in a residential Segment; the SET with both budgets | Each end use once. The Program allowance is replaced. Reapplying adds nothing. No numbers. |
| A10b | A plain six-person model, no Dwellings | Six outage people and a fallback warning |

A13 covers a saved Non-Residential SET (D9m). A2h repeats with no Dwelling: saved components use typed values.

STATUS records a measured gap: in the A7d probe both PHX writers returned 4 throughout, against the estimator's 7 to 9.

### What the packet leaves open or contradicts · the design agenda

Stated as open in the packet:

- The library's office meeting room Program carries 0.538 people / m². Whether to set it to zero is open (D9z, STATUS).
  Until then, staff count twice.
- All 44 library Programs need an activity category. The target codes are unverified (D9z, PHX #596).
- Custom PH patterns, and categories on Programs outside the library, are "outside this batch" (D9z).
- Unfinished non-residential use is only "kept separate" (D6a).
- PHPP needs independent verification (D2b).
- No issue covers Bldg Segment, Create PH Equipment, the Non-Residential SET or the activity category (F22, STATUS).

Entries that disagree:

1. D9i (not yet confirmed) cites "the Room settings in D6b, D6c and D6f". D9z says phase 02 adds no Room field.
2. D6c still refers to a Room "excluded under D6b", a setting that D9z removed.
3. D9n and A14 imply every SET needs Set Dwelling upstream. D9m says the Non-Residential SET's Rooms have no Dwelling.
   PLAN requires Set Dwelling only for the two residential SETs.
4. D9z says a conference room keeps its pattern for lighting. D9o (not yet confirmed) says a Room under the SET loses
   its Program lighting schedule.

Gaps, inferred by the subagent and not stated in the packet:

- The Non-Residential SET is specified for multifamily common Rooms (D9o, A9h). No case applies it in a standalone
  office or school.
- Private equipment belongs to a Dwelling and shared equipment serves households (D3a). The owner of an office
  refrigerator is undefined.
- A new dryer or cooktop cannot be sized with no Dwelling anywhere. It only gives a message (D9j, D9f).
- No pin is named for choosing the non-residential category on Bldg Segment.

## Non-residential · what the code does today

Source: a subagent read the sibling checkouts on 2027-01-01. **code** unless marked **ran**. The **ran** figures came
from the `honeybee_energy_ph` installed in PHX's `.venv`, not from the checkouts.

Path prefixes: `GH/` = `honeybee_grasshopper_ph/honeybee_ph_rhino/gh_compo_io/`. `HBPH/` = `honeybee_ph/`.
`HB/` = `PHX/PHX/from_HBJSON/`.

### The components a non-residential model uses

The row for a small office, in the order the subagent inferred: Program Finder → a Ladybug Tools component that applies
the Program → Create Spaces → optional equipment → Phius Certification → Bldg Segment → HB Model → the PHX writers.
No HBPH component applies a non-residential Program to a Room.

| Library name | Inputs | Outputs | Writes |
| --- | --- | --- | --- |
| HBPH - Phius Program Finder | `_name_`, `description_`, `protocol_`, `base_program_`. Needs a name or a description. | `programs_`, a list | Nothing on Rooms (`GH/program/find_phius_program.py:48-92`) |
| HBPH - Create Spaces | `_flr_seg_geom`, `_weighting_factors`, `_volume_geometry`, `_volume_heights`, `_space_names`, `_space_numbers`, `_space_ph_vent_rates`, `_flr_seg_net_areas` | `error_`, `floor_breps_`, `volume_breps_`, `spaces_` | Spaces. No people or lighting pins. |
| HBPH - Add Spaces | `_spaces`, `_offset_dist_`, `inherit_room_names_`, `_hb_rooms` | `hb_rooms_`, `check_pts_`, `open_rooms_` | `room.properties.ph.spaces` |
| HBPH - Create Spaces from HB-Rooms | `_hb_rooms` | `hb_rooms_` | The same |
| HBPH - Create PH Equipment | `_type`, `display_name`, then pins that change with the type | `equipment_` | Nothing on Rooms. Non-residential types: 11, 17, 18, custom annual kWh (`create_elec_equip.py:363-372`). |
| HBPH - Add Process Equipment | `_equipment`, `_num_bedrooms`, `_num_occupants`, `_num_dwellings`, `_hb_rooms`. All enforced (`add_process_equip.py:80-97`). | `hb_rooms_` | One Process per item on every Room: `room.properties.energy.process_loads`, with the device at `process.properties.ph.ph_equipment` (`:160-207`) |
| HBPH - Get Phius Multi-Family Non-Residential Room Loads | `_hb_rooms` | `program_data_`, `room_data_`, `totals_`, `total_mel_`, `total_lighting_`, `hb_non_residential_rooms_` | Nothing. It reads the Rooms without a Dwelling (`get_phius_mf_nonres_data.py:165`). |
| HBPH - Set Phius Multi-Family Non-Residential Room Loads | `_equipment_`, `_total_mel`, `_total_lighting`, `_hb_non_residential_rooms` | `hb_non_residential_rooms_` | Custom MEL and lighting as Process loads, the total ÷ the number of Rooms (`set_phius_mf_nonres.py:57-78,156-176`) |
| HBPH - Phius Certification | `certification_program_`, `building_category_type_`, `building_use_type_`, `building_status_`, `building_type_`, four thresholds, `_icfa_override` | `phius_certification_` | An object for Bldg Segment (`GH/cert/Phius.py:77-94`) |
| HBPH - PHI Certification | `_phpp_version`, then dynamic pins | `phi_certification_` | An object for Bldg Segment |
| HBPH - Bldg Segment | `_hb_rooms`. For occupancy: `num_dwelling_units_`, `phius_certification_`, `phi_certification_` | `hb_rooms_` | `room.properties.ph.ph_bldg_segment` (`building_segment.py:280-285`) |
| HBPH - Get Occupancy | `_hb_rooms` | bedrooms, people, dwellings | Reads `people.properties.ph` only |

- Set Res Occupancy is not needed for non-residential. If used, it writes `people.properties.ph.number_people` and
  `number_bedrooms`, recalculates `people_per_area`, and swaps in the residential schedule unless told not to
  (`GH/program/set_res_occupancy.py:275-289`). That overrides the derived non-residential count.
- No component was found for a Space-level lighting or occupancy override.
- Only the Program Finder creates occupancy or lighting PH patterns. "HBPH - Operation Period" feeds
  "HBPH - Vent. Schedule", which is ventilation only.
- `HBPH - Space Attributes.ghuser` exists and has no source file. It was not read.
- Equipment sits on the Process load or on the Lighting load. No `electric_equipment.properties.ph.equipment_collection`
  was seen on this path.
- The Ladybug Tools components this leans on, named from general knowledge and not checked: HB Apply ProgramType,
  HB Apply Load Values, HB People, HB Lighting, HB Equipment, HB Process Load, the HB schedule components.

### The Phius Program library

- It lives in `HBPH/honeybee_ph_standards/programtypes/PHIUS_programs.py`. The builder is
  `HBPH/honeybee_energy_ph/library/programtypes.py`.
- 34 `PHIUS_NonRes` Programs (Guidebook Table N-10, v3.02) and 10 `PHIUS_MultiFamily`.
- `PHIUS_NonRes` as the protocol filters to those 34. The name and the protocol are both substring matches
  (`programtypes.py:80-87`), so "office" returns four Programs.

| | Office Workspace Open (`:1055`) | Restroom Public (`:1370`) |
| --- | --- | --- |
| People / m² | 0.056511 | 0 |
| Occupancy | 7–18 h, 250 d, factor 1.0 | 7–18 h, 250 d, factor 0.1 |
| Lighting | 6.566 W / m², 500 lux, 11 h, 250 d, factor 1.0 | 6.781 W / m², 200 lux, 11 h, 250 d, factor 1 |
| Equipment | 7.642 W / m², annual factor 0.512 | 2.906 W / m², annual factor 0.468 |

- Office Meeting Room: 0.538 people / m², factor 0.5, 10.44 W / m² lighting, 3.98 W / m² equipment.
- Hallway: 0 people, 5.38 W / m² lighting, 0 equipment.
- PH extensions: `schedule.properties.ph` holds operating days a week, weeks a year and daily periods.
  `lighting.properties.ph` holds `target_lux` and its height. `people.properties.ph` stays at zero people and no
  Dwelling.

### PHX, from the Honeybee model

- **The non-residential test.** `is_phius_non_residential` checks only that the Segment's Phius building category is 2
  (`HB/create_process_loads.py:30-36`). It does not look at Programs, Dwellings or PHI settings.
- **Patterns.** `add_all_HB_schedules_to_PHX_Project` (`HB/create_schedules.py:747`) builds one pattern per schedule
  identifier. It uses the PH periods if present, otherwise 0–24 h, 365 d with the annual mean (`:341-405`, `:408-472`).
- **People per Space.** `create_room_from_space` takes the peak = density × Room area, split by Space area
  (`HB/create_rooms.py:178-199`).
- **Building count.** `calc_non_res_average_occupants` gives the annual average (`HB/create_building.py:560-586`). It
  is used only if the explicit `number_people` is 0 (`:671-672`), then rounded half up (`PHX/model/building.py:166-179`).
- **Lighting.** Per Space, W / m² plus a pattern (`create_rooms.py:201-205`).
- **Equipment.** Zone-level process-load rows: one per source Room for ElectricEquipment and one per electric Process
  (`build_process_loads_from_hb_rooms`, `create_process_loads.py:104`).
- **The residential branch.** `add_elec_equip_from_hb_room` (`HB/create_variant.py:1058-1115`) turns PH equipment into
  zone devices. Non-residential returns early, with a warning if PH equipment exists. Zone occupants come from
  `set_zone_occupancy` (`create_building.py:425`).

### What the targets receive

| Fact | WUFI XML (`xml_schemas.py`) | METr (`metr_schemas.py`) |
| --- | --- | --- |
| Occupant count | `OccupantQuantityUserDef` `:295` | `nOcc` `:1009` |
| Patterns | `UtilizationPatternsPH` `:62,1915` | `lUtilNResPH` `:102,414` |
| People per Space | `LoadsPersonsPH` `:261,1941` | `lPersZ` `:1471` |
| Lighting per Space | `LoadsLightingsPH` `:265,1967` | `lLight` `:1429` |
| Equipment | `ProcessLoadsPH` `:278,1953` | `lProces` `:1456` |
| Appliances | `HomeDevice`, empty | `lHomeDev`, empty |
| Category and use | `BuildingCategory`, `OccupancyTypeResidential` `:408-409` | `bCatResnR`, `typeOccR` `:1648-1649` |

Lighting rows refer to the occupancy pattern and carry their own full-load hours.

PHPP: the Use non-res, Electricity non-res and IHG non-res sheets are not written. The three methods are stubs
(`PHX/PHX/PHPP/phpp_app.py:1856-1877`) and `hbjson_to_phpp.py:67-104` never calls them. It writes the PHI category, use,
IHG and occupancy selections, plus the unit count. With Phius category 2 the residential Electricity sheet gets no
devices.

### Hazards seen in the code

Not confirmed by a round trip. Do not call one a bug until the board measures its consequence.

1. **Daily hours may be counted twice for library Programs.** The pattern keeps the 7–18 window, but its relative
   factor is `annual_average_operating_fraction`, which already includes 11 / 24 (`create_schedules.py:369-374,436-441`;
   `HBPH/honeybee_energy_ph/properties/ruleset.py:214-228`). **ran**, open office: factor 0.458 instead of 1.0, so
   absence is written as 0.542 instead of 0. Lighting full-load hours 1,260 instead of 2,750. The building occupant
   count is not affected.
2. **The Honeybee schedule ignores the 250 days.** It is a constant 11 / 24 all year (`programtypes.py:135-139,181-185`).
   **ran**: 4,015 lighting hours. The MF "Get" component also yields 4,015, because it fixes 365 days
   (`phius_mf.py:171,292-296`). One Program therefore gives three lighting totals.
3. **The MF "Set" loads count twice in a category-2 building.** PHX exports the Program's equipment and lighting, and
   also the added MEL and lighting Process rows.
4. **Add Process Equipment repeats per Room.** In category 2, each Room exports a full row for each item
   (`create_process_loads.py:112-122`).
5. **The category defaults to residential** (`HBPH/honeybee_ph/phius.py:176`). If left unset, ElectricEquipment is not
   exported and the occupant count is 0. No warning was seen in those functions.
6. **The category is typed twice:** once in Phius Certification and once in PHI Certification. PHX branches only on
   Phius.
7. **Occupants are typed separately** in Add Process Equipment, and used only to size the load. Get Occupancy reports 0
   people for Rooms with a Phius Program, because it reads `number_people`.
8. **`num_dwelling_units_` on Bldg Segment is never read by PHX.** Units come from merged Dwellings, minimum 1
   (`HB/cleanup.py:258-259`).
9. **`target_lux` is not exported.** Both writers fix 300 lux (`xml_schemas.py:1923`, `metr_schemas.py:422`).
10. **`base_program_` on the Program Finder is stored and never used.**
11. **Missing People.** The Space gets 0 occupants on an always-on default pattern, with no warning
    (`create_rooms.py:197-199`). A Room with no Program is "Plenum" with no loads (**ran**).
12. **Rooms without Spaces** add equipment and average occupants, but no people or lighting rows.

Merging Rooms with different Programs is safe here: the Space rows and the process loads read the source Rooms, not
the merged one.

## Non-residential · where the Phius rules are

Source: a subagent read the `phius-rules` corpus on 2027-01-01. Ruleset `phius-2024-r2`, Guidebook v26.1.2 (October
2026). Pages are PDF pages.

**This repository is public, so this section holds pointers and one-line paraphrases only.** No Guidebook sentence,
table value or calculator content goes here. Load `phius-rules` and read the section itself before relying on a line.

Numbering: v25.1.0 had this section as 1.4.4.9. The patterns table is N-8 there and in v26.1.2, and N-10 in Phius
2021. METr follows 1.4.4.10, with the patterns kept under its shared objects (1.4.6.9, p. 165).

| Topic | Where | In one line |
| --- | --- | --- |
| Occupancy | 1.4.4.10, pp. 107-108 | Two separate entries. A whole-building average count, which drives hot water and ventilation and not the gains. A design count for each major space type, which drives the gains together with its absence. |
| Which spaces get people | 1.4.4.10, p. 108 | Auxiliary spaces that serve the main ones get no entry: stairs, restrooms, storage, conference and copy rooms. Corridors are not named. The section has a worked office example. |
| Basis of the count | 1.4.4.10, p. 108 | A realistic maximum. An area density from a code is discouraged and needs a narrative. |
| Unfinished shell space | 1.4.4.12, pp. 121-122 | A share of the building-code occupancy, and a fixed gain. |
| Occupancy Estimator v25.1.0 | the calculator, in the corpus `rules.md` | Per room: a pattern, start and end hours, weeks, absence, and the daily maximum for each weekday. The building average is the sum of the rooms' averages over a 24-hour day, rounded up once. It is not scaled down by 365 days. The workbook ships with an office example. |
| Estimator traps | the same | The pattern total repeats on every room row. Overnight hours drop out of the average. |
| Utilization patterns | 1.4.4.10, pp. 106-107; Table N-8.0, pp. 279-280 | Typical hours, days, lux, absence and lighting factor for each space type. Custom hours and days are allowed. Lux counts only while the lighting power is unknown. |
| Activity | 1.4.4.10, p. 108 | Three choices: a child, an adult sitting, an adult standing or at light work. The default and the watts per person: not found in corpus. |
| Lighting | 1.4.4.10, pp. 112-113; Non-Residential Lighting Calculator v26.1.1 | One line per space type: its pattern, its share of the floor, its installed power density. Full-load hours are not entered. Sensor and daylight credits come off the power density. A default density table: not found in corpus. Non-residential exterior lighting: not found in corpus. |
| Plug loads | 1.4.4.10, pp. 109-111; I-3.10, pp. 252-256 | Office equipment as counted devices with watts and a pattern, or as user-defined annual energy. Kitchens by meals a day. A required W per area: not found in corpus. |
| Process loads | 1.4.4.10, p. 113 | Quantity and annual kWh, always in source energy. Non-residential elevators: not found in corpus. |
| Residential or not | 1.3.4.1, p. 37; 0.5.3.2, p. 16; 0.5.4.1, p. 19; 1.4.4.4, pp. 75-83 | By whom the space mainly serves. Common spaces that serve residents stay in the residential model (1.4.4.8, p. 99; N-7). Mixed use needs separate models. A non-residential model has one unit. |
| Internal gains | 1.4.4.10, pp. 107-110 | Calculated from the entries for finished space. That lighting adds to the gains: not found in corpus. |

Where the corpus disagrees with itself:

- The Estimator's shipped example gives a meeting room its own occupancy. Section 1.4.4.10 (p. 108) gives such a room
  none. It still needs a pattern for its lighting (p. 112).
- 1.4.2.6 (p. 58) and Appendix A use the design count for targets. 1.4.4.12 (p. 121) uses the average for unfinished
  space, and its example does not follow its own text (p. 122).
- The Lighting Calculator still cites the section by its v25.1.0 number.

### What the rules mean for this design · first reading, not discussed with the maintainer

- Phius wants two numbers that today's model does not separate by name: a design count per major space type, and one
  whole-building average. The library Programs carry a density per m², which is not the basis the Guidebook prefers.
- The library gives the meeting room Program 0.538 people / m² and restrooms and hallways 0. The Guidebook gives
  conference rooms no occupancy entry. The library Programs were built from the Phius 2021 table (v3.02).
- Phius enters plug loads as counted devices with watts and a pattern, or as annual energy. The library Programs carry
  an equipment W / m² with an annual factor. Nothing in 1.4.4.10 asks for W / m².
- Phius enters lighting as an installed power density per space type, and no full-load hours.

## Recovered from the earlier sessions

Source: a subagent read the transcripts of sessions 2 and 3 and of session 3's retrospective on 2027-01-01, and listed
what was not yet in the repository. Session 1's results are the packet. **maintainer** where quoted.

### What the maintainer said about the design

- On non-residential: "I don't understand? Why does Non-Res program need occupancy at all? Shouldn't that all be part
  of the Program already?" Then: "absolutely - we'll just add in `activity` to the program library." On the same
  people in two Rooms: "I don't think this matters - its not how occupancy works - check the Phius-rules corpus and
  the non-res occupancy calculator for reference". These became D9z.
- On the three tabs: "tabs for 'single-family-home', 'apartment' and 'non-res' showing the three primary scenarios
  (these are the three, right?)". An agent proposed that Set Phius MF Non-Residential Room Loads belongs on the
  apartment tab and that the third tab is a building with no dwellings, such as an office. He did not object and did
  not confirm it.
- On served Rooms for shared equipment (D9f): "does the user need to somehow break out the 'served rooms' though?
  That might be difficult in some scenarios?" The answer is in D9f. His worry about the burden on the modeler is not.
- On updating components (D9a): "its ok to require users to update their Grasshopper components. prefer not to - but
  it is acceptable".
- He said to review "all the relevant items (occupancy, dwellings, appliances, ....) using this new method… before we
  really start to think about any actual implementation".
- Most packet answers were multiple-choice clicks on the option marked "Recommended": 18 of 20 in session 3 by the
  retrospective's count. Treat them as weak evidence of what he wants.
- How he builds: he said nothing in words. His own house row on the canvas runs Box → HB Room from Solid → Create
  Spaces from HB-Rooms → Set Dwelling → Set Res Occupancy → Set Residential Program → Bldg Segment. It has no Add
  Process Equipment, and it was a simple example on purpose.

### What the maintainer said about how to work

- "we keep swinging from specific edge-case to specific edge-case and changing the domain model shape in ways that they
  cause us to circle back over and over."
- The tool must show "both the Grasshopper component flow, and the data-model states over time".
- The board: Existing on top, Proposed "right under it", three tabs, viewable "(large) outside the confines of the T3
  session". It must persist "across several sessions / agents", be "easily read, quieried, tested, and referenced",
  and let the agent "test A/B/C variants".
- On the canvas: "In combination with out webpage to show the way the data-model changes, I think this is effective."
  He wants component names "in a 'group' so I can easily see what they are".
- "I can't keep track of the design when we work in giant walls of text… **EVERY** time you ask me about design
  questions, I want you to render diagrams… Priority on diagrams over text".

### Advice from session 3's retrospective, never discussed with the maintainer

- One question per picture, three at most in a sitting. Finish each scenario before the next.
- Agents settle anything that changes neither an input nor a result.
- Do not walk him through the 122 unconfirmed bullets.
- Decisions it marked as suspect: D5d, D6e, D9h, D9i, D9u, D9v with A12, D9w, A11b. Remove D6b and the Room-level part
  of D6f.
- D9c, D9d, D9f, D9o and D9s are sound in direction but should be drawn again first.

### Questions still open from the earlier sessions

- Which Program do real apartment Rooms carry? (README open items)
- Is the common-laundry step wanted at all? (README open items)
- Set the meeting-room Program to zero People? (D9z)
- Should `activity` also set the EnergyPlus W / person? D9z assumes no. He was asked and did not answer.
- Is the house's Existing row the one he would build, or does he normally add Add Process Equipment? Not answered.
- Shared equipment: Fixed Total only, one Segment, no name filter? Unconfirmed in D9f.
- **A finding with no open item until now.** People are sized by different rules today. House: the peak equals the
  residents (4 at the peak, 2.88 on average). Apartment: the average equals the residents (16.65 at the peak, 12 on
  average). Variant A uses the peak in both, so the apartment's average falls to 8.65. The numbers are on the board.
  Nobody has asked the maintainer which is right.
- He has not reacted to the apartment result on the board or the canvas.

### Tooling lessons

1. **A live defect in `gh_canvas.py`: the Existing row's warnings can be hidden.** It keys objects by spec id, and the
   mock row overwrites the Existing row's entry. In the apartment six ids are shared (`set_dwelling`, `get_mf_res`,
   `set_mf_res`, `get_mf_nonres`, `set_mf_nonres`, `bldg_segment`), so the printout at the end reports the mocks'
   status for those six. Give Existing and mock components different ids, or read the status by group.
2. A failed draw leaves objects behind. Wrap the `exec` in try / except, compare the object ids before and after, and
   remove the new objects on an error.
3. HB Set Story needs `_story` typed. Without it, Create Spaces errors.
4. The Program Finder's protocol is `PHIUS_NonRes`, not `PHIUS_NR`.
5. The measurement stand-ins differ from Rhino. The fake tree had no `Branch`, so Set Dwelling silently used one unit.
   Both workarounds are commented in `measure_existing.py`. Check each new component for a silent fallback like that.
6. The Rhino MCP server shows wires and warnings, not the data model. Rooms read only as `Room: Room_1`.
7. A mock cannot pick one Room from a list. The laundry mock shows both common Rooms wired.
8. Layout was checked by reading object bounds for overlaps, not by eye.
9. No Rhino slot in the list means the maintainer has not started the MCP server in Rhino.

## Non-residential · what the board measured

**measured** on 2027-01-01 from the checkouts (GH PH 33899a3, Honeybee-PH 647dab0, PHX 4936ba2), in
`measured/non-residential.json`. The office: Open office 200 m², Meeting room 40 m², Corridor 40 m², Restroom 20 m².
The real components on the canvas give the same Room values to every digit.

- No component warns. In the first measurement, with Programs only, no modeler typed a person, an hour or a watt:
  every value in the two tables below comes from the four Programs. The stored measurement now also has the equipment
  item of the next section, which changes only the Process loads.
- The Segment holds 1 unit, although the input was left empty.

| | Open office | Meeting room | Corridor | Restroom |
| --- | --- | --- | --- | --- |
| People / m² | 0.0565 | 0.5382 | 0 | 0 |
| Design people | 11.30 | 21.53 | 0 | 0 |
| Occupancy schedule, h / yr in EnergyPlus | 4,015 | 2,007.5 | 803 | 401.5 |
| Occupancy PH pattern | 7–18 h, 250 d, factor 1 | factor 0.5 | factor 0.2 | factor 0.1 |
| Absence in the PHX people row | 0.542 | 0.771 | 0.908 | 0.954 |
| 1 − the library factor | 0 | 0.5 | 0.8 | 0.9 |
| Lighting W / m² | 6.566 | 10.441 | 5.382 | 6.781 |
| Lighting schedule, h / yr in EnergyPlus | 4,015 | 4,015 | 4,015 | 4,015 |
| Lighting PH pattern | 6.5–17.5 h, 250 d, factor 1 | the same | the same | the same |
| Full-load h in the PHX lighting row | 1,260 | 1,260 | 1,260 | 1,260 |
| Equipment W / m² | 7.642 | 3.983 | 0 | 2.906 |
| Equipment schedule, h / yr | 4,487 | 4,487 | 2,153 | 4,096 |

| Total | EnergyPlus | PHX model, for METr and WUFI |
| --- | --- | --- |
| Design people | 32.83 | 32.83 in four people rows |
| People on average | 10.11 | building count 6.93, written as 7 |
| Lighting kWh / yr | 8,358 | 2,624 from the rows |
| Equipment kWh / yr | 7,811 | 7,811 in three process-load rows |

What the numbers show. None of this is a decision, and none is called a bug here: the files were written (see "The
written files" below) but neither was loaded in WUFI Passive or METr, so what those programs calculate from them has
not been seen.

1. **The absence PHX writes is 1 − (the library factor × 11 / 24).** The pattern keeps its 7–18 window, so the daily
   hours count twice. The rules subagent reports that 1 − the library factor is what Table N-8 gives for all four
   space types. This confirms hazard 1 of the code read, in the PHX model on the checkouts.
2. **Lighting has three totals from one Program.** EnergyPlus runs it 11 h on all 365 days: 4,015 h. The PHX row has
   11 h × 250 d × 11 / 24 = 1,260 h. The pattern alone says 11 h × 250 d = 2,750 h, which would be 5,725 kWh (worked
   out by hand, not measured). This confirms hazards 1 and 2.
   - **The full-load-hours row is deliberate.** PHX points the lighting row at the occupancy pattern and sets the
     full-load hours itself. Its comments say this follows discussions with Phius (`to_WUFI_XML/xml_schemas.py`,
     `_LoadsLighting`) and the 2021 Phius protocol (`model/schedules/lighting.py`, `full_load_lighting_hours`). So the
     question is the value of the hours, and whether the current Guidebook, which enters no full-load hours, changes
     the method. Ask the maintainer what Phius told him before proposing anything here.
   - 2,750 is arithmetic on the Program's own pattern. It is not a figure the Guidebook gives.
3. **The building count.** PHX: Σ design people × factor × 11 / 24 × 250 / 365 = 6.93, rounded to the nearest, 7. The
   Phius estimator's method applied by hand to the same library values: 11.30 × 11 / 24 × 1 + 21.53 × 11 / 24 × 0.5 =
   5.18 + 4.93 = 10.11, rounded up, 11. With no entry for the meeting room: 5.18, rounded up, 6. Both use the library
   density, which is not the realistic count the Guidebook asks for.
4. **The meeting room holds two thirds of the design people.** The Guidebook gives a conference room no entry.
5. **Equipment agrees:** the same 7,811 kWh on both sides. It comes from W / m² in the Programs, which Phius does not
   ask for.

### The written files

**measured** on 2027-01-01. A subagent rebuilt the office as `non_residential()` does, wrote a WUFI XML file and a
METr JSON file with PHX's own writers, and parsed both. Neither file was loaded in WUFI Passive or METr.

- **Every recorded value is in both files**, the same but for rounding: category 2 and use 4, the occupant count 7,
  the four people rows, the four absences, the lighting power and the 1,260.4 full-load hours, and all seven
  process-load rows with 11,811 kWh.
- Where they are. WUFI XML: `OccupantQuantityUserDef`, `UtilizationPatternsPH/UtilizationPattern` with
  `BeginUtilization`, `EndUtilization`, `AnnualUtilizationDays`, `RelativeAbsenteeism`; `LoadsPersonsPH/LoadPerson`;
  `LoadsLightingsPH/LoadsLighting` with `LightingFullLoadHours`; `ProcessLoadsPH/ProcessLoads` with `TotalEnergyUse`.
  METr JSON: `loadsZ.nOcc`, `lUtilNResPH[]` with `beginU`, `endU`, `aUtil`, `relAbs`; `lPersZ[]`; `lLight[]` with
  `lFLoadH`; `lProces[]` with `totEnUse`.
- Only the rounded 7 is written. The 6.93 is in neither file (`PHX/model/building.py:167`).
- "Workstations" is in neither file.
- Constants in both writers, not model data: illumination 300 lux, lighting part-use factor 1, activity 3, lighting
  control 1, motion detector off. `tOccNRes` in METr is always 4 (`metr_schemas.py:1650`), which matches here only
  because the use is office.
- A process-load row has power 0 and hours 0. The real figures are only in its comment.
- The writers differ in three small ways: the XML does not round process energy and the JSON keeps two decimals
  (`metr_schemas.py:1460`); the XML names the lighting row's pattern pointer `RoomCategory` (`xml_schemas.py:1978`);
  the height of the utilization level is 0.5 in the XML and 1 in the JSON (`xml_schemas.py:1919`,
  `metr_schemas.py:418`).
- The writers logged nothing.

### One cause for the absence and the lighting hours

**code**, read on 2027-01-01, and it fits every measured number.

- A library schedule holds a PH pattern: a window (7–18), the days (250) and a factor for that window (1.0 for the
  open office). `annual_average_operating_fraction` turns that into one number for a whole 24-hour day: 11 h × 1.0
  ÷ 24 = 0.458 (`honeybee_ph/honeybee_energy_ph/properties/ruleset.py`, the property of that name).
- PHX builds its pattern with the window and the days kept, and sets the pattern's factor to that whole-day number
  (`PHX/from_HBJSON/create_schedules.py`, `_create_occupancy_schedule_from_ph_style` and its lighting twin:
  `relative_utilization_factor = annual_average_operating_fraction`).
- So the window is applied twice. The absence is written as 1 − 0.458 = 0.542, and the lighting full-load hours as
  11 h × 250 d × 0.458 = 1,260. With the window's own factor they would be 0 and 2,750.
- The Honeybee schedule for EnergyPlus is built from the same whole-day number as a constant for all 8,760 hours
  (`honeybee_ph/honeybee_energy_ph/library/programtypes.py`, `ScheduleRuleset.from_constant_value`). That is where
  4,015 h comes from: it has no window and no days.
- The building count is not touched by this: it multiplies the whole-day number by the days over 365, which is
  right for a yearly average.
- D6c in the frozen packet already says the PH pattern drives PH and the absence applies within the operating hours.
  Its case A7c expects an absence of 0 for full presence in the window.

### Where a library Program's people come from

Looked up on 2027-01-01 after the maintainer asked: "My instinct is that we should jsut use the Program. Why isn't
that right?"

- **code** · A library Program is two sources joined. The file says so at its top
  (`honeybee_ph/honeybee_ph_standards/programtypes/PHIUS_programs.py`): the Phius 2021 patterns table, and the
  Honeybee ASHRAE 90.1-2019 programs. Each Program names its `hb_base_program`.
  - From the Phius table: the window, the days and the factor of the pattern, and the lux.
  - From the Honeybee base program: the people per m², and the lighting and equipment W / m².
- **code** · 26 of the 34 Programs have People. The densities are round figures in ft² a person: open office 190
  (base `2019::LargeOffice::OpenOffice`), meeting room 20 (`2019::LargeOffice::Conference`), classroom 40, closed
  office 211. Hallway, restroom, server room and archive storage have none.
- **rule** · Neither Phius patterns table has a density or an area per person: not Table N-8 of v26.1.2
  (pp. 279-281), and not N-10 of the 2021 Guidebook v3.2 (p. 201). The corpus holds 2021 as v3.2, not v3.02.
- **rule** · A code density as the basis is discouraged, not forbidden, because it may overstate the gains. Any
  design-occupancy assumption needs a narrative (1.4.4.10, p. 108). The one place a code table is the starting point
  is unfinished space with an unknown tenant (1.4.4.12, pp. 121-122).
- **rule** · A meeting room gets no occupancy entry when it is auxiliary to the main occupied space. The reason the
  text gives is double counting. Nothing was found on a meeting room for visitors or a training room. The Estimator's
  own example gives a meeting room occupants, with no explanation (1.4.4.10, p. 108; Estimator v25.1.0).
- **rule** · What the two numbers drive. The design count of each group, with its absence: the occupant gains, and
  the ventilation sizing. It also appears in the peak cooling load target for buildings over 1,000 ft² (Appendix A,
  p. 214). The whole-building average: hot water, tap openings and supply air for persons, not the gains (1.4.4.10,
  pp. 107-108). The non-residential source energy limit scales with floor area, not people (1.3.4.2, p. 41).
- **rule** · The "Optional Data" of a utilization pattern, which holds an average-occupancy field, is left blank
  (1.4.4.10, p. 107). The 2021 Guidebook allowed that entry.
- **rule** · Rounding: no Guidebook rule. The Estimator rounds up the building average and each pattern's total.
- **rule** · Documentation: a narrative for the occupancy assumptions, and floor plans with labeled, dimensioned
  rooms. An instruction to upload the Estimator workbook, or seat counts: not found in corpus.

So the answer to his question: using the Program is right for where the data lives, and for the pattern. The part
that is not Phius's is the headcount. Density × floor area is an ASHRAE figure, and for the board's office two thirds
of it sits in the meeting room.

### The office with a PH equipment item

Added after the maintainer's answer. **measured** on the same checkouts. A subagent read the two workers and ran them.
The real components on the canvas give the same Process loads to every digit.

- **Create PH Equipment.** Typed: `_type` = `11-Custom_Electric_per_Year`, `display_name` = `Workstations`,
  `energy_demand` = `1000`. After `_type` solves, the pins are `comment`, `ref_quantity`, `quantity`,
  `in_conditioned_space`, `norm_reference`, `energy_demand`, `energy_per_use_PHPP`, `CEF`
  (`create_elec_equip.py:126-185, 370`). Types 17 and 18 have the same pins. No code limits a non-residential model to
  types 11, 17 and 18.
- **Add Process Equipment.** Typed: bedrooms 0, occupants 0, dwellings 1, which is the help text's value for a
  non-residential building. This type reads none of the three counts: 0 / 0 / 0 and 5 / 99 / 7 gave the same loads.
  Leaving any count empty makes the component warn and add nothing (`add_process_equip.py:80-97`). The help text says
  dwellings defaults to 1, but the worker has no default.
- **Where it lands.** The same Process goes on every Room it is given (`add_process_equip.py:195-207`). Each of the
  four Rooms gets one load of 114.16 W on "Always On", 8,760 h, 1,000 kWh. Type 11 has no schedule of its own
  (`_schedules.py:34-36`), so it is not on office hours.
- **EnergyPlus:** equipment 7,811 kWh from the Programs, Process loads 4,000 kWh, lighting 8,358 kWh.
- **PHX:** seven process-load rows and 11,811 kWh. Three are the Programs' equipment (6,858, 715 and 238 kWh; the
  corridor has none). Four are the item, 1,000 kWh for each Room, each named `PhCustomAnnualElectric`. No PH device.
- **The name is lost.** Add Process Equipment names the load after its class (`add_process_equip.py:188`) and PHX
  copies that, so "Workstations" is in no row.
- **Warnings.** No component warns. PHX logs one line: the Room is Phius non-residential, so its PH Equipment is not
  exported as appliances (`PHX/from_HBJSON/create_variant.py:1074-1081`).
- The schedule files of Add Process Equipment load from the installed `site-packages`, not from the checkout
  (`add_process_equip.py:69-71`). That does not touch this item. It could touch a measured appliance.

So, in one line: **an item wired to four Rooms counts four times, and the Programs' own plug loads stay beside it.**
Whether the modeler is meant to wire one Room only, and whether the Programs' W / m² is meant to stay, is not known.

### Variant A for the office

It holds only what the packet decided: the same components, Bldg Segment with no unit input (D9j), the building count
by the estimator (D6d, typed as 10.11 and 11 from the formula above), the absence from the PH pattern alone (D6c,
typed as 0, 0.5, 0.8, 0.9) and the activity from the Program (D9z). Add Process Equipment loses its three counts and
gains a count basis, shares, an owner and `served_rooms_` (D7c, D7d, D9c, D9f, D9j): the 1,000 kWh is installed once
and shared by floor area, 667, 133, 133 and 67 kWh. The packet names no pins for the count basis, the shares or the
owner, so `count_basis_`, `shares_` and `shared_` are placeholders taken from the apartment's variant. For the
lighting rows, the process-load rows, the owner of equipment where there is no Dwelling, and PHPP, it says "the packet
is silent".

## Session log

### 2027-01-01 · session 4

- **maintainer** · This is the fourth session on this design. Restarting loses too much. Portion work out to subagents
  so the design work stays in one session, and write everything down as it is learned. That is why this file exists.
- **maintainer** · Next step: add a non-residential case to the Grasshopper canvas.
- **Licensed material.** Commits 3df0953 to deed1c3 of this file held quoted Guidebook sentences, Table N-8 values and
  the Occupancy Estimator's formulas and example. A later commit cut them to pointers. They remain in the history of
  public `main`. Whether to rewrite that history is the maintainer's decision. Do not paste rules text here again.
- Two subagents read the packet and the code for non-residential. Their reports are the two sections above.
- Two more subagents read the Phius rules and the transcripts of sessions 2 and 3. Their reports are above.
- Added the office to `measure_existing.py` and measured it. Only `non-residential` was run, so the other two
  measurements and their commit stamps are untouched. Run the script with a scenario name, never with none.
- `measure_existing.py` now records the schedule hours and PH patterns of a Room's loads, and the rows of the
  non-residential Case, for a scenario whose Recorder asks for them (`Recorder(patterns=True)`).
- EnergyPlus people of a model with no Dwelling now count as "Design people", not as "common Rooms".
- `board.py` and `gh_canvas.py`: a variant row can stand alone (`front`, `drawn`), a row can carry a title (`label`),
  and the printout at the end lists each row's own components. That fixes tooling lesson 1 for new drawings.
- Drew the office on the canvas: 30 objects, no warning on any component, nothing of the maintainer's moved or removed.
  The two rows were then moved 90 px right to line up with the rows above, and the spec's `origin` was set to match.
- Tooling lessons from this session:
  - The script that Rhino runs is Python 3.9.10 (checked with `sys.version`). `zip(strict=True)` needs 3.10, so
    `gh_canvas.py` does not use it.
  - Editing `measure_existing.py` must not change the other scenarios. Check by running `measure()` for each in memory
    and comparing `steps` with the stored file, writing nothing. On 2027-01-01 the house and the apartment were
    identical after this session's edits.
  - The Ladybug Tools components HB Apply Load Values, HB Apply Absolute Load Values, HB People, HB Lighting,
    HB Equipment and HB Apply Room Schedules are all in the maintainer's component library under those names.
  - One Program Finder takes a list of names in one panel and gives one Program for each. The names
    `Office_Workspace_Open`, `Office_Meeting`, `Hallway` and `Restroom_Public` each find exactly one Program. "Office"
    alone finds four.
  - Phius Certification takes the panel values "2" and "4" for the category and the use.
  - A GhPython probe component can read what the Rhino MCP server cannot: see README, "See it in Grasshopper".
  - A subagent can read the transcript of an earlier session with `t3_thread_read`, given the thread id.
- **maintainer** · Answered the first question: on a real non-residential project he adds equipment. See "Resume
  here".
- A fifth subagent added Create PH Equipment and Add Process Equipment to the office: the measurement, the spec and
  variant A. Its report is the section "The office with a PH equipment item".
- The maintainer rearranged the office's Existing row on the canvas while this was going on. The script saw that the
  row's bounds had changed and did not redraw. The variant row was redrawn alone, and the two equipment components
  went into his row as single objects.
- More tooling lessons:
  - Before a redraw, compare each row's bounds with the bounds recorded here. If they differ, the maintainer has
    moved it: do not redraw.
  - In the script that Rhino runs, never compare two Grasshopper objects with `is`. The same object arrives in two
    wrappers. Compare `InstanceGuid`.
  - A component whose pins are renamed by its first solution gets wider, and its left edge moves over the panels
    placed before. `gh_canvas.py` now moves those panels after the first solution. That part was written after the
    drawing and has not run in Rhino yet. On the canvas the panels were moved by hand.
  - End a script for Rhino with prints that cannot fail. A print that raised after a successful draw lost the whole
    report, and the canvas had to be read again.
- **maintainer** · Answered the second and third questions: equipment wired to each Room counts on each Room, and
  the Programs' plug loads stay. See "Resume here". Three questions in this sitting so far.
- A sixth subagent wrote the office to a WUFI XML file and a METr JSON file. Both carry the measured values. See
  "The written files".
- Read the two lines of code behind the absence and the lighting hours. See "One cause for the absence and the
  lighting hours".
- **maintainer** · Answered the fourth question: WUFI and METr should get the Program's own pattern, 2,750 h and
  absence 0. See "Resume here". Four questions in this sitting, each with a picture.
- This turn of session 4 stopped here, with the office on the board and the canvas, the notes current, and
  everything pushed. The session itself goes on: the maintainer asked to keep this work in one session.
- **maintainer** · Asked whether the Phius Non-Residential Occupancy Estimator had been checked before the people
  question. It had not: two subagents had reported on it from the rules corpus, and no agent in this session opened
  it. He stopped the design work, said he does not trust the design, and had the session handed to an independent
  reviewer (Codex) to find out why these sessions fail. Nothing more was designed after that.
