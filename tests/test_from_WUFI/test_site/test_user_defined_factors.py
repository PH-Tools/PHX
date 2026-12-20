from pathlib import Path

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import Tag, get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import (
    WufiCO2FactorsUserDef,
    WufiPEFactorsUserDef,
    WUFIplusProject,
)
from PHX.model.enums.phx_site import SiteEnergyFactorSelection


@pytest.mark.parametrize(
    "raw_value, unit",
    [
        ("0", "Btu/Btu"),
        ("0.0", "Btu/Btu"),
        ("0", "kWh/kWh"),
        ("0.0", "kWh/kWh"),
        (" 0.0 ", "kWh/kWh"),
    ],
)
def test_pe_factor_user_def_accepts_zero(raw_value: str, unit: str) -> None:
    factor = WufiPEFactorsUserDef.model_validate({"PEF5": Tag(text=raw_value, tag="PEF5", attrib={"unit": unit})})
    assert factor.root == 0.0


@pytest.mark.parametrize(
    "raw_value, unit",
    [
        ("0", "g/kBtu"),
        ("0.0", "g/kBtu"),
        ("0", "g/kWh"),
        ("0.0", "g/kWh"),
        (" 0.0 ", "g/kWh"),
    ],
)
def test_co2_factor_user_def_accepts_zero(raw_value: str, unit: str) -> None:
    factor = WufiCO2FactorsUserDef.model_validate({"CO2F4": Tag(text=raw_value, tag="CO2F4", attrib={"unit": unit})})
    assert factor.root == 0.0


@pytest.mark.parametrize(
    "model_cls, tag_name, unit",
    [
        (WufiPEFactorsUserDef, "PEF5", "Btu/Btu"),
        (WufiCO2FactorsUserDef, "CO2F4", "g/kBtu"),
    ],
)
@pytest.mark.parametrize("raw_value", [None, "", "   "])
def test_user_def_factors_reject_missing_or_blank_values(
    model_cls: type[WufiPEFactorsUserDef] | type[WufiCO2FactorsUserDef],
    tag_name: str,
    unit: str,
    raw_value: str | None,
) -> None:
    with pytest.raises(Exception, match="Error converting"):
        model_cls.model_validate({tag_name: Tag(text=raw_value, tag=tag_name, attrib={"unit": unit})})


def test_xml_import_preserves_zero_valued_custom_pe_and_co2_factors(tmp_path: Path) -> None:
    source_xml = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")

    old_pe = '<PEF5 unit="Btu/Btu">1.8</PEF5>'
    old_co2_zero = '<CO2F4 unit="g/kBtu">15.66</CO2F4>'
    old_co2_nonzero = '<CO2F0 unit="g/kBtu">90.86</CO2F0>'
    assert old_pe in xml_text
    assert old_co2_zero in xml_text
    assert old_co2_nonzero in xml_text

    patched_xml = (
        xml_text.replace(old_pe, '<PEF5 unit="Btu/Btu">0</PEF5>', 1)
        .replace(old_co2_zero, '<CO2F4 unit="g/kBtu">0.0</CO2F4>', 1)
        .replace(old_co2_nonzero, '<CO2F0 unit="g/kBtu">100.0</CO2F0>', 1)
    )
    xml_path = tmp_path / "zero_user_def_factors.xml"
    xml_path.write_text(patched_xml, encoding="utf-8")

    wufi_xml_data = get_WUFI_XML_file_as_dict(xml_path)
    wufi_xml_model = WUFIplusProject.model_validate(wufi_xml_data)
    phx_project = convert_WUFI_XML_to_PHX_project(wufi_xml_model)

    factors = phx_project.variants[0].site.energy_factors
    assert factors.selection_pe_co2_factor == SiteEnergyFactorSelection.USER_DEFINED
    assert len(factors.pe_factors) == 16
    assert len(factors.co2_factors) == 16
    assert factors.pe_factors["ELECTRICITY_MIX"].value == 0.0
    assert factors.co2_factors["WOOD"].value == 0.0
    # Non-default custom siblings confirm non-zero user-defined factors are preserved alongside zeros.
    assert factors.pe_factors["ELECTRICITY_PV"].value == pytest.approx(1.7)
    assert factors.co2_factors["OIL"].value == pytest.approx(341.214, rel=1e-3)
