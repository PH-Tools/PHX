# -*- Python Version: 3.10 -*-

"""Tests that an unheated basement's ventilation rate (#282) and slab area (#337) survive WUFI XML."""

import json
import re

import pytest
from honeybee.model import Model
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.foundations import PhUnheatedBasement

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.ground import PhxUnHeatedBasement
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from PHX.to_METr_JSON.metr_schemas import _ardf_user_defined
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_HBJSON.test_shared_segment_exposure import _box_room, _wall_construction
from tests.test_from_WUFI._round_trip import read_wufi_xml, round_trip


def _project(_ach: float, _foundation: PhUnheatedBasement | None = None) -> PhxProject:
    basement = _foundation or PhUnheatedBasement()
    basement.basement_ventilation_ach = _ach
    room = _box_room("House", 0, 4, 0, 4, 0, 3, BldgSegment(), _wall_construction())
    room.properties.ph.add_foundation(basement)
    return convert_hb_model_to_PhxProject(Model("house", rooms=[room]))


def _basement(_project: PhxProject) -> PhxUnHeatedBasement:
    (basement,) = _project.variants[0].phius_cert.ph_building_data.foundations
    assert isinstance(basement, PhxUnHeatedBasement)
    return basement


@pytest.mark.parametrize("ach", [0.35, 0.0])
def test_ventilation_rate_round_trips(ach):
    assert _basement(round_trip(_project(ach))).basement_ventilation_ach == ach


@pytest.mark.parametrize(
    "element, ach",
    [
        ('<BasementVentilationACH unit="1/hr">0.5</BasementVentilationACH>', 0.5),
        ('<BasementVentilationACH unit="1/h">0.5</BasementVentilationACH>', 0.5),
        ('<BasementVentilationACH unit="1/h" />', 0.0),
        ("", 0.0),  # -- As PHX wrote it up to 2.0
    ],
)
def test_ventilation_rate_is_read_as_wufi_writes_it(element, ach):
    written = r"<BasementVentilationACH.*?</BasementVentilationACH>"
    xml_text, count = re.subn(written, element, generate_WUFI_XML_from_object(_project(0.35)))
    assert count == 1
    assert _basement(read_wufi_xml(xml_text)).basement_ventilation_ach == ach


def _written_areas(_project: PhxProject) -> tuple:
    """Return the (slab, ceiling) areas as the WUFI XML holds them, and the METr foundation."""
    xml_text = generate_WUFI_XML_from_object(_project)
    slab, ceiling = (
        re.findall(rf"<{tag}>(.*)</{tag}>|<{tag}/>", xml_text) for tag in ("FloorSlabArea", "FloorCeilingArea")
    )
    metr_variant = json.loads(generate_metr_json_text(_project))["lVariant"][0]
    (metr_basement,) = metr_variant["building"]["lZone"][0]["lFoundPH"]
    return slab, ceiling, metr_basement["flSArea"], metr_basement["ceilCelA"]


@pytest.mark.parametrize("slab_area", [120.0, 0.0])
def test_slab_and_ceiling_areas_round_trip_apart(slab_area):
    project = _project(0.35)
    _basement(project).floor_ceiling_area_m2 = 85.0
    _basement(project).floor_slab_area_m2 = slab_area
    read = round_trip(project)
    assert (_basement(read).floor_slab_area_m2, _basement(read).floor_ceiling_area_m2) == (slab_area, 85.0)
    assert _written_areas(read) == (
        [str(slab_area)],
        ["85.0"],
        _ardf_user_defined(slab_area),
        _ardf_user_defined(85.0),
    )


@pytest.mark.parametrize("element, slab_area", [("<FloorSlabArea/>", None), ("", 85.0)], ids=["blank", "left out"])
def test_a_blank_slab_area_stays_blank_and_a_left_out_one_is_the_ceiling_area(element, slab_area):
    project = _project(0.35)
    _basement(project).floor_ceiling_area_m2 = 85.0
    xml_text = generate_WUFI_XML_from_object(project)
    assert xml_text.count("<FloorSlabArea>85.0</FloorSlabArea>") == 1
    read = read_wufi_xml(xml_text.replace("<FloorSlabArea>85.0</FloorSlabArea>", element))
    assert (_basement(read).floor_slab_area_m2, _basement(read).floor_ceiling_area_m2) == (slab_area, 85.0)


def test_honeybee_basement_writes_its_ceiling_area_as_the_slab_area():
    """Honeybee-PH has no slab area for an unheated basement."""
    basement = PhUnheatedBasement()
    basement.floor_ceiling_area_m2 = 85.0
    project = _project(0.35, basement)
    assert _written_areas(project) == (["85.0"], ["85.0"], _ardf_user_defined(85.0), _ardf_user_defined(85.0))
