# -*- Python Version: 3.10 -*-

"""Run the full export against the blank PHPP of every supported version, without Excel.

A shape file is a hand-made map of one PHPP edition. These tests check it against the
real workbook. The workbooks are licensed, so each case skips when its file is absent
(see 'private_templates.py'); run them locally after any change to a shape file or a writer.
"""

import pathlib
from collections import Counter

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model import elec_equip
from PHX.model.constructions import PhxConstructionOpaque
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.electricity_item import ElectricityItemXLWriter
from PHX.PHPP.sheet_io.io_areas import Areas
from PHX.PHPP.sheet_io.io_components import Components
from PHX.PHPP.sheet_io.io_electricity import Electricity
from PHX.PHPP.sheet_io.io_shading import Shading
from PHX.PHPP.sheet_io.io_windows import Windows
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import col_offset
from tests.test_PHPP.private_templates import load_fake_workbook, load_formulas, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, parse_cell

HBJSON_FILE = pathlib.Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "Multi_Room_Complete.hbjson")


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_full_export_fits_the_blank_workbook(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(HBJSON_FILE))
    phx_project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)
    apertures = [
        aperture
        for variant in phx_project.variants
        for component in variant.building.opaque_components
        for aperture in component.apertures
    ]
    assert len(apertures) > 1
    for i, aperture in enumerate(apertures):
        aperture.variant_type_name = f"Type {i}"

    shape = load_shape(shape_filename)
    fake_xl = load_fake_workbook(path, {"Data"} | {worksheet.name for _, worksheet in shape})
    phpp = PHPPConnection(XLConnection(xl_framework=fake_xl))
    write_phx_project_to_phpp(phpp, phx_project, activate_variants=True)

    # -- Every window type name sits beside one of the workbook's own type IDs.
    window_type_ids = phpp.variants.get_window_type_phpp_ids()
    assert [window_type_ids[f"Type {i}"].prefix for i in range(len(apertures))] == list("abcdef"[: len(apertures)])
    assert len(phpp.variants.get_window_type_slots()) == 26

    # -- The rows PHX uses for gas and for annual energy are the workbook's own kWh rows.
    electricity = phpp.shape.ELECTRICITY
    unit_col = col_offset(electricity.input_columns.energy_demand_per_use, 1)
    cells = fake_xl.books.active.sheets[electricity.name]
    for row in electricity.other_devices.annual_rows.rows:
        assert cells.range(f"{unit_col}{row}").value in ("kWh/a", "kWh/yr")
    if phpp.version.number_major == "10":  # -- PHPP 9 leaves the unit off its gas row
        assert cells.range(f"{unit_col}{electricity.input_rows.clothes_drying.gas_data}").value == "kWh/Use"


@pytest.mark.parametrize("n_assemblies", [26, 27])
@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_every_assembly_keeps_a_u_value_when_variants_are_activated(shape_filename: str, n_assemblies: int) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(HBJSON_FILE))
    phx_project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)
    assemblies = phx_project.assembly_types
    with phx_project.identity_scope():
        while len(assemblies) < n_assemblies:
            extra = PhxConstructionOpaque()
            extra.layers = next(iter(assemblies.values())).layers
            extra.identifier = f"extra-{len(assemblies)}"
            # -- One name for all of them. The last sorts to the end, so it is the one with no slot at 27.
            extra.display_name = "Extra" if len(assemblies) < n_assemblies - 1 else "Zz last"
            assemblies[extra.identifier] = extra
    # -- Give two surfaces an Assembly of their own: one with the shared name, and the last one.
    shared = list(assemblies.values())[-2]
    first, second, *_ = phx_project.variants[0].building.opaque_components
    first.set_assembly_type(shared)
    second.set_assembly_type(extra)

    shape = load_shape(shape_filename)
    fake_xl = load_fake_workbook(path, {"Data"} | {worksheet.name for _, worksheet in shape})
    messages: list[str] = []
    phpp = PHPPConnection(XLConnection(xl_framework=fake_xl, output=messages.append))
    write_phx_project_to_phpp(phpp, phx_project, activate_variants=True)

    inputs = phpp.shape.UVALUES.constructor.inputs
    cells = fake_xl.books.active.sheets[phpp.shape.UVALUES.name]
    links = []
    for start_row in phpp.u_values.used_constructor_start_rows:
        row = start_row + inputs.first_layer_row_offset
        assert cells.range(f"{inputs.sec_1_conductivity.column}{row}").value is not None
        assert cells.range(f"{inputs.r_si.column}{start_row + inputs.rsi_row_offset}").value is not None
        links.append(cells.range(f"{inputs.variants_layer_name}{row}").value)
    linked = [link for link in links if link]
    assert len(links) == n_assemblies
    assert len(linked) == len(set(linked)) == 26
    warnings = [message for message in messages if "PHPPVariantsCapacityWarning" in message]
    assert len(warnings) == (n_assemblies > 26)
    assert all("Zz last" in warning and "Extra" not in warning for warning in warnings)

    areas = phpp.shape.AREAS
    id_column = areas.surface_rows.inputs.assembly_id.column
    used = {str(cell) for cell in fake_xl.books.active.sheets[areas.name].range(f"{id_column}1:{id_column}200").value}
    assert {f"{n_assemblies - 1:02d}ud-Extra", f"{n_assemblies:02d}ud-Zz last"} <= used


def _formulas_per_row(_path: pathlib.Path, _sheet_name: str) -> Counter[int]:
    return Counter(parse_cell(cell)[1] for cell in load_formulas(_path, _sheet_name))


@pytest.mark.parametrize(
    "shape_filename, kind",
    [*((name, "empty") for name in SHAPE_FILENAMES), ("EN_10_6.json", "empty_xxl"), ("EN_10_6.json", "example")],
)
def test_the_last_entry_row_is_the_last_one_phpp_calculates(shape_filename: str, kind: str) -> None:
    """The rows between the last entry row and the end marker hold few formulas or none."""
    path = template_path(shape_filename, kind)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename)
    fake_xl = load_fake_workbook(path, {shape.AREAS.name, shape.WINDOWS.name, shape.SHADING.name})
    xl = XLConnection(xl_framework=fake_xl)
    areas, windows, shading = Areas(xl, shape.AREAS), Windows(xl, shape.WINDOWS), Shading(xl, shape.SHADING)

    for sheet_name, last_row in (
        (shape.WINDOWS.name, windows.last_entry_row),
        (shape.SHADING.name, shading.entry_row_end),
    ):
        formulas = _formulas_per_row(path, sheet_name)
        assert formulas[last_row] == formulas[last_row - 1] > formulas[last_row + 1], sheet_name
    assert windows.row_capacity == shading.row_capacity

    # -- PHPP numbers its 'Areas' rows from 1, so the last number is the capacity.
    cells = fake_xl.books.active.sheets[shape.AREAS.name]
    for block, rows in (
        (areas.surfaces, shape.AREAS.surface_rows),
        (areas.thermal_bridges, shape.AREAS.thermal_bridge_rows),
    ):
        assert cells.range(f"{rows.locator_col_entry}{block.section_last_entry_row}").value == block.row_capacity


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_the_shape_file_describes_what_a_blank_workbook_already_holds(shape_filename: str) -> None:
    """PHPP's own 'Components' entries fill the last rows of each block, and nothing above them is named."""
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename)
    fake_xl = load_fake_workbook(path, {shape.COMPONENTS.name, shape.WINDOWS.name})
    xl = XLConnection(xl_framework=fake_xl)
    components, windows = Components(xl, shape.COMPONENTS), Windows(xl, shape.WINDOWS)

    cells = fake_xl.books.active.sheets[shape.COMPONENTS.name]
    for block, name_column in (
        (components.glazings, shape.COMPONENTS.glazings.inputs.description.column),
        (components.frames, shape.COMPONENTS.frames.inputs.description.column),
        (components.ventilators, shape.COMPONENTS.ventilators.inputs.display_name.column),
    ):
        rows = range(block.section_first_entry_row, block.section_last_entry_row + 1)
        assert len(rows) == 99
        named = [row for row in rows if cells.range(f"{name_column}{row}").value]
        assert named == list(rows[block.row_capacity :])

    cells, inputs = fake_xl.books.active.sheets[shape.WINDOWS.name], shape.WINDOWS.window_rows.inputs
    for column in (inputs.psi_i_left, inputs.psi_i_right, inputs.psi_i_bottom, inputs.psi_i_top):
        values = cells.range(f"{column.column}{windows.first_entry_row}:{column.column}{windows.last_entry_row}").value
        assert set(values) == {shape.WINDOWS.window_rows.empty_row_psi_install}


@pytest.mark.parametrize("shape_filename", [name for name in SHAPE_FILENAMES if name.endswith("IP.json")])
def test_every_ip_appliance_input_reaches_the_si_calculation(shape_filename: str) -> None:
    """The IP editions calculate on SI worksheets, and not every visible input is linked to them."""
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename).ELECTRICITY
    fake_xl = FakeXLFramework(sheet_names=[shape.name, f"{shape.name} SI"])
    devices = [device_class() for device_class in elec_equip.get_device_type_map().values()]
    Electricity(XLConnection(xl_framework=fake_xl), shape).write_equipment(
        [ElectricityItemXLWriter(device) for device in devices]
    )

    written = fake_xl.written_state()
    visible_formulas, si_formulas = load_formulas(path, shape.name), load_formulas(path, f"{shape.name} SI")
    written_to_si = set(written.get(f"{shape.name} SI", {}))
    not_linked = {
        cell
        for cell in written[shape.name]
        if cell not in written_to_si and f"{shape.name}!{cell}" not in si_formulas.get(cell, "").replace("$", "")
    }
    replaced_links = {cell for cell in written[shape.name] if f"{shape.name} SI" in visible_formulas.get(cell, "")}
    assert not_linked == set(), "map these in the shape file's 'si_inputs'"
    assert replaced_links == set(), "the visible cell shows the SI input: set 'write_visible_cell' to false"
