---
DATE: 2027-01-01
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Decision record

The coordinator appends decisions with date, decision maker, alternatives, evidence, affected interfaces, linked issues and tests. Supersede an entry explicitly. A recommendation is not approval.

## Working direction · 2026-12-31

- Household facts belong to the Dwelling. Shared installations need an owner outside individual households. Honeybee Energy retains Room schedules, densities and loads. Calculate each target independently.
- Use existing Building Segments to separate residential and independent nonresidential Cases. Resident-serving amenities may have no Dwelling. The Segment determines the Case category. D6b governs Room participation within a finished nonresidential Case.
- Preserve independent Thermal Zones. See [Honeybee-PH decision 0002](https://github.com/PH-Tools/honeybee_ph/blob/main/context/decisions/0002-dwelling-identity-not-room-zone.md).

## D1 · Aggregate Dwellings

**Accepted by the maintainer · 2026-12-31.** A single Dwelling record may represent several unlike units in one HB Room. Allow totals alone when the mix is unknown. Preserve supplied unit detail. Do not infer an identical unit type from averages or require a separate record for every apartment. Request detail only when a particular calculation or assignment depends on it.

For [A3](ACCEPTANCE.md), a studio, a one-bedroom and a two-bedroom apartment have the same bedroom total as three one-bedroom apartments. Those totals cannot identify the mix. Two installed dishwashers remain two across all three units. If no individual assignments are supplied, the model cannot say which unit lacks one.

This settles the meaning of the input for [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305), [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108). D3 covers shared service. D5 covers storage and compatibility. Neither is decided by D1.

## D2a · Generated residential People

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before.

**Accepted by the maintainer · 2026-12-31.** Use the Dwelling resident count as design occupancy when generating new residential Honeybee Energy People. The fraction schedule determines presence at each timestep. The design value is reached only at full presence. Dividing by the annual mean instead would inflate the design count for a partially occupied home. See [A5](ACCEPTANCE.md) and [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242).

This is a generation default. Preserve saved definitions and independently authored loads pending explicit migration. Do not infer that every certification field means peak, or apply this decision to nonresidential or outage loads.

## D2b · Nonresidential occupancy

**Accepted by the maintainer · 2026-12-31.** For finished nonresidential Cases, use Honeybee Energy People and its schedule from the Room override or inherited ProgramType. PHX derives the values each target needs. Keep group design people, average presence per utilization day, annual person-hours and the target's whole-building count distinct. Do not maintain a second editable population or schedule.

A classroom can have the same annual person-hours as a space used on more days with fewer people present each day. Annual totals alone cannot determine daily use. When the source is ambiguous, identify the missing utilization assumptions or accept an explicit result where the target supports one. Flag conflicts and avoid counting the same users again in ancillary spaces.

[A7](ACCEPTANCE.md) and [PHX #596](https://github.com/PH-Tools/PHX/issues/596) still need to verify grouping, calendar, absence and rounding for each target. Agreement on design people did not guarantee agreement on the building count in the classroom probe. Verify PHPP independently.

## D2c · Schedule edits and legacy sizing

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before.

**Accepted by the maintainer · 2026-12-31.** Editing only a presence schedule keeps the Honeybee Energy design density and Dwelling facts fixed. Allow scheduled presence and annual person-hours to change. Do not resize to recover the previous annual mean. Nonresidential target calculations may still depend on the revised schedule under D2b.

Preserve existing sizing behavior when a legacy definition runs until the user explicitly migrates it. In [A5](ACCEPTANCE.md), a downstream schedule edit kept three design people through a Room JSON round trip. Rerunning the legacy Set Res Occupancy component with the half-presence schedule and a mean target of three sized it to six. These are different operations. See [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242). D5d sets the compatibility policy. Phase 02 must prove recognition and migration of old definitions. Independent authored loads and REVIVE scenario substitutions remain separate.

## D2d · Residential People by floor area

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) and [D9b](#d9b--household-facts-on-set-dwelling) · 2027-01-01.** Set Dwelling generates these People. The clause below that preserves legacy sizing no longer covers saved Grasshopper definitions.

**Accepted by the maintainer · 2027-01-01 · Q1.** When generating residential Honeybee Energy People under D2a, distribute the Dwelling's design residents automatically across all member Rooms in proportion to Honeybee floor area. Use one design density for the Dwelling. Each Room's presence schedule determines its time-varying gains. Keep the Dwelling total fixed through subdivision. A zero entered as one Room's contribution to the household total does not exclude that Room.

A basement in the Dwelling receives its area share. The simplicity of one household input outweighs the added controls for now. Defer Room exclusions and explicit percentages until a project needs them. Preserve legacy sizing under D2c, independently authored People, nonresidential participation under D6b and appliance distribution under D7d. See [A5d](ACCEPTANCE.md), [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108).

## D3a · Shared appliances within one Building Segment

**Accepted by the maintainer · 2026-12-31.** The Dwelling owns private household installations. The existing Building Segment owns each shared installation serving households within that Segment. Record the installed quantity once. Identify whom the equipment serves and which Rooms receive energy loads and gains separately. Moving a gain destination or editing local People must not change the physical inventory. Preserve independent per-Room installations even when they reuse a product.

This avoids inferring ownership from the first Room or a copy of a Process load. See [A2, A6 and A8](ACCEPTANCE.md), [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305), [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108). D3b covers installations serving several Segments. D5 covers storage.

## D3b · Equipment serving several Building Segments

**Deferred by the maintainer · 2026-12-31.** No project reviewed so far needs one appliance installation to serve several PH Cases. Keep D3a local to one Segment. Do not add cross-Segment service fields, allocation logic or authoring controls in this batch. Matching equipment identifiers alone cannot establish shared service. Segments can represent independent design alternatives.

Keep A6 and A8 in scope for independent Cases and partial exports within a Segment. Revisit cross-Segment service when a real project needs it. The deferred A8b probe placed five washers in A and compared attaching the Process to A alone or both A and B. See [Status](STATUS.md) for the writer results. Before choosing an allocation, verify energy, DHW and gains in the target tools for both Cases together and individually.

## D4a · Explicit equipment quantity zero

**Accepted by the maintainer · 2026-12-31.** For a newly assigned item, an omitted count defaults to one on the declared count basis. Entering zero, including text zero, disables that assignment. Positive integers count the installed items. Reject negative or fractional installed counts. Preserve the product specification and independent assignments that use it. Keep allocation fractions, usage factors and annual budgets distinct from installed counts.

Capture the difference between omitted and off where the author enters the quantity. Off contributes no electricity, fuel, DHW or internal gains in any applicable calculation. Disabling the last item must not restore the default set. Preserve historical behavior for unmarked legacy data. Old zeros can mean an unwired input, so a reader cannot reliably infer intent. D5 decides how to persist intent and migrate safely. Verify each target's handling of disabled items under D6.

The [A4](ACCEPTANCE.md) custom annual example produced zero scheduled electricity and a positive equipment total from the same assignment. [GH #240](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/240) covers authoring and [PHX #588](https://github.com/PH-Tools/PHX/issues/588) covers numeric interpretation. [PHX #165](https://github.com/PH-Tools/PHX/issues/165) concerns other zero-valued inputs.

## D4b · Dwelling resident overrides

**Amended by [D9g](#d9g--one-generated-resident-rule) and [D9h](#d9h--a-resident-override-and-phpp) · 2027-01-01.** The applicable rule is bedrooms plus units. No other rule is generated or stored. PHPP does not receive an override, and PHX warns.

**Accepted by the maintainer · 2026-12-31.** Calculate the resident count from the Dwelling's attributes under the applicable residential rule unless the author supplies a whole-Dwelling override. An explicit zero means zero residents. Preserve units, bedrooms, equipment assignments and Dwelling identity. Do not replace that zero with scheduled Honeybee occupancy. Clearing the override restores the calculation. Report missing rule inputs and warn when a certification target does not support the override.

Keep the meanings of zero distinct. Under a bedrooms-plus-units rule a studio with zero bedrooms and one unit has one resident by default. A legacy Room with a zero contribution adds no residents to the household total. It can still have scheduled presence. Preserve legacy behavior where the source cannot distinguish a default from an explicit zero. Independently authored EnergyPlus loads remain independent under D2a and D2c.

[A5b](ACCEPTANCE.md) showed that the current program fallback can treat an explicit zero as missing after a People edit. See [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305), [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108). D5 covers storage. D6 covers each target's restrictions.

## D4c · Conflicting PH declarations

**Accepted by the maintainer · 2026-12-31.** When two declarations of the same PH fact for the same identity, scope and basis disagree, keep the source readable and editable. Stop the affected calculation or export until resolved. Name the object, sources, conflicting values and corrective action. Apply this before load generation as well as at conversion. Room order, addition and choosing the largest value cannot resolve a contradiction.

Count matching copies once. Aggregate legacy Room contributions before comparing them with a whole-Dwelling total. Read legacy-only records under their original rules. Regenerate known, unedited compatibility copies from the authoritative source. Preserve independent Honeybee Energy inputs. A difference between scheduled presence and a PH resident count is permissible.

In [A5c](ACCEPTANCE.md), the first unit count determined scheduled energy while the largest count determined the per-unit equipment quantity at export. See [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305) and [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242). D5 must establish how to recognize derived copies and later edits safely.

## D5a · Room membership in a Dwelling

**Accepted by the maintainer · 2026-12-31.** A participating Honeybee Room holds an optional link on `Room.properties.ph` to a shared, read-only Dwelling using the existing `PhDwellings` identity. Member Rooms can resolve the household before Model assembly. Rooms outside a Dwelling need no link. Keep one source for household facts and assignments. Honeybee Energy retains People density, schedules and activity. Reserve `Room.zone` for thermal zoning.

[A1](ACCEPTANCE.md) demonstrated that replacing a People load can remove membership even when the energy inputs are equivalent. A Model-only lookup would leave standalone Grasshopper Rooms without their household inputs. Follow the existing Building Segment pattern for runtime access. Preserve the identity and zoning principles in [Honeybee-PH decision 0002](https://github.com/PH-Tools/honeybee_ph/blob/main/context/decisions/0002-dwelling-identity-not-room-zone.md). Its current lookup through People must be addressed in the compatibility work.

This settles runtime ownership for [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305), [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108). D5b covers copies and edits. D5c covers on-disk structure. D5d covers public accessors, migration and versioning. No writer change is approved.

## D5b · Copying Rooms and Dwellings

**Amended by [D9d](#d9d--final-check-and-enforced-component-order) · 2027-01-01.** Generated shares are corrected by rerunning the upstream components, and the final check reports the difference. Nothing regenerates them automatically.

**Accepted by the maintainer · 2026-12-31.** Ordinary Room copies keep their Dwelling membership. Replacing a Room with its duplicate leaves the household unchanged. When a copy joins the household or a Room is subdivided, preserve the household totals and installation identities. Reconcile generated load shares across the intended recipients before use. Preserve independently authored loads and flag incomplete inputs.

Creating another apartment is an explicit action. Give it a new Dwelling identity and independent private installation assignments. Product specifications may be shared. Leave Segment-owned equipment in place. An entire Model copy must be independently editable without affecting the original.

[A8c](ACCEPTANCE.md) showed why deduplicating exported equipment alone is insufficient. Adding a copy after sizing increased scheduled dishwasher energy and could duplicate residents. Exercise this at [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242), [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305) and [Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108). D5c specifies how to store copies. The authoring controls remain open.

## D5c · HBJSON Dwelling records

**Amended by [D9i](#d9i--a-member-room-is-not-saved-alone) · 2027-01-01.** A member Room is not written alone. The sentence below that embeds the Dwelling record in a standalone Room now describes the Room in memory only.

**Accepted by the maintainer · 2026-12-31.** In a complete HBJSON Model, write one record per Dwelling identity in the Model's PH properties. Each participating Room references its Dwelling by stable identifier. A standalone Room embeds its Dwelling record, with the same identifier, so the Room can be used before Model assembly. Rooms outside a Dwelling remain unassigned.

When assembling Rooms, consolidate matching records once and apply D4c to conflicting records. Check unresolved membership and gain recipients separately. Loading one Room does not establish that all members are present. Preserve independently authored EnergyPlus loads. The household record remains the single authority for household facts.

See [A11](ACCEPTANCE.md), [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305) and [schema #2](https://github.com/PH-Tools/honeybee-ph-schema/issues/2). This approves the layout. D5d sets the compatibility policy. The prototype must still establish field names, migration and version requirements.

## D5d · Compatibility with older readers

**Accepted by the maintainer · 2026-12-31.** New software must read existing files. Continue writing format 2 where older readers preserve the meaning of the data through edits and saves. If a file needs information an older reader would lose, require a versioned representation that stops that reader on open and explains the need to upgrade. If safe refusal cannot be demonstrated for a particular output, keep that output disabled.

Test complete Models and standalone Rooms independently. In [A11](ACCEPTANCE.md), three residents may be calculated or explicitly entered. The distinction must survive a rename and save so a later bedroom edit updates only the calculated count. A Model version check does not protect an isolated Room.

This approves the compatibility policy only. The prototype must establish migration, rollback, public API compatibility and which readers need updates. Decide file and package versions separately using the [release criteria](#package-and-file-format-decision). No writer switch is authorized.

## D6a · METr occupancy groups by Building Segment

**Accepted by the maintainer · 2026-12-31.** Use the Building Segment's residential or nonresidential classification for each METr Case. A single Honeybee model may supply both Cases in a mixed-use project. No project-wide mixed-use switch is needed.

- In a verified residential Case, derive the Zone count from the Dwellings. Omit generated Space people rows. Emit an empty `loadsZ.lPersZ` when none remain. Resident-serving amenities stay in this Case without adding residents.
- A finished nonresidential Case needs occupancy groups and their utilization patterns for people gains alongside the separate building count under D2b. Apply this equally to independent retail in a mixed-use project and a standalone nonresidential building. Group membership is not determined by geometry alone. Keep unfinished use separate.
- Preserve Honeybee Energy People, lighting, shared pattern references and ventilation in both Cases. Preserve explicit and imported rows under [#105](https://github.com/PH-Tools/PHX/issues/105). Verify each supported program before changing output. Keep unverified paths unchanged and test WUFI independently.

See [A6 and A7](ACCEPTANCE.md) and [#596](https://github.com/PH-Tools/PHX/issues/596). D6b covers people who use more than one Room. This decision authorizes no writer changes.

## D6b · Nonresidential Room participation

**Amended by [D9z](#d9z--nonresidential-occupancy-stays-on-the-program) · 2027-01-01.** There is no Room setting. Under the Phius guidebook an auxiliary space such as a conference room carries no occupancy, so its Program has no People and it has none in EnergyPlus either. The clauses below that add a Room setting and keep that Room's EnergyPlus People are superseded.

**Accepted by the maintainer · 2026-12-31.** For a finished nonresidential Case, allow an optional Room setting that controls participation in generated PH occupancy. Use the effective Honeybee Energy People density and Room floor area for design people. Check the assumed density and area basis. Use the utilization inputs for presence. A utilization pattern alone supplies no headcount. PHX derives the separate building count under D2b.

A meeting room used only by staff already counted in the office can be excluded. It adds neither a generated PH people row nor a second contribution to the PH building count. Keep its EnergyPlus People and schedules, lighting, equipment, ventilation, area and Case membership. Include independently occupied rooms when appropriate. Preserve explicit and imported data. Never infer participation from a Room name.

Use a Room setting without links between Rooms, another editable population or a new occupancy group object. A modeler should be able to replace People without losing this choice. Test copying, HBJSON, multiple Rooms sharing a schedule and legacy inputs with no setting. The primary group's PH utilization must still represent its intended use. [A7b](ACCEPTANCE.md) shows why simply deleting a Room from the current schedule sum can undercount staff. D6c covers the source of that utilization. See [#596](https://github.com/PH-Tools/PHX/issues/596).

## D6c · Nonresidential utilization inputs

**Accepted by the maintainer · 2026-12-31.** For an included Room in a finished nonresidential Case, use an explicitly supplied PH utilization pattern for PH calculations, including a pattern the modeler selects from a supported library. Keep the original hourly Honeybee Energy People schedule for EnergyPlus. Preserve the design count from D6b. The pattern supplies timing and presence. The design headcount still comes from Honeybee People.

Without an explicit PH pattern, derive hours, days and presence from the Honeybee schedule only when they can be determined unambiguously. If required assumptions are missing, identify the affected Rooms and ask for the missing inputs. Do not invent a year-round pattern from an annual total. An auxiliary Room excluded under D6b does not automatically transfer hours to a primary Room. Check that the primary pattern represents the intended occupancy.

Apply absence within the operating period. [A7c](ACCEPTANCE.md) demonstrates why a 24-hour mean cannot stand in for presence during operating hours. Verify PH pattern precedence with deliberately different schedules and with matching schedules. Test each writer independently under [#596](https://github.com/PH-Tools/PHX/issues/596). D6d covers the separate building count. No implementation or new schedule object is approved.

## D6d · Phius nonresidential building count

**Accepted by the maintainer · 2026-12-31.** For finished Phius nonresidential Cases in METr and WUFI, use the [official occupancy estimator](https://www.phius.org/non-residential-occupancy-estimator-v2510) as the reference for the building count. The reference for [A7d](ACCEPTANCE.md) is v25.1.0. Apply this to the nonresidential Case of a mixed-use project as well. Keep residential, unfinished, PHPP and outage calculations separate.

Use participating inputs under D6b and D6c. Respect the distinction between actual scheduled days and the utilization days assigned to a pattern. Sum the unrounded contributions and round the positive total upward once. Keep annual person-hours and annual mean presence separately available. Missing pattern days can cause the reference to omit a contribution. Identify the affected inputs instead of silently producing a partial count. Where the schedule is ambiguous, follow D2b.

This decision concerns only the building quantity. Preserve the EnergyPlus schedules. The separate design quantity for people gains needs its own checks. [A7e](ACCEPTANCE.md) shows that grouping by name alone can change the reference design result after subdivision. D6e addresses that issue under [#596](https://github.com/PH-Tools/PHX/issues/596). No implementation is authorized.

## D6e · Grouping nonresidential design occupants

**Accepted by the maintainer · 2026-12-31.** When only the Room or Space geometry is subdivided, the generated PH design population must remain unchanged. Keep each source contribution traceable. Combine compatible use, schedule and activity during conversion. Keep materially different operating profiles and distinct activity groups separate even when their pattern labels match. Count each shared design total once.

In [A7e](ACCEPTANCE.md), 20 people for eight hours plus five for four hours remain 25 design people across all geometric splits, with the two operating profiles preserved. Applying the estimator to one mixed pattern can change that result purely because its row count changed. D6d continues to govern the separate building quantity. Document any discrepancy and identify incompatible inputs for review. Preserve explicit and imported groups and the original EnergyPlus loads. This requires no new editable group object.

Verify group membership, design totals, pattern references and native gains separately under [#596](https://github.com/PH-Tools/PHX/issues/596). D6f covers how activity is supplied. Numerical code mappings and implementation remain open.

## D6f · Nonresidential activity categories

**Amended by [D9z](#d9z--nonresidential-occupancy-stays-on-the-program) · 2027-01-01.** The PH activity category comes from the Program library and travels with the Program's People. The clauses below that put it on the Room and carry it through a People replacement are superseded.

**Accepted by the maintainer · 2026-12-31.** Allow an explicit PH activity category on a nonresidential Room alongside its PH occupancy participation setting. Preserve the Honeybee Energy activity schedule in W/person independently. An activity rate alone cannot identify age or posture. Keep groups with different PH activities separate even when they share one utilization pattern. Preserve imported activity choices.

[A7f](ACCEPTANCE.md) reproduced the loss of a seated activity on WUFI re-export even when both headcounts survived. Verify category codes and labels independently in each target. Make unresolved choices visible. This decision selects no new default and does not settle multiple activities within one Room. See [#596](https://github.com/PH-Tools/PHX/issues/596) and [#105](https://github.com/PH-Tools/PHX/issues/105).

## D7a · Refrigeration rating period

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before. Under [D9n](#d9n--what-stops-a-component) a custom rating with no period stops the component, on a saved canvas as well.

**Accepted by the maintainer · 2026-12-31.** A new custom refrigerator, freezer or combination rating must specify kWh/day or kWh/year per appliance. Keep the unit visible and attached to the value. A labeled input or a period selection can supply the unit. Reject missing or invalid periods before sizing or export. Preserve preset units and saved definitions. Flag ambiguous legacy ratings for review without guessing from magnitude or changing past results.

[A2b](ACCEPTANCE.md) traced a 365-fold error through HBJSON into the IDF. Accept both periods instead of requiring annual data entry. This decision does not convert PHPP inputs, choose an installation count or set a METr or WUFI multiplier. See [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [PHX #542](https://github.com/PH-Tools/PHX/issues/542).

## D7b · Installed appliance counts

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before.

**Accepted by the maintainer · 2026-12-31.** Give each new appliance assignment a visible count basis. **Per Dwelling Unit** multiplies the entered quantity once by the final number of dwelling units covered by the assignment. **Fixed Total** keeps the quantity unchanged as unit counts change. Keep the basis with the assignment so the same product can be used both ways. D4a still governs omission and zero.

In [A2c](ACCEPTANCE.md), two refrigerators per unit in three apartments means six. Two total means two. Resolve generated EnergyPlus loads and PH inventory against the same final installation count. Neither the chosen component, the number of receiving Rooms nor a target reference code determines the count basis. Preserve legacy behavior pending explicit migration. This does not prescribe how a target calculates demand from a physical count. See [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [PHX #549](https://github.com/PH-Tools/PHX/issues/549).

## D7c · Selecting several Rooms

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before.

**Accepted by the maintainer · 2026-12-31.** Within a single new appliance assignment, selecting multiple Rooms distributes the assignment’s load across them once. One recipient gets the entire load. Repeating the installation in each Room requires explicit intent and creates separate installations. Preserve existing definitions pending migration. This rule applies after identifying the owner and resolving D7b. It does not combine independent private installations belonging to different Dwellings.

In [A2d](ACCEPTANCE.md), one list and three separate calls produced identical scheduled watts but different PH quantities. Neither Room count nor wattage establishes the number of installations. Verify inventory, scheduled energy and Room destinations independently. D7d sets the distribution weights. See [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108).

## D7d · Room distribution weights

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before.

**Accepted by the maintainer · 2026-12-31.** For a new assignment with several recipients, default to each selected Honeybee Room’s floor area divided by the sum of those selected areas. Allow explicit shares totaling 100% to override this distribution. A sole recipient takes the entire load. Keep known destinations explicit. The shares apply to generated EnergyPlus loads and leave physical quantities and PH rating inputs unchanged. Preserve legacy definitions pending migration.

In [A2e](ACCEPTANCE.md), equal shares moved load between floors when one floor was subdivided. Area weighting kept the floor totals stable. This choice does not change the area used to calculate a budget. Check missing areas, changed recipients, multipliers and invalid shares separately. D7e addresses unequal schedule hours. See [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [Composer #1108](https://github.com/ph-composer/ph-composer-skp/issues/1108).

## D7e · Annual electricity and design watts

**Accepted by the maintainer · 2026-12-31.** When generating EnergyPlus loads from a known annual electricity budget, allocate annual kWh to the selected Rooms first. For each share, divide its Wh by the equivalent full-load hours of its equipment schedule to get design W. Shorter schedules can increase peak load. Flag a positive allocation with zero operating hours as an error. A disabled item contributes zero under D4a.

Apply this rule when generating or deliberately regenerating annual loads. Preserve independently authored wattages. Do not silently resize on read, impose annual budgets on outage loads or use the resulting EnergyPlus demand to set PH ratings. [A2f](ACCEPTANCE.md) compares fixed watts and annual targets under different schedules. See [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [GH REVIVE #5](https://github.com/PH-Tools/honeybee_REVIVE_grasshopper/issues/5).

## D7f · Load ownership and validation

**Amended by [D9v](#d9v--phx-checks-declarations-at-the-hbjson-boundary) · 2027-01-01.** PHX checks the declarations at the HBJSON boundary. The clauses below that extend the checks to direct construction and edits of a PHX model are superseded.

**Amended by [D9d](#d9d--final-check-and-enforced-component-order) · 2027-01-01.** Generated shares are corrected by rerunning the upstream components, and the final check reports the difference. Nothing regenerates them automatically.

**Accepted by the maintainer · 2026-12-31.** Prefer native Honeybee Energy People, Lighting, ElectricEquipment and Process loads. Use their PH extensions for applicable PH-specific properties. Each input has one editable source. Keep facts that span Rooms or outlive a replaceable load on the Dwelling or Segment under D3a and D5a. For example, the Dwelling supplies the inputs for calculating residents. It has no second People object or presence schedule.

- **Honeybee-PH** carries PH facts, identities and links. Support explicit helpers, duplication and HBJSON round trips. The extension cannot observe every change to its host. Do not require background synchronization, automatic repair or protection against arbitrary downstream scripts.
- **Honeybee-Grasshopper-PH** is responsible for matching assignments, counts, schedules, loads and PH properties when its components run. Use the available scope, reconcile generated values on supported recomputations and report missing inputs or conflicts at the component. Produce a usable EnergyPlus model independently of PHX. Composer and REVIVE own the corresponding operations in their workflows.
- **PHX** enforces consistency in its own domain model for all supported input paths and model operations. Check incoming assignments before merging away identifying information. Validate local facts and relationships at the scope that has the necessary information. Derive shared totals once and reject unresolved contradictions before affected calculations or exports. Keep target-specific rules in the adapters. PHX must work without a preceding Grasshopper check.

This sets the scope of earlier decisions about edits and conflicts. Preserve normal authoring operations and compatibility checks. An intentional difference between a PH rating and scheduled energy is valid. A9c demonstrates independent values on one object. It does not require detection of every possible later edit. See [A12](ACCEPTANCE.md), [Honeybee-PH #305](https://github.com/PH-Tools/honeybee_ph/issues/305), [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242) and [PHX #589](https://github.com/PH-Tools/PHX/issues/589).

## D7g · SET and ADD components

**Amended by [D9o](#d9o--the-non-residential-set-replaces-program-loads), [D9p](#d9p--add-of-a-complete-budget-warns) and [D9q](#d9q--interior-lighting-is-native-lighting-in-both-residential-sets) · 2027-01-01.** Set Phius MF Non-Residential Room Loads replaces in the same way. ADD of a complete budget over an existing one warns. Both residential SETs write interior lighting as native Lighting.

**Accepted by the maintainer · 2026-12-31.** In the new residential workflow, **Set Residential Program** and **Set Phius MF Residential Room Loads** own and replace the residential loads they supply on the selected Rooms. A complete MEL or interior lighting budget replaces the matching inherited allowance. Applying SET again updates the covered loads once. Keep the shared Program, other Rooms and unrelated loads intact.

**Add Process Equipment** intentionally supplements the existing loads. It leaves the base assignment intact. D7c still governs distribution of a single assignment. ADD does not imply one installation per recipient. Test SET followed by ADD and the treatment of independent supplements when SET is reapplied.

[A9b](ACCEPTANCE.md) exposed overlapping allowances. [A9c](ACCEPTANCE.md) showed that a native load alone does not guarantee a residential PH export. This decision establishes component behavior. D7h settles MEL representation. D7i covers explicit Room overrides. D5d governs compatibility. See [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242).

## D7h · Residential MEL in Grasshopper

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before.

**Accepted by the maintainer · 2026-12-31.** Use the single-family MEL approach for both Set Residential Program and Set Phius MF Residential Room Loads. Each generated residential MEL share uses one active Honeybee Energy Process with PH attributes. For a complete allowance, locally zero the corresponding inherited ElectricEquipment on the selected Rooms. Clearing the override would restore the inherited load. Leave unrelated equipment, the shared Program and other Rooms intact. Keep interior lighting separate and retain intentional ADD supplements under D7g.

In [A9d](ACCEPTANCE.md), native equipment alone gave the intended scheduled energy and no residential PH row. Activating both loads doubled scheduled energy. Using a zero-watt Process merely to carry a second description adds an unnecessary dependency. Verify the annual model before outage replacement under [GH REVIVE #5](https://github.com/PH-Tools/honeybee_REVIVE_grasshopper/issues/5). This decision applies to [GH PH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242). It does not change saved definitions, nonresidential assignments or Composer's implementation.

## D7i · Explicit Room overrides in residential SET

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before.

**Accepted by the maintainer · 2027-01-01 · Q2, option A.** In the new Grasshopper workflow, Set Residential Program and Set Phius MF Residential Room Loads replace matching Room overrides for the end uses they supply, even when a user assigned those overrides deliberately. Issue a nonblocking Grasshopper warning identifying the affected Room and end use. Direct the author to Add Process Equipment downstream for intentional extra equipment.

Keeping a covered override can double the annual allowance. Stopping for confirmation on every such assignment would make SET depend on the incoming Program history. Apply D7g and D7h to the selected Rooms only. Preserve unrelated loads, independent ADD supplements and the shared Program. A prior SET's own generated values are not user overrides. This decision leaves legacy definitions, Composer and the PHX checks for conflicting PH facts unchanged. See [A9e](ACCEPTANCE.md) and [GH #242](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/242).

## D8 · Residential REVIVE outage population

**Amended by [D9a](#d9a--saved-canvases-adopt-the-new-rules) · 2027-01-01.** A saved Grasshopper definition follows this rule on its next recompute. The clause below that preserves saved definitions until migration is superseded. Stored files are read as before.

**Accepted by the maintainer · 2027-01-01 · Q3.** For new residential Set Resiliency Program runs, sum the resolved residents of each included Dwelling once. Respect an explicit zero and keep an aggregate total intact. Do not add amenity users, count a household per member Room or multiply its resident total by the unit count again. When there are no Dwellings, retain the effective Honeybee Energy design population from People density and Room area. Avoid mixing the two sources for the same scope. Add no outage count input.

Use full presence throughout the winter and summer outage copies. Use the chosen count for occupant gains and occupancy-dependent ventilation. Leave annual People, schedules, loads and costs intact. Preserve saved definitions until migration. [The protocol](REVIEW.md#three-questions-for-review) specifies the occupancy schedule. The source priority is our modeling decision.

**Nonblocking warning.** Give one useful Grasshopper warning per affected model when the annual design count differs from the chosen residential count, or when falling back to People. Identify the source, counts when available and what to check. Continue and return the scenario. Keep matching counts quiet, including differences caused by numerical roundoff. Compare design counts, never scheduled annual averages. An absent People object must not crash the worker. Preserve a real zero, avoid per-person division at zero and identify missing data separately.

- “Both outages use 4 residents from the Dwelling. The annual model has 8 design occupants. Check Dwelling membership and resident counts if unexpected.”
- “No Dwellings found. Using 6 annual design occupants for both outages. Check Room People or assign Dwellings.”

Verify [A10 and A10b](ACCEPTANCE.md) in [GH REVIVE #5](https://github.com/PH-Tools/honeybee_REVIVE_grasshopper/issues/5) and check copy and cost preservation in [REVIVE #19](https://github.com/PH-Tools/honeybee_REVIVE/issues/19). Keep plain Honeybee support independent of Honeybee-PH.

## D9a · Saved canvases adopt the new rules

**Accepted by the maintainer · 2027-01-01 · R1, option c.** No legacy mode. Every canvas gets the new rules on update. A saved project changes its results on the next recompute, for example in People sizing and in appliance watts across Rooms. Release notes list the changes.

**Added by the maintainer · 2027-01-01.** Requiring modelers to update their Grasshopper components is acceptable. It is not preferred. This applies to the open questions that weigh keeping a saved component working against a simpler component.

The question arose because a component is a short script stored in the `.gh` file that calls a worker in the installed package. The other options were a version number passed by new components, or new components under new names. This answer supersedes the clauses that preserved saved definitions until an explicit migration in D2a, D2c, D2d, D7a, D7b, D7c, D7d, D7h, D7i and D8.

**Consequences · reviewer's reading · not yet confirmed.**

- Stored files are read as before. A quantity of zero in an older HBJSON keeps its legacy meaning under D4a. A rating in an older file keeps its stored value and is flagged under D7a. D5d still governs older readers and files. Loads already saved in an HBJSON keep their watts. Independently authored loads stay as authored.
- Each worker keeps accepting the positional arguments of the component scripts saved in existing definitions. New inputs are optional and follow them. See [A13](ACCEPTANCE.md).
- A saved custom refrigeration rating with no period now falls under D7a. The audited multifamily canvases are wired that way. Under D9n that case stops the component.
- One result-changing release per package would let a saved project change once.

## D9b · Household facts on Set Dwelling

**Amended by [D9e](#d9e--a-saved-set-res-occupancy-stops) · 2027-01-01.** Set Res Occupancy stays installed only to tell the modeler to use Set Dwelling.

**Amended by [D9k](#d9k--create-revive-residential-program-keeps-its-typed-inputs) · 2027-01-01.** Create REVIVE Residential Program receives no Rooms, so it keeps its typed inputs and reads no Dwelling.

**Accepted by the maintainer · 2027-01-01 · R2, option a.** Set Dwelling takes units, bedrooms and an optional resident override, one value per branch. It is the only writer of a Dwelling record, and it generates People by floor area, because a branch always holds every member Room. Set Res Occupancy stays for legacy canvases. The other components, including Add Process Equipment, Bldg Segment and the REVIVE components, read units, bedrooms and residents from the Dwelling.

The other options were to keep bedrooms and the override on a new Set Res Occupancy, or to add a Create Dwelling component.

**Consequences · reviewer's reading · not yet confirmed.**

- Multifamily models gain a People generator. A component wired to one Room can size a load, because the Room carries its Dwelling.
- A saved Set Dwelling script passes units and Rooms only. Its Dwelling has no bedrooms and no residents, so it cannot generate People. On a saved canvas the bedrooms and people reach Set Res Occupancy alone. D9e settles what that component does.
- D9w says how a unit mix is entered under D1, and D9x how a modeler keeps independently authored People on a member Room. D9j and D9k settle the duplicate count inputs on the other components.

## D9c · Equipment assignments on Add Process Equipment

**Amended by [D9f](#d9f--served-rooms-for-shared-equipment) · 2027-01-01.** For shared equipment whose energy follows occupants, the served households come from a second Rooms input. They are not resolved at export.

**Accepted by the maintainer · 2027-01-01 · R3, option a.** The modeler enters equipment assignments on Add Process Equipment. The Rooms wired in are the recipients. New inputs set the count basis, shares and private or shared ownership. Counts come from each Room's Dwelling, so the three count inputs go away. Shared equipment serves every Dwelling in the recipients' Segment, resolved at export. For a kitchen appliance wire the kitchen Room alone. For a common laundry wire the laundry Room and mark it shared.

The other options were to put the count basis on the equipment object, or to add a Create Equipment Assignment component.

**Consequences · reviewer's reading · not yet confirmed.**

- A component can replace records only on the Rooms it receives. The assignment should therefore travel on each generated load with a link to its owner, and assembly and PHX should consolidate it by identity. Writing it into the Dwelling or Segment record would give one Room a different record. See F4 and [A2g](ACCEPTANCE.md).
- Resolving the served households at export is too late to size the EnergyPlus load of shared equipment whose use follows occupants. D9f settles that part.
- A saved script still passes the three count values. D9j says what the worker does with them. D9m sets the count basis when none is given and the equipment inputs on the two MF SETs. D9p covers the "100" and "200" default sets.

## D9d · Final check and enforced component order

**Accepted by the maintainer · 2027-01-01 · R4, option a.** A new report-only component lists each Dwelling's facts, its EnergyPlus design People and the kWh by end use against the budgets, with warnings. The PH writers and Set Resiliency Program run the same check. Components require their upstream step, for example Set Dwelling before SET, and say what to move. Nothing regenerates silently.

The other options were a required resolve component that regenerates every generated share, or no new component.

**Consequences · reviewer's reading · not yet confirmed.**

- This supersedes automatic reconciliation where D5b, D7f and the [PLAN](PLAN.md) recommendations implied it. A Room copied or subdivided after sizing is corrected by rerunning the upstream components, and the check reports it until then.
- The A2 expectation changes. One shared dishwasher integrates to 269 kWh/year with Set Dwelling first. The reverse order gives a message and never a silent 807.
- Honeybee-PH should hold the shared helper. Set Resiliency Program can run it only when Honeybee-PH is installed, because D8 keeps plain Honeybee support.
- The check depends on the mark on generated loads in F20. D9n sets which findings stop a component, including a missing upstream step.

## D9e · A saved Set Res Occupancy stops

**Accepted by the maintainer · 2027-01-01 · R16, first part, option b.** After the update a saved Set Res Occupancy gives an error that tells the modeler to enter bedrooms and residents on Set Dwelling. Household facts have one entry path. Every saved canvas that uses the component must be edited before it solves again: replace Set Dwelling and move the bedroom and people wires to it.

The question arose where D9a and D9b meet. A saved Set Dwelling script has no bedroom input, so on a saved canvas the bedrooms and people reach Set Res Occupancy alone. The other options kept the component working under the new rules, either hidden or supported. This amends D9b: the component stays installed only to give this message.

**Consequences · reviewer's reading · not yet confirmed.**

- No component writes per-Room bedroom or resident counts any more. Older files that carry them are still read, and the counts are summed per Dwelling under D4b and D4c.
- The mean-based sizing in A5 ends with the component. No release carries both sizing rules.
- A per-Room list on a saved canvas becomes one value per branch on Set Dwelling. Today a unit-count tree that does not match the Rooms tree gives one unit without a message. A mismatched units, bedrooms or override tree needs a message. See [A14](ACCEPTANCE.md).
- D9w, D9x and D9y settle the rest of R16.

## D9f · Served Rooms for shared equipment

**Accepted by the maintainer · 2027-01-01 · R7, option a.** Add Process Equipment keeps `_hb_rooms` for the Rooms that receive the load and gains `served_rooms_` for the Rooms whose households use the equipment. `served_rooms_` is only read. It takes the Dwellings from the Rooms it is given, ignores any Room without one and accepts a tree as it comes. It is required only for shared equipment whose energy follows occupants. The hover and help text must state the intent of both inputs very clearly.

The question arose because D9c resolves the served households at export, which is too late to size an EnergyPlus load. In Honeybee-PH f7b38a5 only the clothes dryer and the cooktop size their load from occupants. Washers, dishwashers, refrigeration and the custom annual types use the rating and the installed count, so a shared refrigerator needs no served Rooms. The other options were household totals carried on the Segment with Bldg Segment moved upstream, or a typed occupant count.

**Consequences · reviewer's reading · not yet confirmed.**

- Nothing has to be picked out of the served list. The Set Dwelling output, the residential branch or every Room in the building can be wired in as is. The served Rooms are not changed and are not in the output.
- A single-family dryer needs `served_rooms_` only when its Room is outside the Dwelling.
- A shared dryer or cooktop with no served Rooms gives a message that names the input.
- Shared equipment uses Fixed Total only. Per Dwelling Unit on a shared installation gives a message.
- The served Rooms and the recipient Rooms lie in one Segment, consistent with D3b. PHX and the final check report any other case.
- The assignment on the load records the served Dwellings, so the final check can compare them.
- A name filter for the recipients was offered and not taken up. The modeler still picks the recipient Room out of a merged list.
- Draft help text. `_hb_rooms`: "The Rooms that receive this equipment. Its electricity and heat go here." `served_rooms_`: "Only for shared equipment, such as a common laundry. The Rooms whose households use it. They are read to count the residents. They are not changed and not returned. Wire the output of Set Dwelling or the whole building list. Rooms without a Dwelling are ignored."

See [A2i](ACCEPTANCE.md).

## D9g · One generated resident rule

**Accepted by the maintainer · 2027-01-01 · R9, first part, option a.** Bedrooms plus units is the only generated resident rule. Set Dwelling calculates residents as bedrooms plus units unless the resident override is wired. The Dwelling stores units, bedrooms and the override. No rule selector is stored. PHPP keeps its own floor-area calculation.

The question arose because D4b and the PRD name an "applicable residential rule" that no input chooses and no record stores (F11). Source check at GH PH 16754f8, Honeybee-PH f7b38a5 and PHX b97c379: no component calculates residents today. Set Res Occupancy takes bedrooms and people as two typed lists, and "bedrooms + 1" appears only in a Set Residential Program message. One selector already exists. The PHI Certification component has an occupancy type, Standard or User-determined, stored on the Building Segment for PHPP 9 settings only. The other options were a rule selector stored on the Dwelling, or a rule taken from the Segment's certification, which would put Bldg Segment upstream of Set Dwelling against D9d.

**Consequences · reviewer's reading · not yet confirmed.**

- The calculated count is the design count for generated People under D2a and D2d, and the count PHX writes to METr and WUFI. A studio has zero bedrooms and one resident per unit (D4b).
- For an aggregate Dwelling under D1 the rule is total bedrooms plus total units. A supplied unit mix gives the same total.
- No record says which rule produced a count. The record holds the inputs and whether an override is present, so a later second rule needs a new field and a decision, and no migration of these records.
- On a PHI project the EnergyPlus People still use bedrooms plus units while PHPP uses its own calculation. The two counts can differ. That is not a conflict under D4c.
- The occupancy type on the PHI Certification component stays as it is. It is a target setting on the Segment and not a household fact.
- The override accepts zero and positive numbers, including a fraction, as the legacy field does. PHX truncates the count to a whole number for METr and WUFI today. Phase 05 checks that.

See [A5b](ACCEPTANCE.md).

## D9h · A resident override and PHPP

**Accepted by the maintainer · 2027-01-01 · R9, second part.** Warn only. When a Dwelling has a resident override and the model is written to PHPP, PHX warns that PHPP ignores the override and uses its own calculation. No new writer work in this batch. The PHPP 10 cell that PHX clears today is logged as a separate Excel check.

The question arose because R9a said PHPP keeps its own calculation "unless an override is written". Source check at PHX b97c379, by reading the code with no Excel run: the PHPP writer sends the unit count and never a resident count. For PHPP 9 it writes the occupancy selector from the Segment's PHI certification. In the PHPP 10 shapes both selector values map to an empty value, and the writer sends it to the cell two rows under the "No. of occupants" label on the Verification worksheet. An empty value clears a cell. The other options were to write the override to PHPP as user-determined occupancy, or to defer the question and add no warning.

**Consequences · reviewer's reading · not yet confirmed.**

- This applies the D4b clause that warns when a certification target does not support the override. The warning names the Dwelling, its override and the fact that PHPP calculates its own count. One warning per write is enough.
- A calculated count gives no warning, because D9g leaves PHPP to its own calculation.
- METr and WUFI receive the override as the resident count, with no warning.
- The PHPP 10 write is listed in [Status](STATUS.md#found-outside-this-stage). Nobody has run it, so it is an observation and not yet a defect. Phase 00 gives it an issue, and phase 05 runs the Excel round trip on PHPP 9 and 10.
- Writing the override to PHPP stays possible as later work. It is outside this batch.

See [A5b](ACCEPTANCE.md).

## D9i · A member Room is not saved alone

**Accepted by the maintainer · 2027-01-01 · R12, option b.** D5d as written. Models use format 3. A member Room saved alone stops with a message to save the HB Model. There is one representation and there are no per-Room legacy counts. Rooms passed on Grasshopper wires are not affected.

The question arose because a standalone Room cannot make an older reader refuse it (F16). Source check at Honeybee-PH f7b38a5, honeybee-core and PHX b97c379: the format check runs for a Model only. `RoomPhProperties.from_dict` reads no version, and honeybee-core catches a `KeyError` from an extension and loads default properties. Three core Ladybug Tools components write a standalone Room when they are given Rooms: HB Dump Objects, HB Dump Compressed Objects and HB Object to String. No PH-Tools component, Composer or PHX writes or reads one. PHX and PH-Navigator load Models only, and the audited canvases dump the Model.

The other options were to write the new record with derived per-Room bedroom and resident counts for older readers, or to write the new record alone. Older readers sum the per-Room counts over the Rooms (PHX `merge_occupancies`). The first option therefore needed a share for each Room, stamped by Set Dwelling, and that share goes stale when a Room is copied (A8c). The second loads in an older reader as an untagged Room with no residents and no message.

**Consequences · reviewer's reading · not yet confirmed.**

- This narrows D5c. In memory a Room still holds its shared Dwelling record before Model assembly (D5a). The record is written once, in the Model. No standalone Room file carries it.
- A Room with no Dwelling saves alone as it does today, and older readers load it.
- A standalone Room written by a released version is still read under its original rules.
- The writer uses format 3 for every Model once it is enabled, with or without a Dwelling. One rule is simpler than a test per file, and an older reader would also lose the assignment mark on loads and the Room settings in D6b, D6c and D6f.
- A format 3 Model writes no bedroom, resident or Dwelling fields on People. Those fields are still read from older files. What the public accessors on People return for a new Model is phase 02 work under D5d.
- Released readers refuse a format 3 Model with the upgrade message. The Model writer stays off until PHX, PH-Navigator and Composer read format 3 (F17, phase 03).
- The release notes say that a member Room can no longer be dumped alone. Tests and probes that round-trip a single member Room through JSON move to a Model.

See [A11 and A11b](ACCEPTANCE.md).

## D9j · Typed counts give way to the Dwelling

**Accepted by the maintainer · 2027-01-01 · R5, option a.** The Dwelling wins. Where a Room has a Dwelling, a typed unit, bedroom or occupant count on a saved Add Process Equipment, Bldg Segment or Set Resiliency Program is ignored, with a warning that names both values when they differ. A Room with no Dwelling still uses the typed count. The new Add Process Equipment and Bldg Segment have no count inputs. Set Resiliency Program keeps its input as the fallback.

The question arose because D9b and D9c move the counts to the Dwelling while saved component scripts still pass typed ones (F3). Source check at GH PH 16754f8, Honeybee-PH f7b38a5 and GH REVIVE bde3e8f: Add Process Equipment requires all three counts today, and with one missing it warns and returns its Rooms unchanged. No equipment type reads the unit count. The Bldg Segment unit count is stored on the Segment, and no reader was found in PHX, PH-Navigator, Composer, GH REVIVE or HBPH+. Set Resiliency Program receives Rooms or a Model, so it can read the Dwellings. The other options were to stop on a difference, or to stop every saved component that still passes a count.

**Consequences · reviewer's reading · not yet confirmed.**

- The workers keep accepting the typed counts by position (A13). The new Add Process Equipment script passes none.
- The audited single-family canvases feed the bedroom count into the occupant input. They now get this warning, and the appliances are sized from the Dwelling's residents.
- When the wired Rooms span several Dwellings, a typed total is compared with the sum over those Dwellings.
- For a Room with no Dwelling, a saved Add Process Equipment sizes from the typed counts as it does today. A new one takes occupants and bedrooms from the Dwellings in `served_rooms_` (D9f). With neither, an item that needs them gives a message.
- The new Bldg Segment has no unit input. The stored Segment field stays readable in older files. What a new file writes there is phase 02 work.
- Set Resiliency Program takes the units for the 33 W allowance from the Dwellings. It uses the typed input only when the model has no Dwelling, which includes a plain Honeybee model with no PH extension. D9s decides the partly tagged model.

See [A2h](ACCEPTANCE.md).

## D9k · Create REVIVE Residential Program keeps its typed inputs

**Accepted by the maintainer · 2027-01-01 · R5, REVIVE part.** Keep the typed inputs. The component is unchanged. Its help text says to match Set Dwelling. Nothing can compare its typed values with the Dwellings, and A2h drops it. It is recorded as a known duplicate.

The question arose because the component inventory and R5a said the REVIVE components read units and bedrooms from the Dwelling. Source check at GH REVIVE bde3e8f: this component takes iCFA, units, bedrooms and a base Program. It receives no Rooms and returns a ProgramType, so it cannot see a Dwelling. The other options were a read-only Rooms input, which would put Set Dwelling upstream of the Program that is then applied to the same Rooms, or to defer with no help-text change. This amends D9b.

**Consequences · reviewer's reading · not yet confirmed.**

- The Program's People density comes from the typed values. On member Rooms Set Dwelling replaces those People downstream (D9b). The typed units and bedrooms then affect only the Program's lighting and MEL.
- The final check in D9d cannot see the typed values. It still reports the kWh by end use on the Rooms against the budgets.
- The Program sets lighting and MEL as annual kWh divided by the entered iCFA, without the schedule hours. That stays a separate item under GH REVIVE #5.
- Overlap between this Program's lighting and MEL and a SET or the "100" default set follows D7g and D9p.

See [A2h](ACCEPTANCE.md).

## D9m · Default count basis and the multifamily equipment inputs

**Accepted by the maintainer · 2027-01-01 · R17.** The Residential SET keeps its equipment input and the Non-Residential SET drops it. The defaults stay as today: Add Process Equipment is Fixed Total, and Set Phius MF Residential Room Loads is Per Dwelling Unit. The new Set Phius MF Non-Residential Room Loads has no equipment input. A saved one still applies what it is given as one Fixed Total assignment and warns to use Add Process Equipment.

The question arose because D7b asks for a visible count basis and D9c moves assignments to Add Process Equipment. Source check at GH PH 16754f8: Add Process Equipment sizes from the quantity as entered. The Residential SET multiplies the quantity by the unit count and stores the quantity per unit. The Non-Residential SET sizes from the quantity as entered and puts each item on every wired Room at full watts. Its Rooms have no Dwelling, so Per Dwelling Unit cannot apply there, and R17a as first written was wrong on that point. The other options were to keep the equipment input on both SETs, to drop it from both new SETs, or to require a count basis with no default.

**Consequences · reviewer's reading · not yet confirmed.**

- The Residential SET has no count basis input. Its equipment is always "the equipment of one dwelling unit". A Fixed Total item in a residential Room goes through Add Process Equipment.
- The count basis input on Add Process Equipment is optional and shows Fixed Total as its default. Per Dwelling Unit there multiplies by the units of the Dwellings of the recipient Rooms.
- On a saved Non-Residential SET the equipment is spread once over its wired Rooms by floor area under D7c and D7d. A dryer or cooktop there cannot name its served Rooms. It keeps today's result, which is zero occupants, and the warning says so.
- The MEL and lighting budgets on both SETs are not changed by this entry. D9o covers their overlap with Program loads.
- No entry is named D9l. The letter reads like D9i.

See [A2c and A13](ACCEPTANCE.md).

## D9n · What stops a component

**Amended by [D9u](#d9u--a-multiplied-room-cannot-be-a-dwelling-member) and [D9w](#d9w--a-bedroom-list-is-the-unit-mix) · 2027-01-01.** Two stops are added: a Dwelling member Room with a multiplier above one, and a bedroom list whose length is neither one nor the unit count.

**Accepted by the maintainer · 2027-01-01 · R14, option a.** A component stops, red and with no output, on six findings. Everything else warns and continues. Canvases with a custom refrigeration rating and no period stop until the period is wired.

| Finding | Level | From |
| --- | --- | --- |
| Two records of one Dwelling disagree | Stop | D4c |
| A required upstream step is missing, for example a SET before Set Dwelling | Stop | D9d |
| A units, bedrooms or override tree does not match the Rooms tree | Stop | D9e, A14 |
| A custom refrigeration rating has no period | Stop | D7a |
| A positive annual budget has zero schedule hours | Stop | D7e |
| Shares do not total 100%, or a count is negative or fractional | Stop | D4a, D7d |
| A saved count input differs from the Dwelling | Warn | D9j |
| A SET replaced a Room override | Warn | D7i |
| The outage count differs, or falls back to People | Warn | D8 |
| Space area fell back to gross Room area | Warn | F12 |
| Anything the final check reports | Warn | D9d |

The question arose because D4c blocks while D7i and D8 warn, and no policy said which applies elsewhere (F19). Source check in `gh_io.py` of PH_GH_Component_IO: a component has three levels. A raise turns it red with no output. `IGH.error` turns it red and still passes the output. `IGH.warning` turns it orange. Today a component with a missing required input warns and passes its Rooms through unchanged. A worker cannot tell a saved component from a new one, so a one-release grace period for saved canvases would have been a warning release for everyone. The other options were that grace period for the rating with no period, or red with the output still passed for all six.

**Consequences · reviewer's reading · not yet confirmed.**

- Stop means the worker raises. Downstream components then do not run on partial Rooms. The message names the object, both values where there are two, and the fix.
- The audited multifamily canvases feed an annual value with no period, so their Create PH Equipment components stop until the period is wired.
- A component that lacks its upstream step no longer passes its Rooms through unchanged. A component with nothing to do, for example no equipment wired, still does.
- The middle level, red with the output passed, is not used for these findings.
- The final check reports and never stops. D9v says what PHX does with a conflict.

See [A1b, A2b, A13 and A14](ACCEPTANCE.md).

## D9o · The Non-Residential SET replaces Program loads

**Accepted by the maintainer · 2027-01-01 · R6, first part.** Replace, as D7g. Set Phius MF Non-Residential Room Loads owns MEL and interior lighting on its Rooms. A complete budget replaces the inherited Program allowance on those Rooms. A matching Room override is replaced with a warning, as D7i does. Reapplying the SET does not add a second copy.

The question arose because D7g to D7i stop at the two residential SETs (F7). Source check at GH PH 16754f8: the worker appends one MEL and one lighting Process to every Room it receives and sets nothing to zero, so a common Room keeps its Program lighting and equipment beside the budgets. The audited multifamily canvases show both. The other options were to keep adding with a warning, or to defer.

**Consequences · reviewer's reading · not yet confirmed.**

- MEL follows D7h: one active PH-tagged Process per share, with the inherited ElectricEquipment set to zero on that Room. Interior lighting follows D9q and becomes native Lighting with a PH device.
- The Program's People, ventilation, setpoints and schedules stay. The shared Program and the Rooms that are not wired are unchanged.
- Under D9a the budgets are shared by floor area over the wired Rooms (D7d), and no longer in equal parts.
- A common Room loses the lighting schedule of its Program for this end use. The budget is sized on the SET's own schedule under D7e.

See [A9h](ACCEPTANCE.md).

## D9p · ADD of a complete budget warns

**Accepted by the maintainer · 2027-01-01 · R6, second part.** Warn and add. Add Process Equipment still supplements, as D7g says. When a complete MEL or interior lighting budget lands on a Room that already has that end use, the component warns and names both sources, so that the modeler removes one. Saved canvases keep solving.

The question arose because "ADD supplements" leaves a complete budget doubled (F7). Source check at GH PH 16754f8: the "100" default set holds five appliances and the Phius MEL, interior lighting and exterior lighting budgets. The "200" set holds appliances only. Both audited single-family canvases add the "100" set over an annual Program that already supplies lighting and MEL, and the two sources follow different standards with different totals. The other options were to replace the inherited allowance, which picks one source silently, or to refuse, which stops every canvas that uses the "100" set.

**Consequences · reviewer's reading · not yet confirmed.**

- "Already has that end use" means a positive inherited or Room-level Lighting or ElectricEquipment load, or a MEL or lighting budget that a SET generated.
- The warning names the Room, the end use and both sources. It says to remove the budget from the ADD, or to use a residential SET, which replaces the Program allowance.
- The final check in D9d shows the same overlap as kWh by end use against the budget.
- An appliance, and a partial supplement such as a single workstation, gives no warning.

See [A9i](ACCEPTANCE.md).

## D9q · Interior lighting is native Lighting in both residential SETs

**Accepted by the maintainer · 2027-01-01 · R6, third part.** Native Lighting in both. Set Residential Program and Set Phius MF Residential Room Loads each write a Room-level Honeybee Lighting load with a PH device. It replaces the inherited Lighting by definition, and EnergyPlus reports it as lighting. The MF SET changes.

The question arose because the two SETs differ and D7g's replacement depends on the choice (F7). Source check at GH PH 16754f8: Set Residential Program writes native Lighting with the Phius interior lighting device and its radiant and visible fractions. The MF SET writes a Process with all fractions at zero. PHX reads a PH device on both. The other options were a Process in both with the inherited Lighting set to zero, or no change.

**Consequences · reviewer's reading · not yet confirmed.**

- Interior lighting needs no zero override. D7h still makes MEL a Process.
- The MF SET result changes on a saved canvas: the lighting gains get radiant and visible fractions, and EnergyPlus reports them under interior lighting. List it for the release notes (A13).
- Each member Room's Lighting carries its share of the budget. The PH encoding of that share is the phase 02 item in F15.
- PHX merges Lighting across Rooms. Phase 03 checks that one PH lighting device per budget survives the merge.
- The Non-Residential SET writes its interior lighting the same way under D9o.

See [A9b, A9c and A9e](ACCEPTANCE.md).

## D9r · Exterior and garage lighting heat no Room unless one is named

**Accepted by the maintainer · 2027-01-01 · R6, fourth part.** No Room unless named. Exterior and garage lighting are metered and give no heat to any Room. A garage budget heats a garage only when the modeler wires that Room as the recipient.

The question arose because A9f tests these gains and no decision placed them (F7). Source check at GH PH 16754f8: every Process is created with a lost fraction of zero, so exterior and garage lighting heat the dwelling Rooms they are attached to. The other options were to keep that, or to lose the exterior gains only.

**Consequences · reviewer's reading · not yet confirmed.**

- Honeybee Energy has no exterior lights object. The representation is a Process with a lost fraction of one on a host Room.
- The SETs get no new input for this. To heat a modeled garage, the modeler assigns the garage lighting item to the garage Room with Add Process Equipment, where the wired Rooms are the recipients (D9c).
- The PH device and its conditioned-space flag do not change.
- The dwelling gains drop by the exterior and garage watts on a saved canvas. List it for the release notes (A13).

See [A9f](ACCEPTANCE.md).

## D9s · Outage residents go to member Rooms, from Dwellings only

**Accepted by the maintainer · 2027-01-01 · R8.** Member Rooms, Dwellings only. Outage residents go to each Dwelling's member Rooms by floor area. When the model has any Dwelling, a Room with no Dwelling gets none, and one warning names each such Room that carries People. This matches D8 and A10b: amenity users are not added.

The question arose because D8 left the placement and the partly tagged model open (F10). Source check at GH REVIVE bde3e8f: Set Resiliency Program sums design People over every Room it receives, spreads them over the total floor area, corridors included, and resets every Room to that one Program. The 33 W per unit is spread the same way. The reviewer's first option kept design People on the untagged Rooms. The worker cannot tell an untagged apartment from a gym, so that option counted amenity users against D8. The third option kept one density over every Room.

**Consequences · reviewer's reading · not yet confirmed.**

- The unit count for the equipment allowance comes from the Dwellings under D9j. The allowance goes to the same member Rooms by floor area.
- Ventilation per person follows the placed residents. A Room with no outage residents gets none.
- With no Dwelling in the model, today's behavior stays: design People over every Room, with the D8 fallback warning.
- The worker sets a Room-level People density for each Dwelling after it resets the Rooms to the outage Program.

See [A10b and A10c](ACCEPTANCE.md).

## D9t · Service hot water, existing generator only

**Accepted by the maintainer · 2027-01-01 · R10.** In, for the existing generator only. Set Residential Program reads bedrooms from the Dwelling and keeps the Dwelling's daily hot water volume fixed through subdivision and copies. A5e tests it. Set Phius MF Residential Room Loads still sets none.

The question arose because the packet left EnergyPlus hot water out (F8). Source check at GH PH 16754f8: Set Residential Program sizes the daily volume from the bedrooms of the Dwelling group and spreads it by floor area. The MF SET sets none. After D9b no component writes per-Room bedrooms, so the worker has to read the Dwelling in any case. The other options were to make the MF SET generate hot water too, or to leave hot water out with the limit recorded.

**Consequences · reviewer's reading · not yet confirmed.**

- The volume is spread over the member Rooms by floor area, as today.
- A Dwelling of several units is still sized as one unit with the existing warning. Hot water for a multi-unit Dwelling is outside this batch.
- The final check in D9d does not compare hot water. A Room copied after sizing is corrected by rerunning the SET.
- A multifamily model takes its EnergyPlus hot water from its Program or from the modeler.

See [A5e](ACCEPTANCE.md).

## D9u · A multiplied Room cannot be a Dwelling member

**Accepted by the maintainer · 2027-01-01 · R11, option a.** Refuse and name the Room. Set Dwelling stops on a member Room with a multiplier above one. Repeated apartments are entered with the unit count. Revisit when a project needs multipliers.

The question arose because the packet says to check multipliers in five places and decides nothing (F13). Source check at GH PH 16754f8, Honeybee-PH f7b38a5, GH REVIVE bde3e8f and PHX b97c379: no household or appliance code reads the Room multiplier, and PHX reads no Room multiplier at all, so the envelope is not multiplied either. EnergyPlus multiplies the whole zone. A multiplier of three gives three times the people and appliance gains in EnergyPlus and one times in the PH export, with no message. The other options were to multiply units, residents and appliance energy by it, or to warn only.

**Consequences · reviewer's reading · not yet confirmed.**

- This adds a stop to the list in D9n.
- PHX also refuses a Model from another producer that has a multiplied member Room, at the HBJSON boundary (D9v).
- A Room with no Dwelling keeps its multiplier. PHX ignoring it there is an existing limit outside this batch.
- The multiplier checks named in D7d, A2e, A2f and A5d reduce to one: member Rooms have a multiplier of one.

See [A5f](ACCEPTANCE.md).

## D9v · PHX checks declarations at the HBJSON boundary

**Accepted by the maintainer · 2027-01-01 · R13, option a.** At the HBJSON boundary. PHX checks the raw declarations before it merges Rooms and stops the conversion on a conflict, naming both sources. The PHX model keeps its three totals. A12 drops direct construction and edits, which narrows D7f.

The question arose because A12 asks PHX to enforce the rules across direct construction and edits, and no object in the PHX model holds them (F18). Source check at PHX b97c379: `PhxZone` holds residents, bedrooms and units as three totals, and a WUFI import fills them with no identities. The other option was to add Dwelling and installation objects to the PHX model, which an import could fill only with one anonymous Dwelling.

**Consequences · reviewer's reading · not yet confirmed.**

- PHX stops on a conflict under D4c, an unresolved Dwelling link and a multiplied member Room (D9u). The other findings of the shared check in D9d are warnings, and the export continues.
- PHX keeps the list of sources behind each total for its messages.
- A WUFI or METr import takes its totals as given, with no Dwelling check.
- The check is the Honeybee-PH helper from D9d, so PHX and Grasshopper report the same finding in the same words.

See [A12](ACCEPTANCE.md).

## D9w · A bedroom list is the unit mix

**Accepted by the maintainer · 2027-01-01 · R16, unit mix, option a.** A list is the mix. One bedroom value on a branch is a total. A list is one count per unit, and its length must equal the unit count. Any other length stops with a message, so an old per-Room list is never read as a mix.

The question arose because D1 keeps a supplied unit mix and D9b gives Set Dwelling one value per branch. Source check at GH PH 16754f8: a saved Set Res Occupancy feeds bedrooms as a per-Room list, and D9e tells the modeler to move that wire to Set Dwelling. Nothing in this batch calculates from the mix, because bedrooms plus units gives the same residents either way. The other options were totals only with the mix input deferred, or to sum the list, which can store a per-Room list as a wrong mix by coincidence.

**Consequences · reviewer's reading · not yet confirmed.**

- This adds a stop to the list in D9n.
- The unit count never comes from the length of the list. A mix needs the unit count wired.
- The total is the sum of the list. The Dwelling record holds the mix as an optional field, which phase 02 names.
- The resident override stays one value per branch. A list there stops.
- The stop message tells a migrating modeler to enter the sum of the old per-Room list.

See [A3 and A14](ACCEPTANCE.md).

## D9x · A switch on Set Dwelling keeps authored People

**Accepted by the maintainer · 2027-01-01 · R16, authored People, option a.** A switch on Set Dwelling. `generate_people_` defaults to True. Set to False, Set Dwelling writes the Dwelling and leaves each Room's People as they are.

The question arose because D2a preserves independently authored People while D9b makes Set Dwelling generate People for every member Room. The other option was no switch, with custom People applied downstream and a warning from the final check on every run.

**Consequences · reviewer's reading · not yet confirmed.**

- The switch is one value for the component.
- When it generates, Set Dwelling sets the design density and also the Honeybee-PH residential presence and activity schedules, as Set Res Occupancy does by default today. To keep a custom schedule, switch generation off or apply the schedule downstream, which keeps the design count under D2c.
- With the switch off, the final check lists the design People beside the residents for that Dwelling and gives no warning, because D4c allows the two to differ.
- Set Resiliency Program still uses the Dwelling residents under D8, whatever the annual People.
- With the switch off, a member Room that has no People of its own gets none.

See [A5 and A5d](ACCEPTANCE.md).

## D9y · Set Residential Program leaves People to Set Dwelling

**Accepted by the maintainer · 2027-01-01 · R16, Set Residential Program, option a.** It leaves People alone. Set Dwelling is the only writer of residential People. Set Residential Program keeps lighting, MEL, appliances, hot water, setpoints and ventilation.

The question arose because two components would otherwise write the same People. Source check at GH PH 16754f8: Set Residential Program writes the density from the resident count and sets the residential presence and activity schedules. The other option kept that, and would overwrite People kept with the D9x switch.

**Consequences · reviewer's reading · not yet confirmed.**

- It no longer sets the presence and activity schedules. They come from Set Dwelling under D9x.
- Its fallback that takes residents from Honeybee People when the PH count is missing goes away. It reads the Dwelling.
- When none of its Rooms has a Dwelling it stops and names Set Dwelling (D9d, D9n). When some have one, a Room without one still gets the empty program and the existing warning, which is right for a crawlspace.
- It still sizes one unit per Dwelling and warns on more.

See [A5b and A14](ACCEPTANCE.md).

## D9z · Nonresidential occupancy stays on the Program

**Accepted by the maintainer · 2027-01-01 · R15.** Program only. There is no new component and there are no Room inputs. The Program carries the People density, the schedule and the PH utilization pattern, as it does today. An `activity` entry is added to the Program library for the PH activity category.

**Added by the maintainer · 2027-01-01.** The same people in two Rooms is not a case to design for. Phius occupancy does not work that way.

Rules check in the Phius Certification Guidebook v26.1.2, §1.4.4.10, pp. 106–114, Table N-8, pp. 279–281, and the Non-Residential Occupancy Estimator v25.1.0. Occupancy is entered as occupancy groups, in general one per space type, with a design count for the major space types. Transient spaces, and auxiliary spaces that serve the main occupied areas such as conference rooms, get no occupancy pattern. The guidebook's example is an office of 20 desks with two conference rooms. The design count is a project number with a narrative, and the guidebook advises against code or ASHRAE densities for a known tenant. Table N-8 supplies patterns and no densities. The guidebook lists three activity choices: a child up to ten years, an adult sitting, and an adult standing or at light work.

The maintainer first chose new inputs on existing components, and then asked why a nonresidential Program needs occupancy inputs at all. Source check at Honeybee-PH f7b38a5, honeybee-energy and PHX b97c379: each of the 44 Phius library Programs carries a People density and an occupancy schedule with a start hour, an end hour, annual days and a utilization factor. The library builder puts that pattern on the schedule's PH properties, and PHX reads it ahead of the hourly schedule. Honeybee Energy People has an activity schedule in W/person and no category. The builder passes no activity schedule, so every library Program gets the Honeybee default of a seated adult. Both PH writers emit activity code 3 on every row. The library's meeting room Program has its own density, so with the library Programs as they are the staff of an office count twice. The other options were one new component, inputs on Phius Program Finder or on Set Phius MF Non-Residential Room Loads, or to defer. This amends D6b and D6f.

**Consequences · reviewer's reading · not yet confirmed.**

- The category is stored on the PH extension of the Program's People, because Honeybee Energy People has no field for it. Replacing People replaces the category with it.
- The Honeybee activity schedule in W/person stays independent, as D6f says. Library Programs keep the Honeybee default in EnergyPlus.
- PHX writes the category in place of the fixed code, and 3 when none is set, as today. The codes and labels of each target are verified under #596 before a mapping ships.
- Each of the 44 library Programs needs a category assigned. Phase 00 gives that an issue.
- An auxiliary space such as a conference room carries a Program with no People, as the guidebook requires. It keeps its utilization pattern for lighting. Nothing moves people between Rooms.
- The library's office meeting room Program carries a People density of 0.538 per m² from its Honeybee base Program. The corridor, restroom, storage and server room Programs carry zero. Whether the library sets the meeting room to zero is open.
- The `activity` entry takes one of the guidebook's three choices.
- Phius Program Finder needs no new input. No component enters a custom PH pattern or a category on a Program from another source. Both are outside this batch.
- Phase 02 adds no Room field for D6b, D6c or D6f. It adds one field on the PH properties of People.
- An older reader that loads a standalone nonresidential Room drops the category and writes 3, which is today's result.
- Composer supplies the same field through its own Programs path under #1108.

See [A7b and A7f](ACCEPTANCE.md).

## Review outcome

D2d, D7i and D8 resolve [Q1–Q3](REVIEW.md#three-questions-for-review). D3b remains deferred. [Engineering recommendations](PLAN.md#engineering-recommendations) are subject to the named tests. Native target behavior and file compatibility require evidence.

The [second review](REVIEW.md#second-review--2027-01-01) of 2027-01-01 logged open questions R1–R15, mostly about the Grasshopper interface these decisions assume. D9a–D9d answer R1–R4, D9e answers the first part of R16, D9f answers R7, D9g and D9h answer R9, D9i answers R12, D9j and D9k answer R5, D9m answers R17, D9n answers R14, D9o–D9r answer R6, D9s answers R8, D9t answers R10, D9u answers R11, D9v answers R13, D9w–D9y answer the rest of R16, D9z answers R15, and each amends the entries it names. Every question R1–R17 is answered. The consequences marked as not yet confirmed still need the maintainer. Record each answer here as its own entry. Until then the options listed there are recommendations.

## Package and file-format decision

Target an additive **minor** release for new compatible public capabilities. Use patch releases for isolated compatible fixes. Assign versions by package. Do not bump every consumer because one library changes. Do not decide a release number from the size of the diff.

[The runtime format check](https://github.com/PH-Tools/honeybee_ph/blob/main/honeybee_ph_utils/format_version.py) distinguishes unversioned format 1 and format 2. An older reader may parse an unknown field and silently discard it. Test semantic preservation, including independent assignments and intentional zeros.

1. Read legacy unversioned and released v2 fixtures with the candidate. Duplicate and edit, write, reload in a fresh process and compare all facts and results.
2. Write candidate files, read and export with the oldest supported and current released stacks, then edit and save there. Reopen with the candidate. Include a non-load edit, a People edit, standalone Rooms, full Models, and Composer's shipped pins. Check membership, counts, identity, off state, schedules and downstream totals.
3. Retain format 2 only for data older readers can ignore safely or reconstruct losslessly. If necessary, keep the old writer as default and guard unsupported operations. Do not silently flatten richer records. Demonstrate the compatibility projection and conflict policy before enabling it.
4. If correct loading by existing readers is impossible, stop the default writer rollout. Present a versioned format proposal, migration and rollback. Preserve old reads and ensure unsupported readers refuse new files clearly. Verify both Model extension markers and standalone Room handling separately.
5. Recommend a **major** for a removed or reinterpreted public accessor, incompatible default output or a required coordinated client upgrade. An opt-in format change with a safe existing default is a separate decision. Require maintainer review of the compatibility evidence, dependency constraints and migration before taking a breaking path.

PHX currently constrains honeybee-ph below 3. Grasshopper PH constrains both below 3. Composer has exact pins as well as packaged wheels. Recheck these at each release. A major alone neither prevents silent value loss nor upgrades an installed host.
