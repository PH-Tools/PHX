# What the code does today

A map, not a judgment. Marks in bold are explained in the [README](README.md). Most of this file is **traced**: two
subagents read the source on 2027-01-01 and the author did not check each line. The bench measures the parts that
matter most; where a row is **measured** or **written** it says so. Check a traced line in the source before you rest
a design on it.

Paths: `GC` = `honeybee_grasshopper_ph/honeybee_ph_rhino/gh_compo_io`. `HE` = `honeybee_ph/honeybee_energy_ph`.
`FH` = `PHX/PHX/from_HBJSON`. `RV` = `honeybee_REVIVE_grasshopper/honeybee_revive_rhino/gh_compo_io`.

## The words

In the author's words, to read the rest of this folder. PHX's own terms are in `context/UBIQUITOUS_LANGUAGE.md`.

| Word | What it means here |
| --- | --- |
| Room | A Honeybee Room: one volume with a Program and loads |
| Program | A Honeybee ProgramType: the default loads and schedules a Room takes |
| People | A Honeybee load: a density per m² with a schedule. "Design" or "peak" people = density × floor area. "Mean" people = design × the schedule's yearly average. |
| Lighting, ElectricEquipment, Process, ServiceHotWater | Honeybee loads. The first two are W / m² with a schedule. A Process is a fixed wattage with a schedule. |
| Space | A floor area inside a Room, made by the Create Spaces components. PHX writes people and lighting rows for each Space. |
| Building Segment | The part of a building that becomes one case. It carries the certification settings. |
| Zone, variant, case | What PHX makes of a Segment: its Rooms merged into one zone, in one variant. One case is one METr or WUFI-Passive model. |
| Dwelling | The object Set Dwelling makes. It holds a unit count and is shared by the Rooms of one branch. The bench gives each a short label. |
| Unit | A dwelling unit |
| Occupants | The head count of a case. In the model: `number_people` on a People load. The bench's labels say "residents". |
| Utilization pattern | The PH description of when a space is used: a daily window, the days a year, and a factor for presence. Relative absence is written as 1 − that factor (**written**). |
| PH equipment, device | An appliance record attached to a Process or Lighting load. METr and WUFI-Passive call the result a device. |
| MEL | Miscellaneous electric loads |
| Process-load row | A line of annual energy in a non-residential METr or WUFI-Passive case |

## The flow

```
Grasshopper components ──┐
PH-Composer export ──────┴──>  Honeybee Model (HBJSON)
                                 Rooms: Program, People, Lighting, ElectricEquipment, Process, ServiceHotWater
                                 PH data hung on those loads, on Spaces and on the Building Segment
                                          │
              ┌───────────────────────────┼───────────────────────────┐
              v                           v                           v
         EnergyPlus                   PHX model                     REVIVE
   reads the loads and         one zone and one variant       its own Programs and
   schedules of each Room      for each Building Segment      components, then EnergyPlus
                                          │
                      ┌───────────────────┼───────────────────┐
                      v                   v                   v
              WUFI-Passive XML        METr JSON         PHPP worksheets
```

PH-Composer's side of this picture has not been traced.

## The components

A leading underscore on a pin means required, a trailing one optional. All are **traced** unless marked.

| Library name | What the modeler types | What it writes |
| --- | --- | --- |
| HBPH - Phius Program Finder | `_name_`, `description_`, `protocol_`, `base_program_` | Nothing on Rooms. Gives library Programs. Name and protocol match parts of names: "Office" finds four (**measured**). |
| HB Room from Solid, HB Apply ProgramType (Ladybug Tools) | a Program | The Program on the Room |
| HBPH - Create Spaces from HB-Rooms, Create Spaces, Add Spaces | geometry | `room.properties.ph.spaces` |
| HBPH - Set Dwelling | `_num_dwellings_`, Rooms as a tree | One dwelling object for each branch, hung on each Room's People. Makes a People load of zero density if the Room has none. (`GC/program/set_dwelling.py`) |
| HBPH - Set Res Occupancy | `_num_bedrooms`, `_num_people`, `_set_res_schedule_` | `number_bedrooms` and `number_people` on the People load. A density calculated from the people, the schedule mean and the floor area. PH schedules. (`GC/program/set_res_occupancy.py`) |
| HBPH - Set Residential Program | Rooms only | People, Lighting, zero ElectricEquipment, infiltration, ventilation, setpoints, hot water and eight appliance Process loads, all calculated. (`GC/program/set_res_program.py`) |
| HBPH - Get Occupancy | Rooms | Nothing. Totals of bedrooms, people and dwellings. |
| HBPH - Create PH Equipment | `_type`, then pins that change with the type | Equipment objects. Nothing on Rooms. |
| HBPH - Add Process Equipment | `_equipment`, `_num_bedrooms`, `_num_occupants`, `_num_dwellings`, Rooms | One Process for each item on every Room given. The three counts size only the EnergyPlus watts. An empty count makes it warn and add nothing. (`GC/program/add_process_equip.py`) |
| HBPH - Get / Set Phius Multi-Family Residential Room Loads | Get: Rooms. Set: `_equipment_`, four annual totals, Rooms | Get writes nothing and gives miscellaneous-load and interior, exterior and garage lighting totals. Set adds one appliance set for each dwelling, and each total divided by the Room count as Process loads. |
| HBPH - Get / Set Phius Multi-Family Non-Residential Room Loads | Get: Rooms. Set: `_equipment_`, two annual totals, Rooms | Get takes the Rooms with no dwelling. Set adds each total divided by the Room count as Process loads on every Room. |
| HBPH - Phius Certification | `building_category_type_`, `building_use_type_`, and more | A certification object for Bldg Segment. The category is the residential or non-residential switch. Its default is residential. |
| HBPH - Bldg Segment | `num_dwelling_units_`, `num_floor_levels_`, certification objects, Rooms | One shared Building Segment on every Room (`GC/building_segment.py`) |
| HB-REVIVE - Create REVIVE Residential Program | total floor area, dwellings, bedrooms, a base Program | Miscellaneous loads, lighting and People on a Program (`RV/standards/`) |
| HB-REVIVE - Set Resiliency Program | Rooms or a Model, `_total_num_dwelling_units`, extra equipment | Resets Room loads to its Program and clears Process loads (`RV/resiliency/`) |
| HB-REVIVE appliance components | watts, or a library item | Plain Process loads with no PH equipment |

The formulas for residential loads are in `HE/load/phius_residential.py` and `HE/load/ph_equipment.py`. The code names
the rule each one follows.

No component was found that sets people or lighting for one Space.

## Where the facts live

| Fact | Where | How it is saved |
| --- | --- | --- |
| Dwelling units | A dwelling object shared by the Rooms of one Set Dwelling branch, on each Room's People load (`HE/properties/load/people.py`) | Written inside each People load, and grouped again by its identifier on reload |
| Bedrooms and occupants | The same People load: `number_bedrooms`, `number_people` | The same |
| People for EnergyPlus | `People.people_per_area` with its schedule. A Room with no People of its own uses its Program's. | Honeybee's own format |
| Appliances, miscellaneous loads, exterior and garage lighting, multifamily lighting | PH equipment on a Process load. One Process object can be on several Rooms. | Inside each Process |
| Interior lighting | `Lighting.watts_per_area`, with PH equipment on it in some cases | Inside the Lighting load |
| General plug load | `ElectricEquipment.watts_per_area` | Honeybee's own format |
| Hot water tied to people | `ServiceHotWater.flow_per_area` | Honeybee's own format |
| Dwelling units of a Segment | `BldgSegment.num_dwelling_units` | Once in the Model, with an id on each Room |
| Residential or non-residential | The Phius certification on the Segment | With the Segment |
| A PH utilization pattern | On a schedule: window, days and factor, beside its hourly values | Inside the schedule |

## The library Programs

**read** · `honeybee_ph/honeybee_ph_standards/programtypes/PHIUS_programs.py` holds 34 non-residential Programs and 10
multifamily ones. Each non-residential Program names the Honeybee ASHRAE 90.1-2019 program it is built on. The
pattern of each schedule comes from a Phius patterns table. The people per m² and the lighting and equipment W / m²
come from the Honeybee program. 26 of the 34 have People.

**read** · The library builds each EnergyPlus schedule as one constant value for the whole year: the pattern's
average over a 24-hour day (`HE/library/programtypes.py`).

## PHX, from the Honeybee model

- Rooms are grouped by Building Segment and merged into one zone and one variant (`FH/create_project.py`,
  `FH/cleanup.py`).
- **Units, bedrooms, occupants.** `merge_occupancies` counts the dwelling objects, with a minimum of 1, and adds up
  `number_bedrooms` and `number_people` (`FH/cleanup.py`). `set_zone_occupancy` copies them to the zone
  (`FH/create_building.py`). The unit count is read a second time for the PH case (`FH/create_variant.py`).
- **Residential devices.** `merge_process_loads` groups Process loads by equipment, dwelling and Process identity.
  Shared appliances count once for each dwelling or unit; custom loads add up over Rooms. PH equipment becomes zone
  devices (`FH/create_variant.py`, `add_elec_equip_from_hb_room`).
- **Residential, not sent.** ElectricEquipment, and a Process with no PH equipment.
- **The non-residential test.** One check: the Segment's Phius building category is 2
  (`FH/create_process_loads.py`).
- **Non-residential patterns.** One pattern for each schedule. It uses the schedule's PH window and days if it has
  them, otherwise 0–24 on 365 days with the annual mean (`FH/create_schedules.py`). **read**: with PH data, the
  pattern's factor is set to the whole-day average.
- **People for each Space.** Density × Room area, shared by Space area (`FH/create_rooms.py`). In a residential case
  the density is read only if no Room sharing that dwelling object has a people count.
- **Building occupant count, non-residential.** An annual average over the Rooms' People and schedules, used only if
  no people count is set, then rounded to the nearest whole number (`FH/create_building.py`, `PHX/model/building.py`).
  A residential count is cut down to a whole number.
- **Lighting.** For each Space, the host Room's W / m² with a pattern (`FH/create_rooms.py`).
- **Non-residential equipment.** One process-load row for each Room's ElectricEquipment and one for each electric
  Process (`FH/create_process_loads.py`).
- Nothing in PHX was found to read ServiceHotWater, or the Segment's unit count.

## What the writers emit

| Fact | WUFI-Passive XML | METr JSON | Mark |
| --- | --- | --- | --- |
| Units | `NumberUnits` | `nUnits` | traced |
| Bedrooms | `NumberBedrooms` | `nBedR` | traced |
| Occupants | `OccupantQuantityUserDef` | `nOcc` | written, for the office |
| Category and occupancy type | `BuildingCategory`, `OccupancyTypeResidential` | `bCatResnR`, `typeOccR` | written |
| Utilization patterns | `UtilizationPatternsPH` | `lUtilNResPH` | written |
| People rows | `LoadsPersonsPH` | `lPersZ` | written |
| Lighting rows | `LoadsLightingsPH`, with `LightingFullLoadHours` | `lLight`, with `lFLoadH` | written |
| Process loads | `ProcessLoadsPH` | `lProces` | written |
| Devices | `HomeDevice` | `lHomeDev` | traced; empty for the office (written) |

**written** · Constants in both writers, not model data: illuminance 300, lighting part-use factor 1, one activity
code, lighting control, motion detector off. A process-load row carries its energy; its power and hours fields are 0.

**traced** · PHPP: the exporter writes the number of dwelling units on Verification, and on Electricity one row for
each residential appliance and annual rows for lighting, miscellaneous and user-defined loads. No write of occupants
or bedrooms was found. The non-residential Use, Electricity and IHG writers are empty.

## The three measured buildings

**measured** · `bench/measured/*.json`, from `bench/measure_existing.py` on the checkouts stamped in each file. Invented
buildings. `python bench/board.py show <scenario> existing [component]` prints any step.

**House.** Three Rooms, one dwelling, three bedrooms. Row: HB Rooms → Create Spaces → Set Dwelling → Set Res Occupancy
→ Set Residential Program → Bldg Segment.

- Model and PHX model: 1 unit, 3 bedrooms, 4 occupants.
- Rooms' People: 4 at the peak, 2.88 on average.
- The Dwelling and the Segment each hold a unit count. Each of the three Rooms holds a bedroom and an occupant count.

**Apartment building.** Five units in two Rooms, a corridor and a common laundry. Row: HB Rooms → Create Spaces → Set
Dwelling → Set Res Occupancy → Get and Set Phius MF Residential loads → Get and Set Phius MF Non-Residential loads →
Bldg Segment.

- Model and PHX model: 5 units, 7 bedrooms, 12 occupants. 11 devices.
- Rooms' People: 16.65 at the peak, 12 on average.
- The multifamily calculators in the components give 4,859 kWh miscellaneous and 1,790 kWh interior lighting for the
  dwellings, and 4,840 kWh miscellaneous and 1,864 kWh lighting for the common Rooms.
- The apartment Rooms keep the generic office Program that HB Room from Solid gives. What Program a real apartment
  Room carries is not known.

**Office.** Four Rooms with library Programs, one equipment item. Row: Phius Program Finder → HB Rooms → Create Spaces
→ Create PH Equipment → Add Process Equipment → Phius Certification → Bldg Segment.

| | Open office | Meeting room | Corridor | Restroom |
| --- | --- | --- | --- | --- |
| Floor, m² | 200 | 40 | 40 | 20 |
| Design people | 11.30 | 21.53 | 0 | 0 |
| Pattern on the occupancy schedule | 7–18, 250 d, factor 1 | factor 0.5 | factor 0.2 | factor 0.1 |
| Relative absence in the people row (**written**) | 0.542 | 0.771 | 0.908 | 0.954 |
| Lighting W / m² | 6.566 | 10.441 | 5.382 | 6.781 |
| Lighting hours in EnergyPlus | 4,015 | 4,015 | 4,015 | 4,015 |
| Full-load hours in the lighting row (**written**) | 1,260 | 1,260 | 1,260 | 1,260 |
| Equipment from the Program, kWh / yr | 6,858 | 715 | 0 | 238 |
| The equipment item, kWh / yr | 1,000 | 1,000 | 1,000 | 1,000 |

- Building occupant count: 6.93 in the PHX model, 7 in both files. People on average in EnergyPlus: 10.11.
- Lighting: 8,358 kWh in EnergyPlus; 2,624 kWh from the rows in the PHX model.
- Process loads: 7 rows and 11,811 kWh. No devices. The item's typed name is in no row.
- No component warns. PHX logs that the PH equipment is not sent as an appliance.
- The same values were read off the real components on the Grasshopper canvas.
