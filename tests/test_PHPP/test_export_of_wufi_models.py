"""The PHPP export of WUFI models with no circulation pipe, or with a Space that has no airflow (#470)."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model.enums.hvac import PhxHotWaterTankType
from PHX.model.hvac.piping import PhxHotWaterPipingMaterial, PhxPipeSegment
from PHX.model.hvac.water import PhxHotWaterTank
from PHX.model.project import PhxProject
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.hot_water_piping import RecircPipingInput
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.private_templates import load_fake_workbook, template_path
from tests.test_PHPP.test_sheet_io.conftest import load_shape

WUFI_FILES = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml")
SHAPE_FILENAME = "EN_10_6.json"


def _read_project(_filename: str) -> PhxProject:
    file_data = get_WUFI_XML_file_as_dict(WUFI_FILES / _filename)
    return convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(file_data))


def _pipe_groups(*_lengths: float) -> list[list[PhxPipeSegment]]:
    """One group for each length."""
    return [[PhxPipeSegment.from_length("", length, PhxHotWaterPipingMaterial.COPPER_K, 0.02)] for length in _lengths]


def test_pipe_groups_without_length_take_no_column():
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape(SHAPE_FILENAME)
    connection.easyPh = False
    connection.hot_water = Mock()
    mech_collection = SimpleNamespace(
        dhw_tank_devices=[],
        dhw_distribution_piping_segments_by_diam=_pipe_groups(0, 1, 2, 3, 4, 5),
        dhw_recirc_piping_segments_by_diam=_pipe_groups(0, 6, 7, 8, 9, 10),
        _distribution_num_hw_tap_points=1,
    )

    connection.write_project_hot_water(
        SimpleNamespace(variants=[SimpleNamespace(default_mech_collection=mech_collection)])
    )

    for write, lengths in (
        (connection.hot_water.write_branch_piping, [1, 2, 3, 4, 5]),
        (connection.hot_water.write_recirc_piping, [6, 7, 8, 9, 10]),
    ):
        [inputs] = write.call_args.args
        assert [sum(segment.length_m for segment in item.phx_pipe) for item in inputs] == lengths
        assert [item.input_column for item in inputs] == ["J", "K", "L", "M", "N"]


def _tank(_name: str) -> PhxHotWaterTank:
    tank = PhxHotWaterTank()
    tank.display_name = _name
    tank.params.tank_type = PhxHotWaterTankType.DHW_ONLY
    return tank


@pytest.mark.parametrize("n_too_many", (0, 1, 2))
def test_tanks_and_pipes_that_do_not_fit_are_named_in_one_warning_per_kind(n_too_many):
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape(SHAPE_FILENAME)
    connection.easyPh = False
    connection.hot_water = Mock()
    connection.xl = Mock()
    no_storage = _tank("No storage")
    no_storage.params.tank_type = PhxHotWaterTankType.NONE
    mech_collection = SimpleNamespace(
        dhw_tank_devices=[*(_tank(f"Tank {i}") for i in range(1, 3 + n_too_many)), no_storage],
        dhw_distribution_piping_segments_by_diam=_pipe_groups(0, *range(11, 16 + n_too_many)),
        dhw_recirc_piping_segments_by_diam=_pipe_groups(0, *range(21, 26 + n_too_many)),
        _distribution_num_hw_tap_points=1,
    )

    connection.write_project_hot_water(
        SimpleNamespace(variants=[SimpleNamespace(default_mech_collection=mech_collection)])
    )

    warnings = [call.args[0] for call in connection.xl.warn.call_args_list]
    left_out = (
        [f"'Tank {i}'" for i in range(3, 3 + n_too_many)],
        [f"20 mm ({length}.0 m long)" for length in range(16, 16 + n_too_many)],
        [f"20 mm ({length}.0 m long)" for length in range(26, 26 + n_too_many)],
    )
    kinds = ("hot water tanks", "branch pipe diameters", "circulation pipe diameters")
    assert len(warnings) == (3 if n_too_many else 0)
    for warning, kind, names in zip(warnings, kinds, left_out, strict=False):
        assert kind in warning
        assert warning.strip().endswith(f"are missing: {', '.join(names)}.")


@pytest.mark.parametrize(
    "tanks, written, named_in_warning",
    [
        ("A- B C", "B C", None),
        ("A- B- C", "A- C", None),
        ("A- B C D", "B C", "'D'"),
        # -- These export as before
        ("A- B C-", "A- B", None),
        ("A- B", "A- B", None),
        ("A B C-", "A B", None),
    ],
)
def test_a_tank_without_storage_takes_no_column_that_a_tank_with_storage_needs(tanks, written, named_in_warning):
    def tank(_name: str) -> PhxHotWaterTank:
        new_tank = _tank(_name)
        if _name.endswith("-"):
            new_tank.params.tank_type = PhxHotWaterTankType.NONE
        return new_tank

    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape(SHAPE_FILENAME)
    connection.easyPh = False
    connection.hot_water, connection.xl = Mock(), Mock()
    mech_collection = SimpleNamespace(
        dhw_tank_devices=[tank(name) for name in tanks.split()],
        dhw_distribution_piping_segments_by_diam=[],
        dhw_recirc_piping_segments_by_diam=[],
        _distribution_num_hw_tap_points=1,
    )

    connection.write_project_hot_water(
        SimpleNamespace(variants=[SimpleNamespace(default_mech_collection=mech_collection)])
    )

    [inputs] = connection.hot_water.write_tanks.call_args.args
    assert " ".join(item.phx_tank.display_name for item in inputs) == written
    assert [item.input_column for item in inputs] == ["J", "M"]
    warnings = [call.args[0].strip() for call in connection.xl.warn.call_args_list]
    assert [warning.split("are missing: ")[1] for warning in warnings] == (
        [f"{named_in_warning}."] if named_in_warning else []
    )


def test_a_circulation_pipe_without_length_has_no_cells():
    [pipe_group] = _pipe_groups(0)
    assert RecircPipingInput(load_shape(SHAPE_FILENAME).DHW, pipe_group, 0).create_xl_items("DHW", 20) == []


def test_a_space_with_no_airflow_is_written_with_its_own_schedule():
    project = _read_project("School.xml")
    project_schedules = {id(schedule) for schedule in project.utilization_patterns_ventilation}
    spaces = [space for zone in project.variants[0].building.zones for space in zone.spaces]
    assert any(id(space.ventilation.schedule) not in project_schedules for space in spaces)
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape(SHAPE_FILENAME)
    connection.easyPh = False
    connection.addnl_vent = Mock()
    connection.check_project_ventilators = Mock()
    connection.xl = Mock()
    unit_numbers = {
        (id(variant), ventilator.id_num): 1
        for variant in project.variants
        for _, ventilator in connection._iter_variant_collection_ventilators(variant)
    }
    connection._unit_numbers_by_ventilator = Mock(return_value=unit_numbers)

    connection.write_project_spaces(project)

    [rows] = connection.addnl_vent.write_spaces.call_args.args
    assert [(row.phx_room_vent, row.phx_vent_pattern) for row in rows] == [
        (space, space.ventilation.schedule) for space in spaces
    ]


@pytest.mark.parametrize("filename", ["Default_Model_Single_Zone.xml", "School.xml"])
def test_the_model_is_exported_to_the_blank_phpp(filename):
    template = template_path(SHAPE_FILENAME)
    if not template.exists():
        pytest.skip(f"licensed workbook absent: {template}")
    sheet_names = {"Data"} | {worksheet.name for _, worksheet in load_shape(SHAPE_FILENAME)}
    phpp = PHPPConnection(XLConnection(xl_framework=load_fake_workbook(template, sheet_names)))

    write_phx_project_to_phpp(phpp, _read_project(filename))
