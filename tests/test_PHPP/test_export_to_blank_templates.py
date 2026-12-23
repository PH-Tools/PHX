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
from tests.test_PHPP.private_templates import load_fake_workbook, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape

HBJSON_FILE = pathlib.Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "Multi_Room_Complete.hbjson")

# -- #354: these editions word the DHW recirculation header differently from their shape file.
_KNOWN_FAILURES = {"EN_10_4IP.json": "#354", "EN_10_6IP.json": "#354"}


@pytest.mark.parametrize(
    "shape_filename",
    [
        (
            pytest.param(name, marks=pytest.mark.xfail(reason=_KNOWN_FAILURES[name], strict=True))
            if name in _KNOWN_FAILURES and template_path(name).exists()
            else name
        )
        for name in SHAPE_FILENAMES
    ],
)
def test_full_export_fits_the_blank_workbook(shape_filename: str, reset_class_counters) -> None:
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
    write_phx_project_to_phpp(phpp, phx_project)

    # -- Every window type name sits beside one of the workbook's own type IDs.
    variants_sheet = fake_xl.books.active.sheets[phpp.shape.VARIANTS.name]
    written_ids = {
        name: variants_sheet.cells.get((col - 1, row)) for (col, row), name in variants_sheet.written.items()
    }
    assert written_ids == {f"Type {i}": "abcdefghijklmnopqrstuvwxyz"[i] for i in range(len(apertures))}
