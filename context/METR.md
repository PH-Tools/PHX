# METr — the app, how to test our JSON in it, and what we have learned

METr (https://metr.c3rro.com, built by C3rro, version seen: front end `1.92` / back end `2.74`)
is Phius's browser replacement for WUFI-Passive. PHX writes its JSON in `PHX/to_METr_JSON/`
(structure: `docs/dev/exporter-patterns.md` § METr JSON Exporter).

Read this before debugging METr output, so the investigation isn't repeated. Add to it as
facts are confirmed. Open bugs and their status belong in `planning/STATUS.md`, not here.

## 1. Test loop: `scripts/metr/metr_web.py`

The PHX launcher runs METr in headless Chromium. It loads local files, calculates every case
and saves the results and screenshots without putting a window on the desktop.

```bash
uv run scripts/metr/metr_web.py model.json            # load, calculate, save
uv run scripts/metr/metr_web.py model.json --no-calc  # only check that the file loads
```

Each run saves in a new folder, `~/.phx-metr/results/<time>_<file name>/` (`--out` changes the parent folder).
Nothing is overwritten or deleted, so clear old folders by hand:

| File | Holds |
|---|---|
| `results.json` | The six main results per case, in SI and IP |
| `case<N>_status.txt`, `case<N>.png` | METr's Status and Results panels, with its warnings, and a screenshot |
| `projectJSON.json` | METr's in-memory model after the last case (§2), ready to diff against our file |
| `failed_status.txt`, `failed.png` | The page when a file failed |

- **Sign-in.** Both modes use `~/.phx-metr/browser-profile/` (`PHX_METR_HOME` moves the folder).
  If the session is unavailable, a background run prints `SIGN IN NEEDED` and exits with code 3.
  Tell the user before opening a window and wait for their go-ahead. For manual sign-in or a
  requested live review, add `--headed`. That run waits up to 300 seconds for sign-in
  (`--sign-in-wait S`) and continues with the files. Subsequent runs default to headless again.
- **Never commit the profile or a client's results.** The script refuses a folder that git would track.
- **One run at a time.** A second run stops with a message, because both would use the same profile.
- **Exit codes:** 0 passed, 1 a file failed, 2 bad arguments, 3 nobody signed in.
- A three-case test model takes about 2.5 minutes. The script waits after a load, because METr's server
  sometimes answers an immediate shading calculation with an empty reply.

METr keeps showing the previous case's results until the new case is calculated. The script clears the
stored results first and reads each case's own record (`lVariant[i].PHIUS.lCase[0].SR`), so it cannot
report one case's results as another's. Do the same when reading METr by hand.

METr re-centers on the origin only the case that is open when a file loads: case 1 for a PHX export, or the
case that was open when METr saved the file. Position changes the results slightly, so identical cases can
differ (155.39 and 155.67 cooling demand on one test model), and so can the same case after a save and
reload (487.29 and 485.08 on another; checked 2026-12-22). That is METr, not the exporter.

### Custom METr checks

For a UI check beyond the command's options, import `metr_web` from `scripts/metr/` with the
same Playwright version as the launcher. Reuse its profile lock, sign-in check and headless
browser. Use Playwright page actions and screenshots for inspection, including on retries.

```python
import metr_web

with metr_web.browser_session() as context:
    page = context.new_page()
    metr_web.open_file(page, model_path, [])  # model_path is a pathlib.Path
    # Inspect the loaded model here. The context closes on exit.
```

### Why not an agent's own browser

Project › Locally › Load opens a `confirm()` ("Store & Sync in the cloud is not checked…"). METr arms its
file reader only when the answer is OK.

- **The Claude app's built-in browser** answers Cancel to every `confirm()` that an agent's click causes,
  so Load does nothing (checked 2026-12-22). It is a rule of that browser, with no setting. Do not
  override `window.confirm` to get around it.
- **Claude in Chrome** needed a page patch and a tab kept in front, and stopped working in Vivaldi on
  2026-12-22 (the tab group was lost after every call).
- **Ticking "Store & Sync in the cloud"** skips the question, but it is a cloud-storage setting. Never
  tick it for a client model.

Playwright, which the script uses, can answer the dialog. The script answers OK to that one question and
cancels any other.

## 2. Reading METr's in-memory model

- `window._c3r_` is the app object. `_c3r_.projectJSON` is the parsed, live model, the same
  shape as our file plus METr's own additions. `_c3r_.def` (about 1,588 entries) looks like the
  field defaults/definitions. Not explored yet.
- After a load, the original file is still readable in the page:
  `await document.querySelector('input[name=own]').files[0].text()`.
- Tool output is truncated at roughly 1–2 kB, so **diff inside the page** and return only the
  diff, in slices. The recursive diff used 2026-10-24 normalized array indices to `[]`, then
  bucketed paths into missing / added / changed with a count and one example each. Rebuild it
  from that description when needed.

### Field definitions: `_c3r_.def`

`_c3r_.def[<key>]` defines a field: `n` is the UI label, and `sel` is the option list as
`[code, label, …]`. Search it by key to decode any enum before guessing. Device-type rules
live in `def.tHdev.sel[…][2]`: `refQ` lists the allowed reference quantities, and `refED`
lists the allowed norm references per type.

**Enums do not match WUFI's.** PHX carries WUFI codes in the model, so the METr writer has to
translate each one.

| METr `refED` | Label | Value field read |
|---|---|---|
| 1 | Use | `enDrU` |
| 2 | Day | `enDrD` |
| 3 | Year | `enDrY` |
| 4 | CEF | `CEFef` |
| 5 | Use | `enDrU1` |
| 6 | Year | `enDY` |
| 7 | Year | `enDrU2` |
| 8 | Use | `enDrU`, `EFGas` |
| 9 | CEF (gas) | `CEFGas` |

For the fridge-type devices (refrigerator, freezer, fridge/freezer combo) METr allows
`refED` ∈ {3 Year, 2 Day}, and WUFI's `ReferenceEnergyDemandNorm` codes them 1 = Day,
2 = Year (verified in WUFI-Passive 3.6, 2026-10-24). The writer translates these for the
fridge types.

**WUFI's norm code is an index into each device's own dropdown**, so its meaning depends on
the device (honeybee-ph `default_elec_equip.py`): dishwasher 2 = Year, washer 2 = Year,
dryer 2 = CEF, fridge types 1 = Day, cooktop 1 = Use.

**METr narrows `refED` by calc scope.** In the Phius scope (`calcScope` 4, checked in the UI
2026-10-24):

| Device | Allowed `refED` | Notes |
|---|---|---|
| Dishwasher | 7 Year only | Hardcoded 7 is correct |
| Washer | 6 Year only | Hardcoded 6 is correct |
| Dryer | by `tDryer`: 1/2/3 → 3 Year (+ `rDamp 0.5`), 4/5/7 → 4 CEF, 6 → 9 CEF (gas) | Mapped from `dryer_type`, matching METr's own saves per type (2026-10-24, [#160](https://github.com/PH-Tools/PHX/issues/160)). METr does not reset `refED`/`rDamp` when the type is switched in the UI, so a hand edit can leave stale values |
| Fridge / freezer / combo | 2 Day or 3 Year | The only real choice; mapped from the model |
| Cooktop | none (kWh/use) | Type comes from `tCook`: 1 Electric coil, 3 Induction, 2 Gas |

The nested `refED` lists in `def.tHdev` appear to be per calc-scope group (compare the
`defVal` groups `[3,5,6]`, `[7,8]`, `[9,10]`), not per `refQ`. That is unconfirmed, so check in
the UI before relying on it.

### Home device comment (`Com`)

A METr home device has no name field, only `Com`. The writer sends the device's comment, or its display name
when the comment is blank, or "default" when both are
([#234](https://github.com/PH-Tools/PHX/issues/234)). The WUFI writer does the same in `Comment`, and leaves
it blank when both are. Honeybee-PH's standard devices (`phius_default()`, `phi_default()`) carry the literal
comment "default". Both writers treat exactly that string as blank, so those rows show the device's name (for
example "Kitchen dishwasher"). The rule is `PhxElectricalDevice.comment_or_display_name`; the model keeps the
comment as it was read.

### Ventilation Room quantity (`lRoom[].quantity`)

METr multiplies the airflow of a row (`dVFrSup`, `dVFrEx`) by its `quantity`: one row of 3 × 90 m³/h, three rows of
1 × 90 and one row of 1 × 270 gave the same results, and 1 × 90 gave others. The `area` of the row changed no result
(30 or 90 m²). Checked 2026-12-29 on a synthetic one-Case model. A row describes one room, so PHX writes the area of one
room too, and a row merged by ventilator has the sum of quantity × area
([#511](https://github.com/PH-Tools/PHX/issues/511)). From an HBJSON, the Zone's floor area (`flAreaZ`) is
the sum of quantity × area and its net volume (`netVolZ`) the sum of quantity × volume. The lighting rows (`lLight[]`)
and the person rows (`lPersZ[]`) have no quantity, so they have the share, area and occupants of all the rooms
([#512](https://github.com/PH-Tools/PHX/issues/512)). How METr calculates with these rows was not checked.

### Certification program (`certCri`)

`def.certCri` (METr v1.98/2.75, read 2026-12-16,
[ph-composer-skp#773](https://github.com/ph-composer/ph-composer-skp/issues/773)). PHX's
`PhiusCertificationProgram` uses the same codes, and the writer sends the value unchanged, both at
the top level and in each `lCase` row.

| `certCri` | METr label | PHX |
|---|---|---|
| 1 | Default Standard | `DEFAULT` |
| 2 | PHIUS+ 2015 | `PHIUS_2015` |
| 3 | PHIUS+ 2018 | `PHIUS_2018` |
| 4 | Italian | `ITALIAN` |
| 5 | PHIUS+ 2018 Core | `PHIUS_2018_CORE` |
| 6 | PHIUS+ 2018 Source Zero | `PHIUS_2018_ZERO` |
| 7 | PHIUS CORE 2021 | `PHIUS_2021_CORE` |
| 8 | PHIUS ZERO 2021 | `PHIUS_2021_ZERO` |
| 9 | PHIUS CORE 2024 | `PHIUS_2024_CORE` |
| 10 | PHIUS ZERO 2024 | `PHIUS_2024_ZERO` |

WUFI-Passive stops at 8, so 9 and 10 are METr-only: the WUFI writer sends 7 and 8 instead
(`docs/dev/exporter-patterns.md` § Target-only enum values). A PHX export with 9 or 10 has not yet
been loaded in METr.

### Climate name (`n`, `nCli`)

Both keys sit in `cliLoc` and are labelled "Name" (`def.n`, `def.nCli`: "Informational only").
The Passive House climate form shows `n` under Climate (front-end chunk `FCliPH`, METr
v1.98/2.75, read 2026-12-16); no climate form in that bundle reads `nCli`. The writer sends
`PhxClimate.display_name`, the honeybee-ph `Climate` name, to both. With no name it sends
"User defined" and "Not defined", as METr does. honeybee-ph names a Climate "New York" when none
is given, so a model with the default Climate shows that name. WUFI's project XML has
no field for the climate name ([#43](https://github.com/PH-Tools/PHX/issues/43)).

### Space conditioning target data (`selSpCtD`)

`def.selSpCtD` (METr v1.98/2.75, read 2026-12-16,
[ph-composer-skp#781](https://github.com/ph-composer/ph-composer-skp/issues/781)): 1 Calculate from
climate data, 2 User defined. The writer sends 1 when `ph_selection_target_data` is 1 and 2 for
anything else, so a file without the choice exports as before. The WUFI writer passes the number
through as `PH_SelectionTargetData`. Only 2 (User defined) has been seen in a WUFI-saved file; what
WUFI-Passive does with 1 is not checked.

On load METr copies `selSpCtD` and the four limits from `cliLoc` into each `PHIUS.lCase` row that
lacks them, so `cliLoc` is the only place PHX writes them. Under 1, the Target data tab (chunk
`FcaseTD`) sends these to METr's server (`C3_TargetD`) and shows the limits that come back:

- from the case: `certCri`, `bCatResnR`, `tOccNRes`, `nCombMat`, `nUnits`, `nFloor`, `pECO2`
- summed over the case's zones: floor area, net volume, bedrooms, occupants, component area
- from `cliLoc`: `cliZUS`, `hNN`, `TMo`, `dewPMo`, `gRadMo`, `hDegDays65`, `cDegDays50`, `elPrice`

| Key | Stored unit | In HBJSON | Source (Phius 2024 Guidebook, Appendix A) |
|---|---|---|---|
| `hDegDays65` | °C·day (°F·day × 5/9) | no, written `NaN` | ASHRAE Handbook - Fundamentals 2021 |
| `cDegDays50` | °C·day (°F·day × 5/9) | no, written `NaN` | ASHRAE Handbook - Fundamentals 2021 |
| `elPrice` | $/kWh | no, written `NaN` | Marginal price by state or province |
| `gRadMo` | kWh/m² per month | yes, written | Meteonorm |

`aGlobRad` ("Sum of monthly global radiation") is not sent, and no form in that bundle reads it, so
the writer leaves it at 1150. METr's own climate database fills the degree days and the price when a
station is picked there.

Honeybee-PH and PHX carry no degree days or electricity price, and will not
([#245](https://github.com/PH-Tools/PHX/issues/245), decided 2026-12-24). The writer still sends 1 when
the model asks for it, and logs one warning per Variant with 1: pick the climate station in METr, or set
the target data to User defined and enter the limits.

**Still to be checked:** a PHX export with 1 has not been loaded in METr. What METr shows for such a
file, and whether it returns any limits with the degree days and the price blank, is unknown.

### Mixed (inhomogeneous) layers

A layer with exchange materials carries three extra keys. Shape taken from Ed's hand-built
`15_METr/With-Exchange-Materials.json`, 2026-10-24:

```json
{"thick": 0.18415, "idMat": 16,
 "lExDivH": [0.18415, 0.0381, 0.3683, 0.0381, 0.18415],   // column widths [m]
 "lExDivV": [],                                           // row heights [m]; [] = one row
 "lExMat":  [[1, 0, 15], [3, 0, 15]]}                     // [column, row, idMat], exchange cells only
```

- Cells holding the layer's own material are not listed. `idMat` must be in `lMaterial`.
- This matches PHX's `PhxLayerDivisionGrid` (`cell.column`, `cell.row`, 0-based from top-left)
  and the WUFI writer's convention of dropping a single row or column.
- On load METr adds `tAss`, `inh`, `U`, `U6946` and `partRes`
  (`{tRes, tRes6946, U, U6946, inh}`). `tRes` is the homogeneous value and `tRes6946` is
  ISO 6946 with the mix. Our `tRes` is ignored and recomputed.

### Specific heat capacity (`shCapZ`)

METr calculates with `val[iV]` and does not use `sel`, which is only the option it shows. `iV` is the position of the
option in `def.shCapZ.psel.sel`, and picking an option in the Zone form changes `sel` and `iV` but no value. Checked
2026-12-29 on a synthetic one-Case model (front end v1.98, [#524](https://github.com/PH-Tools/PHX/issues/524)):

| Option | `sel` | `iV` | Active value (Wh/m²K) | Cooling demand (kWh/m²yr) |
|---|---|---|---|---|
| Lightweight | 1 | 0 | 60 | 556.15 |
| Mixed | 2 | 1 | 132 | 552.26 |
| Massive | 3 | 2 | 204 | 548.64 |
| User defined | 6 | 3 | 150 | 551.33 |

`sel` 3 with `iV` 0 gave the Lightweight result, so PHX exports before this fix calculate every Zone with 60. `sel` 3
with 150 in `val[2]` gave the User defined result: METr takes a value that is not the standard one of its option. PHX
writes the Zone's own value in the active slot, as the WUFI writer does.

### Opaque shading (`shadeC`)

`def.shadeC` is "Shading reduction factor" (0 to 1), on the Surface tab of an opaque component: "An additional, constant,
average shading factor on the surface. For vented attics, use the absorption, emissivity, and shading factors of the roof
above." 0 is fully shaded. `otherShadeC` and `shadeSumC` are other fields, for windows, and typing a value in the Surface
tab does not change them. The writer sends `PhxComponentOpaque.opaque_shading_factor`
([#590](https://github.com/PH-Tools/PHX/issues/590)).

Checked 2026-12-31 (METr v1.98/2.75) on a synthetic one-Case model with a made-up climate and three walls on one plane:

| Factors of the three walls | Heating demand (kWh/m²yr) | Cooling demand (kWh/m²yr) | Cooling load (W/m²) |
|---|---|---|---|
| 1, 1, 1 | 42.55 | 24.06 | 3.39 |
| 1, 0, 0.4, typed in METr | 43.76 | 22.83 | 3.09 |
| 1, 0, 0.4, from the PHX export | 43.76 | 22.83 | 3.09 |

The three values were still on the right walls after a save and a reopen.

### Assembly Assignment (`tAss`)

`tAss` is the Assignment dropdown on Shared objects > Building elements > Assemblies (METr
v1.98/2.75, [#189](https://github.com/PH-Tools/PHX/issues/189)): 1 Outer wall (default),
2 Flat roof, 3 Inclined roof, 4 Floor down to outer air, 5 Inner wall, 6 Floor, 7 Ceiling,
8 Slab on ground, 9 Wall to ground. The dropdown order is not the value order.

- Observed effect: the Assemblies panel picks the films for its displayed U-value by it.
  Components carry their own `Rsi`/`Rse`; on one fixture their U-values and METr's data-check
  result were identical with and without it. Annual results were not compared (no available
  fixture completes a METr calculation), so "display only" is unverified there.
- The writer derives it from the opaque components that reference each assembly by
  `assembly_type_id_num` (the `idAssC` it writes; `face_type` × `exposure_exterior`; shades
  excluded). Exposures other than outdoor and ground count as
  interior. A roof polygon at or under 2:12 tilt is a Flat roof, steeper is Inclined.
- Mixed use: each polygon votes its area across all variants, largest total wins, ties go to
  the lower `tAss`. The largest-area rule matches the PHPP U-Values selectors (#118); their
  tie-break differs (enum order). Unused assemblies write 1.
- The face-type/exposure mapping is from METr's labels; METr's behaviour per value was checked
  only for 1, 2 and 8.

### Cross-Segment shared boundaries (`idEC` = `1` vs `-3`)

When two Building Segments share a `Surface` face pair, `PHX.from_HBJSON` resolves the exterior
exposure and Variant emission from each Segment's `is_certified` flag
(`honeybee_ph.bldg_segment.BldgSegment.is_certified`, `honeybee-ph >= 1.33.100`,
[#257](https://github.com/PH-Tools/PHX/issues/257)):

- **Default / missing / `None` resolves to `True` (certified):** every Building Segment is in
  certification scope unless explicitly marked `is_certified = False`. **Intentional behavior
  change:** legacy multi-Segment HBJSON files without `is_certified` (or with `is_certified: null`
  from `honeybee-ph 1.33.92`) now default to certified (`idEC = 1`) rather than `-3`.
- **Both Segments certified (`is_certified = True`, default):** both Segments export as
  Variants/Cases, and their shared `Surface` faces export `idEC = 1` (`OuterAttachment = 1`,
  matching `idIC = 1` / `Zone 1`). METr excludes components with `idIC == idEC` from Visualized
  Components totals and Target data envelope area, and WUFI-Passive treats them as inner partitions
  (excluded from envelope area, airtightness envelope area, annual demand, and peak loads).
  `PhxComponentOpaque.is_inner_partition` marks these components and excludes them from
  `PhxBuilding.get_total_gross_envelope_area()` as well as PHPP and PPP envelope surfaces.
- **Non-certified Segment (`is_certified = False`):** modeled conditioned non-certified neighboring
  Segment — **omitted as a Variant/Case** (no WUFI/METr Case emitted) and excluded from Project-level
  libraries (opaque Assemblies, Window Types, Shade Types, Utilization Patterns, and
  `DwellingOccupancyIndex`), so `variant_index` stays sequential (`1, 2, ...`) over certified
  Variants only. It contributes only:
  1. Inter-Segment shading (`<OtherSegment> Shading`) onto certified Variants, only when
     `shade_between_segments` is on, and
  2. Shared `Surface` faces on touching certified Variants exporting with `idEC = -3`
     (`"Space with the same inner conditions"`), keeping those Faces in Visualized Components
     totals, Target data envelope area (`A_env`), and airtightness (`q50` weighting and `n50`).
  Child Apertures unconditionally inherit their host Component's resolved exterior exposure (`-1`,
  `-2`, `-3`, `1`, or `2+` for `PhAdditionalZone`).
  If a non-empty Model has zero certified Building Segments (all `is_certified = False`),
  `convert_hb_model_to_PhxProject` raises `ValueError`.
- **Distinction vs. `PhAdditionalZone`:** `PhAdditionalZone` is a face-level boundary condition for
  unsimulated unconditioned/semi-conditioned adjacent spaces (garage, attic, crawlspace) with a
  temperature reduction factor (`ZoneType.ATTACHED`, `idEC = 2+`), whereas
  `BldgSegment.is_certified = False` models a conditioned non-certified neighboring Segment.
- When `_merge_faces=True`, `cleanup.merge_rooms` separates certified-boundary `Surface` faces from
  other faces before `group_hb_faces` so coplanar faces bordering certified and non-certified
  neighbours never merge.
- `add_building_from_hb_room` aligns `room_ph_prop.id_num` with the Variant's simulated `PhxZone.id_num`
  (`1` per Variant, matching variant-scoped `IdentityNamespaces.ZONES`) instead of `new_variant.id_num`,
  so Variant 2+ components reference `idIC = 1` / `InnerAttachment = 1` and match `lZone[0].id = 1`.

### Inter-Segment shading (`<OtherSegment> Shading`)

Off by default since 2.0 (on, with no setting, in 1.61.31 to 1.x): PHX cannot tell neighboring parts of
a site from versions of one building ([#312](https://github.com/PH-Tools/PHX/issues/312)). With
`shade_between_segments` on, `PHX.from_HBJSON.create_project` adds each
other Segment's exterior (`Outdoors`, non-`AirBoundary`) Faces to each exported certified Variant as
one opaque shading `PhxComponentOpaque` per qualifying other Segment (`idIC = -1`, `idEC = -1`,
`idAssC = -1`), named `"<OtherSegment> Shading"` (`create_shades.add_other_segment_shades_to_variant`):

- Includes both certified and non-certified (`is_certified = False`) other Segments, even though
  non-certified Segments emit no Variant/Case of their own.
- Includes `Wall`, `RoofCeiling`, and `Floor` Faces (such as overhanging soffits) with an `Outdoors`
  boundary condition, using unpunched face geometry (preserving true geometric holes without punching
  window apertures).
- Excludes each Variant's own Faces as well as `Surface` (internal, shared between Segments, or
  shared with a third Segment), `Ground`, `Adiabatic`, `PhAdditionalZone`, and `AirBoundary` Faces.
- Skips any other Segment that has zero qualifying exterior Faces (such as a fully below-grade
  Segment). Kept separate from `Model.orphaned_shades` so user-tagged shades never merge into
  inter-Segment shading.
- Single-Segment Models are unchanged by the setting.
- `PhxComponentOpaque` classification helpers (`is_above_grade_wall`, `is_below_grade_wall`,
  `is_above_grade_floor`, `is_below_grade_floor`, `is_roof`) return `False` when `is_shade` is `True`,
  keeping shading components out of wall, roof, envelope-area, and airtightness totals.

### DHW piping calculation method (`cmpW`)

METr's "Calculation method individual pipes" keeps WUFI's numbering but offers only 1
Simplified individual pipes and 3 Hot water piping calculator (unit method); any other value
shows blank ([#187](https://github.com/PH-Tools/PHX/issues/187), confirmed on a METr-saved file
2026-12-05). The METr writer writes 1 for PHX method 1 and 3 for methods 2, 3 and 4 (4, the
floor method, is the PHX default); `pdW` follows the written value. The WUFI writer passes all
four through unchanged. Method 2 (simplified hot water piping calculator), which HBJSON can set
since [#194](https://github.com/PH-Tools/PHX/issues/194), writes 3 with a warning: METr has no
equivalent, and 3 keeps the drawn piping tree in use.

### Hot water fixture effectiveness (`sfeW`, `hwfeW`)

`sfeW` is the selection (1 Standard flow, 2 Low flow, 3 User defined) and `hwfeW` the number;
a METr-saved file with User defined and 0.1234 holds `sfeW: 3`, `hwfeW: 0.1234`
([#193](https://github.com/PH-Tools/PHX/issues/193)). PHX defaults to Low flow. Both writers
take the number from `PhxRecirculationParameters.fixture_effectiveness`: 1.0 for Standard
flow and 0.95 for Low flow (the numbers WUFI-Passive saves), the user value for User
defined. What METr itself expects in `hwfeW` under selections 1 and 2 is not checked.

### Ventilator coverage (`cHWCVHD`)

METr has no per-device ventilation coverage. A METr-saved file with two ventilators in one
system holds `uHWCVHD [F, F, F, true, F, F]` and `cHWCVHD` all `null` on both; the "Space
ventilation" column of the system's coverage table stays empty. A room names its unit
through `idVUnit`. The writer sends a ventilator's `cHWCVHD` as six `null`s, so a unit that
serves no Space differs from a serving one only in having no room that points at it
([#213](https://github.com/PH-Tools/PHX/issues/213)).

### Zone coverage (`lZoneCover[].cHWCVHD`)

A system's `lZoneCover` entry is `{idZone, cHWCVHD}` with 6 values in the device order
(heating, DHW, cooling, ventilation, humidification, dehumidification). The front end never
reads any other key: in bundle `index-BfPtcLzv.js` (2026-12-06) only the `FHVAC` / `FHVACPH`
chunks touch `lZoneCover`, and their `createLC()` rebuilds every entry as six `null`s, copying
values only from an old entry's `cHWCVHD`. The coverage table is hidden when the project has
one zone and one system (`oneZoneOneSys()`). PHX wrote `czHCVHD` with 5 values until
[#219](https://github.com/PH-Tools/PHX/issues/219), which METr dropped. The writer now sends
`cHWCVHD` with the model's five fractions and `null` for DHW (PHX and WUFI have no DHW zone
coverage; `null` is what METr creates). Not checked: METr results with non-null zone coverage
loaded from a PHX export, since earlier exports effectively ran on all `null`s.

### Heat pumps (`tHP`)

`def.tHP`: 2 Combined, 3 Heat pump (annual COP), 4 Heat pump – rated monthly COP,
5 HPWH (EF) inside, 7 HPWH (UEF) inside. Several keys share a UI label, so check by loading
a probe file rather than by label. For `tHP 3`, checked 2026-10-24:

| UI field | Key METr reads | Not it |
|---|---|---|
| Annual heating coefficient of performance (COP) | `aCOPHP` | `aCOP` (a separate "Annual COP" field) |
| Total system performance ratio of heat generator | `tSysPHP` | `pHGHP` (same label, still flagged empty) |

When either is missing, Status shows "No data or invalid format" for it, and no results
appear. The writer has set both since 2026-10-24. Monthly (`tHP 4`) and HPWH (`tHP 5`)
keys are not yet checked this way.

### Boilers (`typeDev` 3)

Observed in METr on 2026-12-24, by loading a PHX export with a fossil and a wood boiler and reading the
device forms and `_c3r_.def` ([#296](https://github.com/PH-Tools/PHX/issues/296),
[#396](https://github.com/PH-Tools/PHX/issues/396), [#412](https://github.com/PH-Tools/PHX/issues/412)).

Both kinds read their location from the same key, but the solar fraction from different ones (found by loading
a different value in each key):

| Key | Boiler | Label | Writer |
|---|---|---|---|
| `inTEnv` | Both | Within thermal envelope | `in_conditioned_space` |
| `solFrB` | Fossil | Solar fraction for space heating | `solar_fraction`, `NaN` when blank |
| `solFCHP` | Wood | Solar fraction for space heating | `solar_fraction`, `NaN` when blank |

A boiler's form does not read `inCondSp`: with only that key, the box is not ticked. The writer still sends
it, as for every device. How much `inTEnv` changes METr's results was not measured. Honeybee-PH has no solar
fraction for a boiler, so an HBJSON never sets one; a WUFI XML import does.

Read on the wood boiler's form. The writer also sends `mPowB` for a fossil boiler:

| Key | Label | Writer |
|---|---|---|
| `mPowB` | Rated heating capacity [kW] | `rated_capacity` |
| `uHbcB` | Useful heat output per basic cycle [kWh] | `useful_heat_output` |
| `avPowB` | Average power output of the heat generator [kW] | `avg_power_output` |
| `psRunB` | Power consumption stationar run [W] | `power_stationary_run` |

METr has no key for the model's `power_standard_run`, so it is not written.

### District heat (`typeDev` 4)

Observed in METr on 2026-12-24, by loading a PHX export and reading the device forms and `_c3r_.def`:
`eCarrDH` uses the same codes 1 to 10 as WUFI-Passive ([#297](https://github.com/PH-Tools/PHX/issues/297)).
The codes are in `docs/reference/wufi-xml-schema.md`.

| Key | Meaning | Writer |
|---|---|---|
| `eCarrDH` | Energy carrier | `energy_carrier`, 1 when there is none |
| `solFrDH` | Solar fraction, space heating | `solar_fraction`, 0 when blank |
| `uFTrSDH` | Utilization factor of the heat transfer station | `util_factor_of_heat_transfer_station` |

### User defined heater (`typeDev` 7)

Read from `def.typeDev`, `def.selES`, `def.selPdi` and the front-end chunk `FHVACdevPH` (METr
v1.98/2.75, 2026-12-16, [ph-composer-skp#772](https://github.com/ph-composer/ph-composer-skp/issues/772)).
Phius asks for this type for a tankless water heater and for a tank rated by EF or UEF (2024
Certification Guidebook, 1.4.4.14).

| Key | Label | Writer |
|---|---|---|
| `perfHG` | Performance ratio of heat generator (input / output) | `performance_ratio` |
| `pEF` | Source energy factor [kWh/kWh] | `source_energy_factor` |
| `eCO2` | CO2 emissions factor [g/kWh] | `co2e_factor` |
| `inTEnvUD` | Within thermal envelope | `in_conditioned_space` |
| `selES` | Energy source: 1 Electric mix, 2 Natural gas, 6 User defined | 6; METr shows `pEF` and `eCO2` only under 6 |
| `selPdi` | Performance data input: 1 Performance ratio, 2 EF, 3 UEF | 1 |

6 and 1 are also what METr fills in when a loaded file has neither key. METr can take an EF
(`selPdi` 2) or a UEF (`selPdi` 3, with the water heater type `selWht`) itself; PHX does not use
those, and what METr calculates from them is not checked. The source is honeybee-ph's
`PhHvacHotWaterHeaterUserDefined`; converting a UEF to an EF is the caller's job. A PHX export with
this device has not yet been loaded in METr or WUFI-Passive.

### Photovoltaic (`typeDev` 10)

Read from `_c3r_.def` (METr v1.98/2.75, 2026-12-16,
[ph-composer-skp#776](https://github.com/ph-composer/ph-composer-skp/issues/776)).

| Key | Label | Options or unit | Writer (`PhxDevicePhotovoltaicParams`) | When unset |
|---|---|---|---|---|
| `sitePV` | Location | 1 On-site, 2 Off-site | `location_type` | 1 |
| `suPV` | Onsite utilization | 1 User defined, 2 PV utilization calculator | `onsite_utilization_type` | 1 |
| `ouPV` | Utilization (off-site kind) | 1 Directly owned off-site, 2 Community, 3 Virtual power purchase agreement, 4 RECs | `utilization_type` | 2 |
| `aSizePV` | Array size | kW | `array_size` | `NaN` |
| `renEnPV` | Photovoltaic / renewable energy | Annual total; PHX writes kWh | `photovoltaic_renewable_energy` | `NaN` |
| `sUtilPV` | Utilization factor | Fraction | `onsite_utilization_factor` | 1.0 |

Until 2026-12-16 the writer put the on-site method in `ouPV` and the off-site kind in `suPV`.
WUFI-Passive's own METr export of `Multi_Room_Complete` (`tests/reference_files/from_WUFI/metr_json/`)
has `suPV` 2 and `ouPV` 1 from `SelectionOnSiteUtilization` 2 and `SelectionUtilization` 1.

- **From HBJSON**, the choices are unset unless honeybee-ph (1.33.86 on) sets `location_type`,
  `onsite_utilization_type` or `offsite_utilization_type`. The unset values above are what PHX wrote
  before the correction, so an older HBJSON exports the same and its typed factor still applies.
  An off-site array should state its kind: unset, METr gets 2 (Community) and WUFI gets 1 (Directly owned).
- **From WUFI XML**, the file states its choices, so its METr output changed: method 2 now chooses
  the calculator. That includes an XML written by PHX, which states 2 when the choice is unset.
- Not checked: whether METr runs the calculator for the 2021 and 2024 programs, and what it applies
  to each off-site kind. A PHX export with these choices set has not been loaded in METr.

### Foundations (`typFoundSel`, `lFoundPH`, `idZrel`)

Confirmed against METr v1.98/2.75 (`index-BfPtcLzv.js`, `FormPHcaseF-DP3DKXHN.js`, `FormZonePH-xsCt1fTn.js`,
and 8 live synthetic probes through METr `Gen/CheckData`, 2026-12-17,
[#249](https://github.com/PH-Tools/PHX/issues/249)):

- **`typFoundSel` on `lZone`**: `6` = User defined (`lFoundPH`), `2` = Automatic detection (`lFoundPHA`).
  PHX writes `typFoundSel: 6` on every zone, matching METr's load-time `SetKeyValueIfNotExists` default.
- **`idZrel` on `lFoundPH[]`**: `FormPHcaseF.createTableParams()` binds the parameter and additional-data
  tables to `lZone` (or attached zone `dZrel`) whenever `idZrel >= 0`, and reads from the `lFoundPH[i]`
  entry itself only when `idZrel < 0` ("Not related to zone"). Writing the zone ID while putting values in
  `lFoundPH[i]` left `lZone` null on first `Gen/CheckData`, causing missing-data errors and dropping PHX
  inputs. PHX writes `idZrel: -1` so METr reads each foundation's own fields, supports multiple
  foundations per Zone without collision, and avoids invalid heated-zone links on Unheated Basement
  (`typFound: 2`) and Vented Crawlspace (`typFound: 4`).
- **Native ArDF format (`_c3r_.SetArDF`)**: the 15 foundation parameter keys (`bmentDepth`, `hbmentWAG`,
  `hcsWAG`, `crowlSVentO`, `flSArea`, `bmentFlU`, `slabFlU`, `ceilCelA`, `ceToUCU`, `bmentWU`, `wallUAG`,
  `wallUcsAG`, `flPer`, `bmentVol`, `crawlFlU`) use `[[[value, label_idx, suffix_num, readonly_flag]], active_idx]`,
  where `label_idx = 1` ("User defined") and `readonly_flag = 0` (editable). On load `_c3r_.SetArDF(1, ...)`
  converts legacy `{sel, val, iV}` dicts (ignoring `sel` and reading only `val[iV]`) to this array shape
  and leaves native ArDF arrays unchanged. PHX writes native ArDF arrays directly.
- **`PhxSlabOnGrade.floor_slab_u_value is None`**: because `honeybee_ph.foundations.PhSlabOnGrade`
  defaults to `None` and METr cannot auto-detect U-values on unlinked (`idZrel: -1`) foundations, PHX
  derives the area-weighted U-value from the Variant's non-shade ground-contact floor Components including
  EN ISO 6946 surface resistances (`Rsi = 0.17`, `Rse = 0.0`, matching `boundCondZ.tResU`), and logs a
  warning with `null` when no qualifying ground-contact floor Component exists.
- **Perimeter insulation (`posPerIns`, `perInsWD`, `thickPer`, `condPer`)**: live `Gen/CheckData` rejects
  `condPer: 0.0` under `posPerIns: 3` (Vertical) with "Conductivity perimeter insulation: Below lower range",
  while accepting `0.0 / 0.0 / 0.0` under `posPerIns: 1` (Not defined). Because PHX and `honeybee-ph`
  default an uninsulated slab to `VERTICAL` with `0.0 / 0.0 / 0.0`, PHX writes `posPerIns: 1` whenever
  both `perInsWD <= 0` and `thickPer <= 0`, and falls back to `0.04` with a warning if active perimeter
  insulation (`posPerIns != 1`) has non-positive conductivity.
- **`flSlabTs`**: written as `foundation_setting_num.value` (`6`). Unused in the front-end bundle and
  absent from the Foundations UI; backend use is unverified.

### Attached Zones (`tAttZ`, `TRedUD`)

Confirmed on METr v1.98 (`index-BfPtcLzv.js`, `FormZonePH-xsCt1fTn.js`) and with synthetic exports calculated in METr,
2026-12-27, [#332](https://github.com/PH-Tools/PHX/issues/332):

- **`tAttZ` is the attached Zone type.** The codes are the same as WUFI's `KindAttachedZone` and PHX's `AttachedZoneType`,
  so the writer sends them unchanged. The type decides which fields the METr form shows:

  | `tAttZ` | METr shows |
  |---|---|
  | 0 | No reduction factor |
  | 1, 4, 5, 6 | `TRedUD` |
  | 2 (cellar) | Basement fields (`bmentVol`, `bmentDepth`, …), no `TRedUD` |
  | 3 (crawlspace) | Crawlspace fields (`hcsWAG`, `crawlFlU`, …), no `TRedUD` |

- **`TRedUD` scales the heat loss to the attached Zone.** On one model with `tAttZ` 1, factors 1.0, 0.5 and 0.0 gave
  heating loads of 2613, 2579 and 2545 W/m²: equal steps.
  With `tAttZ` 0 the form hides the factor, but the calculation still uses it.
- **A cellar or crawlspace ignores the factor.** With `tAttZ` 2 or 3 and a factor of 0.5, the results equal those for a factor
  of 1.0. PHX does not write the basement or crawlspace fields of an attached Zone. Only a WUFI XML import can carry
  types 2 to 6; an HBJSON always gives type 1.
- **METr reads `lZone[].TRedUD`.** On load it moves `desCondZ.TRedUD` there, but not when the value is 0. The calculation
  then stops with "Key/Object not found (TRedUD)". PHX writes the factor in both places for an attached Zone.
- **A heated Zone keeps `tAttZ` 0 and `TRedUD` 1.0**, whatever the model holds. WUFI can leave a type on a heated Zone: its
  own METr export `_multifamily_10_story_no_win.json` (`tests/reference_files/from_WUFI/metr_json/`) has `tAttZ` 1 on one.

### Getting a "truth" file

Ed can fix a value by hand in METr and save it with **Project › Locally › Save**. Diffing
that file against ours (plain Python, both on disk) isolates the one key METr expects.

## 3. Load-time behavior (what METr changes, and what that means)

These diffs between our file and `projectJSON` are **METr's doing, not exporter bugs**,
unless noted:

| Field | What METr does |
|---|---|
| Selector fields `{sel, iV, val[]}` (e.g. zone `flAreaZ`, `netVolZ`, `grossVolZ`) | `val` holds one value per option and `iV` picks the active one. On load METr recomputes the non-selected `val` slots from geometry and **keeps `val[iV]`** (ours). PHX writes the same number into every slot, so those slots always show up in a diff. That is noise as long as `val[iV]` is unchanged |
| Foundation-style fields (`slabFlU`, `flPer`, `flSArea`, `bmentFlU` …) | Stored as native `[[[value, 1, 0, 0]], 0]` ArDF lists; `_c3r_.SetArDF` converts legacy `{sel, val, iV}` dicts and leaves native ArDF lists unchanged, filling `[[[NaN, 1, 0, 0]], 0]` on `lZone` |
| `geom.lIDXYZ` vertices | Translated as a whole (re-centered), so every coordinate changes |
| `geom.lPoly[]` | Rounds `areaP`/`perim`/`incl` to 4 dp, **swaps `horW`/`vertH`**, adds `pos3P`, `tri3P`, `azimN`, `U` |
| `lComponent[].areaC` | Worked out again from the polygons: the outline less its `idPolyI` children. A hole in the outline is not wall, whatever `areaC` we write (checked 2026-12-28, [#481](https://github.com/PH-Tools/PHX/issues/481)) |
| `tv`, `ntv`, `nr`, `view`, `uuid`, `jobNr`, `vFE`, `vBE` … | UI tree and session state |
| `HVAC…distrib.lVentDuct[].id` | Renumbered from 1 |
| `lZone[].desCondZ.TRedUD` | Moved up to `lZone[].TRedUD`, unless it is 0 (§2, "Attached Zones") |
| `lAssembly[]` | Recomputes `tRes` and adds `U` and `partRes`. The 6.99 → 7.86 gap on the reference case (§5) was the missing stud subdivision: METr was computing all-insulation. With the mix written (fixed 2026-10-24), the Exterior-Wall reads `tRes6946` 6.93 / `tRes` 7.86, i.e. R-39.38 inhomogeneous / R-44.66 homogeneous in IP. WUFI shows R-38.38 / R-43.69 for the same wall; that offset of about 1 in both values is METr vs WUFI and not yet explained |
| `lWindow[]` | Rounds `Uw`/`frF`. **Recomputes `Ufr`** (ours 1.578 → 2.396 on the reference case; see §5) |

## 3a. Internal loads (confirmed 2026-11-04 on a nature center model)

- **`relAbs` is relative absence** (DIN V 18599-10, 0 = permanently occupied), not utilization.
  Measured: People gains = Σ `nOcc` × (1 − `relAbs`) × 100 W. PHX writes `1 − utilization`.
- **`lLight[].frFloorA`** is the row's fraction of the zone floor area; METr applies each row's
  `instLP` to `frFloorA` × zone area. PHX writes each Space's share (fractions sum to 1).
- **Non-res tabs** are Occupancy, Office equipment, Kitchen equipment, Lighting, Process loads.
  There is no Home Devices tab, so `lHomeDev` may not count on a non-res case (unverified).
- **`lProces[]` row keys** (from a METr-saved file): `n`, `totEnUse`, `quantity`, `inclSETot`,
  `incrSEA`, `inTEnv`, `powROpt`, `aUHOpt`, `Com`. PHX writes `totEnUse` in kWh/yr, as for
  WUFI `TotalEnergyUse unit="kWh/a"`. **Confirmed kWh** (nature center run, 2026-11-04): 4,011 kWh of
  rows raised site energy by exactly 4,011 kWh/a and `IHG_Total` by 458 W (no separate
  `IHG_Process` key). The IP UI labels the column kBtu/yr but shows the raw kWh value unconverted.

## 4. Hardcoded values in `metr_schemas.py` (audit 2026-10-24)

The writer assigns about 570 literals. METr wants every key on every object (the
"super-device", "super-foundation" and "super-component" pattern), so most of them are
inert structural defaults: hygrothermal (HAM) settings, DIN 4108, the building generator,
unused device families, and the Phius-case extras that the WUFI writer hardcodes too (WC count,
evaporation 15 W, `tVentSys`, `tInfiltr` …). The audit compared each literal with what the
WUFI writer reads from the PHX model, because the WUFI XML is the reference that opens
correctly.

| Where | Literal | Model has | Status |
|---|---|---|---|
| `_component_surface_defaults` | `tAbsC -2`, `absEC 0.4`, `emisEC 0.9` | `assembly.exterior_solar_absorptance` / `exterior_thermal_emissivity` (WUFI writes them when not the PHPP defaults 0.6 / 0.9) | **Fixed 2026-10-24.** METr's own defaults are 0.4 / 0.9 (`def.absEC` help text), so the writer keeps them at the PHPP defaults and overrides only when the assembly differs, the same rule as the WUFI writer. Reference case (§5): 4 components now at 0.7 |
| `_component_surface_defaults` | `shadeC 1.0` | `opaque_shading_factor` | **Fixed 2026-12-31** ([#590](https://github.com/PH-Tools/PHX/issues/590)) for opaque components. Windows keep 1.0. See "Opaque shading" in §2 |
| `_PhxZone` / `_zone_design_conditions` | `tAttZ 0`, `TRedUD 1.0` | `attached_zone_type`, `attached_zone_reduction_factor` | **Fixed 2026-12-27** ([#332](https://github.com/PH-Tools/PHX/issues/332)) for attached Zones. A heated Zone keeps 0 and 1.0. See "Attached Zones" in §2 |
| `_PhxZone` | `grossVolZ.sel 7`, `netVolZ.sel 6`, `flAreaZ.sel 6` | `volume_gross_mode`, `volume_net_mode`, `weighted_floor_area_mode` | Gap. Matches the reference case's modes by luck |
| `_PhxZone` | `shCapZ.iV 0` (always `val[0]` = 60 Wh/m²K) with `sel` from the model | `specific_heat_capacity`, `specific_heat_capacity_wh_m2k` | **Fixed 2026-12-29** ([#524](https://github.com/PH-Tools/PHX/issues/524)). See "Specific heat capacity" in §2 |
| `_PhxElectricalDevice` | `refED` 7 / 6 (dishwasher / washer) | `reference_energy_norm` | OK in the Phius scope (§2); the dryer `refED`/`rDamp` follow `dryer_type` |
| `_PhxElectricalDevice`, device overlays | `<value> or NaN` | a `float | None` field | **Audited 2026-12-24** ([#165](https://github.com/PH-Tools/PHX/issues/165)); see "Zero or blank" below. It started with the gas dryer's `GasCon`: 0.0 became `NaN`, and METr's data check reported "Gas consumption: No data or invalid format" (fixed 2026-10-24, [#160](https://github.com/PH-Tools/PHX/issues/160) stage 5) |
| Components | `inclC 90`, `azimN 180`, `orient 1` | polygon geometry | Probably recomputed from `lPoly` (METr fills polygon `azimN`); not verified |
| Apertures, foundations, DHW recirculation | type defaults | | OK: overridden from the model per type |

### Zero or blank (`NaN`)

The rule ([#165](https://github.com/PH-Tools/PHX/issues/165)): write `NaN` only for `None` when 0 is a real
input. Keep `<value> or NaN` where 0 cannot be a real input, or where the model cannot tell 0 from unset.

| Fields | 0.0 is written as | Why |
|---|---|---|
| Dryer `GasCon`, washer `utilFact`, lighting `fHEff` (interior, exterior, garage) | 0.0 | A real input |
| `auxEn`, `auxEnDHW` of every device except photovoltaic | 0.0 | A real input; the model's unset value is `None` |
| `aT1HP`, `aT2HP`, `hl70B`, `uHbcB`, `areaMRB` | 0.0 | Changed earlier ([#300](https://github.com/PH-Tools/PHX/issues/300), [#298](https://github.com/PH-Tools/PHX/issues/298)) |
| Boiler `solFrB` (fossil), `solFCHP` (wood) | 0.0 | A real input; the model's unset value is `None` ([#396](https://github.com/PH-Tools/PHX/issues/396)) |
| Heat pump `aCOP`, `aCOPHP`, `rCOP1HP`, `rCOP2HP`, `tSysPHP`, `pHGHP`, `hpWHHP` | `NaN` | A COP, performance ratio or energy factor of 0 is not physical |
| Photovoltaic `aSizePV`, `renEnPV`, `auxEn`, `auxEnDHW` | `NaN` | The model defaults them to 0.0, so 0 may mean unset |

Honeybee-PH has no auxiliary energy, so an HBJSON never sets `aux_energy` or `aux_energy_dhw`; only a
WUFI XML import does. Merging two devices adds them with `safe_add`, which returns `None` for 0.0 + 0.0,
so a merged device still writes `NaN`.

**Still to be checked:** an export with these zeros has not been loaded in METr.

## 5. Reference case: a multifamily apartment building

- One project model, exported 2026-10-24 as METr JSON, WUFI-Passive XML and HBJSON. The files are
  client material and stay outside the repository.
- To reproduce the export from the CLI, pass the merge flags (positional, after the output dir:
  `group_components`, `merge_faces`, `merge_spaces_by_erv`, `merge_exhaust_vent_devices`):
  `.venv/bin/python PHX/hbjson_to_metr_json.py <hbjson> <name> <out_dir> True True True False`.
  The defaults (no ERV merge) give 17 rooms instead of 1 and a different polygon set, which
  buries the real change in a diff.
- 1 variant, 1 zone, 6 assemblies, 22 materials, 1 window type, 63 components, 764 polygons.
- Effect of each fix on METr's results (IP, after the shading calc): the fridge Day/Year fix
  lowered heating demand and raised cooling demand (about 0.9 and 0.6 kBtu/ft²yr); the
  mixed-layer fix raised heating demand by about 0.8 kBtu/ft²yr; the exterior absorptance fix
  (0.4 → 0.7 on 4 components) lowered heating demand and raised cooling demand by about
  0.3 and 0.15 kBtu/ft²yr.
- Window `Passive_House`: PHX writes `Ufr = Uw = 1.578` to **both** METr and WUFI (WUFI
  `U_Value_Frame` = `U_Value`, with per-edge `Frame_U_*` = 1.3). So the value comes from the
  PHX model, not the METr writer. Not yet checked whether METr's 2.396 is right.
