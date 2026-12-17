# scripts/perf — Tier-0 Excel Interop Harnesses

Triage/benchmarking tooling for the xlwings-on-macOS-Tahoe slowdown. See the
working plan: `plans/20260714/excel-interop-refactor/04_tier0-tier1-plan.md`.

**These scripts are NOT shipped with the PHX package** (packaging includes
`PHX*` only) and are excluded from the default pytest run where they touch
live Excel.

## ⚠️ Ground rules

1. **Manual invocation only.** Never run any of these while a production PHPP
   export is in progress — every script prompts before touching Excel
   (`--yes` skips the prompt; only use it when you are certain).
2. **Never open the PHPP template for a write-run.** `profile_export.py`
   always copies the template into the scratch dir first. Keep PHPP copies
   outside the repo or under `plans/` (gitignored) — never under `tests/` or `scripts/`.
   On macOS the default scratch dir is `~/Library/Containers/com.microsoft.Excel/Data/phx-perf-scratch/`:
   sandboxed Excel opens files there without a "Grant Access" dialog. Elsewhere it is the packet's
   `scratch/` under `plans/`.
3. Nothing here ever attaches to `books.active` unattended — workbooks are
   always targeted by explicit path, or are brand-new scratch books.

## Scripts

| Script | Plan task | What it does |
|---|---|---|
| `bench_interop.py` | T0.2 | Per-op latency: xlwings vs xlwings `raw_value` vs raw appscript, on a scratch workbook. Also records the Excel build check (T0.1). |
| `profile_export.py` | T0.3 / T0.5 | Full HBJSON→PHPP export on a scratch copy of the template, instrumented with the H1 profiler. `--deep` adds low-level round-trip counting; `--golden` saves + captures the H2 golden read-back. |
| `readback_verify.py` | H2 | Extract key PHPP result cells → JSON (`extract`), and diff two extracts with tolerance (`compare`). Default backend is openpyxl on a *saved* file — no live Excel needed. |
| `record_replay_fixture.py` | §2 record/replay | Records a live export into the replay fixture (`tests/test_xl_replay/fixtures/`) that drives the CI invariant test. Re-run whenever the intended write-output legitimately changes (record with known-good code!). |
| `profiling.py` | H1 | Library: `ProfiledXLConnection` (facade-method timing) + `CountingFrameworkProxy` (low-level event counts). |
| `perf_paths.py` | — | Path/config resolution, scratch-copy helper, environment metadata (T0.1), and `preopen_workbook_macos()`. |

**macOS note:** a freshly-launched Excel silently rejects automation-initiated
`books.open()` (sandbox error −1728) and can wedge an AppleEvent indefinitely when idle
and book-less. All live scripts therefore pre-open the scratch copy via LaunchServices
(`perf_paths.preopen_workbook_macos`) before attaching. If a script hangs at 0% CPU:
force-quit Excel, relaunch, re-run.

> **Status (2026-07-15):** Tier 0 + most of Tier 1 are DONE — measured results and the
> remaining-lever list live in `plans/20260714/excel-interop-refactor/06_tier0-tier1-results-and-next-steps.md`.
> The session below remains the template for re-benchmarking (e.g. after OS/Excel updates)
> and for verifying future batching work (T1.5 etc.).

## Typical Tier-0 session

```bash
source .venv/bin/activate

# T0.1 + T0.2 — microbenchmark (records Excel build in the baseline):
python scripts/perf/bench_interop.py

# T0.3 quick pass, then the real baseline:
python scripts/perf/profile_export.py --label smoke
python scripts/perf/profile_export.py --hbjson plans/20260714/excel-interop-refactor/test_files/<model>.hbjson \
    --deep --golden --label <model>

# Later: verify a Tier-1 refactor run against the golden capture:
python scripts/perf/readback_verify.py compare \
    scripts/perf/baselines/golden_readback__<model>.json  new_extract.json
```

## Configuration

Inputs default to the packet's `test_files/`. Override per-file via CLI args,
env vars (`PHX_TEST_PHPP`, `PHX_TEST_HBJSON`, `PHX_PERF_SCRATCH`), or a
gitignored `scripts/perf/config.local.json`:

```json
{ "phpp": "/path/to/PHPP_DE_V10.6.xlsx", "hbjson": "/path/to/model.hbjson" }
```

## Outputs

Timing/count baselines and golden read-backs land in `scripts/perf/baselines/`
(committed — they are the Tier-0 deliverables). They record file names, never full paths. A
golden read-back holds the model's PHPP results, so commit one only for a synthetic model;
move a real project's to the gitignored `_private/` folder before committing. The read-back cell set is
`readback_spec_en_v10.6.json`; block-count entries are heuristics to be
validated during the first golden capture (T0.5).

## Offline tests

`tests/test_scripts_perf/` unit-tests the H1 profiler and the H2 spec engine
against the in-memory `xl_typing` doubles — CI-safe, no Excel required.
