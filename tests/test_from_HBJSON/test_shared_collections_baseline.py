"""v1 failures that shared collections v2 must fix, recorded before any change.

Each test raises ``KnownV1Failure`` only when it observes the exact v1 defect,
then asserts the intended v2 behavior. The marker ``xfail(strict=True,
raises=KnownV1Failure)`` names the phase that owns the fix. Any other failure
fails the run, and when the phase lands the test passes, strict xfail fails
the run, and the phase removes the marker.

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
from PHX.model.enums.hvac import PhxSupportiveDeviceType
from PHX.model.hvac.collection import (
    PhxExhaustVentilatorCollection,
    PhxRenewableDeviceCollection,
    PhxSupportiveDeviceCollection,
)
from PHX.model.hvac.renewable_devices import PhxDevicePhotovoltaic
from PHX.model.hvac.supportive_devices import PhxSupportiveDevice
from PHX.model.hvac.ventilation import PhxExhaustVentilatorDryer, PhxExhaustVentilatorRangeHood


class KnownV1Failure(Exception):
    """The test observed the documented v1 defect, and nothing else."""


def _two_rooms_one_segment() -> list[Room]:
    a = Room.from_box("A", 4, 4, 3)
    b = Room.from_box("B", 4, 4, 3, origin=Point3D(6, 0, 0))
    a.properties.ph.ph_bldg_segment = b.properties.ph.ph_bldg_segment = BldgSegment()
    return [a, b]


def _from_file(model: Model) -> Model:
    return Model.from_dict(json.loads(json.dumps(model.to_dict())))


# -- Phase 05 fixed this (HB #213): no longer a known v1 failure.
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
    if taps == [4, 8]:
        raise KnownV1Failure("The duplicate counts the shared system once per HB Room.")

    assert taps == [4, 4]


@pytest.mark.xfail(
    strict=True,
    raises=KnownV1Failure,
    reason=(
        "v1: the PHX PV device drops its source ID, so a repeated import doubles it (PHX #266). "
        "PHX #266 is fixed in its own work, outside this refactor; phase 06 left that path unchanged "
        "(a single conversion is one record: test_renewable_sharing.py)."
    ),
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
    ids = [d.identifier for d in devices]
    energy = sum(d.params.photovoltaic_renewable_energy for d in devices)
    if array.identifier not in ids and len(devices) == 2 and energy == 2000:
        raise KnownV1Failure("The array lost its source ID and the second import added it again.")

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
@pytest.mark.xfail(
    strict=True,
    raises=KnownV1Failure,
    reason=(
        "v1: merging overwrites one device type with another under the same identifier (PHX #267, fixed in its own "
        "work, outside this refactor). An HB Model never reaches it: two different devices under one identifier are "
        "refused before conversion (test_supportive_sharing.py)."
    ),
)
def test_merging_two_device_types_under_one_identifier_refuses_or_keeps_both(pump_first):
    pump = _phx_supportive("shared", PhxSupportiveDeviceType.HEAT_CIRCULATING_PUMP)
    other = _phx_supportive("shared", PhxSupportiveDeviceType.OTHER)
    collection = PhxSupportiveDeviceCollection()
    for device in (pump, other) if pump_first else (other, pump):
        collection.add_new_device(device.device_type.name, device)
    before = _snapshot(collection)

    try:
        collection.merge_all_devices()
    except ValueError:
        assert _snapshot(collection) == before
        return
    if [d.device_type for d in collection.devices] == [PhxSupportiveDeviceType.OTHER]:
        raise KnownV1Failure("The pump was replaced by the other device that shares its identifier.")

    assert len(collection.devices) == 2


def _phx_exhaust(device_class: type, identifier: str, flow_m3h: float = 100.0):
    device = device_class()
    device.identifier = identifier
    device.params.exhaust_flow_rate_m3h = flow_m3h
    device.params.annual_runtime_minutes = 60.0
    return device


@pytest.mark.parametrize("hood_first", [True, False])
@pytest.mark.xfail(
    strict=True,
    raises=KnownV1Failure,
    reason=(
        "v1: merging overwrites a range hood with a dryer under the same identifier (PHX #267, fixed in its own work, "
        "outside this refactor). An HB Model never reaches it: two different devices under one identifier are refused "
        "before conversion (test_exhaust_sharing.py)."
    ),
)
def test_merging_a_hood_and_a_dryer_under_one_identifier_refuses_or_keeps_both(hood_first):
    hood = _phx_exhaust(PhxExhaustVentilatorRangeHood, "shared")
    dryer = _phx_exhaust(PhxExhaustVentilatorDryer, "shared")
    collection = PhxExhaustVentilatorCollection()
    for device in (hood, dryer) if hood_first else (dryer, hood):
        collection.add_new_ventilator(type(device).__name__, device)
    before = _snapshot(collection)

    try:
        collection.merge_all_devices()
    except ValueError:
        assert _snapshot(collection) == before
        return
    if [type(d) for d in collection.devices] == [PhxExhaustVentilatorDryer]:
        raise KnownV1Failure("The hood was replaced by the dryer that shares its identifier.")

    assert len(collection.devices) == 2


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
    for key in ("dryer-a", "dryer-b"):  # -- This one cannot: no flow to weight the runtimes by
        collection.add_new_ventilator(key, _phx_exhaust(PhxExhaustVentilatorDryer, "dryer", 0.0))
    return collection


@pytest.mark.parametrize(
    "build, error_type, error, left_over",
    [
        # -- v1 merges the pumps, puts them back, then fails on the fans
        (_supportive_with_a_group_that_cannot_merge, ValueError, "different ihg_usage_profile", [("pump", 2)]),
        (_renewable_with_a_group_that_cannot_merge, ValueError, "different location_type", []),
        (_exhaust_with_a_group_that_cannot_merge, ZeroDivisionError, "division by zero", [("hood", 2)]),
    ],
    ids=["supportive", "renewable", "exhaust"],
)
@pytest.mark.xfail(
    strict=True,
    raises=KnownV1Failure,
    reason="v1: a merge that fails loses the devices it started with (PHX #259, fixed in its own work).",
)
def test_a_merge_that_fails_keeps_every_device(build, error_type, error, left_over):
    collection = build()
    before = _snapshot(collection)

    with pytest.raises(error_type, match=error):
        collection.merge_all_devices()
    if [(d.identifier, d.quantity) for d in collection.devices] == left_over:
        raise KnownV1Failure("The collection was cleared before the merge failed.")

    assert _snapshot(collection) == before
