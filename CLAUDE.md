# PHX (Passive House Exchange)

Converts building energy models between Honeybee (HBJSON) and Passive House formats. Every conversion is
`from_*` → `PHX/model/` (in memory only) → `to_*`. `PHX/PHPP/` with `PHX/xl/` writes to a live Excel PHPP;
`from_PHPP/` only reads results from a closed one.

## Verify

`python -m pytest tests/`. The repository's own rules are checks in `tests/test_repo_rules/`, and each failure
message says how to fix it. Add a rule there, not here.

## What no check can decide

1. **Every tracked file, commit and PR is public.** No client or project names, project numbers, addresses, owners,
   or results that describe a real project. Name a case by what it is ("a 10-story multifamily model"). Real files go
   in the gitignored `_private/`, listed in its `MANIFEST.md`. If a request gives you a client's details, leave them out.
2. **A failing golden or reference test is a finding, not a stale file.** Re-record (`tests/test_xl_replay/`,
   `tests/reference_exports.py`) only when the output is meant to change, and say so.
3. **Names.** Ventilator, not ERV or HRV. Assembly, not construction. Utilization Pattern, not schedule. A Variant is
   one building segment, not a design option. A Component is an opaque envelope surface. A Space is a PHX room; Room
   is Honeybee's. The rest: `context/UBIQUITOUS_LANGUAGE.md`.
4. **A merge to `main` that touches shipped code publishes a patch to PyPI.** A `bump:minor` or `bump:major` PR label
   raises the level.

## Read when the task needs it

| Task | Read |
|------|------|
| Change how PHPP cells are written, or how PHX talks to Excel | `context/EXCEL_INTEROP.md` |
| METr JSON output, or testing a file in METr | the field's section in `context/METR.md` |
| Add or change an importer or exporter | the format's section in `docs/dev/exporter-patterns.md` |
| Model classes, Honeybee → PHX mappings | `docs/reference/phx-model-reference.md` |
| Dependencies, CI, a failed release | `context/TECH_STACK.md` |
| Review a pull request | `REVIEW.md` |
| Work in progress | `planning/STATUS.md` |
