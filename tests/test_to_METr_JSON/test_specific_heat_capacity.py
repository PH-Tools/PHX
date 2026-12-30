# -*- Python Version: 3.10 -*-

"""Tests for a Zone's specific heat capacity in METr JSON ('shCapZ'). METr calculates with 'val[iV]' (#524)."""

import pytest

from PHX.model.building import PhxZone
from PHX.model.enums.building import SpecificHeatCapacityType
from PHX.to_METr_JSON.metr_schemas import _PhxZone


@pytest.mark.parametrize(
    "selection, value, expected",
    [
        (SpecificHeatCapacityType.LIGHTWEIGHT, 60, {"sel": 1, "val": [60.0, 132.0, 204.0, None], "iV": 0}),
        (SpecificHeatCapacityType.MIXED, 132, {"sel": 2, "val": [60.0, 132.0, 204.0, None], "iV": 1}),
        (SpecificHeatCapacityType.MASSIVE, 204, {"sel": 3, "val": [60.0, 132.0, 204.0, None], "iV": 2}),
        (SpecificHeatCapacityType.USER_DEFINED, 150, {"sel": 6, "val": [60.0, 132.0, 204.0, 150.0], "iV": 3}),
        # -- A WUFI file can hold another value than the standard one of its selection (#523). METr gets that value.
        (SpecificHeatCapacityType.MIXED, 62.4671, {"sel": 2, "val": [60.0, 62.4671, 204.0, None], "iV": 1}),
    ],
)
def test_the_active_value_is_the_value_of_the_zone(selection, value, expected):
    zone = PhxZone()
    zone.specific_heat_capacity = selection
    zone.specific_heat_capacity_wh_m2k = value

    assert _PhxZone(zone)["shCapZ"] == expected
