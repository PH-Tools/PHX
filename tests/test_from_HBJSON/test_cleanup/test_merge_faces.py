# -*- Python Version: 3.10 -*-

"""Tests that merging coplanar Faces keeps the envelope area when they cannot become one Face (PHX#255)."""

import itertools
import math
import random
import time

import pytest
from honeybee.aperture import Aperture
from honeybee.door import Door
from honeybee.face import Face
from honeybee.model import Model
from honeybee.shade import Shade
from honeybee_energy_ph.boundarycondition import PhAdditionalZone
from honeybee_ph.bldg_segment import BldgSegment
from ladybug_geometry.geometry2d.pointvector import Point2D
from ladybug_geometry.geometry2d.polygon import Polygon2D
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from PHX.from_HBJSON.cleanup_merge_faces import _is_inside, _point_inside, merge_hb_faces, merge_hb_shades
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.enums.building import ZoneType
from tests.test_from_HBJSON.test_shared_segment_exposure import _box_room, _pair_faces, _wall_construction


def _rectangle(_x0: float, _x1: float, _z0: float, _z1: float, _y: float = 0) -> Face3D:
    return Face3D([Point3D(_x0, _y, _z0), Point3D(_x1, _y, _z0), Point3D(_x1, _y, _z1), Point3D(_x0, _y, _z1)])


def _wall(_name: str, _x0: float, _x1: float, _z0: float, _z1: float, _y: float = 0) -> Face:
    return Face(_name, _rectangle(_x0, _x1, _z0, _z1, _y))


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

    assert [(f.identifier, f.geometry.has_holes, f.area) for f in merged] == [
        ("ring_0", True, pytest.approx(32.0)),
        ("outside", False, pytest.approx(4.0)),
    ]


def _as_shades(_faces: list[Face]) -> list[Shade]:
    return [Shade(f.identifier, f.geometry) for f in _faces]


@pytest.mark.parametrize("merge, convert", [(merge_hb_faces, list), (merge_hb_shades, _as_shades)])
def test_face_in_the_hole_of_a_ring_is_kept_apart_from_it(merge, convert):
    merged = merge(convert([_wall("island", 2.5, 3.5, 2.5, 3.5), *_ring()]), 0.001, 1.0)

    assert [(f.identifier, f.geometry.has_holes, f.area) for f in merged] == [
        ("island", False, pytest.approx(1.0)),
        ("ring_0", True, pytest.approx(32.0)),
    ]


@pytest.mark.parametrize("merge, convert", [(merge_hb_faces, list), (merge_hb_shades, _as_shades)])
def test_ring_open_at_a_corner_is_returned_unmerged(merge, convert):
    # -- Its hole touches the outline at one corner, so the outlines are not one face, but the faces are one part
    faces = convert(_ring()[1:])

    merged = merge(faces, 0.001, 1.0)

    assert merged == faces


def test_face_is_found_in_its_outline_if_ladybug_reports_it_as_outside():
    # -- Ladybug follows a ray in the direction (1, 0.00001). It goes exactly through the tip of the outline
    tip = [(-2, 0, -2), (2, 0, -2), (9.9, 0, 0.0001), (2, 0, 2), (-2, 0, 2)]
    outline = Polygon2D([Point2D(x, z) for x, _, z in tip])
    point = Point2D(-0.1, 0)

    assert not outline.is_point_inside_bound_rect(point)
    assert _is_inside(point, outline)


@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_merge_tolerance_of_zero_does_not_stall(merge, type_: type):
    faces = [type_("a", _rectangle(0, 2, 0, 1)), type_("corner", _rectangle(2, 4, 1, 2))]

    assert merge(faces, 0.0, 1.0) == faces


@pytest.mark.parametrize("corner_first", [True, False])
@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_overlapping_faces_merge_if_another_one_touches_a_corner(merge, type_: type, corner_first: bool):
    """(#446)"""
    faces = [type_("a", _rectangle(0, 2, 0, 2)), type_("b", _rectangle(1, 3, 0, 2))]
    faces.insert(0 if corner_first else 2, type_("corner", _rectangle(3, 4, 2, 3)))

    merged = merge(faces, 0.001, 1.0)

    assert sorted((f.identifier, f.area) for f in merged) == [
        ("a", pytest.approx(6.0)),
        ("corner", pytest.approx(1.0)),
    ]


@pytest.mark.parametrize("sub_face_type", [Aperture, Door])
def test_sub_face_which_does_not_fit_leaves_only_its_own_part_unmerged(sub_face_type: type):
    # -- The sub-face lies past the free edge of its wall
    faces = [_wall("a", 0, 2, 0, 2), _wall("b", 2, 4, 0, 2), _wall("c", 4, 6, 2, 4), _wall("d", 6, 8, 2, 4)]
    faces[3].add_sub_face(sub_face_type("sub_face", _rectangle(7, 9, 2.5, 3.5)))

    merged = merge_hb_faces(faces, 0.001, 1.0)

    assert [(f.identifier, f.area, _sub_face_names([f])) for f in merged] == [
        ("a", pytest.approx(8.0), []),
        ("c", pytest.approx(4.0), []),
        ("d", pytest.approx(4.0), ["sub_face"]),
    ]


def _polygon(*_points: tuple[float, float]) -> Face3D:
    return Face3D([Point3D(x, 0, z) for x, z in _points])


@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
@pytest.mark.parametrize(
    "geometry, other, tolerance, area",
    [
        # -- The upper edge of the second face is moved by half of the tolerance
        (_rectangle(0, 12, 1, 2), _rectangle(0, 10, 0, 2.0005), 0.001, 23.0),
        # -- The second face has a tall projection, which is hardly wider than the tolerance
        (
            _rectangle(0, 2.007, 0, 5),
            _polygon((0, 0), (4, 0), (4, 2), (2.015, 2), (2.015, 5), (2, 5), (2, 2), (0, 2)),
            0.01,
            15.021,
        ),
        # -- Ladybug's point near a corner is outside of the first face
        (
            _polygon((0, 0), (4, 0), (8, 2.999072918861477), (4, 4), (3, 3), (0, 3)),
            _rectangle(1, 3, -1, 1),
            0.001,
            23.498,
        ),
    ],
    ids=["snapped_edge", "narrow_projection", "point_near_corner"],
)
def test_overlap_is_counted_once_beside_a_corner_face(
    geometry: Face3D, other: Face3D, tolerance: float, area: float, merge, type_: type
):
    faces = [type_("a", geometry), type_("b", other), type_("corner", _rectangle(-1, 0, -1, 0))]

    merged = merge(faces, tolerance, 1.0)

    assert [f.identifier for f in merged] == ["a", "corner"]
    assert sum(f.area for f in merged) == pytest.approx(area, abs=0.01)


@pytest.mark.parametrize("seed", range(5))
def test_point_inside_is_inside_any_outline(seed: int):
    rand = random.Random(seed)
    angles = sorted(rand.uniform(0, 2 * math.pi) for _ in range(12))
    vertices = [Point2D(r * math.cos(a), r * math.sin(a)) for a in angles for r in [rand.uniform(1, 10)]]

    assert Polygon2D(vertices).is_point_inside_check(_point_inside(vertices))


def test_long_walls_which_touch_at_a_corner_are_split_quickly():
    """Ladybug's search for the innermost point of a face takes 15 s for a wall of 1000 m."""
    faces = [_wall("a", 0, 1000, 0, 3), _wall("b", 1000, 2000, 0, 3), _wall("corner", 2000, 3000, 3, 6)]

    start = time.perf_counter()
    merged = merge_hb_faces(faces, 0.001, 1.0)

    assert time.perf_counter() - start < 5
    assert [f.area for f in merged] == [pytest.approx(6000.0), pytest.approx(3000.0)]


def test_sub_faces_stay_with_the_part_they_lie_in():
    faces = [_wall("a", 0, 2, 0, 2), _wall("corner", 4, 7, 2, 5), _wall("b", 2, 4, 0, 2)]
    faces[1].add_aperture(Aperture("corner_window", _rectangle(5, 6, 3, 4)))
    faces[2].add_door(Door("door", _rectangle(3, 3.5, 0, 1)))

    merged = merge_hb_faces(faces, 0.001, 1.0)

    assert [(f.identifier, _sub_face_names([f])) for f in merged] == [("a", ["door"]), ("corner", ["corner_window"])]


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


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
@pytest.mark.parametrize(
    "narrow, area",
    [(_rectangle(4, 4.005, 0, 3), 12.015), (_rectangle(0.5, 1.5, 3, 3.005), 12.005)],
    ids=["along_a_whole_edge", "along_a_part_of_an_edge"],
)
@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_narrow_face_beside_two_wide_ones_is_kept(
    merge, type_: type, narrow: Face3D, area: float, order: tuple[int, ...]
):
    """The union returns an outline without the narrow face (#454)."""
    faces = [
        type_("wide_1", _rectangle(0, 2, 0, 3)),
        type_("wide_2", _rectangle(2, 4, 0, 3)),
        type_("narrow", narrow),
    ]

    merged = merge([faces[i] for i in order], 0.01, 1.0)

    assert sum(f.area for f in merged) == pytest.approx(area)
    assert len({f.identifier for f in merged}) == len(merged)


@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_narrow_face_at_the_edge_of_a_hole_is_kept(merge, type_: type):
    faces = [type_(f.identifier, f.geometry) for f in _ring()]
    faces.append(type_("narrow", _rectangle(2, 2.005, 2, 4)))

    merged = merge(faces, 0.01, 1.0)

    assert faces[-1] in merged
    assert sum(f.area for f in merged) == pytest.approx(32.01)


@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_narrow_face_which_the_merged_outline_covers_is_counted_once(merge, type_: type):
    faces = [
        type_("wide_1", _rectangle(0, 2, 0, 3)),
        type_("narrow", _rectangle(2, 2.005, 0, 3)),
        type_("wide_2", _rectangle(2.005, 4, 0, 3)),
    ]

    (merged,) = merge(faces, 0.01, 1.0)

    assert merged.area == pytest.approx(12.0)


@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_adjacent_narrow_faces_are_counted_once(merge, type_: type):
    x_ranges = [(0.023, 0.028), (2.033, 4.033), (0, 0.023), (0.028, 0.033), (0.033, 2.033)]
    faces = [type_(f"face_{i}", _rectangle(x0, x1, 0, 3)) for i, (x0, x1) in enumerate(x_ranges)]

    merged = merge(faces, 0.01, 1.0)

    assert sum(f.area for f in merged) == pytest.approx(12.099)


@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_slanted_strip_wider_than_the_tolerance_is_kept(merge, type_: type):
    """The union compares x and y one by one, here in a plane turned by 45 degrees."""
    first = _rectangle(0, 2, 0, 3)
    first = Face3D(first.boundary, Plane(first.plane.n, first.plane.o, Vector3D(-1, 0, 1)))
    others = [_rectangle(2, 4, 0, 3), _rectangle(4, 4.012, 0, 3)]
    faces = [type_(f"face_{i}", geometry) for i, geometry in enumerate([first, *others])]

    merged = merge(faces, 0.01, 1.0)

    # -- Ladybug rounds the corners of the merged face
    assert sum(f.area for f in merged) == pytest.approx(12.036, abs=0.001)


@pytest.mark.parametrize("sub_face_type", [Aperture, Door])
@pytest.mark.parametrize(
    "narrow, others, area, sub_faces",
    [
        # -- An opening which does not fit the merged face leaves the group unmerged
        ((4, 4.005, 0, 3), [(2, 4, 0, 3)], 12.015, [["window"], [], ["slot"]]),
        ((2, 2.005, 0, 3), [(2.005, 4, 0, 3)], 12.0, [["slot", "window"]]),
        ((2, 2.005, 0, 3), [(2.005, 4, 0, 3), (3, 5, 0, 3)], 15.0, [["slot", "window"]]),
        # -- The merged face has the opening, so the part of the narrow face above it is left out
        ((2, 2.005, 0, 3), [(2.005, 4, 0, 1)], 8.0, [["slot", "window"]]),
    ],
    ids=["dropped", "covered", "covered_beside_an_overlap", "covered_in_part"],
)
def test_sub_face_of_a_narrow_face_is_kept_once(
    sub_face_type: type, narrow: tuple, others: list[tuple], area: float, sub_faces: list[list[str]]
):
    faces = [_wall("wide_1", 0, 2, 0, 3), *(_wall(f"other_{i}", *other) for i, other in enumerate(others))]
    faces.append(_wall("narrow", *narrow))
    faces[0].add_aperture(Aperture("window", _rectangle(0.5, 1.5, 1, 2)))
    faces[-1].add_sub_face(sub_face_type("slot", _rectangle(narrow[0] + 0.001, narrow[0] + 0.004, 0.1, 0.9)))

    merged = merge_hb_faces(faces, 0.01, 1.0)

    assert [_sub_face_names([f]) for f in merged] == sub_faces
    assert merged[0].identifier == "wide_1"
    assert sum(f.area for f in merged) == pytest.approx(area)


@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_narrow_faces_replace_a_merged_one_which_covers_none_of_them(merge, type_: type):
    faces = [
        type_("a", _polygon((0, 0), (0.003, 0), (0.008, 3), (0, 3))),
        type_("b", _rectangle(-0.008, 0, 0, 3)),
    ]

    assert merge(faces, 0.01, 1.0) == faces


@pytest.mark.parametrize("merge, type_", [(merge_hb_faces, Face), (merge_hb_shades, Shade)])
def test_strip_wider_than_the_tolerance_still_merges(merge, type_: type):
    faces = [
        type_(f"face_{i}", _rectangle(x0, x1, 0, 3)) for i, (x0, x1) in enumerate([(0, 2), (2, 2.015), (2.015, 4)])
    ]

    (merged,) = merge(faces, 0.01, 1.0)

    assert merged.area == pytest.approx(12.0)


def _sub_face_names(_faces: list[Face]) -> list[str]:
    return sorted(sub_face.identifier for f in _faces for sub_face in f.sub_faces)


@pytest.mark.parametrize("sub_face_type", [Aperture, Door])
@pytest.mark.parametrize("offset_first, face_count", [(True, 1), (False, 2)])
def test_sub_face_on_offset_planes_is_never_dropped(
    sub_face_type: type, offset_first: bool, face_count: int, caplog: pytest.LogCaptureFixture
):
    """Each plane is inside the tolerance of the next, but the sub-face is not inside that of the far wall (#348)."""
    faces = [_wall("offset", 4, 8, 0, 3, _y=0.0006), _wall("plain", 0, 4, 0, 3)]
    faces[0].add_sub_face(sub_face_type("sub_face", _rectangle(5, 6, 1, 2, _y=0.0013)))
    if not offset_first:
        faces.reverse()

    merged = merge_hb_faces(faces, 0.001, 1.0)

    assert len(merged) == face_count
    assert _sub_face_names(merged) == ["sub_face"]
    assert sum(f.area for f in merged) == pytest.approx(24.0)
    # -- Keeping the source Faces is never silent.
    assert ("sub_face" in caplog.text) is (face_count == 2)


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize(
    "extents",
    [(5, 6, 0, 2), (5, 6, 1, 3), (7, 8, 1, 2), (4, 5, 1, 2), (4, 8, 0, 3)],
    ids=["floor", "head", "free_side", "joint", "whole_wall"],
)
def test_sub_face_on_the_edge_of_its_wall_is_put_back(extents: tuple[float, float, float, float], reverse: bool):
    faces = [_wall("west", 0, 4, 0, 3), _wall("east", 4, 8, 0, 3)]
    faces[1].add_door(Door("door", _rectangle(*extents)))
    if reverse:
        faces.reverse()

    (merged,) = merge_hb_faces(faces, 0.001, 1.0)

    assert _sub_face_names([merged]) == ["door"]


def test_sub_faces_are_put_back_beside_a_hole():
    ring = _ring()
    # -- One Aperture shares an edge with the hole, the other is clear of it.
    ring[3].add_aperture(Aperture("beside_hole", _rectangle(1, 2, 2.5, 3.5)))
    ring[0].add_aperture(Aperture("clear", _rectangle(0.5, 1.5, 0.5, 1.5)))

    (merged,) = merge_hb_faces(ring, 0.001, 1.0)

    assert merged.geometry.has_holes
    assert _sub_face_names([merged]) == ["beside_hole", "clear"]


@pytest.mark.parametrize("tilt_degrees, face_count", [(0.5, 1), (2.0, 2)])
def test_angle_tolerance_is_read_in_degrees(tilt_degrees: float, face_count: int):
    faces = [_wall("west", 0, 4, 0, 3), _wall("east", 4, 8, 0, 3)]
    # -- 0.25 m wide, so at 2 degrees every vertex is still inside the distance tolerance.
    geometry = _rectangle(5, 5.25, 1, 2)
    tilted = geometry.rotate_xy(math.radians(tilt_degrees), geometry[0])
    faces[1].add_aperture(Aperture("window", tilted))

    merged = merge_hb_faces(faces, 0.01, 1.0)

    assert len(merged) == face_count
    assert _sub_face_names(merged) == ["window"]


@pytest.mark.parametrize("extents", [(1, 3, 2.5, 3.5), (-1, 1, 2.5, 3.5)], ids=["over_hole", "past_the_boundary"])
def test_sub_face_outside_the_merged_face_keeps_the_source_faces(extents: tuple[float, float, float, float]):
    ring = _ring()
    ring[3].add_aperture(Aperture("window", _rectangle(*extents)))

    merged = merge_hb_faces(ring, 0.001, 1.0)

    assert merged == ring
    assert _sub_face_names(merged) == ["window"]


@pytest.mark.parametrize("offset", [0, 0.0006])
@pytest.mark.parametrize("reverse", [True, False])
def test_merge_does_not_change_wall_or_aperture_area(offset: float, reverse: bool):
    def _areas(_merge_faces: bool) -> tuple[float, float, float]:
        segment, construction = BldgSegment(), _wall_construction()
        rooms = [
            _box_room("West", 0, 4, 0, 4, 0, 3, segment, construction),
            _box_room("East", 4, 8, offset, 4 + offset, 0, 3, segment, construction),
        ]
        south = next(f for f in rooms[1].faces if f.identifier.endswith("_South"))
        south.add_aperture(Aperture("window", _rectangle(5, 6, 0, 2, _y=offset + 0.0007)))
        if reverse:
            rooms.reverse()
        hb_model = Model("Test", rooms=rooms, tolerance=0.001)
        building = (
            convert_hb_model_to_PhxProject(hb_model, _group_components=False, _merge_faces=_merge_faces)
            .variants[0]
            .building
        )
        return (
            building.get_total_gross_envelope_area(),
            building.get_total_net_wall_area(),
            sum(c.get_total_aperture_area() for c in building.opaque_components),
        )

    merged, plain = _areas(True), _areas(False)

    assert merged == pytest.approx(plain)
    assert merged[2] == pytest.approx(2.0)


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


@pytest.mark.parametrize("reverse", [False, True])
def test_faces_with_different_constructions_of_one_name_do_not_merge(reverse: bool):
    """The first construction would otherwise replace the other one, and change the U-value (#594)."""
    segment, thin, thick = BldgSegment(), _wall_construction("thin"), _wall_construction("thick")
    thick.unlock()
    thick.materials = [*thick.materials, *thick.materials]
    thin.display_name = thick.display_name = "Wall"
    rooms = [_box_room("West", 0, 4, 0, 4, 0, 3, segment, thin), _box_room("East", 4, 10, 0, 4, 0, 3, segment, thick)]
    model = Model("Test", rooms=rooms[::-1] if reverse else rooms)

    project = convert_hb_model_to_PhxProject(model, _group_components=False, _merge_faces=True)

    roofs = [c for c in project.variants[0].building.opaque_components if c.is_roof]
    areas = sorted((c.assembly.r_value, c.get_total_gross_component_area()) for c in roofs)
    assert areas == [pytest.approx((5.0, 16.0)), pytest.approx((10.0, 24.0))]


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
        walls = sorted((c.get_total_gross_component_area(), c.get_total_aperture_area()) for c in shared)
        assert walls == [pytest.approx((12.0, 2.0)), pytest.approx((24.0, 0.0))]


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
