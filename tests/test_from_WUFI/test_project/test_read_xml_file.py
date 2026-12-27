import pathlib

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict, get_WUFI_xml_file_as_str
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model.project import PhxProject


def test_read_xml_file(reset_class_counters) -> None:
    SOURCE_FILE = pathlib.Path(
        "tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "Multi_Room_Complete.xml"
    )
    wufi_xml_data = get_WUFI_XML_file_as_dict(SOURCE_FILE)

    # -- make sure it returned something
    assert len(wufi_xml_data) > 1

    # -- make sure it has the right top-level keys
    for k in [
        "DataVersion",
        "UnitSystem",
        "ProgramVersion",
        "Scope",
        "DimensionsVisualizedGeometry",
        "ProjectData",
        "UtilisationPatternsVentilation",
        "UtilizationPatternsPH",
        "Variants",
        "Assemblies",
        "WindowTypes",
        "SolarProtectionTypes",
    ]:
        assert k in wufi_xml_data


def test_read_xml_and_convert_to_phx_project(reset_class_counters) -> None:
    SOURCE_FILE = pathlib.Path(
        "tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "Multi_Room_Complete.xml"
    )
    wufi_xml_data = get_WUFI_XML_file_as_dict(SOURCE_FILE)
    wufi_xml_model = WUFIplusProject.model_validate(wufi_xml_data)
    phx_project = convert_WUFI_XML_to_PHX_project(wufi_xml_model)

    assert isinstance(phx_project, PhxProject)


# -- The 'erv_room_merge' files hold only a list of rooms.
PROJECT_FILES = sorted(pathlib.Path("tests", "reference_files").glob("*/wufi_xml/*.xml"))


@pytest.mark.parametrize("source_file", PROJECT_FILES, ids=lambda p: f"{p.parts[2]}/{p.name}")
def test_every_wufi_reference_file_imports(source_file: pathlib.Path, reset_class_counters) -> None:
    wufi_xml_model = WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(source_file))

    assert isinstance(convert_WUFI_XML_to_PHX_project(wufi_xml_model), PhxProject)


def test_read_utf8_xml_file_with_non_ascii_names(tmp_path) -> None:
    # -- PHX writes WUFI-XML as UTF-8; it must not be read back with the OS locale encoding
    name = "Wohnzimmer 客廳 20°C"
    file_path = tmp_path / "non_ascii.xml"
    file_path.write_text(
        f'<?xml version="1.0" ?><WUFIplusProject><Name>{name}</Name></WUFIplusProject>', encoding="utf-8"
    )
    assert name in get_WUFI_xml_file_as_str(file_path)
