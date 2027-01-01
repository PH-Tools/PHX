# The GitHub issues

Twenty-five open issues are filed under or beside this work. Some report a failure, some are checks left over from
earlier changes, and a few are side matters: the table says which. A listing here does not put an issue in scope. All
were written by the maintainer's account. On 2026-12-31 and
2027-01-01 an earlier design attempt wrote parts of itself into many of their bodies and comments.

**The issue bodies were put back to their problem text on 2027-01-01**, at the maintainer's request, for 20 of the
25. What the earlier attempt had written is kept in one comment on each, headed "Version 1 design · set aside
2027-01-01". **Do not read a comment with that heading.** The bodies are safe to read.

- A body restored from its own history is the maintainer's last text from before the earlier attempt. Several still
  hold solution options or "Decided" notes that he wrote earlier. Those are older and his; they do not bind a new
  design.
- Seven issues never had a plain body. Theirs is now the text in the last column below.
- Some titles were written or renamed by the earlier attempt and were left as they are. Read a title as a label only.
- The "Was the earlier attempt" column says how much of the old body it was, before the clean-up.

The text in the last column was written on 2027-01-01 by a subagent from `gh`, so each line is **reported** at second
hand. "Older" means the issue was filed before 2026-12-31.

## PH-Tools/PHX

| Issue | Older | Was the earlier attempt | The problem |
| --- | --- | --- | --- |
| [#589](https://github.com/PH-Tools/PHX/issues/589) Residential occupancy and appliance loads, end to end | no | most | Scheduled energy and exported appliance counts can disagree for one house. In a synthetic three-Room dwelling with one dishwasher, moving Set Dwelling after the loads raised the schedule from 269 to 807 kWh / yr while the exported quantity stayed 1. Two components read the same three people differently, one as a peak and one as an annual average. |
| [#591](https://github.com/PH-Tools/PHX/issues/591) Private PHPP replay test fails on main | no | none | A PHPP replay test fails on `main` where the private fixture exists: one Electricity cell is 100 against a stored 200. CI skips the test. The cause has not been traced. |
| [#588](https://github.com/PH-Tools/PHX/issues/588) Text appliance counts | no | some | Older files can store appliance quantities as text. For a 100 kWh / yr item on HB Lighting, a number 2 gives 200 kWh / yr in PHPP, while "2" and "2.0" raise a TypeError. Custom lighting and miscellaneous loads also fail in the WUFI-Passive and METr writers. |
| [#105](https://github.com/PH-Tools/PHX/issues/105) WUFI import: occupants and lighting rows | yes | some | Importing a WUFI-Passive file can change occupants and lighting. A count of 4 is lost at zero floor area. Lighting rows that match no room are dropped, and rows absent from the file gain empty ones. Exporting again changed one activity. |
| [#596](https://github.com/PH-Tools/PHX/issues/596) Head count and per-Space people rows | no | most | PHX writes both a zone head count and per-Space people rows; the effect on residential results is untested. A synthetic classroom at full presence for 1,760 h exports 66.67% absence. For 20 people at 8 h on 220 days PHX writes a building count of 4. Rooms at 100 and 160 W per person export the same activity code. |
| [#549](https://github.com/PH-Tools/PHX/issues/549) Appliance multipliers in WUFI-Passive and METr | yes | some | PHX writes one appliance per dwelling as the quantity, while the Phius defaults also refer to the case's occupants or units. If the program multiplies both, multifamily appliance energy is far too high. Unmeasured in either program. |
| [#165](https://github.com/PH-Tools/PHX/issues/165) Explicit zeros in METr | yes | some | The METr writer turned real 0.0 values into "NaN", and METr's data check failed for a gas dryer. The fields have since changed in code. Whether METr accepts the zeros has not been checked. |
| [#542](https://github.com/PH-Tools/PHX/issues/542) PHPP writes zero for the Phius default appliances | yes | some | With the Phius default appliances the PHPP export writes 0 energy demand for five appliance rows, with no warning. The writer reads a field those defaults leave at 0. |
| [#580](https://github.com/PH-Tools/PHX/issues/580) PHPP keeps removed appliances | no | some | Exporting again to an existing PHPP leaves rows for removed appliances, and the stale-clearing option does not clear them. |
| [#112](https://github.com/PH-Tools/PHX/issues/112) Verify dwelling counts end to end | yes | some | No problem statement. A check left from an earlier refactor: exported dwelling counts have not been confirmed in Rhino with the released components. |
| [#240](https://github.com/PH-Tools/PHX/issues/240) Synthetic WUFI reference models | yes | none | Four public test models are real buildings with identifying fields blanked. About test data, not load behavior. |
| [#40](https://github.com/PH-Tools/PHX/issues/40) PHPP non-residential writers | yes | none | PHPP exports leave the non-residential utilization, lighting and internal-gains worksheets empty. The three writer methods are empty. |
| [#555](https://github.com/PH-Tools/PHX/issues/555) Text Space quantity | yes | none | A Space quantity stored as text stops the HBJSON conversion with a TypeError. |

## PH-Tools/honeybee_ph and honeybee-ph-schema

| Issue | Older | Was the earlier attempt | The problem |
| --- | --- | --- | --- |
| [honeybee_ph #305](https://github.com/PH-Tools/honeybee_ph/issues/305) Dwelling membership through People and Program replacement | no | most | Dwelling links, bedrooms and occupants are stored on the People load. Replacing that load loses the Room's dwelling link, and clearing the largest Room's override can drop bedrooms and occupants from both exports while schedules look unchanged. Reversing Room order can change an exported unit count from 1 to 2. |
| [honeybee-ph-schema #2](https://github.com/PH-Tools/honeybee-ph-schema/issues/2) Schema compatibility across versions | no | most | Honeybee-PH 2.0.3 and 2.0.24 silently drop PH fields they do not recognize after an edit and save. They refuse a whole Model with a newer version marker but accept a single Room with one. |

## PH-Tools/honeybee_grasshopper_ph

| Issue | Older | Was the earlier attempt | The problem |
| --- | --- | --- | --- |
| [#242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) People and appliance energy when component order changes | no | about half | Component order changes EnergyPlus loads but not exported counts: one dishwasher schedules 269 or 807 kWh / yr, and three people average 2.16 or 3.00. Copying a Room raises 269 to 403.5. Add Process Equipment on three Rooms repeats the full load in each. A refrigerator entered as 438 with no period becomes 18,250 W. Plug and lighting loads can double over the Program's. Its first revision is a clean reproduction. |
| [#240](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/240) Zero quantities on custom annual loads | no | some | Quantity 0 on a custom load means different things by output: EnergyPlus schedules 0, PHPP receives the full energy times the units, WUFI-Passive and METr receive the unit count as the quantity. |
| [#74](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/74) Separate EnergyPlus zones after the dwelling change | yes | some | Tagging Rooms as one dwelling also merged them into one EnergyPlus thermal zone. A change shipped; the affected model has not been run again. |
| [#76](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/76) Multifamily lighting and miscellaneous-load reference quantity | yes | some | Six multifamily components once exported a different reference quantity. A change shipped; no export from a canvas has confirmed it. |
| [#162](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/162) Speed of schedule averages and Create Spaces | yes | none | Two components were slow on a real 315-Room canvas. Speed only. |

## ph-composer/ph-composer-skp

| Issue | Older | Was the earlier attempt | The problem |
| --- | --- | --- | --- |
| [#1108](https://github.com/ph-composer/ph-composer-skp/issues/1108) Unit, bedroom and occupant counts through Programs export | no | most | No observed failure. A concern from reading code: the unit, bedroom and occupant counts in a PH-Composer export may be lost if a receiving tool replaces People. |
| [#785](https://github.com/ph-composer/ph-composer-skp/issues/785) Phius multifamily lighting and plug loads | yes | a footer | As filed, PH-Composer applied single-family device rules to multifamily buildings, so users retyped calculator results after each change. Since built. Six checks in SketchUp, the workbook and METr remain. |
| [#968](https://github.com/ph-composer/ph-composer-skp/issues/968) Generated Phius Program files | yes | none | No problem statement. A work item of a separate library project. It notes that the Phius values in Honeybee-PH cite older editions. |

## REVIVE

| Issue | Older | Was the earlier attempt | The problem |
| --- | --- | --- | --- |
| [honeybee_REVIVE #19](https://github.com/PH-Tools/honeybee_REVIVE/issues/19) REVIVE Process costs and service life | no | all | No problem statement. |
| [honeybee_REVIVE_grasshopper #5](https://github.com/PH-Tools/honeybee_REVIVE_grasshopper/issues/5) Outage head count, ventilation and equipment | no | most | Set Resiliency Program derives outage people from density × area and uses that for ventilation, so annual, design and outage head counts can disagree. It also clears Process loads. Zero people raised a ZeroDivisionError. |

## Counts

- 13 of the 25 were filed before 2026-12-31. Three more were filed that day before the earlier attempt began.
- 7 carry the earlier attempt in most or all of the body: PHX #589 and #596, honeybee_ph #305, honeybee-ph-schema #2,
  ph-composer-skp #1108, honeybee_REVIVE #19, honeybee_REVIVE_grasshopper #5.
- 12 have a plain first revision in their edit history.
