# -*- Python Version: 3.10 -*-

"""Tests that the ventilation type of the model reaches the PHPP 'Ventilation' worksheet."""

import pathlib

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model.hvac import PhxDeviceVentilator
from PHX.model.project import PhxProject, PhxVariant
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_ventilation import Ventilation
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.private_templates import load_fake_workbook, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

HBJSON_FILE = pathlib.Path("tests", "test_xl_replay", "fixtures", "Multi_Room_Apertures.hbjson")
BALANCED = "1-Balanced PH ventilation with HR"
EXTRACT_AIR = "2-Extract air unit"
WINDOW = "3-Only window ventilation"


def _project(_sys_type: int = 1) -> PhxProject:
    """A Honeybee model with one ventilation system of the given type, serving two Spaces."""
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(HBJSON_FILE))
    hvac = [hb_room.properties.ph_hvac for hb_room in hb_model.rooms]
    [shared_system] = {id(_.ventilation_system): _.ventilation_system for _ in hvac if _.ventilation_system}.values()
    system = shared_system.duplicate()
    system.sys_type = _sys_type
    for room_hvac in hvac:
        if room_hvac.ventilation_system:
            room_hvac.set_ventilation_system(system)
    return create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)


def _write(_shape_filename: str, _phx_project: PhxProject) -> tuple[str, list[str]]:
    """Write the ventilation type to an empty worksheet. Return the cell and the messages."""
    shape = load_shape(_shape_filename)
    vent_type = shape.VENTILATION.vent_type
    multi_unit = shape.VENTILATION.multi_unit_on
    seed = {
        f"{vent_type.locator_col}12": vent_type.locator_string,
        f"{multi_unit.locator_col}15": multi_unit.locator_string,
    }
    fake_xl = FakeXLFramework(sheet_names=[shape.VENTILATION.name], seed={shape.VENTILATION.name: seed})
    messages: list[str] = []
    phpp = object.__new__(PHPPConnection)
    phpp.easyPh = False
    phpp.xl = XLConnection(xl_framework=fake_xl, output=messages.append)
    phpp.shape = shape
    phpp.ventilation = Ventilation(phpp.xl, shape.VENTILATION)
    phpp.write_project_ventilation_type(_phx_project)
    written = fake_xl.written_state()[shape.VENTILATION.name]
    return written[f"{vent_type.input_column}12"], [m for m in messages if "PHPPVentilationTypeWarning" in m]


def _add_second_unit(_phx_project: PhxProject, _sys_type: int) -> None:
    [variant] = _phx_project.variants
    unit = PhxDeviceVentilator(display_name="Second Unit")
    unit.id_num = 2
    unit.params.sys_type = _sys_type
    variant.mech_collections[0].add_new_mech_device("second-unit", unit)
    next(space for zone in variant.building.zones for space in zone.spaces).vent_unit_id_num = unit.id_num


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
@pytest.mark.parametrize("sys_type, option", [(1, BALANCED), (2, EXTRACT_AIR), (3, WINDOW)])
def test_the_type_of_the_model_is_written(shape_filename: str, sys_type: int, option: str) -> None:
    assert _write(shape_filename, _project(sys_type)) == (option, [])


def test_units_of_one_type_write_that_type() -> None:
    phx_project = _project(2)
    _add_second_unit(phx_project, 2)

    assert _write("EN_10_6.json", phx_project) == (EXTRACT_AIR, [])


def test_a_model_with_no_unit_that_serves_a_space_is_balanced() -> None:
    phx_project = _project(2)
    for zone in phx_project.variants[0].building.zones:
        zone.spaces.clear()

    assert _write("EN_10_6.json", phx_project) == (BALANCED, [])


def test_units_of_different_types_write_balanced_with_a_warning() -> None:
    phx_project = _project(1)
    _add_second_unit(phx_project, 2)

    option, [warning] = _write("EN_10_6.json", phx_project)

    assert option == BALANCED
    assert f"{EXTRACT_AIR}: Second Unit" in warning


@pytest.mark.parametrize(
    "sys_types, option, n_warnings",
    [((2, 3), BALANCED, 1), ((3, 2), BALANCED, 1), ((None, 2), EXTRACT_AIR, 0), ((2, None), EXTRACT_AIR, 0)],
)
def test_every_variant_counts(sys_types: tuple[int | None, ...], option: str, n_warnings: int) -> None:
    """None is a Variant with no ventilator."""
    variants = [_project(sys_type).variants[0] if sys_type else PhxVariant() for sys_type in sys_types]

    written, warnings = _write("EN_10_6.json", PhxProject(variants=variants))

    assert written == option
    assert len(warnings) == n_warnings


def test_a_type_phpp_does_not_have_writes_balanced_with_a_warning() -> None:
    option, [warning] = _write("EN_10_6.json", _project(7))

    assert option == BALANCED
    assert "unknown type 7" in warning


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_an_extract_air_model_exports_to_the_blank_workbook(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename)
    fake_xl = load_fake_workbook(path, {"Data"} | {worksheet.name for _, worksheet in shape})
    vent_type = shape.VENTILATION.vent_type
    cell = fake_xl.books.active.sheets[shape.VENTILATION.name].range(f"{vent_type.input_column}12")
    assert cell.value == BALANCED

    write_phx_project_to_phpp(PHPPConnection(XLConnection(xl_framework=fake_xl)), _project(2))

    assert cell.value == EXTRACT_AIR
    # -- The options are the entries of PHPP's own drop-down list.
    assert set(vent_type.options.values()) <= set(fake_xl.books.active.sheets["Data"].cells.values())
