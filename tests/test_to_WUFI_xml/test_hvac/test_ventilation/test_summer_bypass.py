from pathlib import Path

import pytest
from honeybee_ph.bldg_segment import PhVentilationSummerBypassMode
from lxml import etree

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.model.enums.hvac import PhxSummerBypassMode
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.ventilation import PhxDeviceVentilator, PhxDeviceVentilatorParams
from PHX.model.identity import identity_scope
from PHX.model.project import PhxVariant
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def test_standalone_ventilator_ph_params_defaults_no_summer_bypass_to_true() -> None:
    params = PhxDeviceVentilatorParams()

    result = generate_WUFI_XML_from_object(params, _header="", _schema_name="_DeviceVentilatorPhParams")

    assert "<NoSummerBypass>true</NoSummerBypass>" in result


@pytest.mark.parametrize(
    "mode, expected_xml",
    [
        (PhxSummerBypassMode.ALWAYS, "true"),
        (PhxSummerBypassMode.NONE, "false"),
        (PhxSummerBypassMode.TEMP_CONTROLLED, "false"),
        (PhxSummerBypassMode.ENTHALPY_CONTROLLED, "false"),
    ],
)
def test_variant_derives_wufi_no_summer_bypass_from_summer_bypass_mode(
    mode: PhxSummerBypassMode, expected_xml: str
) -> None:
    with identity_scope():
        variant = PhxVariant()
        variant.phius_cert.ph_building_data.summer_ventilation.summer_bypass_mode = mode
        vent = PhxDeviceVentilator()
        variant.default_mech_collection.add_new_mech_device(vent.identifier, vent)

    xml_text = generate_WUFI_XML_from_object(variant, _header="Variant", _schema_name="_PhxVariant")
    assert set(etree.fromstring(xml_text.encode()).xpath(".//NoSummerBypass/text()")) == {expected_xml}


@pytest.mark.parametrize(
    "bypass_mode, expected_wufi, expected_metr",
    [
        ("4-ALWAYS", "true", True),
        ("2-TEMPERATURE CONTROLLED", "false", False),
    ],
)
def test_hbjson_summer_bypass_mode_drives_both_wufi_and_metr_exports(
    bypass_mode: str, expected_wufi: str, expected_metr: bool
) -> None:
    source = Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "Multi_Room_Complete.hbjson")
    hbjson = read_HBJSON_file.read_hb_json_from_file(source)
    for seg in hbjson["properties"]["ph"]["bldg_segments"]:
        seg["summer_ventilation"]["summer_bypass_mode"] = PhVentilationSummerBypassMode(bypass_mode).to_dict()
    for room in hbjson["rooms"]:
        vent_sys = room["properties"]["ph_hvac"].get("ventilation_system")
        if vent_sys:
            # Legacy HBJSON with contradicting 'has_summer_bypass' must not override segment summer_bypass_mode.
            vent_sys["ventilation_unit"]["has_summer_bypass"] = bypass_mode == "4-ALWAYS"

    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hbjson)
    phx_project = create_project.convert_hb_model_to_PhxProject(hb_model)

    xml_text = generate_WUFI_XML_from_object(phx_project)
    assert set(etree.fromstring(xml_text.encode()).xpath(".//NoSummerBypass/text()")) == {expected_wufi}

    metr = generate_metr_json_dict(phx_project)
    ventilator_flags = [
        dev["noSByP"]
        for var in metr["lVariant"]
        for sys in var["HVAC"]["lSystem"]
        for dev in sys["lDevice"]
        if dev["typeDev"] == 1
    ]
    assert ventilator_flags
    assert all(flag is expected_metr for flag in ventilator_flags)
