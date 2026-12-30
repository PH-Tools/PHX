# -*- Python Version: 3.10 -*-

"""Attached Zones carry the five temperature reduction factors of PHPP 10 (#65)."""

import logging

import pytest

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.building import PhxZone
from PHX.model.enums.building import ZoneType
from PHX.model.project import PhxProject
from PHX.to_METr_JSON import metr_schemas
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.reference_exports import _FixedDatetime
from tests.test_from_HBJSON.test_attached_zone_identifiers import _attached_zones
from tests.test_from_HBJSON.test_cleanup.test_merge_faces import _two_touching_walls_to_attached_zones

OTHER_FACTORS = {
    "heating_load_reduction_factor": 0.0,
    "cooling_demand_reduction_factor": 0.2,
    "cooling_load_reduction_factor": -0.3,
    "passive_cooling_reduction_factor": 1.4,
}


def _convert(_factor: float = 0.5, **_values: float | None) -> PhxProject:
    """Return the project of two Rooms against one attached Zone with these values."""
    model = _two_touching_walls_to_attached_zones("g1", 0.5)
    for bc in _attached_zones(model):
        bc.temperature_reduction_factor = _factor
        for name, value in _values.items():
            setattr(bc, name, value)
    return convert_hb_model_to_PhxProject(model)


def _zone(_project: PhxProject) -> PhxZone:
    [zone] = [z for z in _project.variants[0].building.zones if z.zone_type == ZoneType.ATTACHED]
    return zone


def test_the_zone_carries_all_five_factors():
    assert _zone(_convert(0.5, **OTHER_FACTORS)).attached_zone_factors == (0.5, 0.0, 0.2, -0.3, 1.4)


def test_a_factor_that_is_not_set_is_the_heating_demand_factor():
    assert _zone(_convert(0.5, cooling_load_reduction_factor=0.3)).attached_zone_factors == (0.5, 0.5, 0.5, 0.3, 0.5)

    # -- A Zone read from WUFI has only this factor.
    assert PhxZone(attached_zone_reduction_factor=0.95).attached_zone_factors == (0.95,) * 5


@pytest.mark.parametrize("export", [generate_WUFI_XML_from_object, generate_metr_json_text])
def test_wufi_and_metr_do_not_change_with_the_other_factors(export, reset_class_counters, monkeypatch):
    monkeypatch.setattr(metr_schemas, "datetime", _FixedDatetime)  # -- METr JSON holds the current year
    assert export(_convert(0.5, **OTHER_FACTORS)) == export(_convert(0.5))


@pytest.mark.parametrize(
    ("values", "warns"),
    [
        ({"adjacent_zone_temperature_c": 12.0}, True),
        ({"adjacent_zone_temperature_c": 12.0, "cooling_demand_reduction_factor": 0.4}, False),
        ({"adjacent_zone_temperature_c": 12.0, "_factor": 0.4}, False),
        ({}, False),
    ],
)
def test_a_zone_with_a_temperature_and_no_factor_is_reported(caplog, values, warns):
    with caplog.at_level(logging.WARNING):
        _convert(**{"_factor": 1.0, **values})

    messages = [record.getMessage() for record in caplog.records if "Attached Zone" in record.getMessage()]
    assert len(messages) == warns
    assert all("'g1'" in message and "12.0 C" in message for message in messages)
