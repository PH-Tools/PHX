from pathlib import Path

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model.project import PhxProject
from tests.conftest import _reset_phx_class_counters


@pytest.fixture(scope="session")
def phx_project_from_hbjson() -> PhxProject:
    """A PhxProject created from an HBJSON file."""

    _reset_phx_class_counters()
    SOURCE_HBJSON_FILE = Path(
        "tests", "reference_files", "from_grasshopper_tests", "hbjson", "Multi_Room_Complete.hbjson"
    )
    hb_json_dict = read_HBJSON_file.read_hb_json_from_file(SOURCE_HBJSON_FILE)
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)
    phx_project_hbjson = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=True, _merge_faces=True
    )

    return phx_project_hbjson


@pytest.fixture(scope="session")
def phx_project_from_wufi_xml() -> PhxProject:
    """A PhxProject created from WUFI-XML [Multi_Room_Complete.xml]"""

    _reset_phx_class_counters()
    SOURCE_XML_FILE = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "Multi_Room_Complete.xml")
    wufi_xml_data = get_WUFI_XML_file_as_dict(SOURCE_XML_FILE)
    wufi_xml_model = WUFIplusProject.model_validate(wufi_xml_data)
    phx_project = convert_WUFI_XML_to_PHX_project(wufi_xml_model)

    return phx_project


@pytest.fixture(scope="session")
def phx_project_from_wufi_xml_MF_LOWRISE() -> PhxProject:
    """A PhxProject created from WUFI-XML [_multifamily_lowrise.xml]"""

    _reset_phx_class_counters()
    SOURCE_XML_FILE = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "_multifamily_lowrise.xml")
    wufi_xml_data = get_WUFI_XML_file_as_dict(SOURCE_XML_FILE)
    wufi_xml_model = WUFIplusProject.model_validate(wufi_xml_data)
    phx_project = convert_WUFI_XML_to_PHX_project(wufi_xml_model)

    return phx_project


@pytest.fixture(scope="session")
def phx_project_from_wufi_xml_MF_MIDRISE() -> PhxProject:
    """A PhxProject created from WUFI-XML [_multifamily_midrise.xml]"""

    _reset_phx_class_counters()
    SOURCE_XML_FILE = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "_multifamily_midrise.xml")
    wufi_xml_data = get_WUFI_XML_file_as_dict(SOURCE_XML_FILE)
    wufi_xml_model = WUFIplusProject.model_validate(wufi_xml_data)
    phx_project = convert_WUFI_XML_to_PHX_project(wufi_xml_model)

    return phx_project


@pytest.fixture(scope="session")
def phx_project_from_wufi_xml_MF_10_STORY_NO_WIN() -> PhxProject:
    """A PhxProject created from WUFI-XML [_multifamily_10_story_no_win.xml]"""

    _reset_phx_class_counters()
    SOURCE_XML_FILE = Path(
        "tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "_multifamily_10_story_no_win.xml"
    )
    wufi_xml_data = get_WUFI_XML_file_as_dict(SOURCE_XML_FILE)
    wufi_xml_model = WUFIplusProject.model_validate(wufi_xml_data)
    phx_project = convert_WUFI_XML_to_PHX_project(wufi_xml_model)

    return phx_project


@pytest.fixture(scope="session")
def phx_project_from_wufi_xml_SCHOOL() -> PhxProject:
    """A PhxProject created from WUFI-XML [School.xml]"""

    _reset_phx_class_counters()
    SOURCE_XML_FILE = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "School.xml")
    wufi_xml_data = get_WUFI_XML_file_as_dict(SOURCE_XML_FILE)
    wufi_xml_model = WUFIplusProject.model_validate(wufi_xml_data)
    phx_project = convert_WUFI_XML_to_PHX_project(wufi_xml_model)

    return phx_project
