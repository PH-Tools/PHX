"""v1 failures that shared collections v2 must fix, recorded before any change.

Each test states the intended v2 behavior and is marked ``xfail(strict=True)``
against the phase that owns the fix. When that phase lands, the test passes,
strict xfail fails the run, and the phase removes the marker.

Umbrella: https://github.com/PH-Tools/honeybee_ph/issues/199
"""

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice
from ladybug_geometry.geometry3d.pointvector import Point3D

from PHX.conversion import from_honeybee
from PHX.from_HBJSON.create_variant import add_renewable_devices_from_hb_room


def _two_rooms_one_segment() -> list[Room]:
    a = Room.from_box("A", 4, 4, 3)
    b = Room.from_box("B", 4, 4, 3, origin=Point3D(6, 0, 0))
    a.properties.ph.ph_bldg_segment = b.properties.ph.ph_bldg_segment = BldgSegment()
    return [a, b]


def _from_file(model: Model) -> Model:
    return Model.from_dict(json.loads(json.dumps(model.to_dict())))


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="v1: Model.duplicate() gives each Room a new Hot Water System ID, so 4 taps become 8. Fixed in phase 05.",
)
def test_shared_hot_water_tap_points_survive_model_duplicate():
    system = PhHotWaterSystem()
    system.number_tap_points = 4
    rooms = _two_rooms_one_segment()
    for room in rooms:
        room.properties.ph_hvac.set_hot_water_system(system)
    model = Model("baseline", rooms)

    taps = [
        from_honeybee(_from_file(source)).variants[0].default_mech_collection._distribution_num_hw_tap_points
        for source in (model, model.duplicate())
    ]

    assert taps == [4, 4]


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="v1: the PHX PV device drops its source ID, so a repeated import doubles it (PHX #266). Fixed in phase 06.",
)
def test_shared_pv_array_keeps_source_identity_and_repeated_import_is_idempotent():
    array = PhPhotovoltaicDevice()
    array.photovoltaic_renewable_energy = 1000
    rooms = _two_rooms_one_segment()
    for room in rooms:
        room.properties.ph_hvac.add_renewable_device(array)
    model = _from_file(Model("baseline", rooms))

    variant = from_honeybee(model).variants[0]
    add_renewable_devices_from_hb_room(variant, model.rooms[0], _source_hb_rooms=model.rooms)
    devices = variant.default_mech_collection.renewable_devices.devices

    assert [d.identifier for d in devices] == [array.identifier]
    assert sum(d.params.photovoltaic_renewable_energy for d in devices) == 1000
