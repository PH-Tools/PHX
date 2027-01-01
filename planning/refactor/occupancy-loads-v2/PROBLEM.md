# What has been observed

Observations of today's behavior, grouped by where each shows up. Nothing is ranked, no cause is settled and no
remedy is named. Whether each one is a fault, and which matter, is for the design work and the maintainer to say. Marks in bold are explained in the
[README](README.md). Component names are today's library names.

## What this work is about

A modeler builds a Honeybee model in Grasshopper, or exports one from PH-Composer. The model has to say, for a house,
an apartment building or a non-residential building:

- how many dwelling units, bedrooms and occupants there are;
- how many people are in each Room, at the design maximum and on average, and when;
- which appliances, lighting, miscellaneous electric loads and process loads exist, and how much energy they use.

PHX then carries those facts to four places that each want them in a different shape: EnergyPlus loads and schedules
on each Room (used directly, and by REVIVE), a METr case, a WUFI-Passive case, and the PHPP worksheets. Phius and PHI
each say how the numbers are to be determined, and Phius publishes calculators for several of them.

The issues report that one building can arrive as different buildings in those places. No output has yet been set
beside a Phius calculator run on the same inputs.

## What is observed

### 1. Where a number is typed, and where it is held

- **measured** · The number of dwelling units is typed in Set Dwelling and again in Bldg Segment. In the house and the
  apartment building on the bench, both objects hold it at the end of the row.
- **traced** · PHX takes the unit count from the objects Set Dwelling makes, with a minimum of 1. Nothing found reads
  the Bldg Segment value. A run with 7 typed on the Segment and one dwelling gave 1.
- **traced** · Units, bedrooms and occupants are typed again in Add Process Equipment, and units again in REVIVE's
  Set Resiliency Program.
- **measured** · Bedrooms and occupants are typed for each Room in Set Res Occupancy (0, 0, 3 and 0, 0, 4 for the
  house on the bench) and held on each Room's People load.
- **traced** · People are stored twice on one load: as a count (`number_people`) and as a density
  (`people_per_area`).
- **traced** · Set Residential Program writes interior lighting both as W / m² and as a PH device. Both are sent on.

### 2. Component order

- **reported** (honeybee_grasshopper_ph #242, PHX #589) · In a synthetic three-Room dwelling with one dishwasher,
  placing Set Dwelling after the loads raised the scheduled energy from 269 to 807 kWh / yr, while the exported
  quantity stayed 1. Three people averaged 2.16 in one order and 3.00 in the other. Copying a Room raised 269 to
  403.5. Run with stand-ins for Rhino; no simulation.
- **measured** · In the house, Set Res Occupancy writes the People density and Set Residential Program writes it
  again with a different rule.
- **traced** · Set Residential Program replaces the density from Set Res Occupancy and does not use the schedule's
  mean. Its header asks for the dwelling and occupancy components first; without them it falls back with a warning.

### 3. People: the numbers in each row

- **measured** · House: 4 occupants in the model and in the PHX model. The Rooms' People are 4 at the peak and 2.88
  on average. The peak equals the occupants.
- **measured** · Apartment building: 12 occupants in the model and in the PHX model. The two apartment Rooms' People are
  16.65 at the peak and 12 on average. The average equals the occupants. The common Rooms' People are apart from
  that.
- **reported** (honeybee_REVIVE_grasshopper #5) · Set Resiliency Program derives its outage people from density ×
  area and uses that for ventilation, so annual, design and outage head counts can differ. Zero people raised a
  ZeroDivisionError and a Room with no People or Program raised an AttributeError, in synthetic tests.
- **traced** · PHX truncates a zone's occupants to a whole number: 2.9 became 2 in a run.

### 4. When a Room's People load is replaced, copied or saved

- **reported** (honeybee_ph #305) · The dwelling link, the bedrooms and the occupants are stored on the People load.
  Replacing that load loses the Room's dwelling link. Clearing the override on the largest Room can drop bedrooms and
  occupants from both exports while the schedules look unchanged. If two Rooms give unit counts of 1 and 2 for one
  dwelling, reversing the Room order changes the exported count from 1 to 2. Synthetic files only.
- **reported** (honeybee-ph-schema #2) · Honeybee-PH 2.0.3 and 2.0.24 silently drop PH fields they do not recognize
  after an edit and save. The schema accepts unknown fields and unresolved links.
- **reported** (honeybee_grasshopper_ph #74) · Tagging Rooms as one dwelling once merged them into one EnergyPlus
  thermal zone; a real REVIVE model lost five of six ideal-loads systems. A code change shipped. The model has not
  been run again.

### 5. Appliances, lighting and plug loads: what each component adds

- **traced** · "Phius default" equipment is a different set in different components: eight devices from Create PH
  Equipment with Add Process Equipment, eight Process loads from Set Residential Program with a different membership,
  five appliances from the multifamily component.
- **traced** · The floor area used differs: weighted net Space area, weighted Space area, or Room floor area,
  depending on the component.
- **measured** · Add Process Equipment puts the whole item on every Room it is given. In the office, one item of
  1,000 kWh wired to four Rooms is 4,000 kWh in EnergyPlus and in the files, on an always-on schedule, and the name
  typed for it is in no row. The maintainer says once for each Room is what he intends for a non-residential model
  (see [CONSTRAINTS.md](CONSTRAINTS.md)).
- **traced** · The multifamily components divide each annual total by the number of Rooms and add Process loads,
  leaving the Room's own Lighting and ElectricEquipment in place.
- **reported** (honeybee_grasshopper_ph #242) · A refrigerator entered as 438 with no period became 18,250 W. Plug
  and lighting loads can double over the Program's own: 1,314 to 2,628 kWh / yr.
- **reported** (honeybee_grasshopper_ph #240) · A quantity of 0 on a custom load means different things by output:
  for 100 kWh / yr in a three-unit Room, EnergyPlus schedules 0, PHPP receives 300 kWh / yr, and WUFI-Passive and METr
  receive a quantity of 3.
- **reported** (PHX #588, #555) · Quantities stored as text in older files raise a TypeError in several places.
- **traced** · REVIVE's miscellaneous-load formula multiplies a different part of the per-unit expression by the
  unit count than Honeybee-PH's does. REVIVE also assigns an annual energy per m² to a field that holds W / m²; the
  code carries a comment questioning it.
- **reported** (ph-composer-skp #785) · PH-Composer once applied single-family device rules to multifamily
  buildings. The feature has since been built; its checks against the workbook and METr are outstanding.

### 6. What reaches METr and WUFI-Passive

- **reported** (PHX #549) · PHX writes one appliance per dwelling as the quantity, while the Phius defaults also tie
  each appliance to the case's occupants or units. Whether the programs multiply both has not been measured.
- **reported** (honeybee_grasshopper_ph #76) · Six multifamily lighting and miscellaneous-load components once wrote
  a different reference quantity. A change shipped; no export from a canvas has confirmed it.
- **reported** (PHX #165) · The METr writer once turned real zeros into "NaN". Changed in code; not checked in METr.
- **reported** (PHX #105) · Importing a WUFI-Passive file can change occupants and lighting rows.
- **measured**, **written** · Non-residential office, from library Programs. For the open office the Program's pattern
  says full presence in a 7–18 window on 250 days. The files carry a relative absence of 0.542 for its people row and
  1,260 full-load hours on every lighting row. EnergyPlus gets 4,015 hours for the same lighting.
- **read** · In the code: PHX sets the pattern's factor to the schedule's whole-day average and also keeps the window
  (`PHX/from_HBJSON/create_schedules.py`, the two `_create_*_schedule_from_ph_style` functions). The library builds
  the EnergyPlus schedule as that one average for all 8,760 hours
  (`honeybee_ph/honeybee_energy_ph/library/programtypes.py`).
- **reported** (PHX #596) · A synthetic classroom at full presence for 1,760 hours exported 66.67% absence. For 20
  people at 8 hours on 220 days PHX wrote a building count of 4, which the issue sets beside 7 from the Phius
  estimator. Two Rooms with different heat per person exported
  the same activity code.
- **measured**, **written** · The office's building occupant count is 6.93 in the PHX model and 7 in both files. Its
  four people rows total 32.83, of which 21.53 are the meeting room's. The activity code is the same constant on
  every row.
- **read**, **rule** · A library Program joins two sources. Its pattern comes from the Phius patterns table. Its
  people per m² and its lighting and equipment W / m² come from a Honeybee ASHRAE 90.1-2019 program. The Phius table
  has no column for people (`N-8`). Section `1.4.4.10` says how non-residential occupancy is to be determined, and
  names the calculator for it.
- **traced**, **measured** · In a non-residential case PHX sends the Programs' equipment and every electric Process
  as process-load rows, and no devices. PH equipment on such a Room is not sent as an appliance; PHX logs one line.
- **traced** · In a residential case PHX sends no ElectricEquipment and no Process without PH equipment.
- **traced** · The non-residential switch is one field: the Phius building category on the Building Segment. Its
  default is residential.

### 7. What reaches PHPP

- **reported** (PHX #542) · With the Phius default appliances the export writes 0 energy demand for the dishwasher,
  washer, dryer, fridge-freezer and cooktop, with no warning.
- **reported** (PHX #580) · Exporting again to an existing workbook leaves rows for appliances no longer in the model.
- **reported** (PHX #591) · A private replay test fails on `main`: one Electricity cell is 100 against a stored 200.
- **reported** (PHX #40), **traced** · The non-residential Use, Electricity and IHG worksheets are not written. The
  three writer methods are empty.
- **traced** · The exporter writes the number of dwelling units. No write of occupants or bedrooms was found.

### 8. Not yet confirmed anywhere

- **reported** (PHX #112) · Exported dwelling counts have not been confirmed in Rhino with the released components.
- No finding in this file comes from a run of WUFI-Passive, METr, PHPP or EnergyPlus.
- No finding compares an output with a Phius calculator run on the same inputs. The Non-Residential Occupancy
  Estimator has a tested port; see [RULES.md](RULES.md).

## What this file cannot tell you

- **Which of these are faults.** Several may be intended. The maintainer has said so for one: see item 5.
- **What the right numbers are.** No expected value for the three buildings has been worked out from the rules and
  calculators.
- **The goals and the scope.** Both are the maintainer's to set. [STATUS.md](STATUS.md) has his draft goals.
