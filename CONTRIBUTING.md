Contributing
------------
We welcome contributions from anyone, even if you are new to open source we will be happy to help you to get started.

### Code contribution
This project follows PH-Tools contributing guideline. See [contributing to PH-Tools projects](https://github.com/PH-Tools/contributing).

---

## A few things specific to this repository

PHX is the **converter**. It reads an HBJSON (or an existing PHPP / WUFI XML) into a
normalized in-memory model, then writes that model out to a PHPP workbook, WUFI-Passive
XML, or METr JSON. It is the last stop before a real certification file, so mistakes here
show up directly in a project someone is certifying.

**PHX is modern Python 3 — the IronPython 2.7 rule does not apply here.** f-strings,
`dataclasses`, `pathlib`, `openpyxl` are all fine and used throughout. (The one exception is
`PHX/run.py`, a Grasshopper shim that must stay Py2.7-safe, and it is excluded from
formatting.)

**The PHX model is transient.** Data comes in through a `from_*` family and leaves through a
`to_*` family; the model in the middle is a normalized contract, not a storage format.
Please do not add serialization to the model itself.

**PR titles become the release notes.** Write them as [Conventional Commits](https://www.conventionalcommits.org/):
`fix(scope): ...`, `feat(scope): ...`. The title does not set the version: every merge to `main` that changes shipped
code publishes a patch, and a `bump:minor` or `bump:major` label raises it.

For the full house rules see `context/CODING_STANDARDS.md` and `context/ARCHITECTURE.md`.

### Changes here usually have a partner change upstream

PHX can only write what the model gives it. If a value is missing from a PHPP export, the
cause is often that `honeybee_ph` never stored it, or a Grasshopper component never offered
it. Before starting, read
[Changes that span repositories](https://github.com/PH-Tools/contributing#changes-that-span-repositories)
in the main guide.

### Selector / drop-down values write in two places

This catches people, so it is worth spelling out. A PHPP drop-down value needs **both**:

1. **The enum member** in `PHX/model/enums/…` — e.g. `PhiCertIHGType`, where the member's
   *value* is the number PHPP decodes from the cell.
2. **The number-to-string mapping** in every relevant
   `PHX/PHPP/phpp_localization/EN_*.json` — the `options` dict under the input name.

```json
"phi_building_ihg_type": {
  "locator_col": "R",
  "locator_string": "Building use",
  "input_column": "T",
  "input_row_offset": 4,
  "options": {
    "2": "2-Standard",
    "3": "3-PHPP-calculation ('IHG' worksheet)"
  }
}
```

The **string on the right is written verbatim into the cell**, and those cells carry Excel
data validation. If the text does not match PHPP's own drop-down entry exactly (capitalization,
hyphens, quote characters), PHPP rejects it. Copy the string out of the workbook rather than
retyping it. `tests/test_PHPP/test_dropdown_options.py` fails when a member has no label in one of
the JSON files; it cannot tell whether the label is spelled as PHPP spells it.

### Public repository

Every tracked file is public, and so are commits, pull requests and issues. Keep these out of all of
them:

- client, owner or project names, project numbers, and street addresses;
- personal home-folder and Dropbox paths (write `~` or `<repo>` instead) and personal email addresses;
- results or certification feedback that describe one real project.

Name a case by what it is: "a 10-story multifamily project", "a single-family retrofit". Test
fixtures are synthetic, or a real model with every name, address and contact field blanked (in
WUFI XML: the `ProjectData` block, the Variant name and remarks, any embedded project image, and
names built from the project's name). Real files (client models, certifier correspondence, PHPP
workbooks) go in a `_private/` folder, which git ignores, with a `MANIFEST.md` saying what each
file is; a test that needs one skips when it is absent.

CI fails on a home path, a Dropbox path, or an email address that is not on the allow list in
`.github/scripts/check_public_files.py`. Run the same check before each commit by installing the
repository's hook once per clone:

```
git config core.hooksPath .githooks
```

The check cannot recognise a project name; reviewers flag those (`REVIEW.md`).

### Tests

`python -m pytest tests/` before opening a PR. New code needs tests with it: a test that fails when the
behavior is wrong. CI also stops a large drop in coverage (`fail_under` in `pyproject.toml`), but that
number is a backstop, not a target. Do not write a test only to raise it.
The repository's own rules are tests too, in `tests/test_repo_rules/`; a failure says how to fix it.

One thing to know: any change to *how* cells are written must still reproduce the golden
cell-state in `tests/test_xl_replay/`. If that test fails, treat it as a real finding first.
Only re-record the fixture (`scripts/perf/record_replay_fixture.py`) when the output is
*supposed* to have changed — never to make the test go green.
