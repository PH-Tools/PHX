"""Opaque Honeybee Doors become their own opaque Components, taken out of the host Face's area."""

import json
import logging
import pathlib
from xml.etree import ElementTree

import pytest
from honeybee.aperture import Aperture
from honeybee.door import Door
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.construction.opaque import OpaqueConstruction
from honeybee_energy.constructionset import ConstructionSet
from honeybee_energy.lib.constructionsets import generic_construction_set
from honeybee_energy.material.opaque import EnergyMaterialNoMass
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.from_HBJSON._bare_project import convert_hb_model_to_bare_PhxProject
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_PPP.ppp_schemas import _surface_dims
from PHX.to_WUFI_XML import xml_builder

GROSS_WALL_M2 = 108.0
DOOR_M2 = 2.0
DOOR_R = 0.5


def rectangle(x: float, width: float = 1.0) -> Face3D:
    points = ((x, 0.1), (x + width, 0.1), (x + width, 2.1), (x, 2.1))
    return Face3D([Point3D(px, 0, pz) for px, pz in points])


def door(name: str, x: float, exterior: bool = True, r_value: float = DOOR_R) -> Door:
    new_door = Door(name, rectangle(x))
    material = EnergyMaterialNoMass(f"door_material_{r_value}", r_value)
    new_door.properties.energy.construction = OpaqueConstruction(f"door_construction_{r_value}", [material])
    new_door.properties.ph.is_exterior_door = exterior
    return new_door


def south(room: Room):
    return next(face for face in room.faces if face.normal.y < -0.9)


def box(*sub_faces, name: str = "room") -> Room:
    room = Room.from_box(name, 10, 8, 3)
    for sub_face in sub_faces:
        add = south(room).add_aperture if isinstance(sub_face, Aperture) else south(room).add_door
        add(sub_face)
    return room


def model(*rooms: Room) -> Model:
    """The Model as an HBJSON reader gets it."""
    new_model = Model("model", list(rooms), units="Meters", tolerance=0.001, angle_tolerance=1.0)
    return Model.from_dict(json.loads(json.dumps(new_model.to_dict())))


def building_of(project):
    return project.variants[0].building


def doors_of(project) -> list:
    return [c for c in building_of(project).opaque_components if c.assembly.display_name.startswith("door")]


def metr_components(project) -> list[dict]:
    found: list[dict] = []

    def walk(item) -> None:
        if isinstance(item, dict):
            if "areaC" in item:
                found.append(item)
            for value in item.values():
                walk(value)
        elif isinstance(item, list):
            for value in item:
                walk(value)

    walk(generate_metr_json_dict(project))
    return found


@pytest.mark.parametrize("group", (True, False))
@pytest.mark.parametrize("merge", (True, False))
def test_a_door_leaves_the_wall_and_keeps_the_envelope_area(group: bool, merge: bool) -> None:
    plain = convert_hb_model_to_PhxProject(model(box()), _group_components=group, _merge_faces=merge)
    project = convert_hb_model_to_PhxProject(model(box(door("entry", 2))), _group_components=group, _merge_faces=merge)

    (phx_door,) = doors_of(project)
    assert phx_door.is_exterior_door
    assert phx_door.u_value == pytest.approx(1 / DOOR_R)
    assert phx_door.get_total_net_component_area() == pytest.approx(DOOR_M2)
    building = building_of(project)
    assert building.get_total_net_wall_area() == pytest.approx(GROSS_WALL_M2)
    assert building.get_total_gross_envelope_area() == pytest.approx(building_of(plain).get_total_gross_envelope_area())
    hosts = [c for c in building.above_grade_wall_components if c is not phx_door]
    assert sum(c.get_total_net_component_area() for c in hosts) == pytest.approx(GROSS_WALL_M2 - DOOR_M2)


def test_a_door_and_an_aperture_share_a_wall() -> None:
    project = convert_hb_model_to_PhxProject(model(box(door("entry", 2), Aperture("window", rectangle(5)))))

    wall = next(c for c in building_of(project).above_grade_wall_components if c.apertures)
    assert wall.get_total_gross_component_area() == pytest.approx(GROSS_WALL_M2 - DOOR_M2)
    assert wall.get_total_net_component_area() == pytest.approx(GROSS_WALL_M2 - DOOR_M2 - 2.0)


def test_only_a_flagged_door_is_an_exterior_door_and_the_two_never_merge() -> None:
    project = convert_hb_model_to_PhxProject(
        model(box(door("entry", 2), door("louver", 5, exterior=False))), _group_components=True
    )

    assert sorted(c.is_exterior_door for c in doors_of(project)) == [False, True]


def test_a_door_does_not_merge_into_a_wall_of_the_same_construction() -> None:
    entry = Door("entry", rectangle(2))
    entry.properties.energy.construction = generic_construction_set.wall_set.exterior_construction
    project = convert_hb_model_to_PhxProject(model(box(entry)), _group_components=True)

    walls = building_of(project).above_grade_wall_components
    assert sorted(c.is_exterior_door for c in walls) == [False, True]


def test_a_door_survives_the_merge_of_coplanar_faces() -> None:
    room_1, room_2 = box(door("entry", 2), name="one"), Room.from_box("two", 10, 8, 3, origin=Point3D(10, 0, 0))
    room_2.properties.ph.ph_bldg_segment = room_1.properties.ph.ph_bldg_segment
    Room.solve_adjacency([room_1, room_2], 0.01)
    project = convert_hb_model_to_PhxProject(model(room_1, room_2), _merge_faces=True)

    (phx_door,) = doors_of(project)
    assert phx_door.get_total_net_component_area() == pytest.approx(DOOR_M2)
    assert building_of(project).get_total_net_wall_area() == pytest.approx(2 * 20 * 3 + 2 * 8 * 3)


def test_a_door_takes_its_construction_from_the_room() -> None:
    room = box(Door("entry", rectangle(2)))
    construction_set = ConstructionSet("set")
    construction_set.door_set.exterior_construction = OpaqueConstruction("door_set", [EnergyMaterialNoMass("m", 0.8)])
    room.properties.energy.construction_set = construction_set
    project = convert_hb_model_to_PhxProject(model(room))

    (phx_door,) = doors_of(project)
    assert phx_door.u_value == pytest.approx(1 / 0.8)


def test_a_glass_door_is_left_out_with_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        project = convert_hb_model_to_PhxProject(model(box(Door("glass", rectangle(2), is_glass=True))))

    assert "Glass Door 'glass'" in caplog.text
    assert building_of(project).get_total_net_wall_area() == pytest.approx(GROSS_WALL_M2)
    assert not any(c.is_exterior_door for c in building_of(project).opaque_components)


def test_the_bare_project_reads_doors() -> None:
    project = convert_hb_model_to_bare_PhxProject(model(box(door("entry", 2), door("louver", 5, exterior=False))))

    # -- The Bare PHX Model ignores honeybee-ph, so its Doors carry no exterior door flag.
    (doors,) = doors_of(project)
    assert not doors.is_exterior_door
    assert doors.get_total_net_component_area() == pytest.approx(2 * DOOR_M2)
    assert building_of(project).get_total_net_wall_area() == pytest.approx(GROSS_WALL_M2)


def test_metr_marks_the_door_and_lists_it_in_its_host() -> None:
    project = convert_hb_model_to_PhxProject(model(box(door("entry", 2))))
    rows = metr_components(project)

    (metr_door,) = [row for row in rows if row["eDoorC"]]
    assert metr_door["areaC"] == pytest.approx(DOOR_M2)
    assert metr_door["Uph"] == pytest.approx(1 / DOOR_R)
    wall = next(row for row in rows if row["areaC"] == pytest.approx(GROSS_WALL_M2 - DOOR_M2))
    assert not wall["eDoorC"]
    hosts = [p for p in building_of(project).polygons if metr_door["idPolyC"][0] in p.child_polygon_ids]
    assert [p.id_num in wall["idPolyC"] for p in hosts] == [True]


def test_wufi_round_trip_keeps_the_flag_and_the_areas(tmp_path: pathlib.Path) -> None:
    project = convert_hb_model_to_PhxProject(model(box(door("entry", 2))))
    building_of(project).zones[0].volume_net = 100.0  # -- The import needs one for the airtightness
    text = xml_builder.generate_WUFI_XML_from_object(project)

    assert [node.text for node in ElementTree.fromstring(text).iter("ExteriorDoor")] == ["true"]
    xml_file = tmp_path / "door.xml"
    xml_file.write_text(text, encoding="utf-8")
    wufi_model = WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(xml_file))
    read = convert_WUFI_XML_to_PHX_project(wufi_model)
    (phx_door,) = [c for c in building_of(read).opaque_components if c.is_exterior_door]
    assert phx_door.get_total_net_component_area() == pytest.approx(DOOR_M2)
    assert building_of(read).get_total_net_wall_area() == pytest.approx(GROSS_WALL_M2)


def test_ppp_writes_the_wall_area_without_the_door() -> None:
    project = convert_hb_model_to_PhxProject(model(box(door("entry", 2))), _group_components=False)
    host = next(c for c in building_of(project).above_grade_wall_components if c.polygons[0].child_polygon_ids)

    assert float(_surface_dims(host)[2]) == pytest.approx(30.0 - DOOR_M2)
