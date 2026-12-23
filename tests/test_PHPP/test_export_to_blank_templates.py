# -*- Python Version: 3.10 -*-

"""Run the full export against the blank PHPP of every supported version, without Excel.

A shape file is a hand-made map of one PHPP edition. These tests check it against the
real workbook. The workbooks are licensed, so each case skips when its file is absent
(see 'private_templates.py'); run them locally after any change to a shape file or a writer.
"""

import pathlib

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import col_offset
from tests.test_PHPP.private_templates import load_fake_workbook, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape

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
