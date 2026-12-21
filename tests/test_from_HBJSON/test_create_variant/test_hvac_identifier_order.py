# -*- Python Version: 3.10 -*-

"""A Room's HVAC systems and devices are built in identifier order, whatever their set order (PHX#221).

honeybee-ph keeps them in sets, whose iteration order follows PYTHONHASHSEED. Each test
swaps the Room's set for a list in reverse identifier order, so a builder that reads the
set as it comes builds them out of order.
"""

from typing import Callable

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from honeybee_phhvac.heat_pumps import PhHeatPumpAnnual
from honeybee_phhvac.heating import PhHeatingDirectElectric
from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice
from honeybee_phhvac.supportive_device import PhSupportiveDevice
from honeybee_phhvac.ventilation import ExhaustVentUserDefined
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.project import PhxVariant


def _room() -> Room:
    house = Room.from_box("House", 4, 4, 3, origin=Point3D(0, 0, 0))
    seg = SpaceFloorSegment()
    seg.geometry = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    flr = SpaceFloor()
    flr.add_floor_segment(seg)
    vol = SpaceVolume()
    vol.floor = flr
    vol.avg_ceiling_height = 3.0
    space = Space(house)
    space.add_new_volumes(vol)
    house.properties.ph.add_new_space(space)
    return house


def _mech_device_names(_v: PhxVariant) -> list[str]:
    """Mechanical devices are listed by name, so read their build order from their ID numbers."""
    return [d.display_name for d in sorted(_v.default_mech_collection.devices, key=lambda d: d.id_num)]


def _exhaust_vent_names(_v: PhxVariant) -> list[str]:
    return [d.display_name for d in _v.zones[0].exhaust_ventilator_collection.devices]


def _supportive_device_names(_v: PhxVariant) -> list[str]:
    return [d.display_name for d in _v.default_mech_collection.supportive_devices.devices]


def _renewable_device_names(_v: PhxVariant) -> list[str]:
    return [d.display_name for d in _v.default_mech_collection.renewable_devices.devices]


@pytest.mark.parametrize(
    "_device_class, _set_attr, _names",
    [
        (PhHeatingDirectElectric, "_heating_systems", _mech_device_names),
        (PhHeatPumpAnnual, "_heat_pump_systems", _mech_device_names),
        (ExhaustVentUserDefined, "_exhaust_vent_devices", _exhaust_vent_names),
        (PhSupportiveDevice, "_supportive_devices", _supportive_device_names),
        (PhPhotovoltaicDevice, "_renewable_devices", _renewable_device_names),
    ],
    ids=["heating", "heat_pump", "exhaust_vent", "supportive", "renewable"],
)
def test_hvac_devices_are_built_in_identifier_order(
    _device_class: type, _set_attr: str, _names: Callable[[PhxVariant], list[str]], monkeypatch
) -> None:
    devices = []
    for name in ("B", "A"):
        device = _device_class()
        device.identifier = f"{name.lower()}_device"
        device.display_name = name
        devices.append(device)

    room = _room()
    if _set_attr in ("_heating_systems", "_exhaust_vent_devices", "_supportive_devices", "_renewable_devices"):
        # -- A read-only set view: serve the devices in reverse identifier order through the getter.
        hvac_class = type(room.properties.ph_hvac)
        monkeypatch.setattr(hvac_class, _set_attr.lstrip("_"), property(lambda self: tuple(devices)))
    else:
        setattr(room.properties.ph_hvac, _set_attr, devices)

    project = convert_hb_model_to_PhxProject(Model("house", rooms=[room]))

    assert _names(project.variants[0]) == ["A", "B"]
