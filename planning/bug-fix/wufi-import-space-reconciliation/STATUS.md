# Status — WUFI import: Space-list reconciliation

_Last updated: 2026-12-31_

**Scope decision (2026-08-15):** `from_WUFI_XML` is a **general-purpose WUFI → PHX converter**,
intended to handle any WUFI file — not a round-trip path for PHX-authored output. Full fidelity
may not be reachable; some data does not survive the write.

| Item | Status | Note |
|------|--------|------|
| 1 · Orphan Occupancy Pattern → dangling export reference | **Implemented** | Shared project-registered `Unoccupied` pattern |
| 2 · Name-matching heuristic (2a–2e) | **Implemented** | Option 1: consume-once, normalized join key, area fallback, reconciliation warning |
| 3 · Preserve counts, lighting fractions and row presence | **Scoped** | See the Dec 24 decision below. |

## August implementation record

977 tests pass, 3 skipped. Every new test confirmed to fail on the pre-fix code.

## Where it landed

| File | Change |
|------|--------|
| `PHX/from_WUFI_XML/phx_schemas.py:148` | module `logger`; `_UNOCCUPIED_PATTERN_IDENTIFIER` collection key |
| `PHX/from_WUFI_XML/phx_schemas.py` · `_space_list_join_key()` | whitespace-normalized join key (case deliberately not folded) |
| `PHX/from_WUFI_XML/phx_schemas.py` · `_report_space_list_reconciliation()` | one `logger.warning` per Zone naming every un-paired record |
| `PHX/from_WUFI_XML/phx_schemas.py` · `_get_unoccupied_pattern()` | shared registered `Unoccupied` occupancy pattern |
| `PHX/from_WUFI_XML/phx_schemas.py` · `_PhxZone` | lighting records bucketed into per-name `deque`s and popped; leftover-room loop no longer re-reads person-loads |
| `PHX/from_WUFI_XML/phx_schemas.py` · `_add_occupancy_data_to_space` | blank `AreaRoom` falls back to `FloorAreaUtilizationZone`; assigns the `Unoccupied` pattern when there is no person-load |
| `tests/test_from_WUFI/test_project/test_space_list_reconciliation.py` | new — five tests covering 2a–2e |
| `tests/test_from_WUFI/test_patterns/test_new_xml_util_patterns_occupancy.py` | new — every Space's occupancy-schedule ID is a member of the project collection |

Not yet committed. Also regenerated: `tests/reference_files/from_WUFI/wufi_xml/{School,_multifamily_lowrise,_multifamily_midrise}.xml`.
These **are** test inputs (`test_from_WUFI/test_project/test_occupancy_roundtrip.py` reads them),
and the committed copies are stale from PR #77 — they still carry the item-1 dangling references
and pre-identity-refactor geometry IDs. The suite passes either way; regenerating leaves the
fixtures internally consistent.

## Next step

[Issue #105](https://github.com/PH-Tools/PHX/issues/105), approved 2026-12-24, supersedes Option 2. Keep one PhxSpace. Retain absolute counts regardless of area, supplied fractions and independent occupancy and lighting row presence. Keep unmatched lighting as its own Space. Preserve the matching strategy and warnings. When an explicit share is absent, use the existing weighted share, then unweighted area or equal shares if needed. Reject the unsupported blank occupant method with the row name.

Verify the issue's import fixtures, both writers and unchanged HBJSON behavior in a separate PR before [generated occupancy work](../../refactor/occupancy-and-appliances/PLAN.md). Keep fixture replacement downstream.
