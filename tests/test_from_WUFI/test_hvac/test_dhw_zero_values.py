# -*- Python Version: 3.10 -*-

"""Tests how a 0 (#440) and a blank (#442) in the hot water circulation and trunk inputs of WUFI XML are read."""

import json

import pytest

from PHX.model.enums.hvac import PhxHotWaterPipingMaterial
from PHX.model.hvac.piping import PhxPipeElement, PhxPipeSegment, PhxPipeTrunk
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_WUFI._round_trip import read_wufi_xml

# -- The tag, its METr key, and its unit in WUFI XML
CIRCULATION_INPUTS = [
    ("TemperatureRoom_WR", "trW", "°C"),
    ("DesignFlowTemperature_WR", "dftW", "°C"),
    ("DailyRunningHoursCirculation_WR", "dhcW", "hr"),
]


def _project_xml() -> str:
    """Return WUFI XML with a value that is not 0 or a default in each circulation input, and one trunk."""
    variant = PhxVariant()
    collection = variant.default_mech_collection
    params = collection._distribution_hw_recirculation_params
    params.air_temp, params.water_temp, params.daily_recirc_hours = 11.0, 12.0, 13.0
    element = PhxPipeElement()
    element.add_segment(PhxPipeSegment.from_length("seg", 10.0, PhxHotWaterPipingMaterial.COPPER_L, 0.0127))
    collection.add_distribution_piping(PhxPipeTrunk(multiplier=14, pipe_element=element))
    project = PhxProject()
    project.add_new_variant(variant)
    return generate_WUFI_XML_from_object(project)


def _replace(_xml_text: str, _tag: str, _value: str, _element: str) -> str:
    written = f"<{_tag}>{_value}</{_tag}>"
    assert _xml_text.count(written) == 1
    return _xml_text.replace(written, _element)


def _read_with_circulation_inputs(_element: str) -> PhxProject:
    """Return the project read from WUFI XML that has `_element` for all three circulation inputs."""
    xml_text = _project_xml()
    for (tag, _, unit), value in zip(CIRCULATION_INPUTS, ("11.0", "12.0", "13.0"), strict=True):
        xml_text = _replace(xml_text, tag, value, _element.format(tag=tag, unit=unit))
    return read_wufi_xml(xml_text)


def _circulation_values(_project: PhxProject) -> tuple[float, float, float]:
    """Return the room temperature, the design flow temperature and the daily running hours."""
    params = _project.variants[0].default_mech_collection._distribution_hw_recirculation_params
    return params.air_temp, params.water_temp, params.daily_recirc_hours


def _metr_dhw(_project: PhxProject) -> dict:
    """Return the METr object that holds the hot water distribution."""

    def _find(_node):
        if isinstance(_node, dict):
            if "dhcW" in _node:
                yield _node
            _node = list(_node.values())
        if isinstance(_node, list):
            for item in _node:
                yield from _find(item)

    (dhw,) = _find(json.loads(generate_metr_json_text(_project)))
    return dhw


@pytest.mark.parametrize("element", ["<{tag}>0</{tag}>", '<{tag} unit="{unit}">0</{tag}>'], ids=["no unit", "unit"])
def test_a_circulation_input_of_zero_stays_zero_in_the_model_and_the_exports(element, reset_class_counters):
    project = _read_with_circulation_inputs(element)

    assert _circulation_values(project) == (0.0, 0.0, 0.0)

    xml_text = generate_WUFI_XML_from_object(project)
    metr_dhw = _metr_dhw(project)
    for tag, metr_key, _ in CIRCULATION_INPUTS:
        assert f"<{tag}>0.0</{tag}>" in xml_text
        assert metr_dhw[metr_key][0] == 0.0


def test_a_room_at_32_f_reads_as_0_c(reset_class_counters):
    tag = "TemperatureRoom_WR"
    project = read_wufi_xml(_replace(_project_xml(), tag, "11.0", f'<{tag} unit="°F">32</{tag}>'))

    assert _circulation_values(project)[0] == pytest.approx(0.0)


@pytest.mark.parametrize(
    "element", ["", "<{tag}/>", '<{tag} unit="{unit}"/>'], ids=["missing", "blank", "blank with unit"]
)
def test_a_missing_or_blank_circulation_input_reads_as_wufi_passive_calculates_it(element, reset_class_counters):
    project = _read_with_circulation_inputs(element)

    # -- WUFI-Passive calculates a blank flow temperature as 60 C, and a blank running time as no circulation loss
    expected = (20.0, 60.0, 0.0)
    assert _circulation_values(project) == expected

    xml_text = generate_WUFI_XML_from_object(project)
    metr_dhw = _metr_dhw(project)
    for (tag, metr_key, _), value in zip(CIRCULATION_INPUTS, expected, strict=True):
        assert f"<{tag}>{value}</{tag}>" in xml_text
        assert metr_dhw[metr_key][0] == value


def test_a_trunk_count_of_zero_stays_zero_in_the_model_and_the_exports(reset_class_counters):
    tag = "CountUnitsOrFloors"
    project = read_wufi_xml(_replace(_project_xml(), tag, "14", f"<{tag}>0</{tag}>"))

    (trunk,) = project.variants[0].default_mech_collection.dhw_distribution_trunks
    assert trunk.multiplier == 0
    assert f"<{tag}>0</{tag}>" in generate_WUFI_XML_from_object(project)
    assert _metr_dhw(project)["lTruncW"][0]["cUoF"] == 0
