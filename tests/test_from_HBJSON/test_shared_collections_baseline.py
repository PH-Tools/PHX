"""v1 failures that shared collections v2 fixed, first recorded before any change.

Each was a strict xfail until its fix landed: the shared Hot Water System in phase 05
(HB #213), and the three PHX defects (#266, #267, #259) before the 2.0 release.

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
from PHX.model.enums.hvac import PhxExhaustVentType, PhxSupportiveDeviceType
from PHX.model.hvac.collection import (
    PhxExhaustVentilatorCollection,
    PhxRenewableDeviceCollection,
    PhxSupportiveDeviceCollection,
)
from PHX.model.hvac.renewable_devices import PhxDevicePhotovoltaic
from PHX.model.hvac.supportive_devices import PhxSupportiveDevice
from PHX.model.hvac.ventilation import PhxExhaustVentilatorDryer, PhxExhaustVentilatorRangeHood


def _two_rooms_one_segment() -> list[Room]:
    a = Room.from_box("A", 4, 4, 3)
    b = Room.from_box("B", 4, 4, 3, origin=Point3D(6, 0, 0))
    a.properties.ph.ph_bldg_segment = b.properties.ph.ph_bldg_segment = BldgSegment()
    return [a, b]


def _from_file(model: Model) -> Model:
    return Model.from_dict(json.loads(json.dumps(model.to_dict())))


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
    ids = [d.identifier for d in devices]
    energy = sum(d.params.photovoltaic_renewable_energy for d in devices)

    assert ids == [array.identifier]
    assert energy == 1000


def _snapshot(
    collection: PhxSupportiveDeviceCollection | PhxRenewableDeviceCollection | PhxExhaustVentilatorCollection,
) -> dict[str, tuple]:
    """Each key's device, by its values (not the live objects, which a merge could change in place)."""
    return {k: (d.identifier, d.display_name, d.quantity, repr(d.params)) for k, d in collection._devices.items()}


def _phx_supportive(identifier: str, device_type: PhxSupportiveDeviceType, ihg_usage_profile: int = 1):
    device = PhxSupportiveDevice(device_type=device_type)
    device.identifier = identifier
    device.params.ihg_usage_profile = ihg_usage_profile
    return device


@pytest.mark.parametrize("pump_first", [True, False])
def test_merging_two_device_types_under_one_identifier_is_refused_and_keeps_both(pump_first):
    """An HB Model never reaches this: the conflict is refused before conversion (test_supportive_sharing.py)."""
    pump = _phx_supportive("shared", PhxSupportiveDeviceType.HEAT_CIRCULATING_PUMP)
    other = _phx_supportive("shared", PhxSupportiveDeviceType.OTHER)
    collection = PhxSupportiveDeviceCollection()
    for device in (pump, other) if pump_first else (other, pump):
        collection.add_new_device(device.device_type.name, device)
    before = _snapshot(collection)

    with pytest.raises(ValueError, match="different types of device with the same identifier 'shared'"):
        collection.merge_all_devices()

    assert _snapshot(collection) == before


def _phx_exhaust(device_class: type, identifier: str):
    device = device_class()
    device.identifier = identifier
    device.params.exhaust_flow_rate_m3h = 100.0
    device.params.annual_runtime_minutes = 60.0
    return device


@pytest.mark.parametrize("hood_first", [True, False])
def test_merging_a_hood_and_a_dryer_under_one_identifier_is_refused_and_keeps_both(hood_first):
    """An HB Model never reaches this: the conflict is refused before conversion (test_exhaust_sharing.py)."""
    hood = _phx_exhaust(PhxExhaustVentilatorRangeHood, "shared")
    dryer = _phx_exhaust(PhxExhaustVentilatorDryer, "shared")
    collection = PhxExhaustVentilatorCollection()
    for device in (hood, dryer) if hood_first else (dryer, hood):
        collection.add_new_ventilator(type(device).__name__, device)
    before = _snapshot(collection)

    with pytest.raises(ValueError, match="different types of device with the same identifier 'shared'"):
        collection.merge_all_devices()

    assert _snapshot(collection) == before


def _supportive_with_a_group_that_cannot_merge() -> PhxSupportiveDeviceCollection:
    collection = PhxSupportiveDeviceCollection()
    for key in ("pump-a", "pump-b"):  # -- This group merges
        collection.add_new_device(key, _phx_supportive("pump", PhxSupportiveDeviceType.HEAT_CIRCULATING_PUMP))
    for profile in (1, 2):  # -- This one cannot: its heat gains fall in different seasons
        collection.add_new_device(f"fan-{profile}", _phx_supportive("fan", PhxSupportiveDeviceType.OTHER, profile))
    return collection


def _renewable_with_a_group_that_cannot_merge() -> PhxRenewableDeviceCollection:
    collection = PhxRenewableDeviceCollection()
    for key, identifier, location in (("a", "roof", 1), ("b", "roof", 1), ("c", "mixed", 1), ("d", "mixed", 2)):
        device = PhxDevicePhotovoltaic()
        device.identifier = identifier
        device.params.location_type = location
        collection.add_new_device(key, device)
    return collection


def _exhaust_with_a_group_that_cannot_merge() -> PhxExhaustVentilatorCollection:
    collection = PhxExhaustVentilatorCollection()
    for key in ("hood-a", "hood-b"):  # -- This group merges
        collection.add_new_ventilator(key, _phx_exhaust(PhxExhaustVentilatorRangeHood, "hood"))
    for key in ("dryer-a", "dryer-b"):
        collection.add_new_ventilator(key, _phx_exhaust(PhxExhaustVentilatorDryer, "dryer"))
    # -- This one cannot: the second dryer's params say it is a hood
    collection.devices[-1].params.exhaust_type = PhxExhaustVentType.KITCHEN_HOOD
    return collection


@pytest.mark.parametrize(
    "build, error_type, error",
    [
        (_supportive_with_a_group_that_cannot_merge, ValueError, "different ihg_usage_profile"),
        (_renewable_with_a_group_that_cannot_merge, ValueError, "different location_type"),
        (_exhaust_with_a_group_that_cannot_merge, Exception, "Cannot combine PHX Exhaust Ventilation Device"),
    ],
    ids=["supportive", "renewable", "exhaust"],
)
def test_a_merge_that_fails_keeps_every_device(build, error_type, error):
    collection = build()
    before = _snapshot(collection)

    with pytest.raises(error_type, match=error):
        collection.merge_all_devices()

    assert _snapshot(collection) == before
