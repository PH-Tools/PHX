# -*- Python Version: 3.10 -*-

"""Tests that the HVAC systems and devices of a Honeybee Room with no PH-Spaces reach the PHX model (PHX#207)."""

import json
import logging
import re

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from honeybee_phhvac.ducting import PhDuctElement, PhDuctSegment
from honeybee_phhvac.heat_pumps import PhHeatPumpAnnual
from honeybee_phhvac.heating import PhHeatingDirectElectric
from honeybee_phhvac.properties.room import RoomPhHvacProperties
from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice
from honeybee_phhvac.supportive_device import PhSupportiveDevice
from honeybee_phhvac.ventilation import ExhaustVentKitchenHood, PhVentilationSystem, Ventilator
from ladybug_geometry.geometry3d import Face3D, LineSegment3D, Point3D, Vector3D

from PHX.from_HBJSON import create_hvac
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.heat_pumps import PhxHeatPumpAnnual
from PHX.model.hvac.heating import PhxHeaterElectric
from PHX.model.hvac.ventilation import PhxDeviceVentilator
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _room(_name: str, _x: float, _segment: BldgSegment, _with_space: bool) -> Room:
    room = Room.from_box(_name, 4, 4, 3, origin=Point3D(_x, 0, 0))
    room.display_name = _name
    room.properties.ph.ph_bldg_segment = _segment
    if _with_space:
        floor_segment = SpaceFloorSegment()
        floor_segment.geometry = Face3D(
            [Point3D(_x, 0, 0), Point3D(_x + 4, 0, 0), Point3D(_x + 4, 4, 0), Point3D(_x, 4, 0)]
        )
        volume = SpaceVolume()
        volume.floor = SpaceFloor()
        volume.floor.add_floor_segment(floor_segment)
        volume.avg_ceiling_height = 3.0
        space = Space(room)
        space.add_new_volumes(volume)
        room.properties.ph.add_new_space(space)
    return room


def _hvac(_room: Room) -> RoomPhHvacProperties:
    return _room.properties.ph_hvac


def _ventilation_system(_name: str = "Ventilator") -> PhVentilationSystem:
    system = PhVentilationSystem()
    system.ventilation_unit = Ventilator()
    system.ventilation_unit.display_name = _name
    return system


def _duct(_name: str, _length: float = 2.0) -> PhDuctElement:
    duct = PhDuctElement(_name)
    duct.add_segment(PhDuctSegment(LineSegment3D(Point3D(0, 0, 0), Vector3D(_length, 0, 0))))
    return duct


def _metr_ventilators(_project: PhxProject) -> list[dict]:
    devices = [d for s in generate_metr_json_dict(_project)["lVariant"][0]["HVAC"]["lSystem"] for d in s["lDevice"]]
    return [d for d in devices if d["info"] == "Mechanical ventilation"]


def _convert(*_rooms: Room) -> PhxProject:
    """Convert through a serialized HBJSON round trip, as the CLI and Grasshopper do."""
    hb_model = convert_hbjson_dict_to_hb_model(Model("house", rooms=list(_rooms)).to_dict())
    return convert_hb_model_to_PhxProject(hb_model)


def _variant(_project: PhxProject) -> PhxVariant:
    assert len(_project.variants) == 1  # -- every Room is in the one Building Segment
    return _project.variants[0]


def _collection(_project: PhxProject) -> PhxMechanicalSystemCollection:
    return _variant(_project).default_mech_collection


def _count(_project: PhxProject, _type: type) -> int:
    return sum(isinstance(d, _type) for d in _collection(_project).devices)


def test_spaceless_room_ventilator_reaches_the_phx_model():
    room = _room("House", 0, BldgSegment(), _with_space=False)
    _hvac(room).set_ventilation_system(_ventilation_system())

    assert _count(_convert(room), PhxDeviceVentilator) == 1


def test_spaceless_room_heating_system_reaches_the_phx_model():
    room = _room("House", 0, BldgSegment(), _with_space=False)
    _hvac(room).add_heating_system(PhHeatingDirectElectric())

    assert _count(_convert(room), PhxHeaterElectric) == 1


def test_spaceless_room_heat_pump_reaches_the_phx_model():
    room = _room("House", 0, BldgSegment(), _with_space=False)
    _hvac(room).add_heat_pump_system(PhHeatPumpAnnual())

    assert _count(_convert(room), PhxHeatPumpAnnual) == 1


def test_spaceless_room_exhaust_device_reaches_the_phx_model():
    room = _room("House", 0, BldgSegment(), _with_space=False)
    _hvac(room).add_exhaust_vent_device(ExhaustVentKitchenHood())
    zones = _variant(_convert(room)).zones

    assert sum(len(z.exhaust_ventilator_collection.devices) for z in zones) == 1


def test_spaceless_room_supportive_device_reaches_the_phx_model():
    room = _room("House", 0, BldgSegment(), _with_space=False)
    _hvac(room).add_supportive_device(PhSupportiveDevice())

    assert len(_collection(_convert(room)).supportive_devices.devices) == 1


def test_spaceless_room_renewable_device_reaches_the_phx_model():
    room = _room("House", 0, BldgSegment(), _with_space=False)
    _hvac(room).add_renewable_device(PhPhotovoltaicDevice())

    assert len(_collection(_convert(room)).renewable_devices.devices) == 1


def test_system_shared_by_a_space_room_and_a_spaceless_room_is_added_once():
    segment, heating, heat_pump = BldgSegment(), PhHeatingDirectElectric(), PhHeatPumpAnnual()
    rooms = [_room("Apartment", 0, segment, _with_space=True), _room("Mechanical", 10, segment, _with_space=False)]
    for room in rooms:
        _hvac(room).add_heating_system(heating)
        _hvac(room).add_heat_pump_system(heat_pump)
    project = _convert(*rooms)

    assert _count(project, PhxHeaterElectric) == 1
    assert _count(project, PhxHeatPumpAnnual) == 1


def test_spaceless_room_ventilator_reaches_wufi_and_metr():
    segment = BldgSegment()
    apartment = _room("Apartment", 0, segment, _with_space=True)
    mechanical = _room("Mechanical", 10, segment, _with_space=False)
    _hvac(mechanical).set_ventilation_system(_ventilation_system())
    project = _convert(apartment, mechanical)
    wufi_xml = generate_WUFI_XML_from_object(project)
    metr_json = json.dumps(generate_metr_json_dict(project))

    assert "<SystemType>1</SystemType>" in wufi_xml  # -- the ventilator
    assert '"info": "Mechanical ventilation"' in metr_json


def test_spaceless_room_ventilator_does_not_block_export_of_an_unassigned_space():
    segment = BldgSegment()
    apartment = _room("Apartment", 0, segment, _with_space=True)
    apartment.properties.ph.spaces[0].properties.ph._v_sup = 0.025  # -- airflow, no ventilator assigned
    mechanical = _room("Mechanical", 10, segment, _with_space=False)
    _hvac(mechanical).set_ventilation_system(_ventilation_system())
    project = _convert(apartment, mechanical)

    project.assert_ventilation_assignments_ready()
    assert _count(project, PhxDeviceVentilator) == 1


def test_metr_writes_ventilators_without_coverage_and_rooms_name_only_the_serving_unit():
    # -- METr saves a ventilator's coverage as all nulls; a room's idVUnit says which unit serves it
    segment = BldgSegment()
    apartment = _room("Apartment", 0, segment, _with_space=True)
    apartment.properties.ph.spaces[0].properties.ph._v_sup = 0.025  # -- a ventilated Space
    _hvac(apartment).set_ventilation_system(_ventilation_system("Serving"))
    mechanical = _room("Mechanical", 10, segment, _with_space=False)
    _hvac(mechanical).set_ventilation_system(_ventilation_system("Spare"))
    project = _convert(apartment, mechanical)
    ventilators = {d["n"]: d for d in _metr_ventilators(project)}
    zones = generate_metr_json_dict(project)["lVariant"][0]["building"]["lZone"]

    assert {n: d["cHWCVHD"] for n, d in ventilators.items()} == {"Serving": [None] * 6, "Spare": [None] * 6}
    assert {room["idVUnit"] for zone in zones for room in zone["lRoom"]} == {ventilators["Serving"]["id"]}


def test_shared_ventilation_system_ducts_are_built_once(monkeypatch):
    calls: list[str] = []
    original = create_hvac.build_phx_duct
    monkeypatch.setattr(
        create_hvac, "build_phx_duct", lambda _d, _id: calls.append(_d.display_name) or original(_d, _id)
    )
    segment, system = BldgSegment(), _ventilation_system()
    system.add_supply_duct_element(_duct("Supply"))
    system.add_exhaust_duct_element(_duct("Exhaust"))
    rooms = [_room("Apartment", 0, segment, _with_space=True), _room("Mechanical", 10, segment, _with_space=False)]
    for room in rooms:
        _hvac(room).set_ventilation_system(system)
    project = _convert(*rooms)
    ventilator_ids = {d.id_num for d in _collection(project).devices if isinstance(d, PhxDeviceVentilator)}

    assert sorted(calls) == ["Exhaust", "Supply"]
    assert {duct.vent_unit_id for duct in _collection(project).vent_ducting} == ventilator_ids


def test_rooms_reference_only_the_serving_ventilator_in_wufi_and_metr():
    segment = BldgSegment()
    apartment = _room("Apartment", 0, segment, _with_space=True)
    apartment.properties.ph.spaces[0].properties.ph._v_sup = 0.025
    _hvac(apartment).set_ventilation_system(_ventilation_system("Serving"))
    mechanical = _room("Mechanical", 10, segment, _with_space=False)
    _hvac(mechanical).set_ventilation_system(_ventilation_system("Spare"))
    project = _convert(apartment, mechanical)
    ids = {d.display_name: d.id_num for d in _collection(project).devices if isinstance(d, PhxDeviceVentilator)}
    wufi_xml = generate_WUFI_XML_from_object(project)
    metr_json = json.dumps(generate_metr_json_dict(project))

    assert set(ids) == {"Serving", "Spare"}
    assert re.findall(r"<IdentNrVentilationUnit>(\d+)</IdentNrVentilationUnit>", wufi_xml) == [str(ids["Serving"])]
    assert re.findall(r'"idVUnit": (\d+)', metr_json) == [str(ids["Serving"])]


def test_spare_system_reusing_a_duct_of_the_serving_system_owns_its_own_copy():
    # -- Phase 04 (PH-Tools/honeybee_ph#211): ducts are owned by their system, so each
    # -- ventilation unit keeps its copy of the reused duct (v1 kept one, with a warning).
    segment, shared = BldgSegment(), _duct("Shared")
    serving, spare = _ventilation_system("Serving"), _ventilation_system("Spare")
    serving.add_supply_duct_element(shared)
    spare.add_supply_duct_element(shared)
    spare.add_exhaust_duct_element(_duct("Own"))
    apartment = _room("Apartment", 0, segment, _with_space=True)
    _hvac(apartment).set_ventilation_system(serving)
    mechanical = _room("Mechanical", 10, segment, _with_space=False)
    _hvac(mechanical).set_ventilation_system(spare)
    project = _convert(apartment, mechanical)
    ids = {d.display_name: d.id_num for d in _collection(project).devices if isinstance(d, PhxDeviceVentilator)}

    assert sorted((d.display_name, d.vent_unit_id) for d in _collection(project).vent_ducting) == sorted(
        [("Shared", ids["Serving"]), ("Shared", ids["Spare"]), ("Own", ids["Spare"])]
    )


def test_a_system_listing_two_different_ducts_under_one_identifier_is_refused():
    first, second, spare = _duct("Supply", 2.0), _duct("Exhaust", 5.0), _ventilation_system("Spare")
    second.identifier = first.identifier
    spare.add_supply_duct_element(first)
    spare.add_exhaust_duct_element(second)
    mechanical = _room("Mechanical", 10, BldgSegment(), _with_space=False)
    _hvac(mechanical).set_ventilation_system(spare)

    with pytest.raises(Exception, match="different Duct Elements under the identifiers"):
        _convert(mechanical)


def test_a_duct_listed_twice_on_one_system_is_built_once():
    duct, spare = _duct("Supply", 2.0), _ventilation_system("Spare")
    spare.add_supply_duct_element(duct)
    spare.add_supply_duct_element(duct)
    mechanical = _room("Mechanical", 10, BldgSegment(), _with_space=False)
    _hvac(mechanical).set_ventilation_system(spare)

    assert [(d.display_name, d.length_m) for d in _collection(_convert(mechanical)).vent_ducting] == [("Supply", 2.0)]
