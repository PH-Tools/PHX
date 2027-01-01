---
DATE: 2027-01-01
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Batch ledger

**Scoped · 2027-01-01** · [PHX #589](https://github.com/PH-Tools/PHX/issues/589) · Q1 accepted under [D2d](DECISIONS.md#d2d--residential-people-by-floor-area). Q2 accepted under [D7i](DECISIONS.md#d7i--explicit-room-overrides-in-residential-set). Q3 accepted under [D8](DECISIONS.md#d8--residential-revive-outage-population). First product review complete. The [second review](REVIEW.md#second-review--2027-01-01) opened R1–R17. R1–R4, R7 and the first part of R16 are accepted as [D9a–D9f](DECISIONS.md#d9a--saved-canvases-adopt-the-new-rules). R9 and R12 gate phase 02. Planning only. No implementation assigned. On authorization, begin [phase 00](PLAN.md) by refreshing issues, pins and baselines.

## Issue map

Each issue retains its own acceptance criteria and current state. The phase column identifies when to check it. Existing partial fixes remain valid. Do not reopen released work just to obtain native evidence.

| Owner and issue | Phase | Required evidence |
| --- | --- | --- |
| [PHX #591](https://github.com/PH-Tools/PHX/issues/591) | 00, 05 | A2 · trace replay before changing expected values |
| [honeybee_ph #305](https://github.com/PH-Tools/honeybee_ph/issues/305) | 02–03 | A1–A8, A8c, A9c–A9d, A11 and A12 · membership, explicit helpers and compatibility |
| [honeybee-ph-schema #2](https://github.com/PH-Tools/honeybee-ph-schema/issues/2) | 02–03 | A11, D5c–D5d · schema and runtime coverage |
| [honeybee_grasshopper_ph #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) | 00, 04 | A1, A2, A2b–A2f, A5, A5b–A5d, A7b, A7f, A8c, A9b–A9f, A12 · order, ratings, Room participation, activity and integrated energy |
| [honeybee_grasshopper_ph #240](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/240) | 00, 04 | A4 · intentional off vs legacy zero |
| [PHX #588](https://github.com/PH-Tools/PHX/issues/588) | 03 | A4 · direct, merged and Lighting quantities |
| [PHX #105](https://github.com/PH-Tools/PHX/issues/105) | 03 | Import and A7f · preserve counts, activity and row presence before writer changes |
| [ph-composer-skp #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108) | 02, 04 | A1–A9 including A5d, A9b–A9d, A9f, A11 and A12 · Programs export and bundled stack |
| [ph-composer-skp #785](https://github.com/ph-composer/ph-composer-skp/issues/785) | 01, 04, 06 | A9 · existing MF01–MF06 native checks |
| [honeybee_REVIVE #19](https://github.com/PH-Tools/honeybee_REVIVE/issues/19) | 03–04 | A10, A10b · Process metadata, annual copy and ADORB |
| [honeybee_REVIVE_grasshopper #5](https://github.com/PH-Tools/honeybee_REVIVE_grasshopper/issues/5) | 04, 06 | A2f, A9b, A9d, A10, A10b · annual baseline, outage population, replacement and ventilation |
| [PHX #596](https://github.com/PH-Tools/PHX/issues/596) | 01, 05 | A6, A7, A7b–A7f · Case selection, Room participation, schedules, building count, design groups and activity |
| [PHX #549](https://github.com/PH-Tools/PHX/issues/549) | 01, 05 | A2–A4, A8 · target reference multipliers and shared service within one Segment |
| [PHX #165](https://github.com/PH-Tools/PHX/issues/165) | 01, 05 | A4 · native explicit-zero validation |
| [PHX #542](https://github.com/PH-Tools/PHX/issues/542) | 05 | A2, A2b, A9 · rating basis and PHPP warnings |
| [PHX #580](https://github.com/PH-Tools/PHX/issues/580) | 05 | A4, A9 · PHPP repeat and removal |
| [PHX #112](https://github.com/PH-Tools/PHX/issues/112) | 06 | A1, A3 · released dwelling totals |
| [honeybee_grasshopper_ph #74](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/74) | 06 | A10 · installed Thermal Zones and ideal loads |
| [honeybee_grasshopper_ph #76](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/76) | 01, 06 | A9 · installed custom loads and legacy references |

**New cases by owner.** GH #242 takes A1b, A2g–A2i, A5e, A5f, A9g–A9i, A13 and A14. Honeybee-PH #305 takes A1b, A2g, A8d and A11b, and the schema issue takes A11b. PHX #589 takes A8d under A12. GH REVIVE #5 takes A10c and its part of A2h and A13. Composer #1108 takes A9g. Move each to its stage issue when phase 00 splits them.

**Not yet mapped.** The second review found work with no issue: a PH-Navigator reader update before any format change, the nonresidential Room settings in D6b, D6c and D6f, Bldg Segment, Create PH Equipment and Set Phius MF Non-Residential Room Loads. GH #242, Honeybee-PH #305 and Composer #1108 are too large to assign as they stand. Phase 00 splits and adds issues. HBPH+ reads none of the dwelling or occupancy fields (source search, 2027-01-01).

**Scope checks.** [PHX #240](https://github.com/PH-Tools/PHX/issues/240) is fixture replacement downstream of #105, distinct from the GH zero issue. [PHX #40](https://github.com/PH-Tools/PHX/issues/40) remains parked. [GH #162](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/162) is separate profiling. [PHX #555](https://github.com/PH-Tools/PHX/issues/555) concerns Space multiplicity. [Composer #968](https://github.com/ph-composer/ph-composer-skp/issues/968) owns generation and licensing of Program data. Revisit only on a demonstrated dependency.

## Phase ledger

| Phase | State | Owner | Next evidence or blocker |
| --- | --- | --- | --- |
| 00 | Scoped | Unassigned | Authorization, current pins and reproductions |
| 01 | Requested | Unassigned | D1, D2a–D2d, D3a, D4a–D4c and D9a–D9f accepted. D3b deferred. R5, R6 and R8–R17 open. The rest of the Grasshopper interface and the in-scope target probes remain open. |
| 02 | Blocked | Unassigned | D5a–D5d accepted. Waits for R9 and R12. A11 prototype, generated-load mark, API and release evidence pending. |
| 03 | Requested | Unassigned | Approved contract, reader builds including PH-Navigator, and import checks |
| 04 | Requested | Unassigned | D7a–D7i, D8 and D9a–D9f accepted. Reader availability, host and simulation checks. A13 result-change list for the release notes |
| 05 | Requested | Unassigned | D6a–D6f accepted. Native evidence by target and imported-row regressions pending. |
| 06 | Requested | Unassigned | Installed matrix, release artifacts and closeout |

## Handoffs and verification

Reading this log: each 2026-12-31 entry names the decision just approved and then reports the baseline probe for the next case. The evidence for a decision therefore sits in the entry below its approval. Search by case ID.

2027-01-01 · R7 accepted as D9f. Add Process Equipment gains a read-only `served_rooms_` input for shared equipment whose energy follows occupants, with help text that makes the two Rooms inputs clear. The maintainer's rule on component updates is recorded in D9a. A2i added, 46 cases and 35 approved decisions in total. Next session, with the maintainer: (1) R9 and R12, which gate phase 02. (2) R5, R14 and R17, where the D9a rule applies. (3) R6, R8, R10, R11, R13, R15 and the rest of R16. (4) Confirm or correct the bullets under "Consequences · not yet confirmed" in D9a–D9f. (5) Update the bodies of #589, GH #242, Honeybee-PH #305, Composer #1108 and GH REVIVE #5. Then phase 00 on authorization.

2027-01-01 · R7 under discussion, not decided. Source check: only the clothes dryer and the cooktop size their EnergyPlus load from occupants. Washers, dishwashers, refrigeration and the custom annual types need no served households, so a shared refrigerator already works under D9c. The maintainer leans to a `served_rooms_` input on Add Process Equipment. Proposed shape: it only reads the Dwellings, ignores any Room without one, accepts a tree without flattening, and is required only for shared equipment whose use follows occupants. A single-family dryer needs it only when its Room is outside the Dwelling. Still to confirm with the maintainer: that shape, Fixed Total as the only count basis for shared equipment, and served and recipient Rooms in one Segment. The maintainer also stated a general rule: requiring modelers to update their Grasshopper components is acceptable, though not preferred. Record it beside D9a with the R7 answer, and use it for R5, R14 and R17.

2027-01-01 · First part of R16 accepted as D9e. A saved Set Res Occupancy stops and points to Set Dwelling. Every saved canvas that uses it needs an edit before it solves again. No component writes per-Room household counts any more, and older files that carry them are still read. D9a–D9d were also rewritten to separate the option the maintainer chose from the reviewer's inferences, which are marked as not yet confirmed. A2c, A5, A13 and A14 updated. Next: R7, R9 and R12, then phase 00 on authorization.

2027-01-01 · R1–R4 accepted as D9a–D9d. No legacy mode: a saved canvas runs the new rules after an update and the release notes list the result changes. Household facts and People generation move to Set Dwelling. Equipment assignments are entered on Add Process Equipment and travel on the generated loads. One report-only check covers the whole model, and components enforce their order with no automatic regeneration. Eleven earlier entries carry an amendment line. A1b, A2, A2b, A2d, A5, A5d, A8c, A13 and A14 have new expectations. R16 and R17 added. The bodies of #589, GH #242, Honeybee-PH #305, Composer #1108 and GH REVIVE #5 still describe preserved legacy behavior, 269 kWh in both component orders and 32 cases. Update them after the maintainer reads this packet.

2027-01-01 · Second review. Read the packet, the 19 mapped issues and six related ones, the private field audits, and the component source at GH PH 16754f8, Honeybee-PH f7b38a5, PHX 9fe233e and GH REVIVE bde3e8f, plus the honeybee-core extension loader and the PH-Navigator backend pins. No probe rerun, no code changed, no issue edited. Logged F1–F23 and R1–R15 in [REVIEW](REVIEW.md#second-review--2027-01-01). Added gates and the component inventory to [PLAN](PLAN.md#gates-from-the-second-review). Added 13 cases to [ACCEPTANCE](ACCEPTANCE.md), 45 in total. The #589 issue body still says 32 cases and a complete review. Next: the maintainer answers R1–R4.

2027-01-01 · Q3 accepted as D8. A10b now checks source selection, both outages, nonblocking warnings, zero and copy safety. All three product questions resolved. No agent or phase started. Next step after authorization is phase 00.

2027-01-01 · Q2 accepted as D7i. A9e distinguishes explicit Room overrides, inherited allowances, the previous SET and intentional ADD supplements. Q3 addressed separately under D8.

2027-01-01 · Q1 accepted as D2d. A5d now checks automatic floor-area distribution through Room subdivision. Exclusions and explicit residential People shares deferred. Q2 addressed separately under D7i.

2026-12-31 · Planning checks on PHX 2415db4 plus this packet. 576 focused tests passed covering repo rules, equipment, Zone, HBJSON creation and cleanup, Space exports, METr schema and WUFI import. Checked packet links, issue count and public files. These checks establish a baseline only. They include no new implementation or native acceptance.

2026-12-31 · Planning review. Surveyed 30 open PHX and 27 open GH PH issues. Confirmed the umbrella and all 19 items above are open across seven repositories. Composer #785 reports implementation in #838, #840 and #842. Keep MF01–MF06 as verification work. No duplicate feature, issue closure or implementation assignment. D7h accepted. D3b deferred. Q1–Q3 proposed.

2026-12-31 · A9f and A10b baselines at GH PH 16754f8, Honeybee-PH f7b38a5, PHX 2415db4, GH REVIVE bde3e8f and REVIVE 075f347. One 40 m² Room. The MF worker emitted exterior and garage Processes of 10 and 5 W for 87.6 and 43.8 kWh/year. Both had PH in_conditioned_space false and IDF lost fraction zero after HBJSON reload. Check zone gains and meters in the solver. In a separate outage check three design people yielded three with zero per-person ventilation without heat recovery. Zero people raised ZeroDivisionError at set_resiliency_program.py line 203. Removing People and the Program raised AttributeError at line 176. CPython with a GH host double, annual IDF inspection and outage worker only. No installed host or solver result.

2026-12-31 · D7g approved. A9d at GH PH 16754f8, Honeybee-PH f7b38a5, PHX 9fc0702, GH REVIVE bde3e8f and REVIVE 075f347. A single active PH-tagged Process scheduled 876 kWh/year and both PH writers listed 876. Native ElectricEquipment alone scheduled 876 but yielded no residential home-device row. Both active scheduled 1,752. Native plus a zero-watt tagged Process scheduled 876 and both writers listed 876. All four REVIVE copies had zero Processes and 33 W design equipment on the refrigerator schedule. The annual inputs retained their original watts and Process counts. Synthetic CPython workers with host double, HBJSON reload and IDF checks only. No solver, ADORB or installed host run.

2026-12-31 · D7f approved. A12 assigns data retention to Honeybee-PH, assignment checks to supported authoring tools and independent model validation to PHX under #589. Arbitrary script edits to Honeybee objects are out of scope. D7g keeps the inherited-load policy open. No implementation authorized.

2026-12-31 · A9c at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX 14f84b3. Plain residential Lighting and ElectricEquipment produced IDF records but no PH home-device rows. Attaching custom PH lighting to Lighting alone produced one 438 kWh/year row in each PH writer. Changing the native schedule to 12 h/day gave 219 scheduled kWh with the PH value still 438. Restoring equivalent inherited lighting kept 438 scheduled kWh and removed the row. Twelve synthetic cases across two Room orders with HBJSON reload, full IDF and both writers. No native solver run. This establishes independent fields. Which differences are intentional remains a design choice.

2026-12-31 · D7e approved. A9b at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX 44c75fd. The MF worker added complete plug and interior lighting budgets alongside identical inherited allowances. IDF inputs integrated to 2,628 kWh/year across those two uses against 1,314 intended, excluding the separate refrigerator. Explicit Room zeros suppressed inheritance and clearing them restored it. Applying the component again to its own output added another set. The second Room sharing the Program stayed unchanged. Fourteen CPython cases with a GH host double, HBJSON reload and full IDF. Both PH writers listed the two budgets and refrigerator once in all ten single-application cases. No native solver run. The synthetic overlap was deliberate. A real Program’s coverage requires confirmation.

2026-12-31 · D7d approved. A2f at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX 40bceec. The MF worker generated two 50 W Processes for a single 876 kWh/year custom assignment. Varying only B’s schedule to 12 h/day in synthetic HBJSON yielded 657 kWh/year combined. Setting B to 100 W recovered 876. At 6 h/day B needed 200 W. A zero schedule with B at 50 W gave zero there. The Honeybee-PH annual wattage helper raised ZeroDivisionError on that schedule. Both PH writers kept one item rated 876 throughout. Ten cases including reversed Rooms, HBJSON reload and full IDF. CPython with host double, in-memory variations only. No solver run. GH REVIVE bde3e8f also needs a separate annual check of kWh/year converted to W/m² before outage replacements.

2026-12-31 · D7c approved. A2e at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX 5bcc682. The MF worker divided a constant 50 W equally. Splitting the upper floor into two Rooms shifted 8⅓ W from the unchanged lower floor to the upper floor. Area and explicit weights were simulated by editing only Process watts in synthetic in-memory HBJSON before reload. The lower-only control used Add Process Equipment. All 16 combinations of layout, order and assignment preserved 438 scheduled kWh/year in the full IDF and quantity one in both PH writers. CPython with a host double. No native host or solver test. The alternative weights are proposals only.

2026-12-31 · D7b approved. A2d at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX 53d996c. One list passed to Add Process Equipment produced a 50 W refrigerator in each of three Rooms under one Process identifier. The full IDF scheduled 1,314 kWh/year in total while METr and WUFI each listed one appliance. Three separate calls gave the same watts with three Process identifiers and quantity three in both writers. The MF worker split 50 W equally across the three Rooms. Targeting the kitchen alone kept 50 W there in either order. Selecting the first Room moved that load on reorder. With the same Rooms assigned to three separate single-unit Dwellings, both list paths correctly gave three private refrigerators and 1,314 kWh/year. Sixteen CPython worker cases with a host double, HBJSON reload, full Honeybee IDF and both PH writers. Native hosts and solver demand remain untested for A2d.

2026-12-31 · D7a approved. A2c at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX b7de125. In one Room representing three units, quantity two at 438 kWh/year each produced six refrigerators and 300 W via Set Phius MF Residential Room Loads, two and 100 W via Add Process Equipment. Replacing a one-unit Dwelling with three units after MF sizing left 100 W in the reloaded Process IDF but both PH writers emitted six. Reversing the change left 300 W and both emitted two. References 4 and 5 behaved alike in these checks. The MF component assumes a per-unit count. PHX re-evaluates it at export. The scheduled load retains the earlier count. CPython workers with a host double and both writers only. No native host or solver results for A2c.

2026-12-31 · D6f approved. A2b at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX d107b40. Used CPython with the GH host test double. For each refrigeration type, custom 438 with no period yielded 18,250 W over 8,760 hours after HBJSON reload and in IDF. Explicit 438 yearly and 1.2 daily each yielded 50 W. Unknown code 9 gave daily sizing, a yearly METr selector and WUFI code 9. All twelve cases passed through the worker without a warning. These are scheduled inputs and writer fields. Native GH, Composer, target calculations and PHPP remain unverified for this case.

2026-12-31 · D6e approved. At a290208 the A7f synthetic HBJSON reload and Honeybee People IDF export kept distinct 100 and 160 W/person schedules. Both PHX writers emitted activity 3 twice. In a WUFI reference control with matched names and positive areas, the reader parsed activity codes 2 and 3 and the WUFI writer returned 3 and 3 with both design counts and pattern IDs intact. The METr writer also emitted 3 twice. Verify METr labels independently. No simulation or new default approved.

2026-12-31 · D6d approved for the building count. Verified a fresh official v25.1.0 download against the archived source. Excel 16.118.1, synthetic A7e. The shared eight-hour pattern showed the same combined 25 on each of two rows. With unequal hours under one pattern the design result was 30, then 27 or 34 depending on which input was split. Building count stayed 8. Distinct patterns for the two durations gave design counts of 20 and 5. At a09c978 both PHX writers kept separate contributions totaling 25 for the two-schedule controls before and after splitting. Their building count was 5. The spreadsheet sensitivity is not an observed duplication in PHX. No target solver run.

2026-12-31 · D6c approved. A7d at PHX 04a7720, Excel 16.118.1 and official estimator v25.1.0 on synthetic inputs. At 20 design people, 8 h × 220 days and 10 h × 176 days gave estimator building counts of 7 and 9 when pattern days matched each calendar. Holding both patterns at 220 days gave 7 twice. With matching calendars, two groups of ten at 8 h gave 7 together. Changing one group to 10 h × 176 days with its own matching pattern gave 8. Both PHX writers returned 4 throughout using hourly schedules or matching PH periods after HBJSON reload. Source workbook unchanged. No METr or WUFI solver run. These results informed D6d.

2026-12-31 · D6b approved. Use optional Room participation without linking Rooms. A7c on PHX a7e6ccd, Honeybee-PH 2.0.24 and Honeybee Energy 1.128.19. After HBJSON reload the hourly-only classroom exported a 24 h × 365 day pattern preserving 1,760 equivalent hours. With a matching explicit 08:00–16:00 period at full presence on 220 days, METr JSON and WUFI XML retained the hours and days but wrote 66.67% absence. That implies 586.67 equivalent hours. The conversion uses a fraction averaged across 24 hours as presence within the eight-hour period. Both cases wrote 20 design people and a building count of 4. Verify the building count independently under A7. No solver run.

2026-12-31 · D6a approved by Segment for METr. Under A7b at be0d59d, reloaded synthetic HBJSON and inspected METr JSON and WUFI XML. The staff transfer and visitor cases both wrote design counts of 20 and 8 and a rounded Zone count of 7. Unrounded means were 6.667 and 7.333 respectively. Ignoring the meeting room in the transfer case reduced the mean to 6. The rounded count alone misses the difference. No solver run or target grouping rule established.

2026-12-31 · D5d approved. Require safe legacy reads and lossless exchange or clear refusal with upgrade guidance. No release numbers selected. For D6a at 3c8d00c, a synthetic Zone with three residents, a 40 m² gym at 0.25 people/m² and an empty corridor emitted two people rows and two lighting rows using the same pattern IDs. Changing gym density to zero changed only `lPersZ` in the Zone loads and still emitted both people rows. Writer check only. A6 needs independent target tests under #596.

2026-12-31 · D5c layout approved. A11 control in PHX 90771b8 with Honeybee-PH 2.0.24 and Composer's PHX 2.1.3 with Honeybee-PH 2.0.3. Synthetic automatic and explicit counts both exported as three after a rename and save. Unrecognized override information was lost. Each Model version marker independently caused refusal when raised. A Room marker alone was ignored. Changing the Room PH type failed to protect the data under optimized Python. These were reader probes, with no proposed writer or native host tested.

2026-12-31 · D5b approved. A11 baseline with synthetic fields in fresh Python processes. Honeybee-PH 2.0.24, Composer's 2.0.3 pin and local f7b38a5 kept the legacy count and dropped the unknown fields on a name edit and save. A synthetic future version marker stopped Model loading but did not protect a standalone Room. Schema 37178d7 accepted the v2 example even with an unresolved synthetic link. Existing readers only. No proposed writer or packaged host tested. This baseline informed D5c and D5d.

2026-12-31 · D5a approved. A8c at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX a7e96a5. Adding a copy of either member Room after sizing raised annual dishwasher energy from 269 to 403.5 kWh in Honeybee schedules. Both writers retained one dishwasher. Copying the Room carrying the household totals doubled residents from three to six. Replacing a Room with its duplicate preserved totals. Tested both orders with CPython host stubs and HBJSON reload. No native solve or simulation. D5b remains open.

2026-12-31 · D4c approved. A1 baseline with Honeybee-PH 2.0.24 and local f7b38a5 in fresh processes. An equivalent replacement People load lost Dwelling membership after save and reload in both a standalone Room and a two-Room Model. The Building Segment link survived. A display-name edit alone retained existing links but both readers discarded synthetic unknown PH fields on save. No candidate writer or migration tested. Decide D5a before file format or version changes.

2026-12-31 · D4b approved. A5c reproduced on PHX 954a316 with Honeybee-PH 2.0.24 and local f7b38a5. Two Rooms declared one and two units under the same Dwelling ID. Reversing only the HBJSON Room order changed both METr nUnits and WUFI NumberUnits from one to two. Equal copies stayed at one. Distinct IDs totaled three. In a separate GH PH 16754f8 MF worker probe with host stubs, reversing the conflicting input Rooms changed scheduled electricity from 100 to 200 kWh/year. Both writers kept equipment quantity two in both orders. No solver run. The future storage format and conflict response remain open.

2026-12-31 · D4a approved. A5b probe at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX ee6607c used host stubs, HBJSON reload and both writers. With a two-person Honeybee load, Set Residential Program resolved both an omitted and an explicitly zero PH count to two with a warning. Both written residential Zone counts remained zero. A positive override of three survived. A studio with one resident and three equal Rooms with household contributions of 0, 3, 0 retained the correct totals in both Room orders. No native solve or simulation. D4b remains open.

2026-12-31 · A4 reproduced at GH PH 16754f8 using the MF worker with host stubs and HBJSON reload. Three units, one 100 kWh/year custom electric load per unit. With numeric or text zero, the schedule integrated to 0 kWh/year while the attached equipment recalculated to 300 kWh/year. Omission gave 300 and quantity two gave 600 on both paths. No native host or solver run. See GH #240.

2026-12-31 · D3b deferred. A8b is a historical probe outside this batch. Retain independent Cases, shared equipment within a Segment and subset checks. D4a concerns installed quantities only. Occupant declarations and conflicting records are separate decisions.

2026-12-31 · D3a approved. D3b probe at PHX 8afa306 used a synthetic five-washer Process, two Segments, three certification scopes and both Room orders. After HBJSON reload, METr and WUFI wrote reference 1 and quantity 5 in every included Case carrying the Process, with no row elsewhere. All 12 writer comparisons agreed. No solver run. Verify energy, DHW and gains separately under #549 before choosing a target mapping.

2026-12-31 · D2c approved. A5 schedule edit and legacy rerun reproduced in CPython with GH PH 16754f8 using the repository's host stubs and a synthetic Room JSON round trip. The design count held on edit and doubled on legacy rerun at half presence. No native canvas solve or simulation. Review single-Segment ownership before cross-Segment allocations. Implementation remains on hold.

2026-12-31 · D2b keeps nonresidential People and schedules in Honeybee Energy. PHX derives each target's inputs. A7 adds an equal person-hours test with different calendars. The target calculations in #596 remain open. Next review schedule edits separately from rerunning a legacy sizing component under D2c.

2026-12-31 · D2a sets the new residential generation default. For A7 a synthetic classroom matched design counts across PHX and an independent estimator but differed on whole-building counts. Confirmed at HBJSON reload, both export writers and native spreadsheet calculation. Check the operating calendar and rounding separately in #596. No new solver run or behavior change.

2026-12-31 · The maintainer approved the planning and coordination approach and aggregate counts under D1. A3 now specifies both aggregate-only and known-mix round trips. These are planned tests. Finish architecture review before implementation.

2026-12-31 · Planning. Reconciled the open issues above. Starting references include PHX `76b0418`, Honeybee-PH `2985be2`, GH PH `16754f8`, schema `37178d7`, REVIVE `075f347`, GH REVIVE `bde3e8f` and Composer `c21205a2`. These identify source snapshots, not a tested release combination. Existing observations motivate a synthetic reproduction. No new writer, migration or package version approved.

Append one dated record per handoff with the phase, assignee, issue, repository, base and head, PR, artifact version, test IDs, actual versus expected results, skips, blockers and next owner. Record private evidence by scope and status only. Confirm closure against each local issue. Link merged changes and released artifacts separately.

## Found outside this stage

None assigned. Log new findings here with a reproducer and impact before broadening scope.
