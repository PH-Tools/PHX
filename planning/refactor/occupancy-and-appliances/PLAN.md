---
DATE: 2027-01-01
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Delivery order

Work in one phase at a time. Each phase starts when the previous phase supplies its required inputs. Integrate small reversible PRs. An automatically published merge must be safe for the existing installed stack on its own.

| Phase | Owner and work | Exit evidence |
| --- | --- | --- |
| 00 · Baseline | Coordinator inventories current issues and release pins. GH PH and Composer reproduce A1–A5. PHX traces #591 and records private or unavailable prerequisites. | Reproducers with before values, synthetic inputs and pinned environments. Distinguish existing failures from regressions. Hold the golden until justified. |
| 01 · Decisions and probes | Apply [D1–D8](DECISIONS.md) except deferred D3b. Verify D2d with A5d in both producers. Verify D7i with A9e in GH. Use D8 for A10b in GH REVIVE. Run the [target checks](ACCEPTANCE.md#evidence-by-boundary) for #596, #549, GH #76, #165 and Composer MF05. | Agreed calculations and failing examples, with a separate result per target. Missing evidence blocks the affected change. |
| 02 · Compatibility prototype | Honeybee-PH and schema owners test the agreed Room PH link, Model registry and standalone records on a branch. GH and Composer supply standalone and assembled examples. PHX and REVIVE read the candidate. | D5d compatibility matrix, conflicts, API comparison, installed pin constraints, migration and rollback reviewed. No default writer switch. |
| 03 · Readers and shared logic | Land compatible Honeybee-PH data helpers, schema coverage and PHX reading first. PHX checks inputs before merging and enforces model rules across imports and direct construction under A12. Test the REVIVE extension with both stacks. Fix #588 normalization at all entry points. Keep #105 a distinct import PR with unchanged HBJSON exports. | Released or otherwise reproducibly installable readers. Legacy files and GH API still work. Import presence and typed values verified before touching shared writer behavior. |
| 04 · Authoring and scenarios | GH PH matches and checks assignments at component execution under #242 and #240. Composer does the same during export under #1108 and #785. REVIVE GH and core exercise A10 and A10b. After reader availability, enable only approved new representations. | Compare equivalent inputs across producers, reloaded HBJSON, standalone EnergyPlus and outage results. No double expansion of Composer quantities. Installed components and bundled pins accounted for. |
| 05 · Targets | PHX validates assignments independently of the producer and exposes consistent model totals to target writers. Separate PRs for #596, #549 and #542/#580. Revisit #591 with evidence. Complete any target validation deferred in phase 01. | Import regression suite intact. Repeatable target calculations, Excel checks, field validation and explicit per-target limits. Keep blocked work open. |
| 06 · Installed integration | Coordinator checks releases, dependency floors and ceilings, clean installs and upgrades. Finish PHX #112, GH #74/#76, Composer native cases and REVIVE. | All in-scope issue criteria met with linked evidence. Documentation, release and rollback records updated. Any scope reduction needs explicit approval and an owner. |

## Engineering recommendations

These are starting points for implementation review. Preserve the [approved behavior](DECISIONS.md) if a probe rules out a proposed mechanism. No field names or new wire format are fixed here.

### 00–01 · Freeze observable results

- Start with A2, A5, A9b and A11. Reverse the GH order, replace People, reload a standalone Room, and compare the same input through PHX. Capture household totals, physical quantities, Room watts × hours, PH rows and post-edit results independently. A numerically correct export cannot clear a wrong annual model.
- Snapshot from 2026-12-31 source manifests. PHX 2415db4 requires honeybee-ph ≥2.0.24 and <3. GH PH 16754f8 requires honeybee-ph ≥2.0.14 and PHX ≥2.1.81, both <3. Composer 626e41c7 pins honeybee-ph 2.0.3 and PHX 2.1.3 for its PHX test group. Test Composer's packaged wheels separately. Never substitute a newer sibling checkout in a released-stack result.
- Use the same synthetic examples for both producers. Record the effective Program, explicit overrides, installation identity, selected recipients and multipliers before merging. Compare the source, reload, standalone IDF and PHX model. Reserve private project repeats for the authorized host operator.
- Assign #591 to a separate baseline check. Trace the differing Electricity cell through source, quantity, rating, conversion and workbook row. Keep the existing expectation until the cause and intended result are independently established.

### 02–03 · Minimum data and validation

1. Begin at Honeybee-PH `honeybee_energy_ph/dwellings.py`, the Room and Model PH properties and existing load extensions. Keep aggregate units, bedrooms, optional detail and resident override presence on the Dwelling. Use the existing Segment for shared service. Keep rating units, count basis, off state and ownership recoverable. Reuse identifiers where they survive copy and assembly. A product ID, display name or identical watts cannot identify an installation.
2. Prototype the smallest relationship that connects one owner's assignment to its generated shares. Keep each editable value once. Use derived compatibility fields only where A11 proves that legacy edits remain unambiguous. Exercise missing links, duplicate declarations, copied assignments, standalone reassembly and schema validation in honeybee-ph-schema #2. Preserve unmarked definitions on their legacy path. Offer explicit migration with a before/after comparison on a copy. Never infer off from an old unwired zero.
3. In PHX check raw declarations before `from_HBJSON` cleanup can combine Rooms. Resolve references and normalize counts once across appliance, Process and Lighting entry points. Treat missing, invalid, disabled and valid zero separately. Direct construction and edits must enforce the same domain constraints, including after a member is removed. Check again at calculation and export boundaries. Report owner, source IDs, conflicting values and remedy. Preserve the source for correction.
4. With a partial export include a complete selected owner once. Omit unrelated owners. For a cut through a required service group or missing recipient, report the missing scope before generating affected loads. Never silently renormalize to the remaining Rooms. Keep independent Cases exportable. Prove import fidelity under #105 before #596 changes generated rows.

### 04 · Authoring and scenarios

- **GH PH #242 and #240.** Start with `set_dwelling.py`, `set_res_occupancy.py`, `set_res_program.py`, `set_phius_mf_res.py` and `add_process_equip.py` in the program workers. Call the same explicit calculation on the complete selected group when a supported operation changes membership, counts or recipients. In either component order, re-evaluate only generated shares using recoverable inputs. If a branch lacks the complete scope, identify what to connect or rerun before producing affected loads. Prove both orders on the installed canvas before proposing another required component.
- **Coverage.** Distinguish omitted input from a complete zero budget. Match prior SET by scope, end use and assignment. Replace covered user overrides with a nonblocking warning under D7i. Preserve explicit ADDs and unrelated Processes when SET is repeated. Prefer native interior Lighting with PH attributes where schedules, daylight controls and heat fractions survive. Keep exterior lighting electricity metered without gains to the dwelling. Where modeled, direct garage gains to the actual garage. Test A9c–A9f before choosing the exact representation.
- **Conservation.** Verify that the sum of design shares times applicable multipliers recovers design people, and watts × schedule hours × applicable multipliers / 1,000 recovers each generated annual kWh budget. Document whether inputs already include repetitions. Reject an ambiguous multiplier, invalid shares or missing area needed for allocation. Never round each Room to a whole person or appliance.
- **Composer #1108 and #785.** Compare preflight, Ruby export, Python `program_sections.py`, HBJSON and PHX. Trace pre-expanded counts and consolidated budgets so each expands once. Match outcomes across producers without imposing GH component internals. Reuse MF01–MF06 for the installed checks.
- **REVIVE #19 and GH REVIVE #5.** Check `properties/load/process.py` before and after copy, reload and removal. Verify cost, lifetime, labor and ADORB inputs. In `set_resiliency_program.py` apply D8 to both outage periods. Verify outputs still reach downstream components with one actionable warning for a mismatch or fallback. Distinguish absent People from explicit zero. Preserve independent ventilation requirements and handle zero without division. Check incomplete inputs separately. Keep plain Honeybee support without requiring PH packages.

### 05–06 · Target decisions and release evidence

| Owner | Working rule | Evidence required before enabling or closing |
| --- | --- | --- |
| PHX #105 and #596 | Separate imported rows from generated rows. Limit D6a omission to verified residential METr Cases. Keep WUFI behavior until independently tested. | A6–A7f. Test mixed Cases together and apart, lighting references, ventilation, group activity, calendar and final rounding. An unchanged residential result needs a positive Zone control. |
| PHX #549, #165 and GH #76 | Keep physical quantity separate from the target reference multiplier. Preserve legacy codes and validate each zero field independently. | A2–A4 and A8–A9f. Vary one count at a time in both native programs. Compare the actual annual end uses, DHW and gains. Never infer a multiplier from the writer's row alone. |
| PHX #542, #580 and #591 | Warn by name for incompatible PHPP ratings. Convert only with proven inputs. Distinguish an unsupported item from a removed row. | Recalculate 9.6a and 10.6 in Excel. Warn on stale output. Restore only known managed cells with clearing enabled, including suppressed template lighting. Protect user edits. Check a fresh write and both repeat modes against the baseline. |
| PHX #112, GH #74 and #76, Composer #785, both REVIVE repos | Verify actual resolved components, wheels and versions on clean and upgraded installations. | Reopen, recompute, inspect thermal zoning and ideal loads, run the annual and outage simulations and check scenario costs. Retain skipped checks as open work. |

## Release sequence and recovery

- Capture the currently working installation and artifact versions first. Compare current main with the oldest supported stack and actual bundled pins. Do not assume adjacent checkouts match installed packages.
- Before **each** merge check automatic publishing and labels. Release compatible runtime readers before raising minimums. Update PHX and schema, then dependent components, installers, wheels and locks. Retest approved writers against the oldest supported readers. Coordinate interdependent unreleased changes on branches if no intermediate release is safe.
- If an upgrade fails, stop enabling new writes. Preserve source files, compare the last known good stack on copies and revert the producer change or pin the known working artifacts. Do not downgrade files already using new semantics through a lossy reader. Supply a tested migration before proceeding.
- Investigate PH-Navigator, OpenPH, HBJSON viewers, PH-Composer's future REVIVE integration, PH-ADORB, OpenStudio and the PHPP bridge where they actually consume the changed contract. Record tests or an explicit no-impact rationale. Create another work item only on evidence. Avoid introducing dependencies into standalone REVIVE.
