# -*- Python Version: 3.10 -*-

"""Tests for the attached-zone type and temperature reduction factor in METr JSON ('tAttZ', 'TRedUD')."""

import pytest

from PHX.model.building import PhxZone
from PHX.model.enums.building import AttachedZoneType, ZoneType
from PHX.to_METr_JSON.metr_schemas import _PhxZone


@pytest.mark.parametrize(
    "zone_type, expected_type, expected_factor",
    [
        (ZoneType.ATTACHED, 5, 0.5),
        # -- A WUFI file can leave attached-zone values on a heated Zone. METr must not get them (#332).
        (ZoneType.SIMULATED, 0, 1.0),
    ],
)
def test_only_an_attached_zone_writes_its_type_and_factor(zone_type, expected_type, expected_factor):
    zone = PhxZone()
    zone.zone_type = zone_type
    zone.attached_zone_type = AttachedZoneType.UNHEATED_ATTIC
    zone.attached_zone_reduction_factor = 0.5

    metr_zone = _PhxZone(zone)

    assert metr_zone["tAttZ"] == expected_type
    assert metr_zone["desCondZ"]["TRedUD"] == expected_factor


def test_attached_zone_writes_a_factor_of_zero_where_metr_reads_it():
    """METr does not move a 0 up from 'desCondZ', and then reports 'Key/Object not found (TRedUD)'."""
    zone = PhxZone()
    zone.zone_type = ZoneType.ATTACHED
    zone.attached_zone_type = AttachedZoneType.UNHEATED_SPACE
    zone.attached_zone_reduction_factor = 0.0

    metr_zone = _PhxZone(zone)

    # -- METr overwrites the Zone's value with any other value left in 'desCondZ', so both must be 0.
    assert metr_zone["TRedUD"] == 0.0
    assert metr_zone["desCondZ"]["TRedUD"] == 0.0
    assert "TRedUD" not in _PhxZone(PhxZone())
