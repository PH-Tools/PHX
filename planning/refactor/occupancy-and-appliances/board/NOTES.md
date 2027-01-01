# Board notes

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

- The task in hand: add the non-residential scenario to the board and to the Grasshopper canvas (Rhino on port 10500,
  document `test.gh`), then work through its design with the maintainer.
- See the session log at the foot for what is done and what is next.

## Canvas rules

- **maintainer** · The maintainer arranged the components on the canvas by hand. Do not move them.
- Never run `board.py canvas` for `single-family` or `apartment` again. Their rows were rearranged by hand, and a rerun
  deletes every member of those groups and draws them again at the script's positions.
- After the maintainer moves a new row, do not redraw that whole scenario either. Change single objects.
- Before drawing, check every library name and pin name in a read-only script. `gh_canvas.py` raises in the middle of
  a row on a wrong name and leaves objects that belong to no group, which a rerun cannot find.
- The canvas on 2027-01-01, before the non-residential rows, by group and bounds (x, y):
  - unnamed group, the house's Existing row placed by hand: (42, 33) to (1848, 462)
  - `MOCK A single-family`: (50, 518) to (1819, 736)
  - `EXISTING apartment`: (48, 996) to (2993, 1839)
  - `MOCK A apartment`: (54, 1873) to (2693, 2642). It holds its own solids, Program finders and Room components.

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

## Session log

### 2027-01-01 · session 4

- **maintainer** · This is the fourth session on this design. Restarting loses too much. Portion work out to subagents
  so the design work stays in one session, and write everything down as it is learned. That is why this file exists.
- **maintainer** · Next step: add a non-residential case to the Grasshopper canvas.
- Two subagents read the packet and the code for non-residential. Their reports are the two sections above.
