"""The PHPP export of WUFI models with no circulation pipe, or with a Space that has no airflow (#470)."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model.hvac.piping import PhxHotWaterPipingMaterial, PhxPipeSegment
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


def test_circulation_pipes_without_length_write_nothing():
    def items(*_lengths: float) -> list:
        pipes = [
            PhxPipeSegment.from_length("", length, PhxHotWaterPipingMaterial.COPPER_K, 0.02) for length in _lengths
        ]
        return RecircPipingInput(load_shape(SHAPE_FILENAME).DHW, pipes, 0).create_xl_items("DHW", 20)

    assert items(0.0) == []
    assert [item.write_value for item in items(0.0, 5.0)] == [item.write_value for item in items(5.0)] != []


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
