# -*- Python Version: 3.10 -*-

"""Shared collections v2 phase 04: a shared Ventilation System in PHX.

The served PHX Spaces find their device by the source system's identifier, PHX never
writes to the source, and the mechanical key namespace and duct accounting are checked
before conversion. https://github.com/PH-Tools/honeybee_ph/issues/211
"""

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from honeybee_phhvac.ducting import PhDuctElement, PhDuctSegment
from honeybee_phhvac.heating import PhHeatingDirectElectric
from honeybee_phhvac.ventilation import PhVentilationSystem, Ventilator
from ladybug_geometry.geometry3d import Face3D, LineSegment3D, Point3D, Vector3D

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.heating import PhxHeaterElectric
from PHX.model.hvac.ventilation import PhxDeviceVentilator
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _segment(name: str, is_certified: bool | None = True) -> BldgSegment:
    segment = BldgSegment()
    segment.display_name = name
    segment.identifier = name
    segment.is_certified = is_certified
    return segment


def _room(name: str, x: float, segment: BldgSegment, with_space: bool = True) -> Room:
    room = Room.from_box(name, 4, 4, 3, origin=Point3D(x, 0, 0))
    room.display_name = name
    room.properties.ph.ph_bldg_segment = segment
    if with_space:
        floor_segment = SpaceFloorSegment()
        floor_segment.geometry = Face3D(
            [Point3D(x, 0, 0), Point3D(x + 4, 0, 0), Point3D(x + 4, 4, 0), Point3D(x, 4, 0)]
        )
        volume = SpaceVolume()
        volume.floor = SpaceFloor()
        volume.floor.add_floor_segment(floor_segment)
        volume.avg_ceiling_height = 3.0
        space = Space(room)
        space.name = name
        space.add_new_volumes(volume)
        space.properties.ph._v_sup = 0.025  # -- A ventilated Space
        room.properties.ph.add_new_space(space)
    return room


def _duct(duct_type: int, length: float = 3.0) -> PhDuctElement:
    duct = PhDuctElement("duct", duct_type)
    duct.add_segment(PhDuctSegment(LineSegment3D(Point3D(0, 0, 0), Vector3D(length, 0, 0))))
    return duct


def _system(name: str, n_ducts: int = 0) -> PhVentilationSystem:
    ventilator = Ventilator()
    ventilator.display_name = name
    ventilator.sensible_heat_recovery = 0.8
    supply = [_duct(1) for _ in range(n_ducts)]
    exhaust = [_duct(2) for _ in range(n_ducts)]
    return PhVentilationSystem.balanced_hrv(ventilator, supply, exhaust, display_name=name).as_read_only()


def _six_rooms() -> tuple[list[Room], PhVentilationSystem, PhVentilationSystem]:
    """ERV-1 (no ducts) on A, B and the space-less C; ERV-2 (two ducts each way) on D and E; F unassigned."""
    segment = _segment("Building")
    rooms = [_room(n, 6 * i, segment, with_space=(n != "C")) for i, n in enumerate("ABCDEF")]
    first, second = _system("ERV-1"), _system("ERV-2", n_ducts=2)
    for room in rooms[:3]:
        room.properties.ph_hvac.set_ventilation_system(first)
    for room in rooms[3:5]:
        room.properties.ph_hvac.set_ventilation_system(second)
    rooms[5].properties.ph.spaces[0].properties.ph._v_sup = None  # -- Unassigned and unventilated
    return rooms, first, second


def _from_file(model: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))


def _collection(project: PhxProject) -> PhxMechanicalSystemCollection:
    return project.variants[0].default_mech_collection


def _service(project: PhxProject) -> dict[str, tuple[str | None, int | None]]:
    """Each PHX Space's serving ventilator name and the ventilator ID it refers to."""
    ventilators = {d.id_num: d.display_name for d in _collection(project).devices}
    return {
        space.display_name.strip("-"): (ventilators.get(space.vent_unit_id_num), space.vent_unit_id_num)
        for zone in project.variants[0].building.zones
        for space in zone.spaces
    }


@pytest.mark.parametrize("from_file", [False, True])
def test_each_ph_space_refers_to_the_ventilator_of_its_host_system(from_file):
    rooms, _, _ = _six_rooms()
    model = Model("six", rooms)

    project = convert_hb_model_to_PhxProject(_from_file(model) if from_file else model)

    ventilators = [d for d in _collection(project).devices if isinstance(d, PhxDeviceVentilator)]
    assert sorted(d.display_name for d in ventilators) == ["ERV-1", "ERV-2"]
    by_name = {d.display_name: d.id_num for d in ventilators}
    service = _service(project)
    assert {name: unit for name, (unit, _) in service.items()} == {
        "A": "ERV-1",
        "B": "ERV-1",
        "D": "ERV-2",
        "E": "ERV-2",
        "F": None,
    }
    assert service["A"][1] == by_name["ERV-1"] and service["D"][1] == by_name["ERV-2"]
    assert len(_collection(project).vent_ducting) == 4  # -- ERV-2's ducts, once


def test_conversion_never_changes_the_source_and_twice_gives_the_same_result():
    rooms, first, second = _six_rooms()
    model = Model("six", rooms)
    before = model.to_dict()
    hvac = lambda d: json.dumps([d["properties"]["ph_hvac"]] + [r["properties"]["ph_hvac"] for r in d["rooms"]])

    results = [_service(convert_hb_model_to_PhxProject(model)) for _ in range(2)]

    assert results[0] == results[1]
    assert hvac(model.to_dict()) == hvac(before)
    assert first.id_num == 0 and first.ventilation_unit.id_num == 0 and second.id_num == 0
    reloaded = Model.from_dict(
        json.loads(json.dumps(model.to_dict()))
    )  # -- v1 failed here on a "conflicting" ID Number
    assert (
        reloaded.rooms[0].properties.ph_hvac.ventilation_system
        is reloaded.rooms[1].properties.ph_hvac.ventilation_system
    )


def test_wufi_and_metr_rooms_name_their_own_ventilator():
    rooms, _, _ = _six_rooms()
    project = convert_hb_model_to_PhxProject(Model("six", rooms))
    by_name = {d.display_name: d.id_num for d in _collection(project).devices}

    metr = generate_metr_json_dict(project)
    metr_rooms = {r["n"].strip("-"): r["idVUnit"] for z in metr["lVariant"][0]["building"]["lZone"] for r in z["lRoom"]}
    wufi = generate_WUFI_XML_from_object(project)

    assert metr_rooms["A"] == metr_rooms["B"] == by_name["ERV-1"]
    assert metr_rooms["D"] == metr_rooms["E"] == by_name["ERV-2"]
    assert wufi.count("<IdentNrVentilationUnit>{}</IdentNrVentilationUnit>".format(by_name["ERV-2"])) == 2


def test_a_heating_system_with_a_ventilation_system_identifier_is_refused_before_conversion():
    rooms, first, _ = _six_rooms()
    heater = PhHeatingDirectElectric()
    heater.identifier = first.identifier
    heater.display_name = "Baseboard"
    rooms[5].properties.ph_hvac.add_heating_system(heater)

    with pytest.raises(ValueError, match="Ventilation System 'ERV-1' on HB Room 'A'.*Heating System 'Baseboard'"):
        convert_hb_model_to_PhxProject(Model("six", rooms))


def test_the_mechanical_collection_refuses_a_second_device_under_one_key():
    collection = PhxMechanicalSystemCollection()
    ventilator = PhxDeviceVentilator()
    collection.add_new_mech_device("K", ventilator)
    collection.add_new_mech_device("K", ventilator)  # -- The same device again is fine

    with pytest.raises(ValueError, match="share the key 'K'"):
        collection.add_new_mech_device("K", PhxHeaterElectric())
    assert collection.get_mech_device_by_key("K") is ventilator


def _two_buildings(n_ducts: int, second_certified: bool | None = True) -> list[Room]:
    system = _system("Central", n_ducts=n_ducts)
    rooms = [_room("A", 0, _segment("SegA")), _room("B", 10, _segment("SegB", second_certified))]
    for room in rooms:
        room.properties.ph_hvac.set_ventilation_system(system)
    return rooms


def test_a_central_system_without_ducts_serves_each_certified_variant_by_its_own_spaces():
    project = convert_hb_model_to_PhxProject(Model("two", _two_buildings(n_ducts=0)))

    assert len(project.variants) == 2
    for variant in project.variants:
        (ventilator,) = variant.default_mech_collection.devices
        spaces = [s for z in variant.building.zones for s in z.spaces]
        assert len(spaces) == 1 and spaces[0].vent_unit_id_num == ventilator.id_num


def test_a_central_system_with_ducts_in_two_certified_segments_is_refused():
    with pytest.raises(ValueError, match="'Central'.*'SegA'.*'SegB'.*ducts would be counted in both"):
        convert_hb_model_to_PhxProject(Model("two", _two_buildings(n_ducts=1)))


def test_a_non_certified_neighbor_may_share_a_system_with_ducts():
    project = convert_hb_model_to_PhxProject(Model("two", _two_buildings(n_ducts=1, second_certified=False)))

    assert len(project.variants) == 1
    assert len(project.variants[0].default_mech_collection.vent_ducting) == 2


# ---------------------------------------------------------------------------------------------------------------------
# -- Review round 1


def test_two_systems_selecting_one_ventilator_serve_their_own_spaces_with_their_own_ducts():
    segment = _segment("Building")
    rooms = [_room(n, 6 * i, segment) for i, n in enumerate("ABCD")]
    first = _system("V1", n_ducts=1).duplicate()
    second = _system("V2", n_ducts=2).duplicate()
    second.ventilation_unit = first.ventilation_unit.duplicate()  # -- The same selected Ventilator
    second.display_name = "V2"
    for room, system in zip(rooms, (first, first, second, second)):
        room.properties.ph_hvac.set_ventilation_system(system)
    model = Model("m", rooms)
    assert len(model.properties.ph_hvac.ventilation_systems) == 2

    project = convert_hb_model_to_PhxProject(_from_file(model))

    ventilators = [d for d in _collection(project).devices if isinstance(d, PhxDeviceVentilator)]
    assert len(ventilators) == 2 and len({d.id_num for d in ventilators}) == 2
    service = _service(project)
    assert service["A"][1] == service["B"][1] != service["C"][1] == service["D"][1]
    by_unit = {}
    for duct in _collection(project).vent_ducting:
        by_unit.setdefault(duct.vent_unit_id, 0)
        by_unit[duct.vent_unit_id] += 1
    assert by_unit == {service["A"][1]: 2, service["C"][1]: 4}


def test_a_key_collision_on_a_non_certified_neighbor_does_not_block_conversion():
    system = _system("ERV")
    certified = _room("A", 0, _segment("SegA"))
    neighbor = _room("B", 10, _segment("SegB", is_certified=False))
    certified.properties.ph_hvac.set_ventilation_system(system)
    heater = PhHeatingDirectElectric()
    heater.identifier = system.identifier
    neighbor.properties.ph_hvac.add_heating_system(heater)

    project = convert_hb_model_to_PhxProject(Model("two", [certified, neighbor]))

    assert len(project.variants) == 1


def test_a_refused_conversion_leaves_the_source_model_unchanged():
    rooms = _two_buildings(n_ducts=1)
    model = Model("two", rooms)
    before = model.to_dict()

    with pytest.raises(ValueError, match="ducts would be counted in both"):
        convert_hb_model_to_PhxProject(model)
    assert model.to_dict() == before


def test_a_wufi_style_duct_copied_to_two_units_keeps_both():
    from PHX.model.hvac.ducting import PhxDuctElement

    collection = PhxMechanicalSystemCollection()
    first, second = PhxDuctElement("D", "Duct", 1), PhxDuctElement("D", "Duct", 2)
    collection.add_vent_ducting(first)
    collection.add_vent_ducting(second)

    assert collection.vent_ducting == [first, second]
    with pytest.raises(ValueError, match="share the identifier 'D'"):
        collection.add_vent_ducting(PhxDuctElement("D", "Other", 1))
