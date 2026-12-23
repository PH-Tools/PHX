# -*- Python Version: 3.10 -*-

"""Tests that an unheated basement's ventilation rate survives WUFI XML (#282)."""

import re

import pytest
from honeybee.model import Model
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.foundations import PhUnheatedBasement

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.ground import PhxUnHeatedBasement
from PHX.model.project import PhxProject
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_HBJSON.test_shared_segment_exposure import _box_room, _wall_construction
from tests.test_from_WUFI._round_trip import read_wufi_xml, round_trip


def _project(_ach: float) -> PhxProject:
    basement = PhUnheatedBasement()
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
