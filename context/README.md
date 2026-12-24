# context/ — canonical repo documentation

Stable, ground-truth documentation for PHX: scope, orientation, and the rules for changing it. Distinct from `planning/` (in-flight work) and `docs/` (the public site published by the ph-docs hub).

Note the split for PHX: the **deep reference** (full architecture, model graph, exporter patterns) already lives in the public `docs/` spoke and is authoritative there — `context/` does not duplicate it, it points to it. `context/` holds scope, a short orientation, and the engineering rules.

## Index

| Doc | Read when you need… |
|-----|---------------------|
| [`UBIQUITOUS_LANGUAGE.md`](UBIQUITOUS_LANGUAGE.md) | The canonical domain glossary — the right word for a concept when naming a class, field, doc heading, or commit, plus the terms that are genuinely ambiguous |
| [`PRD.md`](PRD.md) | What PHX is for, who uses it, what belongs here and what does not |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Decisions the code does not show: Zones, dwellings, `Room.zone` |
| [`TECH_STACK.md`](TECH_STACK.md) | Runtime, dependencies, packaging, CI, release |
| [`CODING_STANDARDS.md`](CODING_STANDARDS.md) | The rules that need judgment; the rest are checks |
| [`AGENT_TEXT.md`](AGENT_TEXT.md) | Before adding a line to `CLAUDE.md`: what was measured to work, and where a new rule goes |
| [`EXCEL_INTEROP.md`](EXCEL_INTEROP.md) | Why the PHPP write path works the way it does — the live-calc constraint, backends already ruled out, batching invariants, macOS gotchas |
| [`METR.md`](METR.md) | Testing our JSON in the METr web app (`scripts/metr/metr_web.py`, reading its in-memory model), what METr changes on load, reference cases |

Authoritative deep docs (in the public spoke):
- `../docs/dev/architecture.md` — full data flow + package/module map
- `../docs/reference/phx-model-reference.md` — PHX object graph, patterns, HB→PHX mappings
- `../docs/dev/exporter-patterns.md` — how each `from_*`/`to_*` works
- `../docs/reference/wufi-xml-schema.md`, `../docs/reference/phpp-field-mapping.md`

## Maintenance rule

When a design decision changes how PHX works, update the relevant doc (here or in `docs/`, wherever that topic is authoritative). Don't let the two drift.
