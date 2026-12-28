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

## CI & release

- **`main` requires CI and allows auto-merge.** The ruleset *main: CI must pass* requires the PR checks, so a PR can arm auto-merge and GitHub merges it once they pass. Repository admins (direct planning pushes) and the deploy key *Release bump (CI)* bypass it. The release job in `.github/workflows/ci.yml` pushes with that key (secret `RELEASE_DEPLOY_KEY`), because GitHub Actions' own token cannot bypass a repository ruleset. The key is written to disk only inside the push step; checkout keeps no credentials, so the dependencies, builds and tests in the same job never see it. Version commits carry `[skip ci]` (`message` under `[tool.bumpversion]`), and the job checks the marker before it pushes. An empty secret, a removed or read-only key, or a missing bypass all fail the release at the push step, before anything is published: fix the key or the ruleset, then run the workflow again.
- A push to `main` releases a **patch** to PyPI (`bump-my-version` in `.github/workflows/ci.yml`) if anything shippable changed since the latest release tag, whichever push brought it. Changes in `planning/`, `context/`, `docs/`, `tests/`, `.github/` or markdown do not count.
- A `bump:minor` or `bump:major` PR label raises the level. The job takes the highest label among the PRs merged since the last release tag (each commit in the range → `listPullRequestsAssociatedWithCommit`), so squash, rebase and merge-commit merges all work, and a label is not lost when several merges ship in one release. A label on a docs-only PR (which releases nothing) raises the next code release. A manual run (`workflow_dispatch`) takes its level from the labels the same way. Before 2026-12-06 it matched `Merge pull request #N` commits only, and squash merges always released a patch (PHX 1.61.6 went out as a patch despite `bump:minor`).
- **A release that failed at the PyPI upload:** its tag is already pushed. Re-run the failed job, or run the CI workflow by hand on `main`. The job finds that the latest tag is missing from PyPI (`.github/scripts/is_on_pypi.py`), builds that tag and uploads it, without a new version. Anything merged after the tag needs one more run.
- **A release that reached PyPI but has no GitHub Release:** recover it the same way. The job finds the gap (`.github/scripts/has_github_release.py`) and creates the GitHub Release for that tag. Both checks look at the latest tag only: once a newer version is tagged, create the older GitHub Release by hand (`gh release create <tag> --verify-tag --generate-notes`). If PyPI or GitHub does not answer, the run stops before it changes anything.
- GitHub Actions runs pytest on Python 3.10, with the newest versions of the dependencies and with those in `uv.lock`. The ruleset does not require the job for `uv.lock` before a merge, but the release waits for it; `.github/workflows/notify-hub.yml` triggers a ph-docs rebuild on doc changes.
- **A push to `main` during a release** makes the release's own push fail. It pushes the version commit and the tag
  together (`--atomic`), so nothing is left behind. The run of the later push then releases both changes, even if that
  push holds only docs. A run that reaches the release job after newer shippable code has landed releases nothing and
  leaves both changes to that code's own run, because it tested only its own commit while the job builds the current
  tip. The job's concurrency queue keeps every waiting run (`queue: max`), so a deferring run cannot lose the later
  run it defers to. This holds for a manual run too. If the checks of the newer commit fail, nothing is released until
  a later push fixes them. If the newer commit has no run (`[skip ci]` in its message), run the CI workflow by hand on
  `main`.
