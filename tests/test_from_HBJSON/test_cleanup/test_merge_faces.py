# -*- Python Version: 3.10 -*-

"""Tests that merging coplanar Faces keeps the envelope area when they cannot become one Face (PHX#255)."""

import pytest
from honeybee.aperture import Aperture
from honeybee.face import Face
from honeybee.model import Model
from honeybee.shade import Shade
from honeybee_energy_ph.boundarycondition import PhAdditionalZone
from honeybee_ph.bldg_segment import BldgSegment
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from PHX.from_HBJSON.cleanup_merge_faces import merge_hb_faces
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.enums.building import ZoneType
from tests.test_from_HBJSON.test_shared_segment_exposure import _box_room, _pair_faces, _wall_construction


def _wall(_name: str, _x0: float, _x1: float, _z0: float, _z1: float) -> Face:
    points = [Point3D(_x0, 0, _z0), Point3D(_x1, 0, _z0), Point3D(_x1, 0, _z1), Point3D(_x0, 0, _z1)]
    return Face(_name, Face3D(points))


def _ring() -> list[Face]:
    """Return eight 2 x 2 m walls around a 2 x 2 m hole."""
    corners = [(0, 0), (2, 0), (4, 0), (0, 2), (4, 2), (0, 4), (2, 4), (4, 4)]
    return [_wall(f"ring_{i}", x, x + 2, z, z + 2) for i, (x, z) in enumerate(corners)]


@pytest.mark.parametrize("small_first", [True, False])
def test_corner_touching_faces_are_returned_unmerged(small_first: bool):
    faces = [_wall("small", 0, 1, 0, 3), _wall("large", 1, 11, 3, 6)]
    if not small_first:
        faces.reverse()
    source = list(faces)

    merged = merge_hb_faces(faces, 0.001, 1.0)

    assert merged == source
    assert faces == source


def test_ring_of_faces_merges_to_one_face_with_a_hole():
    (merged,) = merge_hb_faces(_ring(), 0.001, 1.0)

    assert merged.geometry.has_holes
    assert merged.area == pytest.approx(32.0)


def test_face_outside_a_ring_is_not_cut_out_of_it():
    merged = merge_hb_faces([*_ring(), _wall("outside", 6, 8, 6, 8)], 0.001, 1.0)

    assert sum(f.area for f in merged) == pytest.approx(36.0)


@pytest.mark.parametrize("lower_first", [True, False])
def test_gross_envelope_area_does_not_depend_on_room_order(lower_first: bool):
    segment, construction = BldgSegment(), _wall_construction()
    # -- Two 4 x 4 x 3 m Rooms (80 m2 each) whose south and north walls touch only at a corner.
    rooms = [
        _box_room("Lower", 0, 4, 0, 4, 0, 3, segment, construction),
        _box_room("Upper", 4, 8, 0, 4, 3, 6, segment, construction),
    ]
    if not lower_first:
        rooms.reverse()

    project = convert_hb_model_to_PhxProject(Model("Test", rooms=rooms), _group_components=False, _merge_faces=True)

    assert project.variants[0].get_total_gross_envelope_area() == pytest.approx(160.0)


def test_wall_narrower_than_the_tolerance_does_not_remove_its_neighbor():
    faces = [_wall("wide", 0, 3.995, 0, 3), _wall("narrow", 3.995, 4, 0, 3)]

    merged = merge_hb_faces(faces, 0.01, 1.0)

    assert sum(f.area for f in merged) == pytest.approx(12.0)


def _two_touching_walls_to_attached_zones(_second_identifier: str, _second_factor: float) -> Model:
    """Return two Rooms whose south walls make one plane, each wall against an attached Zone."""
    segment, construction = BldgSegment(), _wall_construction()
    rooms = [
        _box_room("West", 0, 4, 0, 4, 0, 3, segment, construction),
        _box_room("East", 4, 10, 0, 4, 0, 3, segment, construction),
    ]
    for room, identifier, factor in zip(rooms, ("g1", _second_identifier), (0.5, _second_factor), strict=True):
        south = next(f for f in room.faces if f.identifier.endswith("_South"))
        south.boundary_condition = PhAdditionalZone(
            identifier=identifier, zone_name=identifier, temperature_reduction_factor=factor
        )
    return Model("Test", rooms=rooms)


def _attached_walls(_project) -> list[tuple[str, float, float]]:
    """Return (attached Zone name, reduction factor, wall area) for every wall against an attached Zone."""
    building = _project.variants[0].building
    zones = {z.id_num: z for z in building.zones if z.zone_type == ZoneType.ATTACHED}
    return sorted(
        (zone.display_name, zone.attached_zone_reduction_factor, component.get_total_gross_component_area())
        for component in building.opaque_components
        if (zone := zones.get(component.exposure_exterior.value))
    )


def test_walls_to_different_attached_zones_do_not_merge():
    project = convert_hb_model_to_PhxProject(
        _two_touching_walls_to_attached_zones("g2", 0.9), _group_components=False, _merge_faces=True
    )

    assert _attached_walls(project) == [("g1", 0.5, pytest.approx(12.0)), ("g2", 0.9, pytest.approx(18.0))]


def test_walls_to_one_attached_zone_still_merge():
    project = convert_hb_model_to_PhxProject(
        _two_touching_walls_to_attached_zones("g1", 0.5), _group_components=False, _merge_faces=True
    )

    assert _attached_walls(project) == [("g1", 0.5, pytest.approx(30.0))]


def test_shared_walls_with_apertures_convert_and_keep_every_area():
    """Honeybee does not add an Aperture to a Face paired with another, so such a Face is not merged (#252)."""
    construction = _wall_construction()
    segments = []
    for name in ("SegA", "SegB"):
        segments.append(BldgSegment())
        segments[-1].display_name = segments[-1].identifier = name
    # -- Three Rooms in a row on each side of the plane x = 4: their walls on it touch, and only the
    # -- first pair has an Aperture.
    rooms_a, rooms_b = (
        [_box_room(f"{s}{i}", x, x + 4, 4 * i, 4 * i + 4, 0, 3, segment, construction) for i in range(3)]
        for s, x, segment in (("A", 0, segments[0]), ("B", 4, segments[1]))
    )
    for i, (room_a, room_b) in enumerate(zip(rooms_a, rooms_b, strict=True)):
        east = next(f for f in room_a.faces if f.identifier.endswith("_East"))
        west = next(f for f in room_b.faces if f.identifier.endswith("_West"))
        if i == 0:
            points = [Point3D(4, 1, 1), Point3D(4, 3, 1), Point3D(4, 3, 2), Point3D(4, 1, 2)]
            east.add_aperture(Aperture("A_window", Face3D(points)))
            west.add_aperture(Aperture("B_window", Face3D(points[::-1])))
        _pair_faces(east, west, construction)
    model = Model("Test", rooms=[*rooms_a, *rooms_b])

    merged = convert_hb_model_to_PhxProject(model, _group_components=False, _merge_faces=True)

    for variant in merged.variants:
        shared = [c for c in variant.building.opaque_components if c.is_inner_partition]
        assert sorted(c.get_total_gross_component_area() for c in shared) == pytest.approx([12.0, 24.0])
        assert sorted(c.get_total_aperture_area() for c in shared) == pytest.approx([0.0, 2.0])


def _merged_canopy(_x_ranges: list[tuple[float, float]], _model_tolerance: float, _merge_tolerance: float):
    """Return the shading component made from 2 m deep shades with one name."""
    room = _box_room("Room", 0, 4, 0, 4, 0, 3, BldgSegment(), _wall_construction())
    shades = []
    for i, (x0, x1) in enumerate(_x_ranges):
        points = [Point3D(x0, 0, 0), Point3D(x1, 0, 0), Point3D(x1, 2, 0), Point3D(x0, 2, 0)]
        shades.append(Shade(f"shade_{i}", Face3D(points), is_detached=True))
        shades[-1].display_name = "Canopy"
    hb_model = Model("Test", rooms=[room], orphaned_shades=shades, tolerance=_model_tolerance)
    project = convert_hb_model_to_PhxProject(hb_model, _group_components=False, _merge_faces=_merge_tolerance)
    (component,) = project.variants[0].building.shading_components
    return component


def test_explicit_merge_tolerance_applies_to_orphaned_shades():
    # -- The shades are 5 mm apart: closer than the model tolerance, farther than the merge tolerance.
    canopy = _merged_canopy([(10, 12), (12.005, 14.005)], _model_tolerance=0.01, _merge_tolerance=0.001)

    assert len(canopy.polygons) == 2


def test_shade_narrower_than_the_merge_tolerance_is_kept():
    canopy = _merged_canopy([(10, 12), (12, 12.005)], _model_tolerance=0.001, _merge_tolerance=0.01)

    assert canopy.get_total_gross_component_area() == pytest.approx(4.01)
