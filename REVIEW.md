# Review instructions

Repository-wide calibration for pull-request reviews (`codex_pr_review.py`, `/code-review`).

## Severity calibration

- **P0 / P1 (Important, fix before merge):**
  - Client or project names, project numbers, street addresses, owners, personal home or Dropbox paths,
    personal email addresses, or results that describe a real project, in any tracked file: code, tests,
    fixtures (including the `ProjectData` block, Variant names and remarks, embedded images and
    project-named assemblies inside WUFI XML, METr JSON or HBJSON), docs, planning or perf baselines. Also
    in the PR title, body or commit messages. Licensed PHI, Phius or PHPP material in a tracked file. Cite
    `file:line` only; never quote the name, path or address in the review.
  - A change to how PHPP cells are written that does not reproduce the recorded golden state
    (`tests/test_xl_replay/`), or serialization added to the transient PHX model (`CLAUDE.md`, hard rules 1
    and 4).
- **P2:** A functional defect with a workaround, or a missing test for a stated behavior.
- **P3 (Nit):** Readability or consistency polish.
- **Pre-existing:** A defect already on `main`; mark it and do not block the merge.

## Do not report

- What CI already enforces: black, isort, the 100% coverage floor, and
  `.github/scripts/check_public_files.py` (home paths, Dropbox paths, unlisted email addresses).
- Generated files: `uv.lock`, regenerated reference files under `tests/reference_files/` (review the
  contract change, not the bytes).

## Always check

- Every new or changed fixture, reference file, example, perf baseline and planning note for the private
  material listed under P0 / P1. The automated check cannot recognise a name; this review is where names
  are caught.
