# -*- Python Version: 3.10 -*-

"""Tests that a WUFI import and export keeps the heat loss coefficient of the hot water circulation pipes (#445)."""

import logging
import re

import pytest

from PHX.model.enums.hvac import PhxHotWaterPipingMaterial
from PHX.model.hvac.piping import PhxPipeElement, PhxPipeSegment
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_WUFI._round_trip import read_wufi_xml

TOLERANCE = 1e-4  # W/mK
WRITTEN_COEFFICIENT = re.compile(r"<HeatLossCoefficient_WR>([^<]+)</HeatLossCoefficient_WR>")


def _project_with_circulation_pipe(_insulation_m: float = 0.0254, _conductivity: float = 0.04) -> PhxProject:
    """Return a project with 10 m of circulation pipe."""
    segment = PhxPipeSegment.from_length("seg", 10.0, PhxHotWaterPipingMaterial.COPPER_L, 0.0254)
    segment.insulation_thickness_m, segment.insulation_conductivity = _insulation_m, _conductivity
    element = PhxPipeElement()
    element.add_segment(segment)
    variant = PhxVariant()
    variant.default_mech_collection.add_recirc_piping(element)
    project = PhxProject()
    project.add_new_variant(variant)
    return project


def _xml_with_coefficient(_element: str) -> str:
    """Return WUFI XML with 10 m of circulation pipe and `_element` as its heat loss coefficient."""
    xml_text, count = WRITTEN_COEFFICIENT.subn(
        _element, generate_WUFI_XML_from_object(_project_with_circulation_pipe())
    )
    assert count == 1
    return xml_text


def _wufi_coefficient(_project: PhxProject) -> float:
    (value,) = WRITTEN_COEFFICIENT.findall(generate_WUFI_XML_from_object(_project))
    return float(value)


def _metr_coefficient(_project: PhxProject) -> float:
    (value,) = re.findall(r'"hlcW":\s*\[\s*([^,\s]+)', generate_metr_json_text(_project))
    return float(value)


# -- 0.07039 and 0.0704 are at a step of the pipe calculation: no conductivity gives exactly these values
@pytest.mark.parametrize("coefficient", [0.07039, 0.0704, 0.1, 0.2, 0.3, 0.4, 0.5, 1.0, 1.9])
def test_the_coefficient_does_not_drift_over_four_imports_and_exports(coefficient, reset_class_counters, caplog):
    xml_text = _xml_with_coefficient(f"<HeatLossCoefficient_WR>{coefficient}</HeatLossCoefficient_WR>")

    with caplog.at_level(logging.WARNING, logger="PHX.from_WUFI_XML"):
        for _ in range(4):
            project = read_wufi_xml(xml_text)
            xml_text = generate_WUFI_XML_from_object(project)

            assert _wufi_coefficient(project) == pytest.approx(coefficient, abs=TOLERANCE)
            assert _metr_coefficient(project) == pytest.approx(coefficient, abs=TOLERANCE)

    assert "HeatLossCoefficient_WR" not in caplog.text


def test_a_coefficient_that_is_not_a_number_imports_with_a_warning(reset_class_counters, caplog):
    xml_text = _xml_with_coefficient("<HeatLossCoefficient_WR>NaN</HeatLossCoefficient_WR>")

    with caplog.at_level(logging.WARNING, logger="PHX.from_WUFI_XML"):
        read_wufi_xml(xml_text)

    assert "HeatLossCoefficient_WR" in caplog.text


@pytest.mark.parametrize(
    "element",
    ["", "<HeatLossCoefficient_WR/>", "<HeatLossCoefficient_WR>0</HeatLossCoefficient_WR>"],
    ids=["missing", "blank", "0"],
)
def test_a_missing_blank_or_zero_coefficient_adds_no_heat_loss(element, reset_class_counters):
    project = read_wufi_xml(_xml_with_coefficient(element))

    assert _wufi_coefficient(project) == pytest.approx(0.0, abs=TOLERANCE)
    assert _metr_coefficient(project) == pytest.approx(0.0, abs=TOLERANCE)


@pytest.mark.parametrize(("coefficient", "nearest"), [(5.0, 2.243), (-0.1, 0.0)])
def test_a_coefficient_out_of_reach_imports_as_the_nearest_with_a_warning(
    coefficient, nearest, reset_class_counters, caplog
):
    xml_text = _xml_with_coefficient(f"<HeatLossCoefficient_WR>{coefficient}</HeatLossCoefficient_WR>")

    with caplog.at_level(logging.WARNING, logger="PHX.from_WUFI_XML"):
        project = read_wufi_xml(xml_text)

    assert _wufi_coefficient(project) == pytest.approx(nearest, abs=0.001)
    (message,) = [r.getMessage() for r in caplog.records if "HeatLossCoefficient_WR" in r.getMessage()]
    assert str(coefficient) in message


def test_a_bare_circulation_pipe_exports(reset_class_counters):
    project = _project_with_circulation_pipe(_insulation_m=0.0, _conductivity=0.0)

    assert _wufi_coefficient(project) == _metr_coefficient(project) == pytest.approx(0.791, abs=0.001)
