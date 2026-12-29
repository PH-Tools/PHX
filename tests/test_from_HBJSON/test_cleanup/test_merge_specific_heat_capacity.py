# -*- Python Version: 3.10 -*-

"""Tests for the specific heat capacity of a Zone whose Honeybee Rooms have different ones (#528)."""

import logging

import pytest
from honeybee.facetype import face_types
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.properties.room import PhSpecificHeatCapacity
from honeybee_ph.space import Space
from ladybug_geometry.geometry3d import Point3D

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.enums.building import SpecificHeatCapacityType

LIGHTWEIGHT, MIXED, MASSIVE = "1-LIGHTWEIGHT", "2-MIXED", "3-MASSIVE"
USER_DEFINED = "6-USER_DEFINED"


def _room(
    name: str, origin_x: float, width: float, capacity: str, value: float | None = None, weighting: float | None = 1.0
) -> Room:
    """A Room 10 m deep, with one Space on its whole floor, or with none if the weighting factor is None."""
    hb_room = Room.from_box(name, width, 10, 3, origin=Point3D(origin_x, 0, 0))
    hb_room.properties.ph.specific_heat_capacity = PhSpecificHeatCapacity(capacity)
    hb_room.properties.ph.specific_heat_capacity_wh_m2k = value
    if weighting is not None:
        space = Space.from_room(hb_room, 2.5)
        for segment in space.floor_segments:
            segment.weighting_factor = weighting
        hb_room.properties.ph.add_new_space(space)
    return hb_room


def _zone_capacity(*_hb_rooms: Room) -> tuple[SpecificHeatCapacityType, float]:
    """Convert the Rooms as one Building Segment, and return the heat capacity of its Zone."""
    segment = BldgSegment()
    for hb_room in _hb_rooms:
        hb_room.properties.ph.ph_bldg_segment = segment
    (variant,) = convert_hb_model_to_PhxProject(Model("model", rooms=list(_hb_rooms))).variants
    (zone,) = variant.building.zones
    return zone.specific_heat_capacity, zone.specific_heat_capacity_wh_m2k


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if "specific heat capacit" in r.getMessage()]


@pytest.mark.parametrize("order", [1, -1], ids=["lightweight first", "massive first"])
def test_different_values_give_their_average_by_floor_area_in_any_order(order, caplog):
    rooms = [_room("Light", 0, 30, LIGHTWEIGHT), _room("Heavy", 30, 10, MASSIVE)]

    with caplog.at_level(logging.WARNING):
        capacity = _zone_capacity(*rooms[::order])

    assert capacity == (SpecificHeatCapacityType.USER_DEFINED, 96.0)  # -- (300 m2 x 60 + 100 m2 x 204) / 400 m2
    (message,) = _warnings(caplog)
    assert "LIGHTWEIGHT 60, MASSIVE 204" in message and "96.0 Wh/m2K" in message


@pytest.mark.parametrize("order", [1, -1], ids=["150 first", "90 first"])
def test_different_user_defined_values_give_their_average_too(order, caplog):
    rooms = [_room("A", 0, 30, USER_DEFINED, 150), _room("B", 30, 10, USER_DEFINED, 90)]

    with caplog.at_level(logging.WARNING):
        capacity = _zone_capacity(*rooms[::order])

    assert capacity == (SpecificHeatCapacityType.USER_DEFINED, 135.0)
    (message,) = _warnings(caplog)
    assert "USER_DEFINED 150, USER_DEFINED 90" in message


@pytest.mark.parametrize(
    "capacity, value, expected",
    [
        (LIGHTWEIGHT, None, (SpecificHeatCapacityType.LIGHTWEIGHT, 60)),
        (MIXED, None, (SpecificHeatCapacityType.MIXED, 132)),
        (MASSIVE, None, (SpecificHeatCapacityType.MASSIVE, 204)),
        (USER_DEFINED, 150, (SpecificHeatCapacityType.USER_DEFINED, 150)),
    ],
)
def test_rooms_that_agree_keep_their_selection(capacity, value, expected, caplog):
    rooms = [_room("A", 0, 30, capacity, value), _room("B", 30, 10, capacity, value)]

    with caplog.at_level(logging.WARNING):
        assert _zone_capacity(*rooms) == expected
    assert _warnings(caplog) == []


def test_the_floor_area_is_the_icfa_or_tfa_with_the_quantity_of_each_space():
    light, heavy = _room("Light", 0, 30, LIGHTWEIGHT), _room("Heavy", 30, 10, MASSIVE, weighting=0.75)
    heavy.properties.ph.spaces[0].quantity = 2

    # -- 300 m2, and 2 x 0.75 x 100 m2
    assert _zone_capacity(light, heavy) == (SpecificHeatCapacityType.USER_DEFINED, 108.0)


@pytest.mark.parametrize("weighting", [None, 0.0], ids=["no Spaces", "Spaces with a weighting factor of 0"])
def test_without_any_icfa_or_tfa_the_honeybee_floor_area_is_the_weight(weighting):
    rooms = [
        _room("Light", 0, 30, LIGHTWEIGHT, weighting=weighting),
        _room("Heavy", 30, 10, MASSIVE, weighting=weighting),
    ]

    assert _zone_capacity(*rooms) == (SpecificHeatCapacityType.USER_DEFINED, 96.0)


def test_without_any_floor_area_each_room_has_an_equal_share():
    rooms = [_room("Light", 0, 30, LIGHTWEIGHT, weighting=None), _room("Heavy", 30, 10, MASSIVE, weighting=None)]
    for hb_room in rooms:
        for hb_face in hb_room.floors:
            hb_face.type = face_types.wall

    assert _zone_capacity(*rooms) == (SpecificHeatCapacityType.USER_DEFINED, 132.0)


def test_a_user_defined_room_without_a_value_counts_as_60_and_the_warning_says_so(caplog):
    rooms = [_room("Blank", 0, 30, USER_DEFINED), _room("Heavy", 30, 10, MASSIVE)]

    with caplog.at_level(logging.WARNING):
        assert _zone_capacity(*rooms) == (SpecificHeatCapacityType.USER_DEFINED, 96.0)
    (message,) = _warnings(caplog)
    assert "USER_DEFINED without a value (60 is used)" in message
