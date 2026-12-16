from pathlib import Path

import pytest
from honeybee_phhvac.ventilation import Ventilator
from lxml import etree

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


@pytest.mark.skipif(
    not hasattr(Ventilator(), "has_summer_bypass"),
    reason="the installed honeybee-ph has no Ventilator.has_summer_bypass",
)
def test_hbjson_ventilator_without_summer_bypass_survives_wufi_export_and_import(tmp_path: Path) -> None:
    source = Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "Multi_Room_Complete.hbjson")
    hbjson = read_HBJSON_file.read_hb_json_from_file(source)
    ventilation_units = [
        room["properties"]["ph_hvac"]["ventilation_system"]["ventilation_unit"]
        for room in hbjson["rooms"]
        if room["properties"]["ph_hvac"].get("ventilation_system")
    ]
    assert ventilation_units
    for ventilation_unit in ventilation_units:
        ventilation_unit["has_summer_bypass"] = False

    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hbjson)
    xml_text = generate_WUFI_XML_from_object(create_project.convert_hb_model_to_PhxProject(hb_model))
    assert set(etree.fromstring(xml_text.encode()).xpath(".//NoSummerBypass/text()")) == {"true"}

    xml_file = tmp_path / "no_summer_bypass.xml"
    xml_file.write_text(xml_text, encoding="utf-8")
    wufi_model = WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(xml_file))
    phx_project = convert_WUFI_XML_to_PHX_project(wufi_model)

    ventilators = [d for v in phx_project.variants for c in v.mech_collections for d in c.ventilation_devices]
    assert ventilators
    assert all(v.params.has_summer_bypass is False for v in ventilators)
