# -*- Python Version: 3.10 -*-

"""Tests that the hot-water system of an HB-Room with no PH-Spaces reaches the PHX model (PHX#141)."""

from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac.hot_water_devices import PhHvacHotWaterHeaterElectric, PhHvacHotWaterTank
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from ladybug_geometry.geometry3d import Point3D

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.hvac.heating import PhxHeaterElectric
from PHX.model.hvac.water import PhxHotWaterTank


def _room_with_hot_water(_name: str, _origin: Point3D) -> tuple[Room, PhHotWaterSystem]:
    hb_room = Room.from_box(_name, 4, 4, 3, origin=_origin)
    hb_room.display_name = _name

    hw_system = PhHotWaterSystem()
    hw_system.tank_1 = PhHvacHotWaterTank()
    hw_system.add_heater(PhHvacHotWaterHeaterElectric())
    hb_room.properties.ph_hvac.set_hot_water_system(hw_system)
    return hb_room, hw_system


def _devices(_project, _type) -> list:
    variant = _project.variants[0]
    return [d for d in variant.default_mech_collection.devices if isinstance(d, _type)]


def test_spaceless_room_hot_water_tank_and_heater_reach_phx_model():
    hb_room, _ = _room_with_hot_water("House", Point3D(0, 0, 0))
    assert len(hb_room.properties.ph.spaces) == 0

    project = convert_hb_model_to_PhxProject(Model("house", rooms=[hb_room]))

    assert len(_devices(project, PhxHotWaterTank)) == 1
    assert len(_devices(project, PhxHeaterElectric)) == 1


def test_shared_hot_water_system_on_two_spaceless_rooms_is_added_once():
    room_a, hw_system = _room_with_hot_water("House_A", Point3D(0, 0, 0))
    room_b = Room.from_box("House_B", 4, 4, 3, origin=Point3D(10, 0, 0))
    room_b.display_name = "House_B"
    room_b.properties.ph_hvac.set_hot_water_system(hw_system)

    project = convert_hb_model_to_PhxProject(Model("house", rooms=[room_a, room_b]))

    assert len(_devices(project, PhxHotWaterTank)) == 1
    assert len(_devices(project, PhxHeaterElectric)) == 1
