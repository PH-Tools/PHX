# Rules and calculators

Where the governing rules are, and how far each is prepared for use. The author of this folder opened each file
below on 2027-01-01, but read only some of them through: the "Read" column says how much. The one-line notes are
paraphrases, to help you find the place. Where the column says "title" the note comes from the title and topics
alone. **They are not the rule. Open the section.**

The corpora are private repositories beside this one. Load the skill, then read its instructions.

| Standard | Skill | Corpus | Ruleset to use |
| --- | --- | --- | --- |
| Phius | `phius-rules` | `bldgtyp/phius-rules/` | `phius-2024-r2`, Guidebook v26.1.2, October 2026 |
| PHI | `phi-rules` | `bldgtyp/phi-rules/` | `phi-10c-r1` for criteria, `phpp-10-r1` for the PHPP manual and worksheets |

Section numbers differ between Phius rulesets. Never carry a number from one ruleset to another. Pages are PDF pages.

## Phius · sections

Paths are under `rulesets/phius-2024-r2/guidebook/`.

| Section | Pages | What it covers | Read |
| --- | --- | --- | --- |
| `0.5.3.2` Mixed-use approach | 16–19 | When residential and non-residential parts are modeled and certified separately. Where common spaces that serve residents belong. | part: the lines on separate models and common spaces |
| `1.3.4.1`, `1.3.4.2` | 37–42 | Source energy limits for residential and non-residential. Ventilation sizing and which occupancy figure it uses. | person-based ventilation and design occupancy in §1.3.4.2 |
| `1.4.2.6` Calculations and analyses | 58–65 | Which calculators a submission needs. | design occupancy and estimator entries |
| `1.4.4.4` PH case | 75–83 | Building category, occupancy type and number of units for a residential and a non-residential case. Which calculators feed the case. | category, type, units and DHW utilization days |
| `1.4.4.8` Residential internal loads and occupancy | 97–100 | How the occupant count follows from bedrooms and units, with its exceptions. What counts as a bedroom. The device list. The reference quantity each appliance type is tied to. How lighting and miscellaneous loads are entered for a single-family home and for a multifamily building. Common kitchens and common laundry. | all |
| `1.4.4.10` Non-residential internal loads and occupancy | 106–114 | Utilization patterns and what each field affects. The two occupancy entries, whole-building and per group, and what each drives. Which spaces get an occupancy group. Activity of persons. Office equipment, kitchen equipment, lighting and process loads, each with its own inputs. | most: patterns, occupancy, office and kitchen equipment in full; lighting and process loads by their headings |
| `1.4.4.12` Unfinished space | 121–123 | The fixed pattern and occupancy assumptions for a shell space with an unknown tenant. | first half |
| `1.4.6.1` METr Shared Objects | 157–159 | Where to enter utilization patterns for internal loads. | Internal Loads tab |
| `1.4.6.4`, `1.4.6.9` METr | 162–165 | PH cases in METr. Internal loads in METr follow the WUFI-Passive sections, with two stated differences. | `1.4.6.9` all; `1.4.6.4` title |
| `1.5.2.7` Appliances and electrical load | 190 | What quality assurance checks on site. | title |
| `I-3.10` Equipment tables | 252–256 | Power ratings for non-residential office equipment. | title |
| `I-3.15` Non-rated appliances | 262 | Values for appliances the tenant supplies. | title |
| `N-7` Multi-unit lighting and miscellaneous loads | 275–279 | The normative calculation behind the multifamily calculator: dwelling units, common spaces, large uncommon loads, interior, exterior and garage lighting. | headings |
| `N-8` Non-residential utilization patterns | 279–281 | The table of typical patterns by space type. Its columns are the start and end time, the annual days, the illuminance, the work-plane height, the relative absence and a lighting factor. It has no column for people. | the table's header row only |
| Appendix A | 214–218 | How the performance targets are set, and which occupancy figure enters them. | occupancy terms on p. 214 |

`rulesets/phius-2024-r2/INDEX.md` maps topics to sections. `guidebook/outline.json` lists every section.

## Phius · calculators

Official files are in the corpus under `sources/`, pinned by hash. The official file wins over any port.

| Calculator | Version in the corpus | Where | Prepared how far |
| --- | --- | --- | --- |
| Non-Residential Occupancy Estimator | v25.1.0 | Page: <https://www.phius.org/non-residential-occupancy-estimator-v2510>. File: `sources/non-residential-occupancy-estimator-v2510/`. Teardown and port: `rulesets/phius-2024-r2/calculators/non-res-occupancy/` | **Teardown, Python port and tests.** The port's 8 tests pass (run 2027-01-01). The teardown lists every input, every formula, what goes into WUFI-Passive and METr, and seven traps in the workbook. |
| Multifamily Lighting & Misc Load Calculator | v24.0.2 | Page: <https://www.phius.org/phius-multifamily-lighting-misc-load-calculator>. File: `sources/phius-multifamily-lighting-misc-load-calculator/` | **Occupancy checked in Excel** by floor and by unit type in [the apartment example](RESIDENTIAL.md). No load teardown or port. `N-7` holds its normative method. |
| Non-Residential Lighting Calculator | v26.1.1 | Page: <https://www.phius.org/phius-non-residential-lighting-calculator>. File: `sources/phius-non-residential-lighting-calculator/` | **Official file only.** |
| Non-Res Effective DHW Usage Calculator | v25.0 | Page: <https://www.phius.org/phius-non-res-effective-dhw-usage-calculator>. File: `sources/phius-non-res-effective-dhw-usage-calculator/` | **Official file only.** It takes occupancy as an input. |
| Phius 2024 Performance Criteria Calculator | see the corpus manifest | `sources/phius-2024-performance-criteria-calculator/` | **Official file only.** The occupancy estimator's teardown notes which occupancy figure it uses. |
| Quality assurance workbooks: single-family, multifamily, non-residential | see the corpus manifest | `sources/phius-*-quality-assurance-workbook/` | **Official files only.** |

Of these, the author read the occupancy estimator's teardown through, ran its tests, and saw only the file names of
the others.

To run the occupancy port: in the corpus, from `rulesets/phius-2024-r2/calculators/non-res-occupancy/`, run
`../../../../.venv/bin/python -m pytest`, or import `estimate(patterns, spaces)` from `impl.py`.

A calculator with no teardown has to be opened and read before it is used. A workbook's contents stay out of this
repository: write what you learn into the corpus, under its own rules, or into a private note.

## Phius · what the sections ask the modeler for

A map of the inputs, in the author's words, so that a reader knows what to look for in each section. It rests on
`1.4.4.8` read through, `1.4.4.10` read as the table above says, and the headings of `N-7`.

**Residential (`1.4.4.8`, `N-7`)**

- An occupant count and a bedroom count for the case. The section gives the rule that ties occupants to bedrooms and
  units, and its exceptions.
- A device list. Each appliance type has a reference quantity, which is the case's occupants, its units or a
  user-defined number, depending on the type.
- Lighting and miscellaneous loads. A single-family home uses the software's predefined entries, each with a fixed
  reference quantity. A multifamily building uses the multifamily calculator and enters its results as user-defined
  annual entries: interior lighting, exterior lighting, garage lighting and miscellaneous loads.
- Notes on a common kitchen and on common laundry in a multifamily building.

**Non-residential (`1.4.4.10`, `N-8`)**

- Utilization patterns: hours, annual days, relative absence, a lighting factor and an illuminance.
- Occupancy from the Non-Residential Occupancy Estimator: one whole-building figure, and one figure for each
  occupancy group tied to a pattern. The section says what each of the two drives.
- Which spaces get an occupancy group, with a worked office example.
- An activity for each group.
- Office equipment and kitchen equipment as counted items with their own inputs, and user-defined items by annual
  energy.
- Lighting by space type, from the Non-Residential Lighting Calculator.
- Process loads by quantity and annual energy.

**Both in METr (`1.4.6.9`)**: the same protocols, with the differences that section lists.

## Which occupancy number goes where

**Rule.** Checked the pinned `phius-2024-r2` [Guidebook v26.1.2](https://www.phius.org/phius-certification-guidebook)
against the archived PDF. There is no dedicated occupancy checklist. The following covers
ordinary dwellings and a finished office on the performance path.

- **Residential case** (§1.4.4.8, p. 97). Count bedrooms plus dwelling units across both
  house and apartment models. A studio contributes one resident. Dormitories use beds.
  The [multifamily workbook](RESIDENTIAL.md#five-apartments) is required for the apartment
  case. Resident-serving common areas stay in the residential model (§0.5.3.2, pp. 16–19).
- **METr** (§§1.4.6.1 and 1.4.6.9, pp. 159 and 165). Leave the Shared Objects internal-load
  pattern tab blank for residential. The residential headcount stands on its own. The
  year-round instruction in §1.4.4.4, p. 77 concerns DHW tap use. It supplies no hourly
  People schedule.
- **Finished office** (§1.4.4.10, pp. 106–108). The occupied group's design count, activity,
  utilization pattern and absence determine people gains. The separate building average
  feeds DHW and the model's person-based supply air calculation. The [worked office](OFFICE.md#worked-calculation)
  has 16 staff, one group and a building entry of 8. The same staff using a meeting room add
  no group. The estimator normalizes over utilization days and rounds the building total up.
- **Sizing and targets** (§1.3.4.2, p. 41, §1.4.2.6, p. 58 and Appendix A, p. 214).
  Non-residential ventilation equipment sizing uses design occupancy and applicable code.
  The target calculation uses the building's peak occupancy for non-residential projects
  and the bedroom and unit count for homes.

**Run.** With 250 pattern days and 16 people for 11 hours on five weekdays, the estimator
port gave 8 building occupants at 50 weeks, matching Excel. At 45 weeks the port gave 7.
The group stayed at 16. All eight port tests passed.

**Interpretation.** The residential rules checked above do not prescribe scaling a Honeybee
schedule by its annual mean. [Using the residents at full presence](RESIDENTIAL.md#same-rooms-different-people-loads)
is an EnergyPlus modeling choice. The [office average](OFFICE.md#building-count-recheck-on-the-merged-mock-a-wire)
also differs from an annual average over 8,760 hours.

## PHI · sections, manual and worksheets

| What | Where | What it covers |
| --- | --- | --- |
| Criteria `2.5.4` Occupancy rates | `rulesets/phi-10c-r1/criteria/2.5.4-occupancy-rates.md` | What occupancy a residential and a non-residential PHPP uses. Other conditions for the calculation are in `2.5.*`. |
| Checklist: non-residential use | `rulesets/phi-10c-r1/checklists/non-residential-use.md` | Use type, the profile library, the room list, occupancy, internal gains and lighting for a non-residential PHPP. |
| PHPP 10 manual | `rulesets/phpp-10-r1/manual/`: `P07` Verification, `P34` Electricity, `P35` Use non-res, `P36` Electricity non-res, `P37` Aux electricity, `P38` IHG, `P39` IHG non-res | What each worksheet means and needs. |
| Worksheet teardowns | `rulesets/phpp-10-r1/calculators/`: `phpp-verification`, `phpp-electricity`, `phpp-ihg`, `phpp-use-non-res` | Which cell and column holds what. **No teardown exists for `Electricity non-res` or `IHG non-res`.** |

Of the PHI material the author read two lines of `2.5.4` and the checklist's headings, and saw the file names of the
manual chapters and teardowns.

Precedence on a conflict: the certifier, then the PHPP workbook, then the criteria, then the manual.
`openpyxl` reads cached values from a workbook and never recalculates.

## Not found by the earlier lookups

Two lookups in the Phius corpus on 2027-01-01 reported these as absent. They are **traced**, not rules: check before
relying on an absence.

- The default activity of persons, and the heat per person for each activity.
- A required power density for non-residential plug loads.
- Non-residential exterior lighting, and non-residential elevators.
- An instruction to upload the occupancy estimator workbook with a submission.
