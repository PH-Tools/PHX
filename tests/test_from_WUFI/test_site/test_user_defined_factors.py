import re
from pathlib import Path

import pytest
from pydantic import ValidationError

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


@pytest.mark.parametrize("tag", ["PEF5", "CO2F4"])
@pytest.mark.parametrize(
    "element",
    [
        "<{tag}/>",
        '<{tag} unit="kWh/kWh"/>',
        "<{tag}>1</{tag}>",
        '<{tag} unit="m">1</{tag}>',
        '<{tag} unit="x">1</{tag}>',
    ],
    ids=["blank without unit", "blank with unit", "no unit", "unit of another kind", "unknown unit"],
)
def test_xml_import_names_the_tag_of_an_unusable_custom_factor(tmp_path: Path, tag: str, element: str) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    patched_xml = tmp_path / "unusable_factor.xml"
    patched_xml.write_text(
        xml_text.replace(_factor_element(xml_text, tag), element.format(tag=tag), 1), encoding="utf-8"
    )

    with pytest.raises(ValidationError, match=f"Error converting '{tag}'"):
        WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(patched_xml))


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


def _factor_element(xml_text: str, tag: str) -> str:
    match = re.search(rf"<{tag}[ >].*?</{tag}>", xml_text, re.DOTALL)
    assert match is not None, f"<{tag}> not found"
    return match.group()


@pytest.mark.parametrize(
    "first_tag, second_tag, factor_set",
    [("PEF5", "PEF6", "pe_factors"), ("CO2F5", "CO2F6", "co2_factors")],
)
def test_xml_import_orders_custom_factors_by_tag(
    tmp_path: Path, first_tag: str, second_tag: str, factor_set: str
) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    first = _factor_element(xml_text, first_tag)
    second = _factor_element(xml_text, second_tag)
    patched = xml_text.replace(first, "@FIRST@", 1).replace(second, first, 1).replace("@FIRST@", second, 1)
    patched_xml = tmp_path / "reordered.xml"
    patched_xml.write_text(patched, encoding="utf-8")

    baseline = convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(source_xml)))
    project = convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(patched_xml)))

    baseline_factors = getattr(baseline.variants[0].site.energy_factors, factor_set)
    patched_factors = getattr(project.variants[0].site.energy_factors, factor_set)
    # The swapped tags must hold different values, or a positional import would pass this test too.
    assert baseline_factors["ELECTRICITY_MIX"].value != baseline_factors["ELECTRICITY_PV"].value
    assert {name: factor.value for name, factor in patched_factors.items()} == {
        name: factor.value for name, factor in baseline_factors.items()
    }


@pytest.mark.parametrize("tag, prefix", [("PEF1", "PEF"), ("CO2F1", "CO2F")])
def test_xml_import_rejects_omitted_custom_factor_tag(tmp_path: Path, tag: str, prefix: str) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    patched_xml = tmp_path / "omitted.xml"
    patched_xml.write_text(xml_text.replace(_factor_element(xml_text, tag), "", 1), encoding="utf-8")

    with pytest.raises(ValidationError, match=f"must include each of {prefix}0..{prefix}15 exactly once"):
        WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(patched_xml))


@pytest.mark.parametrize("prefix", ["PEF", "CO2F"])
def test_xml_import_rejects_duplicated_custom_factor_tag(tmp_path: Path, prefix: str) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    patched = xml_text.replace(_factor_element(xml_text, f"{prefix}1"), _factor_element(xml_text, f"{prefix}0"), 1)
    patched_xml = tmp_path / "duplicated.xml"
    patched_xml.write_text(patched, encoding="utf-8")

    with pytest.raises(ValidationError, match=f"must include each of {prefix}0..{prefix}15 exactly once"):
        WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(patched_xml))


@pytest.mark.parametrize("prefix, container", [("PEF", "PEFactorsUserDef"), ("CO2F", "CO2FactorsUserDef")])
@pytest.mark.parametrize(
    "nested",
    [
        "<Group>{first}{second}</Group>",
        "<Group>{first}{first}</Group>{second}",
        "<{prefix}5>{second}</{prefix}5><{prefix}6>{first}</{prefix}6>",
    ],
)
def test_xml_import_rejects_nested_custom_factor_tags(tmp_path: Path, prefix: str, container: str, nested: str) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    first = _factor_element(xml_text, f"{prefix}5")
    second = _factor_element(xml_text, f"{prefix}6")
    nested_xml = nested.format(first=first, second=second, prefix=prefix)
    patched_xml = tmp_path / "nested.xml"
    patched_xml.write_text(xml_text.replace(second, "", 1).replace(first, nested_xml, 1), encoding="utf-8")

    with pytest.raises(ValueError, match=f"<{container}> must hold a flat list of factors"):
        get_WUFI_XML_file_as_dict(patched_xml)


@pytest.mark.parametrize("prefix", ["PEF", "CO2F"])
@pytest.mark.parametrize("unknown_tag", ["{prefix}05", "{prefix}16", "X{prefix}5"])
def test_xml_import_rejects_unrecognized_custom_factor_tag(tmp_path: Path, prefix: str, unknown_tag: str) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    factor = _factor_element(xml_text, f"{prefix}5")
    renamed = factor.replace(f"{prefix}5", unknown_tag.format(prefix=prefix))
    patched_xml = tmp_path / "unrecognized.xml"
    patched_xml.write_text(xml_text.replace(factor, renamed, 1), encoding="utf-8")

    with pytest.raises(ValidationError, match=f"Expected user-defined factor tags {prefix}0..{prefix}15"):
        WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(patched_xml))


@pytest.mark.parametrize("container", ["PEFactorsUserDef", "CO2FactorsUserDef"])
@pytest.mark.parametrize("attributes", ["", ' count="16"'])
def test_xml_import_rejects_text_in_factor_container(tmp_path: Path, container: str, attributes: str) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    original = _factor_element(xml_text, container)
    patched_xml = tmp_path / "text.xml"
    patched_xml.write_text(
        xml_text.replace(original, f"<{container}{attributes}>1.25</{container}>", 1), encoding="utf-8"
    )

    with pytest.raises(ValueError, match=f"<{container}> must hold only factor elements"):
        get_WUFI_XML_file_as_dict(patched_xml)


@pytest.mark.parametrize("container", ["PEFactorsUserDef", "CO2FactorsUserDef"])
@pytest.mark.parametrize("keep_factors", [True, False])
def test_xml_import_rejects_repeated_factor_container(tmp_path: Path, container: str, keep_factors: bool) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    first = _factor_element(xml_text, container)
    second = first if keep_factors else f'<{container} count="0"/>'
    patched_xml = tmp_path / "repeated.xml"
    patched_xml.write_text(xml_text.replace(first, first + second, 1), encoding="utf-8")

    with pytest.raises(ValueError, match=f"Expected one <{container}>"):
        get_WUFI_XML_file_as_dict(patched_xml)


@pytest.mark.parametrize("container", ["PEFactorsUserDef", "CO2FactorsUserDef"])
@pytest.mark.parametrize("attributes", ["", ' unit="kWh/kWh"'])
def test_xml_import_uses_standard_factors_for_blank_container(tmp_path: Path, container: str, attributes: str) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    original = _factor_element(xml_text, container)

    def _import_with(_container_xml: str) -> list[float]:
        patched_xml = tmp_path / "blank.xml"
        patched_xml.write_text(xml_text.replace(original, _container_xml, 1), encoding="utf-8")
        project = convert_WUFI_XML_to_PHX_project(
            WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(patched_xml))
        )
        factors = project.variants[0].site.energy_factors
        factor_set = factors.pe_factors if container == "PEFactorsUserDef" else factors.co2_factors
        return [factor.value for factor in factor_set.values()]

    blank = _import_with(f"<{container}{attributes}>\n      </{container}>")
    assert blank == _import_with("")
    assert blank != _import_with(original)


@pytest.mark.parametrize("prefix, container", [("PEF", "PEFactorsUserDef"), ("CO2F", "CO2FactorsUserDef")])
@pytest.mark.parametrize("index", [5, 15])
def test_xml_import_rejects_text_after_custom_factor(tmp_path: Path, prefix: str, container: str, index: int) -> None:
    source_xml = Path("tests/reference_files/from_grasshopper_tests/wufi_xml/_multifamily_midrise.xml")
    xml_text = source_xml.read_text(encoding="utf-8")
    factor = _factor_element(xml_text, f"{prefix}{index}")
    patched_xml = tmp_path / "text_after.xml"
    patched_xml.write_text(xml_text.replace(factor, f"{factor}1.25", 1), encoding="utf-8")

    with pytest.raises(ValueError, match=f"<{container}> must hold only factor elements"):
        get_WUFI_XML_file_as_dict(patched_xml)
