# -*- Python Version: 3.10 -*-

"""Tests that a reduction factor of 0 in WUFI XML stays 0, and that a missing or blank one reads as 1.0 (#437)."""

import json

import pytest

from PHX.model.building import PhxZone
from PHX.model.enums.building import AttachedZoneType, ZoneType
from PHX.model.project import PhxProject, PhxVariant
from PHX.model.shades import PhxWindowShade
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_WUFI._round_trip import read_wufi_xml

ZONE_TAG = "TemperatureReductionFactorUserDefined"
SHADE_TAG = "MaxRedFactorRadiation"


def _read_project_with(_element: str) -> PhxProject:
    """Return a project with one attached Zone and one shade, read from WUFI XML that has `_element` for both factors."""
    zone = PhxZone()
    zone.display_name = "Unheated space"
    zone.zone_type = ZoneType.ATTACHED
    zone.attached_zone_type = AttachedZoneType.UNHEATED_SPACE
    zone.attached_zone_reduction_factor = 0.5
    variant = PhxVariant()
    variant.building.add_zone(zone)
    shade = PhxWindowShade()
    shade.reduction_factor = 0.5
    project = PhxProject()
    project.add_new_variant(variant)
    project.add_new_shade_type(shade)

    xml_text = generate_WUFI_XML_from_object(project)
    for tag in (ZONE_TAG, SHADE_TAG):
        written = f"<{tag}>0.5</{tag}>"
        assert xml_text.count(written) == 1
        xml_text = xml_text.replace(written, _element.format(tag=tag))
    return read_wufi_xml(xml_text)


def _model_factors(_project: PhxProject) -> tuple[float, float]:
    """Return the factor of the attached Zone and the factor of the shade."""
    (zone,) = _project.variants[0].building.zones
    (shade,) = _project.shade_types.values()
    return zone.attached_zone_reduction_factor, shade.reduction_factor


@pytest.mark.parametrize("element", ["<{tag}>0</{tag}>", '<{tag} unit="-">0</{tag}>'], ids=["no unit", "unit"])
def test_a_factor_of_zero_stays_zero_in_the_model_and_the_exports(element, reset_class_counters):
    project = _read_project_with(element)

    assert _model_factors(project) == (0.0, 0.0)

    xml_text = generate_WUFI_XML_from_object(project)
    assert f"<{ZONE_TAG}>0.0</{ZONE_TAG}>" in xml_text
    assert f"<{SHADE_TAG}>0.0</{SHADE_TAG}>" in xml_text

    metr = json.loads(generate_metr_json_text(project))
    (metr_zone,) = metr["lVariant"][0]["building"]["lZone"]
    assert metr_zone["TRedUD"] == 0.0
    assert metr_zone["desCondZ"]["TRedUD"] == 0.0
    assert metr["lSolProt"][0]["maxRedSolP"] == 0.0


@pytest.mark.parametrize("element", ["", "<{tag}/>", '<{tag} unit="-"/>'], ids=["missing", "blank", "blank with unit"])
def test_a_missing_or_blank_factor_reads_as_one(element, reset_class_counters):
    assert _model_factors(_read_project_with(element)) == (1.0, 1.0)
