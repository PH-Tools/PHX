---
DATE: 2026-12-31
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Delivery order

Work in one phase at a time. The phase number identifies a dependency boundary, not a required PR size. Integrate small reversible PRs. An automatically published merge must be safe for the existing installed stack on its own.

| Phase | Owner and work | Exit evidence |
| --- | --- | --- |
| 00 · Baseline | Coordinator inventories current issues and release pins. GH PH and Composer reproduce A1–A5. PHX traces #591 and records private or unavailable prerequisites. | Reproducers with before values, synthetic inputs and pinned environments. Distinguish existing failures from regressions. Hold the golden until justified. |
| 01 · Decisions and probes | Apply D1, D2a–D2c, D3a and D4a–D4c to A2–A8. Defer D3b. Apply D5a and D5b to A1, A8 and A8c. Apply D5c and D5d to A11. Apply D6a to both METr Cases under A6. Apply D6b to A7b. Apply D6c to A7, A7b and A7c. Apply D6d to A7 and A7d. Apply D6e to A7e. Apply D6f to A7f. Apply D7a to A2b. Apply D7b to A2c. Apply D7c to A2d. Apply D7d to A2e. Apply D7e to A2f and A9. Apply D7f to A12. Apply D7g to A9b and A9c. Review residential MEL representation under D7h with A9d. Test target behavior for #596, #549, GH #76, #165 and Composer MF05 before assuming export rules. Use A6–A10 to define scope and recipients. | Decision record, pending target matrix, agreed calculations and failing cases. Unavailable target evidence blocks its affected change. Never extrapolate across engines. |
| 02 · Compatibility prototype | Honeybee-PH and schema owners test the agreed Room PH link, Model registry and standalone records on a branch. GH and Composer supply standalone and assembled examples. PHX and REVIVE read the candidate. | D5d compatibility matrix, conflicts, API comparison, installed pin constraints, migration and rollback reviewed. No default writer switch. |
| 03 · Readers and shared logic | Land compatible Honeybee-PH data helpers, schema coverage and PHX reading first. PHX checks inputs before merging and enforces model rules across imports and direct construction under A12. Test the REVIVE extension with both stacks. Fix #588 normalization at all entry points. Keep #105 a distinct import PR with unchanged HBJSON exports. | Released or otherwise reproducibly installable readers. Legacy files and GH API still work. Import presence and typed values verified before touching shared writer behavior. |
| 04 · Authoring and scenarios | GH PH matches and checks assignments at component execution under #242 and #240. Composer does the same during export under #1108 and #785. REVIVE GH and core exercise A10. After reader availability, enable only approved new representations. | Compare equivalent inputs across producers, reloaded HBJSON, standalone EnergyPlus and outage results. No double expansion of Composer quantities. Installed components and bundled pins accounted for. |
| 05 · Targets | PHX validates assignments independently of the producer and exposes consistent model totals to target writers. Separate PRs for #596, #549 and #542/#580. Revisit #591 with evidence. Complete any target validation deferred in phase 01. | Import regression suite intact. Repeatable target calculations, Excel checks, field validation and explicit per-target limits. Keep blocked work open. |
| 06 · Installed integration | Coordinator checks releases, dependency floors and ceilings, clean installs and upgrades. Finish PHX #112, GH #74/#76, Composer native cases and REVIVE. | All in-scope issue criteria met with linked evidence. Documentation, release and rollback records updated. Any scope reduction needs explicit approval and an owner. |

## Release sequence and recovery

- Capture the currently working installation and artifact versions first. Compare current main with the oldest supported stack and actual bundled pins. Do not assume adjacent checkouts match installed packages.
- Before **each** merge check automatic publishing and labels. Release compatible runtime readers before raising minimums. Update PHX and schema, then dependent components, installers, wheels and locks. Retest approved writers against the oldest supported readers. Coordinate interdependent unreleased changes on branches if no intermediate release is safe.
- If an upgrade fails, stop enabling new writes. Preserve source files, compare the last known good stack on copies and revert the producer change or pin the known working artifacts. Do not downgrade files already using new semantics through a lossy reader. Supply a tested migration before proceeding.
- Investigate PH-Navigator, OpenPH, HBJSON viewers, PH-Composer's future REVIVE integration, PH-ADORB, OpenStudio and the PHPP bridge where they actually consume the changed contract. Record tests or an explicit no-impact rationale. Create another work item only on evidence. Avoid introducing dependencies into standalone REVIVE.
