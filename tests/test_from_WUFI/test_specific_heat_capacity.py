# -*- Python Version: 3.10 -*-

"""Tests that the WUFI XML import keeps a Zone's specific heat capacity: the selection and the value (#523)."""

import logging

import pytest

from PHX.model.building import PhxZone
from PHX.model.enums.building import SpecificHeatCapacityType
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_WUFI._round_trip import read_wufi_xml, round_trip

LIGHTWEIGHT = SpecificHeatCapacityType.LIGHTWEIGHT
MIXED = SpecificHeatCapacityType.MIXED
MASSIVE = SpecificHeatCapacityType.MASSIVE
USER_DEFINED = SpecificHeatCapacityType.USER_DEFINED


def _selection(_text: object) -> str:
    return f"<SpecificHeatCapacity_Selection>{_text}</SpecificHeatCapacity_Selection>"


def _value(_text: object, _attributes: str = "") -> str:
    return f"<SpecificHeatCapacity{_attributes}>{_text}</SpecificHeatCapacity>"


def _read_project_with(_selection_element: str, _value_element: str) -> PhxProject:
    """Return a project with one Zone, read from WUFI XML that has the two elements for its heat capacity."""
    zone = PhxZone()
    zone.display_name = "Zone"
    variant = PhxVariant()
    variant.building.add_zone(zone)
    project = PhxProject()
    project.add_new_variant(variant)

    xml_text = generate_WUFI_XML_from_object(project)
    for written, element in ((_selection(1), _selection_element), (_value(60), _value_element)):
        assert xml_text.count(written) == 1
        xml_text = xml_text.replace(written, element)
    return read_wufi_xml(xml_text)


def _heat_capacity(_project: PhxProject) -> tuple[SpecificHeatCapacityType, float]:
    """Return the specific heat capacity selection and value of the project's one Zone."""
    (zone,) = _project.variants[0].building.zones
    return zone.specific_heat_capacity, zone.specific_heat_capacity_wh_m2k


@pytest.mark.parametrize(
    "selection, value, expected_type",
    [
        (1, 60, LIGHTWEIGHT),
        (2, 132, MIXED),
        (3, 204, MASSIVE),
        (6, 150, USER_DEFINED),
        # -- The value of a file does not have to be the standard one for its selection
        (1, 62.4671, LIGHTWEIGHT),
        (2, 60, MIXED),
        (6, 132, USER_DEFINED),
    ],
)
def test_the_selection_and_the_value_survive_a_round_trip(selection, value, expected_type, reset_class_counters):
    project = _read_project_with(_selection(selection), _value(value))

    assert _heat_capacity(project) == (expected_type, value)
    assert _heat_capacity(round_trip(project)) == (expected_type, value)


def test_a_value_in_ip_units_is_converted(reset_class_counters):
    selection, value = _heat_capacity(_read_project_with(_selection(1), _value(11, ' unit="Btu/ft²F"')))

    assert selection == LIGHTWEIGHT
    assert value == pytest.approx(62.461, abs=0.001)


@pytest.mark.parametrize(
    "value_element",
    ["", "<SpecificHeatCapacity/>", '<SpecificHeatCapacity unit="Wh/m²K"/>'],
    ids=["missing", "blank", "blank with unit"],
)
@pytest.mark.parametrize(
    "selection, expected, warns",
    [
        (1, (LIGHTWEIGHT, 60), False),
        (2, (MIXED, 132), False),
        (3, (MASSIVE, 204), False),
        (6, (USER_DEFINED, 60), True),
    ],
)
def test_no_value_reads_as_the_standard_value_of_the_selection(
    selection, expected, warns, value_element, reset_class_counters, caplog
):
    with caplog.at_level(logging.WARNING):
        project = _read_project_with(_selection(selection), value_element)

    assert _heat_capacity(project) == expected
    assert ("SpecificHeatCapacity" in caplog.text) is warns


@pytest.mark.parametrize("selection_element", ["", "<SpecificHeatCapacity_Selection/>"], ids=["missing", "blank"])
@pytest.mark.parametrize(
    "value_element, expected",
    [
        (_value(60), (LIGHTWEIGHT, 60)),
        (_value(132), (MIXED, 132)),
        (_value(204), (MASSIVE, 204)),
        (_value(150), (USER_DEFINED, 150)),
        ("", (LIGHTWEIGHT, 60)),
    ],
    ids=["60", "132", "204", "150", "no value"],
)
def test_no_selection_reads_as_the_one_that_fits_the_value(
    value_element, expected, selection_element, reset_class_counters
):
    assert _heat_capacity(_read_project_with(selection_element, value_element)) == expected


def test_an_unknown_selection_keeps_the_value_and_warns(reset_class_counters, caplog):
    with caplog.at_level(logging.WARNING):
        project = _read_project_with(_selection(4), _value(150))

    assert _heat_capacity(project) == (USER_DEFINED, 150)
    assert "SpecificHeatCapacity_Selection" in caplog.text
