# -*- Python Version: 3.10 -*-

"""Tests for PHX.model.enums.building"""

import pytest

from PHX.model.enums.building import (
    ComponentExposureExterior,
    ComponentFaceType,
    SpecificHeatCapacityType,
    SpecificHeatCapacityValueWhM2K,
)


def test_component_face_types():
    """The names count too: the export builds component names from them."""
    assert {m.name: m.value for m in ComponentFaceType} == {
        "NONE": 0,
        "WALL": 1,
        "FLOOR": 2,
        "ROOF_CEILING": 3,
        "WINDOW": 4,
        "ADIABATIC": 5,
        "CUSTOM": 6,
        "AIR_BOUNDARY": 7,
    }


class TestComponentExposureExterior:
    def test_known_members(self):
        assert ComponentExposureExterior.EXTERIOR.value == -1
        assert ComponentExposureExterior.GROUND.value == -2
        assert ComponentExposureExterior.SURFACE.value == -3

    def test_zone_id_pseudo_member_from_int(self):
        z3 = ComponentExposureExterior(3)
        assert z3.value == 3
        assert z3.name == "ZONE_3"
        assert ComponentExposureExterior(3) is z3

    def test_zone_id_pseudo_member_from_digit_string(self):
        z7 = ComponentExposureExterior("7")
        assert z7.value == 7
        assert z7.name == "ZONE_7"

    def test_unknown_negative_value_raises(self):
        with pytest.raises(ValueError):
            ComponentExposureExterior(-99)


def test_specific_heat_capacity_values():
    """'create_specific_heat_capacity' looks up the Wh/m²K value by the name of the type; USER_DEFINED has none."""
    assert {m.name: m.value for m in SpecificHeatCapacityType} == {
        "LIGHTWEIGHT": 1,
        "MIXED": 2,
        "MASSIVE": 3,
        "USER_DEFINED": 6,
    }
    assert {m.name: m.value for m in SpecificHeatCapacityValueWhM2K} == {
        "LIGHTWEIGHT": 60,
        "MIXED": 132,
        "MASSIVE": 204,
    }
