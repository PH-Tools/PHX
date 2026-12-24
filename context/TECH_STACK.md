---
DATE: 2026-07-15
STATUS: CANONICAL
---

# PHX — Tech Stack

## Runtime

- **CPython ≥ 3.10** (`requires-python = ">=3.10"`). PHX runs as a normal Python library / CLI, not inside Rhino — with one exception: `PHX/run.py` is a Python-2.7 shim for invocation from Grasshopper/Rhino.

## Dependencies

Base (`pyproject.toml [project] dependencies`) — everything HBJSON → PHX model → METr JSON / WUFI XML / PPP needs:

- `honeybee-core`, `honeybee-energy`, `honeybee-ph` — source model classes + PH extensions.
- `pydantic>=2.0` — WUFI XML schema parsing (`from_WUFI_XML/`) and PHPP localization shapes (`PHPP/`). Also arrives through `honeybee-core` → `honeybee-schema`.
- `PH-units` — unit conversion.

Extras (`[project.optional-dependencies]`):

| Extra | Adds | For |
|---|---|---|
| `phpp` | `xlwings`, `openpyxl` | Writing to an open PHPP (`hbjson_to_phpp.py`; `PHX/xl` and `PHX/PHPP` receive the framework by injection) and reading a closed PHPP (`from_PHPP/`) |
| `wufi` | `lxml` | **Reading** WUFI XML (`from_WUFI_XML/`). Writing WUFI XML needs no extra |
| `all` | all three | Everything; the Honeybee-PH Grasshopper installer asks for `PHX[all]` |
| `dev` | `black`, `isort`, `coverage`, `pytest`, `pytest-cov` + all three | Tests and lint (CI `test` / `lint` jobs) |

`all` and `dev` list packages explicitly rather than self-referencing `PHX[...]`. Each direct
import of an optional library raises an `ImportError` naming its extra. `rich` was removed
(#157). On macOS `xlwings` pulls `appscript`, which requires `lxml`, so `PHX[phpp]` there also
installs `lxml`; on Linux and Windows it does not. The CI `bare-install` job keeps the split
true (see `context/ARCHITECTURE.md`).

## Packaging

- setuptools + wheel; published to PyPI as **`PHX`**.

## Testing

- **pytest** — `python -m pytest tests/`. Tests mirror the source layout (`test_model/`, `test_from_HBJSON/`, `test_to_WUFI_xml/`, …).
- **Fixtures/invariants:**
  - `reset_class_counters` — resets `_count` ClassVars for predictable ID numbering.
  - `tests/reference_exports.py` — the HBJSON-in → whole WUFI XML / METr JSON reference comparisons. When an export changes on purpose, rewrite the files with `python -m tests.reference_exports` and review the diff.
  - `to_xml_reference_cases` — the same WUFI cases as a fixture.
  - `tests/test_xl_replay/` — record/replay golden cell-state for the PHPP write path (re-record only via `scripts/perf/record_replay_fixture.py` when output legitimately changes).
  - Reference files in `tests/reference_files/` (by source: `from_grasshopper_tests/`, `from_hb_json_tests/`, `from_WUFI/`).
  - `live_excel`-marked tests drive a real Excel app and are deselected by default (`pytest -m live_excel`).

## Formatting & style

- **Black** + **isort** (`profile="black"`), line length **120**. **Ruff** (target py310). `PHX/run.py` excluded from formatting.

## CI & release

- **`main` requires CI and allows auto-merge.** The ruleset *main: CI must pass* requires the PR checks, so a PR can arm auto-merge and GitHub merges it once they pass. Repository admins (direct planning pushes) and the deploy key *Release bump (CI)* bypass it. The release job in `.github/workflows/ci.yml` pushes with that key (secret `RELEASE_DEPLOY_KEY`), because GitHub Actions' own token cannot bypass a repository ruleset. The key is written to disk only inside the push step; checkout keeps no credentials, so the dependencies, builds and tests in the same job never see it. Version commits carry `[skip ci]` (`message` under `[tool.bumpversion]`), and the job checks the marker before it pushes. An empty secret, a removed or read-only key, or a missing bypass all fail the release at the push step, before anything is published: fix the key or the ruleset, then run the workflow again.
- Every shippable push to `main` releases a **patch** to PyPI (`bump-my-version` in `.github/workflows/ci.yml`). Pushes touching only `planning/`, `context/`, `docs/`, `tests/`, `.github/` or markdown release nothing. **Conventional commits** (`feat(scope):`, `fix(scope):`) are the house style; they do not set the version.
- A `bump:minor` or `bump:major` PR label raises the level. The job takes the highest label among the PRs merged since the last release tag (each commit in the range → `listPullRequestsAssociatedWithCommit`), so squash, rebase and merge-commit merges all work, and a label is not lost when several merges ship in one release. A label on a docs-only PR (which releases nothing) raises the next code release. A manual run (`workflow_dispatch`) takes its level from the labels the same way. Before 2026-12-06 it matched `Merge pull request #N` commits only, and squash merges always released a patch (PHX 1.61.6 went out as a patch despite `bump:minor`).
- **A release that failed at the PyPI upload:** its tag is already pushed. Re-run the failed job, or run the CI workflow by hand on `main`. The job finds that the latest tag is missing from PyPI (`.github/scripts/is_on_pypi.py`), builds that tag and uploads it, without a new version. Anything merged after the tag needs one more run.
- GitHub Actions runs pytest on Python 3.10; `.github/workflows/notify-hub.yml` triggers a ph-docs rebuild on doc changes.
- **Do not push to `main` while a release run is in flight.** The "Bump version and publish"
  job pushes a version commit + tag back to `main`; a racing push rejects that push mid-job and
  strands an **orphan tag** (tagged bump commit on no branch), which then kills every later run
  with `fatal: tag 'vX.Y.Z' already exists`. Repair: `git push origin :refs/tags/vX.Y.Z`, delete
  it locally, re-run the failed workflow (observed 2026-08-27, v1.56.97). The lint gate also
  enforces `isort --check-only` — run isort, not just black, before pushing.

## Docs

- `docs/` is a **spoke** in the ph-docs Astro hub (docs.passivehousetools.com). It also carries hand-authored `dev/` and `reference/` deep-dives that are the authoritative architecture docs. Do not restructure `docs/`; keep `docs/nav.yml` current. See `docs/.instructions.md`.

## Scratch / working area

- `plans/` is **gitignored** — dated working notes plus licensed PHPP fixtures and perf scratch, referenced by `scripts/perf/`. Not part of the package; not the tracked planning surface (that's `planning/`).
