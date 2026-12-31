---
title: Export / Import Patterns
card_title: IO
card_description: "Temporary text...."
card_index: "02"
llm_purpose: "Patterns and conventions for PHX exporters (to WUFI XML, PHPP, PPP) and importers (from HBJSON, WUFI XML)"
llm_use_when: "Before writing or modifying an exporter/importer, or debugging data conversion between formats"
llm_related:
  - "reference/phx-model-reference.md"
  - "dev/architecture.md"
---

# PHX Exporter & Importer Patterns

Guide for understanding existing exporters/importers and adding new ones.

## Common Pipeline

All Honeybee-based exporters share one object boundary: convert a live Honeybee model carrying
honeybee-ph extensions into a transient PHX project:

```python
from PHX.conversion import from_honeybee

phx_project = from_honeybee(
    hb_model,
    group_components=True,        # Group components by assembly type
    merge_faces=False,            # True | False | float (custom tolerance)
    merge_spaces_by_erv=False,    # Merge spaces served by the same ERV
    merge_exhaust_vent_devices=False,
    shade_between_segments=False,  # Shade each Variant with the other Building Segments
)
```

`merge_faces` accepts `bool | float`; a float supplies the merge tolerance instead of using
`hb_model.tolerance`. When an Aperture or Door does not fit the merged Face within that tolerance, the
source Faces stay unmerged and a warning names it.

When honeybee-ph is not importable, `from_honeybee` builds a bare PHX model instead (see
`docs/dev/architecture.md`). There `group_components` applies, `merge_faces` is ignored with a
warning, and `merge_spaces_by_erv`, `merge_exhaust_vent_devices` and `shade_between_segments` have
nothing to act on.

File-oriented entry points prepend the HBJSON reading step:

```python
from PHX.from_HBJSON import read_HBJSON_file

hb_json_dict = read_HBJSON_file.read_hb_json_from_file(source_path)
hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)
# convert_hbjson_dict_to_hb_model normalizes the model to Meters.

phx_project = from_honeybee(hb_model)
```

Each CLI entry point wires up these parameters differently:

| Entry point | `_group_components` | `_merge_faces` | `_merge_spaces_by_erv` | `_merge_exhaust_vent_devices` | `_shade_between_segments` |
|---|---|---|---|---|---|
| `hbjson_to_wufi_xml.py` | CLI arg | CLI arg | CLI arg | CLI arg | CLI arg (optional) |
| `hbjson_to_metr_json.py` | CLI arg | CLI arg | CLI arg | CLI arg | CLI arg (optional) |
| `hbjson_to_phpp.py` | `True` (hardcoded) | `False` (default) | `False` (default) | `False` (default) | `False` (default) |
| `hbjson_to_ppp.py` | `False` (hardcoded) | `False` (hardcoded) | `True` (hardcoded) | `False` (hardcoded) | `False` (default) |

Then each exporter serializes the `PhxProject` to its target format.

### Identity lifecycle and export gates

Every public conversion owns a fresh project-scoped identity allocator. Do not
reset class counters in an importer or exporter. Builders allocate through the
active namespace, WUFI importers claim source IDs, and explicit post-conversion
mutation enters `phx_project.identity_scope()` (with the variant ID as `owner`
for variant-local objects). `to_WUFI_XML/_bug_fixes.py` is the worked example:
it builds new mechanical collections after the conversion has returned, so it
re-enters the scope to number them.

The scope is a **no-op on a project that has no allocator** — one assembled from
bare constructors rather than by a converter. Those objects were numbered by the
legacy class counters, which are already unique within that project; attaching a
fresh allocator there would restart numbering at 1 and collide. This means a
post-conversion mutation site needs no "was this converter-built?" guard: enter
the scope unconditionally and both project kinds come out correct.

The allocator is not thread-safe. Concurrent mutation of one project is not
supported: run exports of the same `PhxProject` sequentially, or build a separate
project per thread.

`generate_WUFI_XML_from_object()`, `generate_metr_json_dict()`, and the canonical
`write_phx_project_to_phpp()` sequence run target-specific, read-only identity
validation before serialization or Excel writes. The aggregate diagnostic
reports the object path, namespace, numeric value, and duplicate/dangling kind.
Keep PPP independent unless it gains a concrete numeric-reference contract.

### PH-style and Honeybee-style schedule fallback

`from_HBJSON/create_schedules.py` supports both schedule representations that occur in source
models. When a schedule has explicit Passive House `daily_operating_periods`, PHX preserves the
PH-style start/end windows, operating days, and relative utilization factor. When those periods
are absent, PHX derives an HB-style fallback from the Honeybee schedule instead of
exporting an all-zero utilization factor.

For occupancy and lighting, the fallback is a `0 / 24 / 365` pattern whose relative utilization
factor is the annual mean of the Honeybee values. The two representations are equivalent
at the annual level:

```
annual utilization = operating-window hours / 8760 * relative utilization factor
```

Thus a PH-style `7-18`, 250-day pattern at factor `1.0` and a `0-24`, 365-day pattern at factor
`0.313927` carry the same annual utilization. Ventilation follows the same PH-style-versus-HB-style
branching pattern but uses its existing four-part Honeybee fallback because ventilation needs
daily operating periods rather than a single annual mean.

The fallback reads a schedule at the timestep that shows each of its changes, so a change at 08:30 counts
from 08:30. A Honeybee `ScheduleFixedInterval` never has PH periods, so it always takes the fallback.
Hours that its values do not cover get the schedule's `placeholder_value`.

The hours of the four ventilation periods are rounded to 0.01 h, the precision of the exports, and high speed gets
the rest of the 24 h. If the rounding leaves nothing for high speed, the longest period gives up the excess.
A ventilation pattern without PH periods is calculated for each HB Room, from its own airflows and occupancy schedule,
so one ventilation schedule can give several patterns, all with its name. Rooms on one schedule share a pattern if
WUFI XML and METr JSON write the same values for them (0.01 h and 0.01 speed); it has the lowest unrounded speeds of
these Rooms. The patterns of one schedule are numbered by their values, so the Room order does not change them; the
schedules themselves are numbered in Room order. The conversion passes the pattern of each Room to its Spaces by Room
identifier (`_vent_pattern_ids`).
A PH-style schedule on a certified Room whose standard, basic and minimum periods are more than 24 h (plus a tolerance
of 0.001 h) is refused before conversion (`create_schedules.check_ph_style_ventilation_hours`).

Lighting full-load hours are then calculated as the lighting schedule's annual operating-window
hours multiplied by its relative utilization factor. This is EFLH (the sum of hourly load
fractions), not the raw window. The convention comes from the 2021 Phius non-residential loads
protocol: use one occupancy pattern for the space, then use EFLH for lighting because WUFI treats
the EFLH input as the governing lighting value. Keeping the fallback and EFLH calculation together
means `8760 * mean(hourly lighting values)` reproduces the source schedule's annual lighting load.

---

## WUFI XML Exporter (`to_WUFI_XML/`)

**Pattern:** Schema-based recursive conversion to XML DOM

### Modules

| Module | Role |
|---|---|
| `xml_schemas.py` | Schema functions — one per PHX class — that return `list[xml_writable]` describing the XML structure |
| `xml_writables.py` | Three writable types (`XML_Node`, `XML_List`, `XML_Object`) plus a `xml_writable` type alias |
| `xml_converter.py` | Discovers schema functions by PHX class name via `getattr` on `xml_schemas` |
| `xml_builder.py` | Recursively walks the writable tree, builds an XML DOM, returns `toprettyxml()` |
| `xml_txt_to_file.py` | Writes UTF-8 XML with an optional timestamped copy |
| `_bug_fixes.py` | WUFI-Passive workarounds applied before XML generation |

### How it works

1. **Schema functions** in `xml_schemas.py` are named with a leading underscore (`_PhxProject`, `_PhxVariant`, etc.). Top-level schemas match the PHX class name; helper schemas use WUFI-centric names (e.g., `_Systems`, `_DistributionDHW`, `_PH_ClimateLocation`). Each returns a `list[xml_writable]`.

2. **Writable types** (`xml_writables.py`):
    - `XML_Node` — leaf element with a text/numeric value and an optional attribute
    - `XML_List` — container whose `count` attribute is auto-computed from `len(node_items)` (overridable)
    - `XML_Object` — references a PHX object; optionally accepts `_schema_name` to override the default class-name lookup

3. **Schema lookup** (`xml_converter.py`): `get_PHX_object_conversion_schema()` constructs `f"_{_phx_object.__class__.__name__}"` by default, or uses an explicit `_schema_name` from `XML_Object`. Looks up via `getattr(xml_schemas, name)`. Raises `NoXMLSchemaFoundError` if not found.

4. **Builder** (`xml_builder.py`): `generate_WUFI_XML_from_object()` recursively walks the writable tree using duck-typing (`hasattr` checks for `node_object`, `node_items`), builds a `minidom` XML DOM, and returns `doc.toprettyxml()`.

    ```python
    def generate_WUFI_XML_from_object(
        _phx_object: Any,
        _header: str = "WUFIplusProject",
        _schema_name: str | None = None,
    ) -> str:
    ```

5. **File writer** (`xml_txt_to_file.py`): `write_XML_text_file(_file_address, _xml_text, _write_copy=True)` writes UTF-8 XML. When `_write_copy=True` (default), also writes a timestamped copy (`{stem}_{M}_{D}_{h}_{m}_{s}{ext}`). On `PermissionError` (e.g., file locked by WUFI), writes only the timestamped copy.

6. **Bug fixes** (`_bug_fixes.py`): `split_cooling_into_multiple_systems()` works around a WUFI-Passive v3.x limitation of 200 kW per mechanical system, for supply-air and for recirculation cooling separately. A system's capacity is the sum of its heat pumps. If a variant's total recirculation cooling capacity is 200 kW or more, it splits across multiple mechanical system collections of equal size. Together they keep the total capacity, airflow and cooling coverage (up to 100%), and dehumidify only if the original heat pumps do. Heat pumps with no recirculation cooling are left as they are. Supply-air cooling is never split, because it depends on the airflow of its own system: a system with 200 kW or more of it exports unchanged, with a warning that says to model it as recirculation cooling. This runs in the WUFI XML CLI entry point *after* the common pipeline and *before* XML generation.

### Climate name

The WUFI XML cannot carry the name of the climate. WUFI-Passive shows the name held in its own Passive House
climate data, and its project XML has no field for that name, so an imported project shows "User defined".
Filling `Name_DB` does not change it ([#43](https://github.com/PH-Tools/PHX/issues/43)). METr is not affected: the
METr JSON exporter writes `PhxClimate.display_name`.

### Usage

```python
from PHX.to_WUFI_XML import xml_builder, xml_txt_to_file

xml_txt = xml_builder.generate_WUFI_XML_from_object(phx_project)
xml_txt_to_file.write_XML_text_file(target_path, xml_txt)
```

---

## METr JSON Exporter (`to_METr_JSON/`)

**Pattern:** Schema-based class-name dispatch to plain dicts, serialized as JSON

### Modules

| Module | Role |
|---|---|
| `metr_schemas.py` | Schema functions — one per PHX class — that accept a PHX object and return a `dict` |
| `metr_converter.py` | Discovers schema functions by PHX class name via `getattr` on `metr_schemas` |
| `metr_builder.py` | Walks the PHX object graph using the converter, builds a nested dict |
| `metr_json_to_file.py` | Writes UTF-8 JSON |

### How it works

Follows the same class-name dispatch pattern as the WUFI XML exporter, but simpler:

1. **Schema functions** (`metr_schemas.py`) are plain functions named `_ClassName` that accept a PHX object and return a `dict`. No intermediate writable types.

2. **Schema lookup** (`metr_converter.py`): `get_schema_function()` constructs `f"_{_phx_object.__class__.__name__}"` by default, or uses an explicit `_schema_name`. Raises `NoMETrSchemaFoundError` if not found.

3. **Builder** (`metr_builder.py`) provides two entry points:
    - `generate_metr_json_dict(_phx_object, _schema_name=None) -> dict`
    - `generate_metr_json_text(_phx_object, _schema_name=None) -> str` — wraps the above with `json.dumps(indent=2, ensure_ascii=False)`

4. **File writer** (`metr_json_to_file.py`): `write_metr_json_file(_file_path, _json_text)` writes UTF-8 text.

5. **Window frame side order:** METr's `lrtbFrW`, `lrtbFrU`, `lrtbGlPsi`, and
   `lrtbFrPsi` arrays are ordered **Left, Right, Top, Bottom**. This differs from
   the PHX model's clockwise frame iterator (Top, Right, Bottom, Left), so the
   schema maps each side explicitly.

### Target-only enum values

When one target's option list is longer than the others', the PHX model keeps the superset and
the narrower writers fall back through one shared model property, so the mapping lives in one
place and every writer warns the same way. The clothes dryer is the precedent: METr's
`tDryer` adds 7 (Ventless: Heat Pump) after WUFI's codes 1–6, which it keeps in the same order.
`PhxDeviceClothesDryer.dryer_type` stays the METr value; `wufi_phpp_dryer_type` returns 4
(Condensation dryer) for 7 with a warning naming the device, and both the WUFI `Dryer_Choice`
and the PHPP selector read that property ([#160](https://github.com/PH-Tools/PHX/issues/160)).

The Phius certification program works the same way. METr offers Phius 2024 CORE (9) and ZERO (10);
WUFI-Passive has no Phius 2024 option, and the Phius 2024 Certification Guidebook (Table 1.4.4.1.0)
directs users to the 2021 program of the same level.
`PhxPhiusCertificationSettings.phius_building_certification_program` keeps the program, and
`wufi_certification_program` returns 7 or 8 with a warning naming both programs. Only
`PH_CertificateCriteria` changes: the targets and the energy factors are written from the model.
WUFI-Passive's own source energy target is then not the Phius 2024 limit. A WUFI XML file read
back into PHX has the 2021 program.

Per-target defaults that depend on the enum (METr's `refED`/`rDamp` by dryer type) are tables in
the writer, taken from the target's own saves (`context/METR.md` §2).

### Usage

```python
from PHX.to_METr_JSON import metr_builder, metr_json_to_file

metr_dict = metr_builder.generate_metr_json_dict(phx_project)
metr_text = metr_builder.generate_metr_json_text(phx_project)
metr_json_to_file.write_metr_json_file(target_path, metr_text)
```

---

## PHPP Exporter (`PHPP/`)

**Pattern:** Sheet-by-sheet Excel writing via xlwings

### Modules

| Module/Package | Role |
|---|---|
| `phpp_app.py` | `PHPPConnection` — main interface to a PHPP workbook; orchestrates all write operations |
| `sheet_io/` | 25 per-sheet read/write controllers (`io_areas.py`, `io_climate.py`, `io_windows.py`, etc.) plus `io_exceptions.py` |
| `phpp_model/` | Data classes representing PHPP rows; generate `XlItem` objects for writing |
| `phpp_localization/` | PHPP version and language detection; shape-file JSON for cell-address mapping |

### How it works

1. **`PHPPConnection`** (`phpp_app.py`) wraps an `XLConnection` (from `PHX/xl/xl_app.py`). On init, it auto-detects the PHPP version and language from the Data worksheet, loads the matching shape file, and instantiates all sheet controller objects as attributes.

2. **Sheet controllers** (`sheet_io/`) handle per-worksheet read/write. 25 controllers cover: Areas, Ground, Climate, Components, Verification, U-Values, Windows, Shading, Ventilation, AddnlVent, DHW+Distribution, Electricity, Variants, Overview, PER, SolarDHW, SolarPV, CoolingDemand, CoolingPeakLoad, CoolingUnits, HeatingDemand, HeatingPeakLoad, IHG-NonRes, Use-NonRes, Elec-NonRes.

3. **PHPP data models** (`phpp_model/`) are dataclasses that generate `XlItem` objects. `XlItem` (defined in `PHX/xl/xl_data.py`) carries a sheet name, cell address, write value, optional SI/IP unit conversion, and optional cell/font color.

   **Write batching:** interop round trips are expensive (especially on macOS), so section row-writers do not write cell-by-cell. `xl_data.merge_xl_item_rows()` merges each row's `XlItem`s into contiguous column-groups and stacks uniform consecutive rows into 2D-valued block items — one interop write per section column-group. Colored items and irregular rows fall back to per-item writes. Any change to this write path must keep the record/replay invariant green (`tests/test_xl_replay/`): the final written cell-state must match the recorded golden exactly.

4. **Localization** (`phpp_localization/`) provides shape-file JSON that maps logical field names to cell addresses for a given PHPP version. Currently ships with **English-only** shape files for PHPP v9 (9.6A, 9.7IP) and v10 (10.3, 10.4A, 10.4IP, 10.6, 10.6IP). The version detection code recognizes German (DE) and Spanish (ES) worksheet names for navigation, but no DE/ES shape files are provided.

   The `unit` of a field is the unit PHPP calculates with, which is not always the one on its label. PHPP 9.7 IP labels the four psi-install cells on `Windows` BTU/hr.ft°F but uses them as W/(mK), so PHX writes W/(mK) there and warns. PHPP 10.4 IP does the same with four cells on `Ground` (`label_unit` in the shape file): the
   perimeter insulation width and thickness are in inches (labelled ft), and the crawl space wall height and interior wall area in ft
   and ft² (labelled m and m²).

   PHX carries version-specific PHI certification enums because the PHPP 9 and 10 drop-down keys differ. The PHPP 10 builder `set_phx_phpp10_settings` deliberately leaves building category, occupancy type, and EnerPHit type on their PHPP 9 enum members; the PHPP 10 localization options accept those retained keys.

5. **`PHPPConnection` exposes 22 `write_*` methods** — 19 functional write operations plus 3 non-residential stubs (`write_non_res_utilization_profiles`, `write_non_res_space_lighting`, `write_non_res_IHG`). The canonical write sequence writes ventilation units first, then ducts, then rooms; duct assignments use the same project order as the ventilation-unit rows. Exhaust devices follow the ventilators in all three.

6. **Unmapped worksheets skip, loudly.** A shape file may leave a worksheet's layout unmapped (`GROUND.input_block` is `None` for PHPP 9.x). The writer then writes nothing to that sheet and reports it through `xl.output`, rather than guessing at a layout or at units no workbook has confirmed.

### Mutually exclusive `x` cells

PHPP selects among options with groups of `x` cells validated by `PHPP_Daten_Ankreuzen` (`["", "x"]`). Its formulas resolve to whichever cell they test first, so a stale `x` left on a populated workbook silently wins. Write a group with `phpp_model/xl_checkbox_group.checkbox_group_items`, which sets the chosen cell to `"x"` and every sibling to `""` (never `None`, which is not a member of the validation list). The `Ground` floor-slab type selectors (`C24`/`C30`/`C33`/`C40`) are the first user; the `SummVent` "HRV/ERV in summer" group is the second (`R15:R18` in PHPP 10, `R21:R24` in PHPP 9, so it is located by its column-`Q` header, never by row). Its four boxes map ordinally to `PhxSummerBypassMode` 1-4, the same order WUFI-Passive shows for "Summer HRV/ERV recovery mode".

### Exhaust devices are ventilation units

PHPP has no input for a kitchen hood, dryer or user-defined exhaust device. `phpp_model/exhaust_vent.py` turns each
distinct device (one type, airflow and run time) into a ventilation unit with 0 % heat recovery, as PHI does for a
kitchen hood (PHPP 10 manual, 21.1.6 and table 14). The unit rows follow those of the ventilators, so a ventilator keeps
its unit number and its duct columns. PHPP 9 and easyPH get no units, only a warning. Four things on `Addl vent`
decide whether PHPP counts such a unit, checked in Excel with PHPP 10.6:

- **The airflow is supply and extract air.** With extract air only, PHPP calculates nothing for the unit, and its heat
  loss is 0.
- **Each unit needs two duct rows.** With fewer, PHPP has no result for the unit, and leaves out the heat recovery of the
  whole building. `ExhaustDuctRow` marks every unit after the ventilators in the last two duct rows, with a quantity of 0
  and no duct. An exhaust unit that an earlier export left on the worksheet so keeps its marks. A ventilator has the same
  rule, but gets no such rows, because the result depends on its ducts: `PHPPVentDuctWarning` names the ventilators with
  too few rows. PHPP 9.6 has the rule too, and then calculates with a default heat recovery of 75 %.
- **The unit needs an average airflow.** A device with no run time has the same effect as missing duct rows.
  Grasshopper asks for the run time of user-defined devices only. So a hood with none gets PHI's 0.5 h/day, and the
  warning names it. A dryer or user-defined device with none is left out, with a warning, because PHI has no value for it.
- **The unit needs a limit temperature** for frost protection, or its row shows an error message.

`SummVent` takes the average airflow and heat recovery from `Ventilation`, so it includes these units. Do not add them
to its extract air input too.

### Section locators and component-ID lookups

Entry-block row positions are **not fixed**, and not a function of the PHPP
version: a section sits lower in a populated project file than in an empty one.
Controllers therefore locate a section by searching a column for its marker
string (`locator_string_header` / `locator_string_entry` in the shape files)
rather than by hard-coding rows. Three rules follow, and all three have been violated:

1. **A locator returns a worksheet row number, not an index.** The scan reads a
   block starting at `_row_start`, so it must `enumerate(xl_data, start=_row_start)`.
   Enumerating from `0` — or from a hard-coded `1` — returns an index that
   happens to be right only when the block starts at row 1.

2. **A component-ID lookup must be bounded to the user-defined entry block.** IDs
   are built as `"<prefix>-<name>"`, where the prefix is read from the ID cell
   beside the matched name. A search that starts at row 1 can match a header,
   label, or note row whose ID cell is empty, producing `"None-<name>"` — a
   string PHPP cannot resolve. Never format an empty prefix into an ID: raise
   `ResolveComponentIDException` instead.

   Bounding matters at *both* ends, because a `Components` component block holds
   **two** lists: the 99 user-defined slots (rows 13–111, IDs `01ud`…`99ud`) that
   PHX writes into, and below them PHI's certified-component library (IDs like
   `2088vs03`). PHPP's own lookups deliberately span both — a user may select
   either — but **PHX's must not**: PHX writes the component and then resolves
   the name it just wrote, so the target is always in the user block. A wide scan
   that reaches the library resolves a colliding name to a real-but-wrong prefix,
   which is a quieter failure than `None-` because the ID *looks* valid.
   `section_first_entry_row .. section_last_entry_row` is the right span.

   Even in that span a name can match the wrong row: two window types can share a
   frame or glazing name with different values, and both get a row. So `Windows`
   takes the ID from the row its own window type was written to
   (`PHPPConnection._component_ids_by_window_type`), not from the name. PHPP itself
   finds the entry by the prefix alone. Ventilators follow the same rule: a unit on
   `Addl vent` takes the ID from the `Components` row of its own ventilator, and a
   Space takes its unit number from the unit row of its own ventilator.
   A surface on `Areas` takes the ID of the `U-Values` block its own Assembly was
   written to (`UValues.get_constructor_phpp_id`). On `U-Values` the layer names are
   in the same column as the Assembly names, so a search by name reads only the name
   cell of each block.
   A `U-Values` block has one share per area section for all its layers. An Assembly
   whose divided layers have different shares, or with more than three materials in a
   layer, does not fit. Each of its divided layers is written as one material with an
   equivalent conductivity (`ConstructorBlock._equivalent_conductivities`), and the
   export warns. The average by area alone gives a U-value that is too high.
   A block has 8 layer rows, and rows past them do not count in the U-value. For an
   Assembly with more layers, PHX first closes the empty rows of its Mass layers. It then
   combines neighbors with one material each until 8 are left (`_combine_neighbors`), which
   keeps the total thickness and resistance, and warns. If framing leaves too few such
   neighbors, the divided layers become equivalent materials first. Two divided layers are
   never combined section by section, because that changes the lower limit of EN ISO 6946.

3. **A list writer measures its block before writing.** Users extend an entry
   block by inserting rows (PHPP's Tools workbook), so capacity is
   `last_entry_row - first_entry_row + 1` on the workbook actually open, never a
   constant. Locate both rows before the first write (a locator run after an
   overflowing write measures the damage), warn through `xl.warn` with the
   section, the count and the capacity, and truncate at the last entry row: rows
   past a block sit outside the workbook's own `SUMIF` ranges and overwrite the
   labels below it. `sheet_io/_row_capacity.py::rows_that_fit` does the check for
   surfaces, thermal bridges, windows, shading, rooms, ventilation units, ducts,
   and the three `Components` lists, and every `find_section_last_entry_row` returns the last entry row, not
   the empty row after it. On `Windows` and `Shading` the end marker sits a few
   rows below the last row that has formulas; the last entry row is the one with
   formulas (152 window rows on a standard blank). A window whose host surface did
   not fit is left out too. A window that no surface lists as a child gets the
   surface of its Component in the same plane that it lies in, or the nearest one. It is left
   out with a warning if there is none. `Windows` and `Shading` take their rows from one
   ordered list in `PHPPConnection`, never from names read back off the worksheet.
   A `Components` block ends above PHPP's own entries (see below). A window type
   that did not fit there uses the row of a type with the same name and values. The psi
   average on that row is weighted with the edge lengths of every type that uses it.
   `Variants` has 26 Assembly slots and 26 window type slots. When Variants are
   activated, an Assembly past the last slot is not linked and keeps its own layers.
   Users type the values of each slot beside its name, and PHPP finds them by the slot
   letter alone. So a second export leaves every name in its slot
   (`Variants._assign_names`), and new names take the free slots. An unused name with
   typed values stays, with a warning, also with `clear_stale`: PHX did not write those
   values. An unused name with none makes room. Two Assemblies that share a name get two
   slots, matched from the top down, because nothing on the worksheet tells them apart.

4. **A project the workbook cannot hold at all is refused before the first write.**
   `write_phx_project_to_phpp` runs its `check_project_*` steps first: more than
   one Variant (`SeveralVariantsException`), more than one Foundation, or one whose type or values PHPP cannot use, such as a heated
   basement with no wall below grade (`GroundExportError`), more Assemblies than `U-Values` has
   blocks (`UValuesCapacityException`), a surface whose Assembly is not in the project
   (`SurfaceAssemblyException`), windows that would get no frame or glazing
   because `Components` has too few rows (`WindowTypeCapacityException`), and more
   ventilators than `Components` or `Addl vent` has rows
   (`VentilatorCapacityException`). Several Variants are refused because a PHPP
   describes one building: its lists would hold every Variant, and single cells such as
   the treated floor area only the last one. Assemblies are refused
   rather than truncated because every surface that uses a missing one would lose
   its U-value. Ventilators are refused because PHPP counts the airflow of a room
   only through its unit, so the ventilation heat loss would be too low. Window
   types are refused because a warning about a window with no frame is easy to miss.
   A type that no window uses, or that matches a type with a row, is not a reason to
   refuse.
   A check may only read; one that reads a formula cell must allow for it being an
   error before the climate is set.

### Messages and failures

The export runs in its own process, so what the user must know crosses to the
Grasshopper component as text on stdout.

- **`xl.warn(text)`** is for anything the user must see: an entry left out, a choice
  PHPP cannot hold, a stale row. `xl.output(text)` is for progress ("Reading",
  "Writing"). Without a `warn` function on `XLConnection`, warnings go to `output`.
- **`hbjson_to_phpp.py` prints each warning as one marked line**,
  `PHX-MESSAGE {"level": "warning", "text": "..."}`. Conversion warnings from Python
  `logging` take the same route. `PHX/_phpp_messages.py` writes and reads these lines.
  `run.read_phpp_messages(stdout)` returns them as (level, text) for the component.
- **A failed export exits with 1 and prints one `error` message.** It says that nothing was
  written, or that the export stopped part-way and the workbook should be closed
  without saving. A traceback goes to stderr, except for a refusal: an exception class of PHX, before the first write.
- **A model that has to be changed is refused with `ModelRefusedError`** (`PHX/model/refusal.py`), a `ValueError`.
  The conversion raises it itself. Honeybee-PH raises a plain `ValueError`, which a real bug can raise too, so
  `honeybee_ph_refusals()` turns only those from a `raise` statement of honeybee-ph into it. Put that around a call
  that reads, scales or checks a model, and not around a whole conversion: any other error must keep its traceback.
- **An export that is told to stop puts Excel's settings back first.** The calculation setting belongs to Excel
  and not to the workbook, so a workbook that is closed and opened again keeps manual calculation. The command line
  turns the first SIGHUP (the user closed the Terminal window), SIGTERM or SIGINT into an exception, so that silent
  mode ends normally, and ignores the ones that follow. That exception is no `Exception`, so code between the signal
  and `main` must not use a bare `except:`. On Windows, SIGBREAK is included, but the system ends the process soon
  after a console closes.
- **An export that is killed leaves a record.** `PHX/_phpp_export_guard.py` keeps the calculation setting to put back in
  a small file, from before silent mode until Excel has the setting again. The next export uses it, and says so in a
  `remark`, if it finds the same Excel (process number and start time) still in manual mode. In any other mode somebody
  changed the setting since, and the record is dropped. PHX cannot tell manual mode that the user chose after the
  export was killed from the manual mode that the export left.
- **One export at a time.** The command line takes a lock before it converts the model, and refuses with `ExportRunningError`
  if another export of the same user holds it. The operating system holds the lock, so it ends with its process.
  Calculation is a setting of all of Excel, so two exports to different workbooks are refused too.
- **The lock and the record are in one folder per user**: `~/Library/Application Support/PHX` on macOS,
  `%LOCALAPPDATA%\PHX` on Windows. Only the command line uses them, not `XLConnection`. A problem with either one never
  stops an export.
- **`run.py` decides failure from the exit code only**, and raises `PHPPExportError`
  with that message. Text on stderr is not a failure. It takes the code from
  `process.wait()`, because IronPython on macOS leaves `returncode` at `None`.
- **On macOS, `_hbjson_to_phpp.sh` runs the export in a Terminal window and waits for it**,
  because Rhino cannot get permission to control Excel. It returns the output and the
  exit code of the export, with stdout and stderr apart, so `run.py` treats both platforms alike. It also ends, with
  an `error` message, if the window does not start the export within 60 seconds
  (`PHX_TERMINAL_START_TIMEOUT`), if macOS refuses access to Terminal, or if the user closes the
  window. An export that starts after the launcher gave up stops before it does anything.
- **`before_first_write`** of `write_phx_project_to_phpp` is called after the checks. The
  command line enters silent mode and unprotects the worksheets there, so a refused workbook
  keeps its protection and is not recalculated. Silent mode around the checks would not do: Excel
  can recalculate by itself when the calculation setting goes back to automatic.
- **The workbook file is copied first.** Before the first write, the command line copies the
  saved file beside itself, as `<name> (before PHX export <date> <time>).xlsx`, and reports it as a
  `remark` message (`PHPP/workbook_copy.py`). It keeps the newest three copies of each
  workbook, never deletes a copy that somebody has edited, and never overwrites a file. The message adds that unsaved changes are not in the copy when Excel reports
  any; a recalculation alone counts as one, so it is not a warning. If there is no file to copy, the export goes on with a warning. `--no-copy`
  turns this off.

### Rows left by an earlier, longer export

PHX writes over an open workbook, so a shorter second export leaves rows of the first one below
its own, and PHPP still counts them. Every list writer checks the rows below the ones it wrote with
`sheet_io/_stale_rows.py::warn_or_clear_stale_rows`. It warns by default, because a user may have
typed those rows, and clears them with `clear_stale=True` (`--clear-stale` on the command line).

- **Clear only what a blank row does not hold.** Leave out PHPP's formulas (`Windows` angles, areas
  and U-values) and its defaults on empty rows (`_TEMPLATE_DEFAULT_FIELDS_BY_SECTION` for `Addl vent`).
  PHX overwrites the four psi-install cells of a `Windows` row, so a clear puts back what the blank
  has there: `empty_row_psi_install` in the shape file.
- **`Components` holds PHPP's own entries.** They fill the last rows of each user-defined block.
  `supplied_rows` in the shape file counts them, from the end of the block because users insert rows
  above them. PHX never writes to or clears them. Above them, only the unbroken run of filled rows
  straight below PHX's rows is stale, so entries a user keeps below an empty row are safe.
- **`Shading` keeps what a user typed beside a window.** Its rows follow `Windows`, so they move when the model changes.
  `write_project_window_surfaces` records which window each row held (`WindowInRow.is_same_window`: name and host
  surface, plus size and place when windows share both). A cell the model has no value for stays only if its row still
  holds that window. Otherwise it is emptied, with a warning. `clear_stale=True` empties it in every row. PHX cannot
  tell its own old value from a typed one, so a value removed from the model stays too, with a warning.
- **An empty list still counts.** With `clear_stale=True` it clears the section. With `False` it does
  not touch the worksheet at all (`Components` still reads and warns).
- **Hot water pipes are in columns, not rows.** `io_hot_water.py` does the same for the columns after the
  pipes it wrote, and always looks, because PHPP goes on counting the heat losses of a pipe left there.
  It clears the length, diameter and insulation. The other inputs hold a formula or a default.
- **Hot water tanks are in columns too**, and PHPP counts the standby losses of each tank unless its type is
  "0-No storage tank". An unused column has a default text for the type and the location, so a clear writes
  those two texts back and empties the other four cells. PHX never writes to or clears the buffer tank column.
- **A row that is written again can keep old cells** if its row class leaves some out. `VentDuctRow` leaves out the
  other air direction, the other shape and the marks of other units, so PHX clears the inputs of those duct rows before
  it writes them, with and without `clear_stale`. With a supply and an exhaust flag in one row, PHPP leaves out the heat
  recovery of the whole building. The marks that assign a duct to a unit are different: without `clear_stale`, the marks
  of units that an earlier export left stay, because PHPP needs two for each unit.
- **A single cell where PHPP calculates its own value** (the two window air change rates of `SummVent`): without
  a modeled value, a formula in the cell is PHPP's or the user's and stays. A number above zero in its place is
  from an earlier export or the user, so PHX warns, and `clear_stale=True` puts back what an empty PHPP of that
  version has. `xl.get_formula` tells the two apart; a value alone cannot. If the Excel framework cannot read
  formulas, the cell stays as it is, with a warning.

- **The three custom area groups of `Areas`** (rows 19 to 21) work the same way: PHX warns about a letter, name or factor
  beside a group that it does not use, and `clear_stale=True` clears it. Old factors beside a group that PHX uses for
  outdoor air or the ground are always cleared.

### Custom area groups: one for each attached Zone

PHPP 10 has three area groups (12 to 14) for surfaces that need a temperature zone of their own.
`phpp_model/areas_custom_groups.py` gives them out:

- **Without a surface towards an attached Zone** the groups are fixed: 12 for floors over outdoor air, 13 for floors to
  any other exposure, 14 for roofs in the ground.
- **With one**, floors over outdoor air take group 12 and roofs in the ground take group 14, if the model has any. Each
  attached Zone takes one of the groups that are left, for all its surfaces, whatever their face type. An attached Zone
  that no surface faces takes none.
- **The letter belongs to the row**: group 12 is `X`, 13 is `Y`, 14 is `Z`. PHPP finds the factors by the letter, but
  `Verification` multiplies each group with the factors in its own row.
- **A model that needs more than three is refused** before the first write. PHX does not merge Zones, also if their
  factors are the same.
- PHPP counts sun and sky radiation only on opaque surfaces with temperature zone `A`, so a surface of an attached Zone has none.
- PHPP counts every window towards outdoor air. PHX warns about a window that faces an attached Zone.
- PHPP 9 has one user-defined factor, which PHX does not write: its attached Zones count as outdoor air.

### Electricity: an authored category replaces the template

A PHPP starts with PHI's template appliances switched on. `Electricity.write_equipment`
applies one rule: **a device category the model authors replaces PHPP's template rows
for that category, and an unauthored category keeps the template.**

- `electricity_item.replaced_template_rows` owns the mapping. It is the only place
  that writes quantity 0:
  - authored refrigeration zeroes all three refrigeration rows;
  - authored interior lighting zeroes the per-occupant lighting row;
  - authored MEL or user-defined devices zero the standard small-device rows.
- Cooking, dishwashing, washing and drying are one row each, which the device writer
  overwrites.
- Every appliance row also gets its "inside the thermal envelope" flag, as a number. PHPP's
  internal heat gains use it.
- A gas dryer writes its auxiliary electricity to the dryer row and its gas to the shape's
  `gas_data` row.
- The outside-dwelling lighting quantity (`E39` in PHPP 10.6) is a formula and is never
  written.

PHPP's residential lighting and standard-device rows take no annual energy. Devices the
model carries as annual kWh (lighting, MEL, custom, elevators) are therefore grouped one
row per category onto the `Other devices` annual rows, where the result is quantity x
energy with the energy in kWh/a (`ANNUAL_ROW_CATEGORIES`). Every shape file maps those rows
in its `other_devices` block: 64-66 in PHPP 10, 31-33 in PHPP 9. They take kWh in the IP
editions too.

The IP editions calculate on an SI copy of the worksheet. Most visible inputs feed it, but a
few do not, and a value typed there changes nothing. The IP shapes list those cells in
`si_inputs`, and the writer puts them on the SI worksheet.

### Climate: library data set or user-defined block

PHPP computes with whatever `Climate!D9`/`D10`/`D12` select; filling the
user-defined block does nothing until it is selected. `write_climate_data` first
tries the model's `PhxPHPPCodes`: write the country, recalculate, check it against
its validation list; then the region; then check the data-set name. Each list is
recomputed from the selectors above it, so every check needs the recalculation
before it. A valid triple selects the library data set and writes no user-defined
block. Any miss puts back the selection the workbook had, and warns with the codes.

If the codes are blank or not found, and the model has monthly climate data, the
export writes the block, names it through the `Klimadaten_Muster` /
`Klimadaten_Muster_Quelle` defined names, and selects it with the shape's
`user_defined_selectors` literals and `ud---00-<name>`. The name is
`PhxSite.climate_name`: the climate's name, or the Site's if the climate has none.
PHPP looks up only the first seven characters of the selector, so any name works.
A blank Site `display_name` still fails PHPP export readiness.

If the model has no monthly climate data (honeybee-ph's default is zero for every
month), the export selects nothing and warns. It still writes the site elevation if
the model has one, because that belongs to the building and corrects any climate.

Validation ranges and selector literals are per-shape data
(`library_validation_ranges`, `user_defined_selectors`), not Python constants.

Rule 2 matters because the failure is silent end-to-end. PHPP reports `#N/A` on
a sheet most users never open, the dependent result cell shows a clean `0`, and
the resulting energy demand stays plausible — only a comparison against an
independently-computed expectation catches it.

### Usage

```python
from PHX.xl import xl_app
from PHX.PHPP import phpp_app

xl = xl_app.XLConnection(xl_framework=xw, output=print)
phpp_conn = phpp_app.PHPPConnection(xl)
with phpp_conn.xl.in_silent_mode():
    phpp_conn.write_certification_config(phx_project)
    phpp_conn.write_climate_data(phx_project)
    phpp_conn.write_project_constructions(phx_project)
    # ... envelope and component writes ...
    phpp_conn.write_project_ventilators(phx_project)
    phpp_conn.write_project_vent_ducting(phx_project)
    phpp_conn.write_project_spaces(phx_project)
    # ... remaining project writes ...
```

`in_silent_mode()` is a context manager on `XLConnection` that disables screen updating, display alerts, and sets calculation to manual on enter. On exit it turns the first two back on, puts back the calculation setting it found (or the one it is given), and recalculates if PHX changed any cells since the last recalculation. A step that fails does not skip the others: it raises `ExcelSettingsError` at the end, or warns if the export itself failed.

---

## PPP Exporter (`to_PPP/`)

**Pattern:** Section-based text serialization

### Modules

| Module | Role |
|---|---|
| `ppp_sections.py` | `PppSection` and `PppFile` dataclasses |
| `ppp_schemas.py` | Schema functions that return `list[PppSection]` for each domain area |
| `ppp_builder.py` | Orchestrates section generation with cross-reference maps |
| `ppp_txt_to_file.py` | Writes UTF-16LE text (no BOM) |

### How it works

1. **Data structures** (`ppp_sections.py`):
    - `PppSection` — `name: str`, `rows: int`, `cols: int`, `values: list[str]`; has `to_lines()` method
    - `PppFile` — `sections: list[PppSection]`; has `to_lines()` method that injects `END_MARKER` after designated sections

2. **Schema functions** (`ppp_schemas.py`) return `list[PppSection]` and cover: meta, EBF, surfaces, thermal bridges, windows, shading, ventilation, U-values, user components, and overbuilt sections. The module also defines the row count of each table (`MAX_SURFACES=100`, `MAX_WINDOWS=152`, etc.) and cross-reference map type aliases (`AssemblyMap`, `GlazingMap`, `FrameMap`, `SurfaceIndexMap`).

3. **Builder** (`ppp_builder.py`): `build_ppp_file(project: PhxProject) -> PppFile` refuses a project with more than one Variant, builds four cross-reference maps (assembly, glazing, frame, surface-index) mapping identifiers to PPP slot indices, checks that the model fits, then calls each schema function in sequence to produce the `PppFile`.

    A PPP file describes one building, so a project with more than one Variant is refused first, with a `PppSeveralVariantsError` that names them. The PHPP export has the same rule.

    A PPP table has a fixed number of rows. A model with too many items is refused with one `PppCapacityError`, which names every table that does not fit, before any section is built. The usable limits are 99 surfaces, 99 Thermal Bridges and 151 windows (the end marker takes the last name of these three tables), 17 Assemblies, 99 glazing types and 99 frame types. All of the Project's Assemblies are written, so all of them count. For either error, `hbjson_to_ppp.py` ends with exit code 1 and only the message on stderr, and `PHX/run.py` raises it to the Grasshopper component.

4. **File writer** (`ppp_txt_to_file.py`): `write_ppp_file(_filepath, _ppp_file)` writes UTF-16LE encoded text with no BOM.

### Usage

```python
from PHX.to_PPP import ppp_builder, ppp_txt_to_file

ppp_file = ppp_builder.build_ppp_file(phx_project)
ppp_txt_to_file.write_ppp_file(target_path, ppp_file)
```

---

## WUFI XML Importer (`from_WUFI_XML/`)

**Pattern:** lxml parsing -> Pydantic v2 validation -> PHX builder functions

### Modules

| Module | Role |
|---|---|
| `read_WUFI_XML_file.py` | Parses WUFI XML into a nested Python dict of `Tag` objects via lxml `XMLPullParser` |
| `wufi_file_types.py` | Pydantic v2 custom types with built-in SI unit conversion (e.g., `Watts`, `M`, `DegreeC`) |
| `wufi_file_schema.py` | Pydantic v2 `BaseModel` classes mirroring the WUFI XML structure |
| `phx_schemas.py` | Builder functions that convert Pydantic WUFI objects into PHX model objects |
| `phx_converter.py` | Single-function entry point: `convert_WUFI_XML_to_PHX_project()` |

### How it works

1. **XML parsing** (`read_WUFI_XML_file.py`): `get_WUFI_XML_file_as_dict()` reads the XML file in 1024-byte chunks via `lxml.etree.XMLPullParser(recover=True, encoding="utf-8")`, then recursively converts the element tree into a nested dict using `xml_to_dict()`. Leaf values become `Tag(text, tag, attrib)` dataclass instances. List-like nodes (detected by a `count` XML attribute or specific tag names) become Python lists.

2. **Unit types** (`wufi_file_types.py`): Custom types (subclassing `float` or `int`) that implement `__get_pydantic_core_schema__` for Pydantic v2. Two base classes:
    - `BaseConverter` — for values with a `unit` attribute; converts to SI via `ph_units.convert()`
    - `BaseCaster` — for values needing type-cast only; handles `None`/`"NONE"` strings

    Concrete types cover power (`Watts`, `KiloWatt`), energy (`kWh`, `kWh_per_M2`), length (`M`, `MM`), temperature (`DegreeC`, `DegreeDeltaK`), airflow (`M3_per_Hour`, `ACH`), and many more.

3. **Pydantic schema** (`wufi_file_schema.py`): `WufiBaseModel` applies a `@model_validator(mode="before")` that calls `unpack_xml_tag()` on every field — converting `Tag` objects into either bare strings or `{"value": ..., "unit_type": ...}` dicts that the unit types understand. The root model is `WUFIplusProject`. Key sub-models include `WufiVariant`, `WufiBuilding`, `WufiZone`, `WufiComponent`, `WufiAssembly`, `WufiWindowType`, `WufiSystem`, `WufiDevice`, `WufiFoundationInterface`, and many more.

4. **PHX builders** (`phx_schemas.py`): Functions named `_PhxClassName` (or `_WufiClassName` for WUFI-specific types) that consume Pydantic objects and produce PHX model objects. A central dispatcher `as_phx_obj(_model, _schema_name, **kwargs)` looks up builders via `getattr` on the module. Type libraries (windows, assemblies, shades, schedules) are built first, then each variant's building, certification, and HVAC systems.

5. **Entry point** (`phx_converter.py`): `convert_WUFI_XML_to_PHX_project(_wufi_xml_project: WUFIplusProject) -> PhxProject` — a thin wrapper that calls `_PhxProject()` from `phx_schemas`.

### Ventilation Rooms for WUFI and METr

WUFI `RoomsVentilation` and the METr room lists are written from
`PHX/model/ventilation_rooms.ventilation_rooms(zone)`, one read-only projection both exporters share.
It returns frozen `VentilationRoom` records: one per ventilated Space, or, when the Zone's
`merge_spaces_by_erv` is set, one per Ventilation Assignment, with floor areas and flows summed and
clear height area-weighted. A row holds the area and airflow of one room, so each merged Space counts as
often as its `quantity`, in these sums and in the averages below, and the merged row has quantity 1. Spaces with
quantity 0 are left out, so a ventilator that serves no others gets no row. The
arithmetic is that of `PhxSpace.__add__` (a left fold, so the floats are
bit-identical). Merged Spaces with one exported ventilation pattern keep it, with the lowest ID Number if
several patterns have the same values. Merged Spaces with different patterns get their airflow-weighted
average: each of the four periods has the average hours and the speed that keeps its airflow, which is the
averaging that Phius 2024 1.4.4.10 describes. An export may not add a pattern to the Project, so the HBJSON
conversion registers the averages (`create_schedules.add_merged_ventilation_patterns`) and the Zone keeps them
in `merged_ventilation_patterns`. The export warns and names the ventilator in two cases: supply and extract
need different averages (one pattern serves both, so only the total is kept), or the Zone has no average that
fits its Spaces, as in a model changed after the conversion. Exporters never construct, copy, rename or merge a `PhxSpace`, so an export allocates
no Space ID Numbers and leaves the model unchanged. PHPP `Addl vent` and PPP keep reading the
unmerged `zone.spaces`. `tests/test_export/test_erv_room_merge_golden.py` pins the room output.

### WUFI utilization zones without ventilation rooms

WUFI does not require its three per-zone lists to have identical membership. A zone can contain
`LoadsPersonsPH` and `LoadsLightingsPH` records for utilization zones that are absent from
`RoomsVentilation` (for example, stairs, corridors, elevator areas, and laundry rooms with no
mechanical ventilation assignment).

The importer therefore builds `PhxSpace` objects in person-load order from the union of person
loads and ventilation rooms. Matching records are joined by name, duplicate-named ventilation
rooms remain distinct, and load-only Spaces take their floor area from
`FloorAreaUtilizationZone`. On export, `LoadsPersonsPH` and `LoadsLightingsPH` include every
Space, while `RoomsVentilation` includes only Spaces with nonzero ventilation airflow. This
preserves WUFI's asymmetric list membership through a WUFI XML → PHX → WUFI XML round-trip.

WUFI XML and METr JSON write the same areas on these rows. A person row's area
(`FloorAreaUtilizationZone` / `flAUZone`) is `PhxSpace.weighted_floor_area` × `quantity`, and its occupants are
`peak_occupancy` × `quantity`, because the row has no quantity of its own. The WUFI importer divides both by the
quantity of the ventilation room. A quantity of 0 turns off the ventilation room only: these rows then keep the
values of one room (`PhxSpace.load_row_quantity`). A lighting row's
`FractionTreatedFloorArea` / `frFloorA` is `PhxZone.space_floor_area_fraction(space)`, the Space's
share of the weighted floor area of all the Zone's Spaces, each counted as often as its `quantity`. The
target applies the row's installed power to that fraction of the Zone's floor area. The importer does not read the
`FractionTreatedFloorArea` of a WUFI file, so re-exporting an imported file writes the calculated share.

### Ventilation assignment boundaries

PHX keeps no assignment as `PhxSpace.vent_unit_id_num = None`. Exporters do
not look up device ID `0`:

- PHPP omits the Space's ventilator assignment.
- WUFI XML and METr JSON emit numeric `0` as a legacy writer convention.
- WUFI import normalizes a missing, blank, or numeric `0` reference back to
  `None`; positive IDs are preserved.
- PPP, PHPP, WUFI, and METr project entry points validate all exported
  ventilation references before section/schema/cell generation.

Use `PhxVariant.ventilation_assignment_issues()` for non-raising diagnostics
and `assert_ventilation_assignments_ready()` at a new project exporter
boundary. Do not infer PHPP K12 window-only mode from an unassigned Space;
summer window-ventilation ACH remains a separate input.

### Full pipeline

```
WUFI XML file (UTF-8)
    |  get_WUFI_XML_file_as_dict()
    v
dict[str, Tag | list | dict]
    |  WUFIplusProject.model_validate(data)
    |    unpack_xml_tag() -> unit type validation -> SI values
    v
WUFIplusProject (Pydantic, fully typed, all SI)
    |  convert_WUFI_XML_to_PHX_project()
    |    _PhxProject() -> type libraries first, then variants
    v
PhxProject (in-memory PHX model)
```

---

## Adding a New Exporter

To add a new export target (e.g., `to_NewFormat/`):

1. **Create a new package** under `PHX/` following the naming convention `to_<FORMAT>/`
2. **Choose a schema pattern:**
    - For tree-structured outputs (XML, JSON): class-name dispatch with schema functions (see `to_WUFI_XML/` or `to_METr_JSON/`)
    - For flat/tabular outputs: section-based builders (see `to_PPP/`)
3. **Implement the layers:**
    - Schema module — functions that describe how each PHX class maps to the target format
    - Converter module — `getattr`-based schema lookup by PHX class name
    - Builder module — entry point that walks the `PhxProject` object graph
    - File writer — handles target encoding and file I/O
4. **Create a CLI entry point** (e.g., `hbjson_to_newformat.py`) that wires up the common pipeline parameters
5. **Add tests** in `tests/test_to_<format>/` with reference output files
