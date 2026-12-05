# Refactor: optional dependencies (lean default install, `phpp` / `wufi` / `all` extras, `honeybee-ph` import guards)

**Issue:** [#157](https://github.com/PH-Tools/PHX/issues/157)

**Status:** Complete (2026-12-04). Part A released as PHX 1.60.0, Part B as 1.61.0, follow-up #183 as
1.61.1. Ed confirmed a fresh Grasshopper install that writes to a PHPP on macOS and on Windows. Records:
§10 (Part A), §7.4 and §7.5 (Part B), §9 (acceptance). Archived.
**Date:** 2026-12-04
**Author:** Ed May + Claude
**Kind:** Cross-repo packaging refactor. PHX is **primary**. `honeybee_grasshopper_ph` must change
before the PHX release; `openph-workspace` and `ph-composer-skp` follow it.
**Absorbs:** [#110](https://github.com/PH-Tools/PHX/issues/110) (optional `honeybee-ph`), merged into #157 on
2026-12-04 and closed. It is Part B here, see §7.

---

## 1. Decision (Part A: extras)

`pip install PHX` installs only what the HBJSON → METr / WUFI XML / PPP conversion needs. The
Excel and WUFI-import libraries move to extras.

| Install | Adds | Unlocks |
|---|---|---|
| `PHX` | `honeybee-core`, `honeybee-energy`, `honeybee-ph`, `PH-units`, `pydantic>=2.0` | HBJSON → PHX model → METr JSON, WUFI XML, PPP |
| `PHX[phpp]` | `xlwings`, `openpyxl` | Writing to an open PHPP (`PHX.PHPP`, `hbjson_to_phpp.py`) and reading a closed PHPP (`PHX.from_PHPP`) |
| `PHX[wufi]` | `lxml` | **Reading** a WUFI XML (`PHX.from_WUFI_XML`). Writing WUFI XML needs no extra |
| `PHX[all]` | all three | Everything. This is what Grasshopper installs |

`rich` leaves the project altogether (Ed, 2026-12-04): its one use is replaced by the builtin
`print` (§3.2).

`pydantic` stays in the base list. `PHX.PHPP` and `PHX.from_WUFI_XML` both import it, and any
resolved install already has it through `honeybee-core` → `honeybee-schema` →
`pydantic-openapi-helper` → `pydantic~=2.0`.

Why the motivating consumer needs this: `ph-composer-skp` runs PHX inside Pyodide to turn its own
HBJSON into a METr model, under a payload budget, and that path never touches Excel. The issue says
`xlwings` has no wheel for that environment. PyPI lists a `py3-none-any` wheel for `xlwings` 0.37.16
(2026-12-04); nothing was tested in Pyodide. Either way the METr path has no use for it. In the
clean macOS install `xlwings` was 2.0 MB and
pulled in the compiled `appscript` and `psutil`.

### Routes considered and dropped

| Route | Why not |
|---|---|
| Subtracting extra (`PHX[no-excel]`) | Extras can only add dependencies |
| Default extras (PEP 771) | Exactly the wanted behaviour, but still a Draft; installers that predate it skip the defaults |
| Platform marker (`xlwings; sys_platform != 'emscripten'`) | Zero downstream change, but lean by platform only, and unverified in Pyodide |
| Second distribution (`phx-core`) | Ruled out by Ed, 2026-12-04 |

## 2. Evidence

**Tested** (PHX 1.59.4, 2026-12-04):

- A full conversion of `tests/reference_files/from_grasshopper_tests/hbjson/Multi_Room_Complete.hbjson`
  to METr JSON, and separately to WUFI XML, leaves none of `xlwings`, `openpyxl`, `rich`, `lxml`,
  `pydantic` in `sys.modules`. Importing every `PHX.to_PPP` module loads none either.
- Importing `PHX.PHPP.phpp_app` loads `pydantic` only. Importing `PHX.from_WUFI_XML` loads
  `pydantic`, `lxml` and `rich`. Importing `PHX.from_PHPP` loads `openpyxl`.
- On a clean `pip install PHX`, `import PHX.from_PHPP` fails with
  `ModuleNotFoundError: No module named 'openpyxl'`. It is only in the `dev` extra today. The
  `phpp` extra closes this gap.
- `pip install 'PHX[all]>=1.59.4'` against today's release exits 0 with
  `WARNING: phx 1.59.4 does not provide the extra 'all'` (pip 26.3). The installer can therefore
  ask for `PHX[all]` before PHX defines it.

**Read, not run:**

- `xlwings` is imported at one line in the whole package, `PHX/hbjson_to_phpp.py:82`, inside
  `if __name__ == "__main__":`. `PHX/xl` and `PHX/PHPP` receive the framework by injection. The
  issue text says it is imported under `PHX/xl/` and `PHX/PHPP/`; it is not.
- Direct imports of the other libraries: `openpyxl` in `PHX/from_PHPP/xl_openpyxl.py:18`; `lxml`
  in `PHX/from_WUFI_XML/read_WUFI_XML_file.py:9`; `rich` in `PHX/from_WUFI_XML/phx_schemas.py:12`
  (`from rich import print`, used once at line 1661); `pydantic` in
  `PHX/PHPP/phpp_localization/shape_model.py:7` and two `from_WUFI_XML` modules.
- No test imports `xlwings` (the xl tests use `tests/test_xl_replay/fake_xl_framework.py`).
  `scripts/perf/*` does.
- `PHX/run.py` raises `Exception(stderr)` when a subprocess writes to stderr, so an `ImportError`
  message raised in `hbjson_to_phpp.py` reaches the Grasshopper component.

## 3. Changes in PHX

### 3.1 `pyproject.toml`

```toml
dependencies = [
    "honeybee-core>=1.64.9",
    "honeybee-energy>=1.116.103",
    "honeybee-ph>=1.33.68",
    "pydantic>=2.0",
    "PH-units>=1.5.26",
]

[project.optional-dependencies]
phpp = ["xlwings", "openpyxl"]
wufi = ["lxml"]
all = ["xlwings", "openpyxl", "lxml"]
dev = [
    "black==26.5.1",
    "coverage",
    "isort==8.0.1",
    "pytest",
    "pytest-cov",
    "xlwings",
    "openpyxl",
    "lxml",
]
```

`all` and `dev` list the packages explicitly, not as `PHX[phpp,wufi]`, so nothing depends on a
self-referencing extra resolving. Regenerate `uv.lock` (`uv lock`); the `bumpversion` search
pattern for `uv.lock` is unaffected.

### 3.2 Import guards

Each direct import of an optional library raises an `ImportError` that names the extra.

| Site | Library | Message names |
|---|---|---|
| `PHX/hbjson_to_phpp.py:82` | `xlwings` | `PHX[phpp]`, and "re-run the current Honeybee-PH installer" for a Grasshopper user |
| `PHX/from_PHPP/xl_openpyxl.py:18` | `openpyxl` | `PHX[phpp]` |
| `PHX/from_WUFI_XML/read_WUFI_XML_file.py:9` | `lxml` | `PHX[wufi]` |

`rich` gets no guard because it is removed: delete `from rich import print` at
`PHX/from_WUFI_XML/phx_schemas.py:12` so the one call at line 1661 uses the builtin, and delete the
`"**/phx_schemas.py" = ["A004"]` per-file ignore in `pyproject.toml` that existed for that import.
No test or script imports `rich`, so it leaves `dev` too.

`PHX/xl` and `PHX/PHPP` need no guard: they import neither `xlwings` nor `openpyxl`. Nothing about
how cells are written changes, so the `tests/test_xl_replay/` golden state is untouched.

### 3.3 Tests

- One test runs the HBJSON → METr JSON and HBJSON → WUFI XML conversions in a subprocess and
  asserts none of `xlwings`, `openpyxl`, `lxml`, `pydantic` are in `sys.modules`
  afterwards. A subprocess is required because the test session has already loaded them. This is
  ph-composer's S1 test.
- One test per guard: with the library hidden, the import raises `ImportError` naming the extra.

### 3.4 CI (`.github/workflows/ci.yml`)

- The existing `test` and `lint` jobs keep `pip install '.[dev]'`.
- New job `bare-install`: `pip install .` with no extras, assert the three libraries are **not**
  importable, then convert one fixture HBJSON to METr JSON. This is what keeps the split true.
- The same job then installs `'.[phpp]'` plus `pytest`, imports `PHX.from_PHPP` and runs
  `tests/test_from_PHPP`. Today's check of that import ran with `lxml` present, so `phpp` alone is
  unproven until this step exists.
- `bump-and-release` adds `bare-install` to `needs`.

### 3.5 Docs

- `docs/getting-started.md:39` and `docs/index.md:20` both say `pip install PHX`: give the four
  install spellings and what each unlocks. `ph-docs/src/content/docs/phx/index.md:20` carries the
  same line; confirm it re-syncs from `docs/` and is not edited by hand.
- `context/PRD.md:15` names `hbjson_to_phpp.py` beside a bare `pip install PHX`.
- `context/TECH_STACK.md` Dependencies: base list versus extras.
- `context/PRD.md` or `context/ARCHITECTURE.md`: one line stating the rule that the
  `from_HBJSON` → `model` → `to_METr_JSON` / `to_WUFI_XML` / `to_PPP` path imports no optional
  library, with a pointer to the test that enforces it.

### 3.6 Release

A `pyproject.toml` change is a shippable push and auto-releases. Label the PR `bump:minor`
(1.60.0): a bare install loses three packages it has today (`xlwings`, `lxml`, `rich`; `openpyxl`
was never in it), which is a breaking change for anyone relying on them arriving transitively.

## 4. Changes outside PHX

### 4.1 `honeybee_grasshopper_ph` (required before the PHX release)

The installer's requirements panel lists `plotly`, `ladybug-rhino`, `honeybee-ph`, `PHX>=1.57.7`
and `PH-units`. The installer text promises `xlwings` but the panel has no line for it; PHX is the route found
for it. A `PHX[all]` line breaks three places: the installer's dist-info check and the two
release scripts. The panel line and `requirements.txt` are the plain edits that follow. Each
breakage was confirmed 2026-12-04 by calling the function on `PHX[all]>=1.59.4` (the installer's
two functions extracted from the `.ghx` and run against a clean venv holding PHX 1.59.4); neither
script was run end to end:

| File | Today | Change |
|---|---|---|
| `hbph_installer.ghx`, `pip_install()` | Derives the folder name from the requirement name, so `PHX[all]` looks for `phx[all]-*.dist-info` and reports a failed install | Strip the `[...]` part before deriving the folder name |
| `hbph_installer.ghx`, requirements panel | `PHX>=1.57.7` | `PHX[all]>=<version>` |
| `scripts/update_installer_ghx.py` | Matches a line by `startswith("phx")` and rewrites it as `PHX>=<version>`, dropping the extra on every release | Preserve the extras when rewriting |
| `scripts/update_requirements.py` | Regex `^PHX\s*([><=!~]+)` does not match `PHX[all]>=`, so the pin silently stops updating | Allow an optional `[...]` after the name, and preserve it |
| `requirements.txt` | `PHX>=1.57.7` | `PHX[all]>=<version>` |

Grasshopper does not need `[wufi]` to export WUFI XML: that path loads none of the optional
libraries, and no Grasshopper code imports `PHX.from_WUFI_XML`. `[all]` is still the right line,
because it keeps the installer correct if another extra is added later.

`honeybee_grasshopper_ph_plus` is installed by the same installer and has four scripts that run in
the Ladybug Tools Python with `from rich import print`:
`honeybee_ph_plus_rhino/phpp/read_phpp_data_room_ventilation.py`, `read_phpp_data_climate.py`,
`read_phpp_data_variants.py` and `phpp/bt_web/process_phpp_csv_data.py`. The installer copies that
repo from GitHub into the Ladybug Tools site-packages, and its requirements panel does not list
`rich`, so PHX is the only route found for it. That is not proof: the same scripts import `pandas`,
which is in neither the panel, PHX's dependencies nor `plotly`'s, so that Python gets packages some
other way that was not traced. If PHX is the only route, these fail on a fresh install once `rich`
leaves PHX (§1), even with `PHX[all]`. None uses rich markup: delete the four imports so they use
the builtin `print`, which is harmless either way. The first three also import `xlwings`,
`PHX.PHPP` and `PHX.xl`, which `PHX[all]` covers. Ship this before the PHX release.

Verify with a fresh install on macOS and on Windows. On Windows the installer runs pip with
`shell=True`, and the requirement string contains `>`; how `cmd.exe` treats that is untested here
and predates this change.

### 4.2 `openph-workspace`

`tools/write_native_reference_phpp.py` and `tools/set_surface_resistance_selectors.py` import
`xlwings` or `PHX.xl`, and the workspace gets `xlwings` only through its editable `phx`
dependency. Change `phx>=1.56.53` to `phx[phpp]>=1.60.0` (read, not run).

### 4.3 `ph-composer-skp`

- `planning/features/unscheduled/metr-export/DECISIONS.md` DM-06 and `PLAN.md` S1 say five
  libraries move to extras, including `pydantic`. The decision here is three to extras (`xlwings`,
  `openpyxl`, `lxml`), `rich` removed, and `pydantic` in the base list. Both rows need that
  correction.
- This costs the runtime nothing: `src/ph_composer/html/runtime/runtime.js:211-216` unzips the
  wheels named in the manifest's `wheel_order` and puts them on `sys.path`. It never reads a
  wheel's dependency metadata, which is also why the shipped `honeybee-core` wheel works without
  `honeybee-schema`.
- `tools/runtime/vendor.py` has no dependency-metadata check either (grep for `Requires-Dist`,
  `METADATA`, `importlib.metadata`: no hits).
- Its plan cites "PHX#157" as stage S1. Since the merge that means Part A of #157; the issue
  stays open afterwards for Part B.
- S2 as planned: pin the released PHX wheel in `vendor/wheels/` and the manifest, move the `phx`
  dependency group to the same version, re-measure the payload.

### 4.4 No change needed

| Repo | Why |
|---|---|
| `CarbonCheck` | Pins `PHX==1.39.1` with its own `xlwings`, `lxml` and `rich` pins. Use `PHX[all]` when it next bumps PHX; it is the only downstream user of `PHX.from_WUFI_XML` |
| `PH_Baseliner` | `PHX>=1.40.0`. Imports `PHX.xl` and `PHX.PHPP`, which need only `pydantic`; the caller supplies the `xlwings` connection |
| `ph-navigator` | Pins `PHX==1.55.0` and uses `PHX.from_HBJSON` only. Its image drops `xlwings`, `lxml` and `rich` when it next bumps |

## 5. Sequence

1. **`honeybee_grasshopper_ph`:** installer fix, `PHX[all]` panel line, both scripts,
   `requirements.txt`. **`honeybee_grasshopper_ph_plus`:** the four `rich` imports. Release both.
   Safe ahead of PHX because pip only warns on an unknown extra.
2. **PHX:** Part A, one PR, `bump:minor` → 1.60.0. The PR says `Part of #157`, not `Closes #157`.
3. **`honeybee_grasshopper_ph`:** the normal release workflow raises the pin to 1.60.0.
4. **`openph-workspace`:** `phx[phpp]`.
5. **`ph-composer-skp`:** correct DM-06 and S1, then S2.

## 6. Accepted risk

An installer file downloaded before step 1, run on a machine with no previous install, installs
PHX 1.60+ without `xlwings`. "Write to PHPP" then fails with the guard message from §3.2. Nothing
closes this: the old panel asks for `PHX>=1.57.7` with no upper bound. Existing installs that
upgrade keep `xlwings`, because pip does not remove a package that a newer release stops
requiring.

## 7. Part B: `honeybee-ph` import guards (absorbed from #110)

Let a caller build a "bare" PHX model (geometry and assemblies only, no HVAC, no certification
data) when `honeybee-ph` is not importable, instead of hitting an `ImportError`. Requested by
Ladybug Tools for Pollination. #110 was the sole record of this; it was merged into #157 on
2026-12-04 and its scope is carried here unchanged.

**Decided (Ed, 2026-12-04): no dependency-metadata change.** Pollination does not need
`pip install PHX` to skip `honeybee-ph`. It stays in the base list, so Part B is import guards
only and does not touch Part A's definition of "base". The one `honeybee-ph` distribution ships
`honeybee_ph`, `honeybee_energy_ph`, `honeybee_phhvac`, `honeybee_ph_utils` and
`honeybee_ph_standards`.

**To weigh at the go decision:** a resolved install always has `honeybee-ph`, so the guards only
help an environment built without dependency resolution (`--no-deps`, a vendored set).

**State:** Go given by Ed, 2026-12-04. Re-measured the same day (§7.1); the approach drafted below
is superseded by §7.2, which Ed's two decisions in §7.3 settle. There will be no `HAS_PH` flag.

**Scope as measured 2026-04-02 (re-measure before implementing):**

- 29 module-level imports from the three PH packages across 10 files in `PHX/from_HBJSON/`.
- About 54 runtime `.properties.ph` accesses across 6 files.

**Approach as drafted:**

- Conditional imports behind a `HAS_PH` flag in `PHX/from_HBJSON/_type_utils.py`.
- Guard at two levels: `create_project.py` (entry) and `create_variant.from_hb_room()`, where one
  `if` skips 15 PH-only `add_*` calls.
- `cleanup.py` already wraps the PH imports in `try`/`except`; change the re-raise to set the flag.
- `create_building.py:389` already models the pattern with `getattr(..., "ph", None)`.

**Relation to Part A:**

- No code overlap. Part B touches `PHX/from_HBJSON/` only; Part A touches none of it.
- Part A ships on its own PR. That PR says `Part of #157`, not `Closes #157`, so the issue stays
  open for Part B.
- `PHX/from_WUFI_XML/wufi_file_schema.py:9` imports `honeybee_ph_standards`, so the WUFI importer
  is outside Part B's "bare" path.
- Part B reuses Part A's guard-message pattern. A CI job that runs with `honeybee-ph` uninstalled
  would be its equivalent of `bare-install`.

### 7.1 Re-measure, 2026-12-04 (PHX 1.60.0)

**Tested**, in a clean Python 3.10 venv holding `honeybee-core`, `honeybee-energy`, `pydantic`,
`PH-units` and PHX 1.60.0 installed with `--no-deps` (so no `honeybee-ph`):

- `PHX.model.project`, `PHX.to_METr_JSON.metr_builder`, `PHX.to_WUFI_XML.xml_builder`,
  `PHX.to_PPP.ppp_builder` and `PHX.from_HBJSON.read_HBJSON_file` all import.
- `import PHX.conversion` fails at `PHX/from_HBJSON/create_project.py:11`
  (`No module named 'honeybee_ph'`). The converter is the only part of the lean path that needs it.
- `Multi_Room_Complete.hbjson` loads through `honeybee.model.Model.from_dict`. The model, its rooms
  and its materials have no `.properties.ph`; `.properties.energy` is there.
- A PHX project built by hand (one variant; then one variant with a zone, an opaque assembly and one
  wall component) is written by all three writers: METr JSON, WUFI XML and PPP. The writers need no
  work for a model that carries no spaces, HVAC or certification data.

**Read, not run:**

- 29 module-level imports from the PH packages across 10 files in `PHX/from_HBJSON/` (unchanged
  since April), and 67 `.properties.ph` accesses across 8 files, `PHX/conversion.py` among them.
- Only 3 of the 19 modules in `PHX/from_HBJSON/` have `from __future__ import annotations`. The
  rest name PH classes in signatures, so a guarded import alone ends in a `NameError` at import.
  `create_building.py` and `create_variant.py` also test PH classes with `isinstance`.
- `honeybee_ph_utils` ships in the same distribution and is not only "PH data":
  `face_tools.group_hb_faces` and `polygon2d_tools.merge_lbt_face_polygons` do the face merging
  (behind `_merge_faces` only), and `create_assemblies.py` and `create_building.py` import
  `color`, `iso_10077_1` and `aperture_psi_install` at module level.
- `PHX/from_HBJSON/create_geometry.py` imports nothing from the PH packages. It is the one
  converter module a bare path can reuse as it stands.
- No record of which output Pollination needs was found (this packet and #110 are the only
  mentions in PH-Tools).

**What this breaks in the drafted approach:**

- **A public contract now says the opposite.** `PHX.conversion.from_honeybee` (added 2026-08-14,
  #82; in `README.md`; two tests) raises `MissingHoneybeePhPropertiesError` when the model or a room
  has no `properties.ph`, and tells the caller to load honeybee-ph. That is exactly the case in
  which Part B wants a bare model. The April draft predates the facade.
- **"One `if` skips 15 PH-only `add_*` calls" does not hold.** `create_variant.from_hb_room` reads
  `properties.ph` before the first `add_*`, and the calls that are left (`add_building_from_hb_room`,
  assemblies, rooms) read PH data throughout. Guarding the existing converter means touching all 10
  files on the path every Grasshopper export runs, where each saved edit deploys into Rhino.

### 7.2 Design

A **separate bare converter**, not guards threaded through the existing one, reached
**automatically** through `from_honeybee` when honeybee-ph is not importable (§7.3).

- New module in `PHX/from_HBJSON/` that imports only `honeybee`, `honeybee_energy`,
  `ladybug_geometry`, `PHX.model` and `create_geometry`. The existing converter modules are not
  edited, so the Grasshopper export path and its tests do not move.
- `PHX.conversion.from_honeybee` keeps its signature. When honeybee-ph is not importable it builds
  the bare model through the new module and logs a warning that says so. When honeybee-ph is
  importable, nothing changes: the full converter runs, and a model or room without
  `properties.ph` still raises `MissingHoneybeePhPropertiesError` (that state means the extension
  failed to attach, not that the caller wants less).
- The one edit to existing code is `PHX/conversion.py`: it imports `create_project` at module
  level, so `import PHX.conversion` fails without honeybee-ph. That import moves inside
  `from_honeybee`.
- Options in the bare case: `group_components` applies. `merge_faces` needs `honeybee_ph_utils`, so
  it is not available; asking for it logs a warning and the faces stay unmerged.
  `merge_spaces_by_erv` and `merge_exhaust_vent_devices` have nothing to act on.
- The CLI entry points (`PHX/hbjson_to_*.py`) and `create_project.convert_hb_model_to_PhxProject`
  are the Grasshopper path and keep requiring honeybee-ph.
- The bare model holds: default project data; opaque assemblies from the honeybee-energy
  constructions (layer thickness, conductivity, density, specific heat); window types from the
  window constructions (U-factor, SHGC) with PHX's default frame; one variant; one zone per
  Honeybee room with its volume and floor area; opaque and aperture components with geometry and
  exposure from the boundary conditions; orphaned shades as shading components. Everything else
  (spaces, HVAC, loads and schedules, climate, certification, foundations, thermal bridges) stays
  at the PHX model defaults.
- "Bare PHX model" gets an entry in `context/UBIQUITOUS_LANGUAGE.md` before any name is chosen.

**Tests and CI:**

- In the normal test session: the bare converter on the reference HBJSON gives one component per
  exposed face and aperture, and each of the three writers accepts the result.
- A new CI job, the Part B equivalent of `bare-install`: `pip install .`, `pip uninstall -y
  honeybee-ph`, confirm no honeybee-ph package is importable, convert the fixture through
  `from_honeybee` and write METr JSON, WUFI XML and PPP. `bump-and-release` needs it.
- In a child process with the PH packages hidden: `import PHX.conversion` works and `from_honeybee`
  returns a bare model. The existing `tests/test_conversion.py` cases pass unchanged.

**Release:** new behaviour on a public function, so `bump:minor` (1.61.0), merged with a merge commit.
The PR says `Closes #157` only if the Grasshopper fresh-install row (§9) has been ticked by then.

**Docs:** docstrings in the `ph-docs` format, the README example, and the `context/PRD.md` scope
line. `docs/nav.yml` is untouched: the bare converter is the private module `_bare_project.py`, so no
public name was added.

### 7.3 Decisions (Ed, 2026-12-04)

| Question | Decision |
|---|---|
| How a caller gets the bare model | **Automatic.** `from_honeybee` builds it on its own when honeybee-ph is not importable. The explicit-function alternative (recommended at the time, on the grounds that it is purely additive) was not taken |
| Separate converter, or guards in the existing one | **Separate converter** (§7.2). The April draft, a `HAS_PH` flag and guarded imports through the 10 files, is dropped |

### 7.4 Implementation record (2026-12-04, branch `feat/bare-phx-model`)

- `PHX/from_HBJSON/_bare_project.py` (new, private): `convert_hb_model_to_bare_PhxProject(hb_model,
  _group_components=True)`. Imports only `honeybee`, `honeybee_energy`, `PHX.model`, `create_geometry`
  and `_type_utils`; reads no `.properties.ph`.
- `PHX/conversion.py`: `_missing_honeybee_ph_package()` imports the five packages and returns the
  first one whose `ModuleNotFoundError.name` is a honeybee-ph package; any other missing module
  re-raises. `from_honeybee` builds the bare model when it returns a name, and logs a warning naming
  it. `create_project` is imported inside `from_honeybee`; `conversion.create_project` stays
  reachable through a module `__getattr__`, which `tests/test_conversion.py` relies on.
- New CI job `no-honeybee-ph`, in `bump-and-release.needs`.

**Evidence** (saved logs, scratchpad `evidence/partb-stage-*.txt`):

- Gate: `1573 passed, 3 skipped, 1 deselected` (after the review fix); black `483 files would be left unchanged`; isort clean.
  `tests/test_conversion.py` unchanged and passing.
- The `no-honeybee-ph` job's steps, run locally in a Python 3.10 venv built from the branch with
  `pip uninstall -y honeybee-ph`: none of the five packages importable; `PHX.__file__` in
  `site-packages`; the warning `honeybee-ph is not importable (no module named 'honeybee_ph'):
  building a bare PHX model ...`; `Zones: 2, components: 8`; METr JSON 98527 characters, WUFI XML
  49092 characters, PPP 82564 bytes.
- Fixture `Multi_Room_Complete.hbjson`, ungrouped: zones `Room_4` and `Room_3` (133.1 m³, 24.2 m²
  each), 10 opaque components (12 faces less the 2 between the rooms), 5 apertures, 2 shades,
  4 assemblies, 1 window type. Gross envelope area equals the full converter's (266.2 m²).
- Each behavioural test was mutation-checked and every mutant was killed. The writer test only
  asserts that each writer returns output; it was not mutated.
- Review on #182 (Codex `gpt-6-astra`): round 1, 2 P1 (aperture exposure fixed in `ed6b630`; units
  declined as pre-existing, below); round 2 on `ed6b630`, no findings. After the cap, unreviewed:
  the test file moved to `tests/test_from_HBJSON/` to mirror the source layout, and a docs line in
  `docs/dev/exporter-patterns.md`.

**Where delivery departs from §7.2:**

- Window types take the full converter's no-PH frame (frame U-value equal to the U-factor, 0.1 m,
  no psi-values), so the written window U-value is the construction's U-factor.
- Assemblies also take the outermost material's solar absorptance and thermal emissivity, as the
  full converter does; both come from honeybee-energy and change the solar results.
- Assemblies are built only for constructions on envelope faces (the full converter also builds the
  ones on faces between rooms): 4 for the fixture where the full converter has 6.
- Component colours stay at PHX defaults; zones carry gross volume and floor area only (net volume
  stays 0).
- An aperture takes its exterior exposure from its own boundary condition (review on #182); the full
  converter leaves every aperture at the default `EXTERIOR`.
- Not fixed here (review on #182): `from_honeybee` does not normalize a live model's units, in the
  bare path or in the full one (a 10 ft cube gives 1000 m³ through `create_project` too). Only the
  HBJSON reader converts to metres. A follow-up for both paths.

### 7.5 Release record (2026-12-04)

- [#182](https://github.com/PH-Tools/PHX/pull/182) merged with a merge commit and the `bump:minor`
  label; PHX 1.61.0 on PyPI. Reviewed by `gpt-6-astra`, two rounds: two P1 findings, one fixed
  (aperture exposure in a `Surface` face), one declined as pre-existing (units, below), none in
  round two.
- **Checked against the published wheel:** a Python 3.10 venv holding `honeybee-core`,
  `honeybee-energy`, `pydantic`, `PH-units` and `PHX==1.61.0` installed with `--no-deps` (no
  honeybee-ph). `from_honeybee` on `Multi_Room_Complete.hbjson` logs the bare-model warning and
  returns 2 zones, 8 components, 4 assemblies and 1 window type; METr JSON (98,527 characters),
  WUFI XML (49,092 characters) and the PPP file all build.
- **Merged unreviewed, after the two-round cap:** the test file moved to `tests/test_from_HBJSON/`
  and one line in `docs/dev/exporter-patterns.md`. No package code.
- **Follow-up, fixed the same day in PHX 1.61.1** ([#185](https://github.com/PH-Tools/PHX/pull/185)): [#183](https://github.com/PH-Tools/PHX/issues/183).
  `from_honeybee` does not convert a live model's units to metres; only the HBJSON reader does.
  Reproduced on the full converter: a 10 ft cube gives a 1000 m³ zone. It predates Part B and
  applies to both converters, and a live model is what a bare-model caller passes in.
  `from_honeybee` now converts a model that is not in metres on a copy before either converter runs.
  Checked against the 1.61.1 wheel, with and without honeybee-ph: the cube gives 28.317 m³ and
  55.742 m², and the caller's model still reads Feet.

## 8. Decisions and open questions

Decided by Ed, 2026-12-04:

| Question | Decision |
|---|---|
| Drop `rich` or make it optional | Drop it. `wufi = ["lxml"]` |
| The name `wufi` (it covers reading WUFI XML only) | Keep `wufi`. The docs state plainly that writing needs no extra |
| Does #110 move `honeybee-ph` out of the base list | No. Import guards only (§7) |
| #157 and #110 | Merged into #157; #110 closed |

Decided by Ed, 2026-12-04 (later the same day): **go for Part B.**

The two Part B design decisions are in §7.3. Nothing is open.

## 9. Acceptance

All rows met as of 2026-12-04. The first five are ticked with their evidence on #157; the last was run by
hand.

- `pip install PHX` installs none of `xlwings`, `openpyxl`, `lxml`, and converts a fixture
  HBJSON to METr JSON (the `bare-install` CI job).
- `pip install "PHX[all]"` installs today's set plus `openpyxl` and minus `rich`;
  `python -m pytest tests/` passes unchanged.
- `import PHX.from_PHPP` works on `pip install "PHX[phpp]"` alone, and `tests/test_from_PHPP`
  passes there (the `phpp-only` CI step).
- Calling a PHPP or WUFI-import path without its extra raises an `ImportError` naming the extra.
- `rich` appears nowhere in `pyproject.toml` or `PHX/`.
- A fresh Grasshopper install from the updated installer writes to a PHPP, on macOS and Windows.
  **Confirmed by Ed on both, 2026-12-04.**

## 10. Part A delivery record (2026-12-04)

| Step (§5) | Repo | PR | Result |
|---|---|---|---|
| 1 | `honeybee_grasshopper_ph` | [#102](https://github.com/PH-Tools/honeybee_grasshopper_ph/pull/102) | Merged; released as Honeybee-PH v1.44.1. The released `hbph_installer.ghx` asks for `PHX[all]>=1.59.4` |
| 1 | `honeybee_grasshopper_ph_plus` | [#12](https://github.com/PH-Tools/honeybee_grasshopper_ph_plus/pull/12) | Merged; released as Honeybee-PH+ v1.9.1 |
| 2 | `PHX` | [#180](https://github.com/PH-Tools/PHX/pull/180) | Merged with a merge commit and the `bump:minor` label; PHX 1.60.0 on PyPI |
| 3 | `honeybee_grasshopper_ph` | none (release workflow) | Honeybee-PH v1.44.2 released, **pin not raised**: still `PHX[all]>=1.59.4` (see below) |
| 4 | `openph-workspace` | [#24](https://github.com/Open-PH/openph-workspace/pull/24) | Merged: `phx[phpp]>=1.60.0`, `uv.lock` regenerated |
| 5 | `ph-composer-skp` | [#667](https://github.com/ph-composer/ph-composer-skp/pull/667) | Merged: DM-06 and S1 corrected. S2 (pin the wheel, re-measure the payload) belongs to that repo's METr-export packet and was not started |

**Checked against the published wheel** (clean Python 3.10 venvs, macOS):

- `pip install PHX==1.60.0`: none of `xlwings`, `openpyxl`, `lxml`, `rich` importable. `import PHX.from_PHPP`,
  importing `PHX.from_WUFI_XML.read_WUFI_XML_file` and running `PHX/hbjson_to_phpp.py` each raise an
  `ImportError` that names the extra.
- `pip install 'PHX[all]==1.60.0'`: `xlwings`, `openpyxl` and `lxml` present, `rich` absent; both
  import paths load. With `pytest` added, `python -m pytest tests/` gives 1559 passed, 3 skipped,
  1 deselected.

**Other consumers, swept 2026-12-04:** every repo under `00_PH_Tools` was searched for imports of
`rich`, `lxml`, `xlwings` and `openpyxl`. Outside the repos in the table, each hit declares the
library itself (`PH_ADORB`: `rich`; `ph-navigator-v2`: `openpyxl`; `CarbonCheck`: its own pins against
PHX 1.39.1) or uses `openpyxl`, which PHX never installed (`phx-phpp-bridge`, `PH-Demonstrator`).
Nothing else needed a change.

**Where delivery departed from this plan:**

- §4.1 said none of the four `honeybee_grasshopper_ph_plus` scripts used rich markup. Three did, for one
  `[bold green]` message each. That message is now plain text.
- §5 step 3 did not raise the pin. The release workflow read PyPI's JSON API about a minute after the
  1.60.0 upload and got 1.59.4. A fresh install still resolves `PHX[all]` to 1.60.0, and the next
  Honeybee-PH release raises the pin on its own.
- The lean-path test (`tests/test_optional_dependencies.py`) also builds PPP and also asserts `rich` is
  not loaded.
- The `phpp`-only CI step is two steps: the import check runs outside the checkout against the
  installed wheel, the tests run from the checkout.
- On macOS `xlwings` depends on `appscript`, which depends on `lxml`, so `PHX[phpp]` brings `lxml`
  there. `phpp` without `lxml` is proven on Linux (CI) only.
- PHX's CI reads a PR's labels only from a `Merge pull request` commit, so a squash merge would have
  released a patch. #180 was merged with a merge commit.

**Follow-ups filed, not fixed** (both predate this work, both in `hbph_installer.ghx`):

- [honeybee_grasshopper_ph#103](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/103): the
  installer never reads pip's exit status, so a failed extra can be reported as success when PHX itself
  is already installed.
- [honeybee_grasshopper_ph#104](https://github.com/PH-Tools/honeybee_grasshopper_ph/issues/104): on
  Windows a requirement containing `>` goes through `cmd.exe` unquoted. Read from code, not run. The
  Windows fresh install passed (2026-12-04), which shows the install works there; it does not show
  whether the minimum version reaches pip on an upgrade, so the issue stays open.
