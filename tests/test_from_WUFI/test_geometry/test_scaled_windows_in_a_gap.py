"""A wall whose outline goes around a window has no hole in the exports when the window is scaled (#481)."""

import logging
from pathlib import Path

import pytest
from ladybug_geometry.geometry2d import Polygon2D

from PHX.from_WUFI_XML.phx_schemas import _give_each_window_one_host
from PHX.model.building import PhxBuilding
from PHX.model.components import PhxApertureElement, PhxComponentOpaque
from PHX.model.geometry import PhxPolygon
from PHX.model.project import PhxProject
from PHX.model.transforms import fill_gaps_around_scaled_windows
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_WUFI.test_geometry.test_windows_that_no_wall_lists import (
    GAP_WINDOW_IDS,
    GAPPED_WALL_ID,
    SEVERAL_WALLS_XML,
    _read_project,
    _wall_polygon,
    _window_hosts,
)
from tests.test_model.test_building.test_component_with_wall_and_roof_windows import SOURCE_XML

NOTCHED_WALL = ((0, 0), (1, 0), (1, 2), (2, 2), (2, 0), (5, 0), (5, 3), (0, 3))


def _round_trip(_project: PhxProject, _folder: Path) -> PhxBuilding:
    path = _folder / "exported.xml"
    path.write_text(generate_WUFI_XML_from_object(_project), encoding="utf-8")
    return _read_project(path).variants[0].building


def _areas(_building: PhxBuilding) -> dict[int, tuple[float, float]]:
    """The gross and net area of each wall, floor and roof, by Component ID."""
    return {
        c.id_num: (c.get_total_gross_component_area(), c.get_total_net_component_area())
        for c in _building.opaque_components
    }


def _assert_same_areas(_building: PhxBuilding, _expected: dict[int, tuple[float, float]]) -> None:
    areas = _areas(_building)
    assert areas.keys() == _expected.keys()
    for id_num, expected in _expected.items():
        assert areas[id_num] == pytest.approx(expected, rel=1e-5), id_num


def _gapped_surface(_building: PhxBuilding) -> PhxPolygon:
    [surface] = [s for c in _building.opaque_components for s in c.polygons if s.id_num == GAPPED_WALL_ID]
    return surface


def _corners(_polygon: PhxPolygon) -> list[tuple[float, float]]:
    return [(vertex.x, vertex.z) for vertex in _polygon.vertices]


def _project_with_one_wall(_wall: PhxPolygon, *_windows: PhxPolygon) -> tuple[PhxProject, PhxComponentOpaque]:
    """A project with one wall, and windows that the wall does not list."""
    project = _read_project(SOURCE_XML)
    building = project.variants[0].building
    aperture = building.aperture_components[0]
    aperture.elements = []
    for polygon in _windows:
        element = PhxApertureElement(aperture)
        element.polygon = polygon
        aperture.add_element(element)
    wall = aperture.host
    wall.polygons, wall.apertures = [_wall], []
    building._components = [wall]
    _give_each_window_one_host(aperture, [wall])
    return project, wall


@pytest.mark.parametrize("factor", [0.5, 1.1])
def test_a_scaled_model_keeps_its_areas_in_a_wufi_round_trip(tmp_path, factor):
    """Six windows fill one gap of a wall, and one of them is in a component of its own."""
    project = _read_project(SEVERAL_WALLS_XML)
    building = project.variants[0].building
    building.scale_all_wall_aperture_components(factor)
    areas, hosts = _areas(building), _window_hosts(building)

    exported = _round_trip(project, tmp_path)

    _assert_same_areas(exported, areas)
    assert _window_hosts(exported) == hosts
    surface = _gapped_surface(exported)
    assert set(surface.child_polygon_ids) >= GAP_WINDOW_IDS
    assert surface.gap_openings == {}


def _metr_wall(_project: PhxProject) -> tuple[dict, dict]:
    """The polygon and the Component of the wall with the gap, in the METr JSON of the first Variant."""
    variant = generate_metr_json_dict(_project)["lVariant"][0]
    [polygon] = [p for p in variant["geom"]["lPoly"] if p["id"] == GAPPED_WALL_ID]
    [component] = [c for c in variant["building"]["lComponent"] if GAPPED_WALL_ID in c["idPolyC"]]
    return polygon, component


def test_metr_gets_the_full_outline_and_the_same_wall_area():
    project = _read_project(SEVERAL_WALLS_XML)
    building = project.variants[0].building
    building.scale_all_wall_aperture_components(0.5)
    gross_area = _gapped_surface(building).component_area
    [wall] = [c for c in building.opaque_components if GAPPED_WALL_ID in c.polygon_ids]
    net_area = wall.get_total_net_component_area()

    polygon, component = _metr_wall(project)

    assert polygon["areaP"] == pytest.approx(gross_area, rel=1e-5)
    assert set(polygon["idPolyI"]) >= GAP_WINDOW_IDS
    assert component["areaC"] == pytest.approx(net_area, rel=1e-5)


@pytest.mark.parametrize("factor", [None, 1.0])
def test_a_wall_with_no_scaled_window_is_exported_as_it_was(factor):
    project = _read_project(SEVERAL_WALLS_XML)
    building = project.variants[0].building
    surface = _gapped_surface(building)
    if factor:
        building.scale_all_wall_aperture_components(factor)
    vertices, child_ids = list(surface.vertices), list(surface.child_polygon_ids)

    generate_WUFI_XML_from_object(project)
    polygon, _ = _metr_wall(project)

    assert polygon["idVert"] == [vertex.id_num for vertex in vertices]
    assert polygon["idPolyI"] == child_ids
    assert surface.vertices == vertices
    assert surface.child_polygon_ids == child_ids
    assert surface.gap_openings.keys() == GAP_WINDOW_IDS

    # -- A later export of the scaled model leaves the earlier METr dictionary as it was
    building.scale_all_wall_aperture_components(0.5)
    generate_WUFI_XML_from_object(project)
    assert polygon["idPolyI"] == child_ids


def test_a_scaled_window_at_the_end_of_a_wall_stays_in_the_wall(tmp_path):
    """When it is smaller it touches nothing, so the import could not find its wall."""
    window = _wall_polygon((4, 0), (5, 0), (5, 2), (4, 2))
    project, wall = _project_with_one_wall(_wall_polygon((0, 0), (4, 0), (4, 3), (0, 3)), window)
    window.scale(0.5)

    exported = _round_trip(project, tmp_path)

    assert _window_hosts(exported) == {window.id_num: wall.id_num}
    assert _areas(exported)[wall.id_num] == pytest.approx((14.0, 13.5))


def test_all_windows_in_a_gap_become_children_if_one_is_scaled():
    scaled, other = _wall_polygon((1, 0), (1.5, 0), (1.5, 2), (1, 2)), _wall_polygon((1.5, 0), (2, 0), (2, 2), (1.5, 2))
    project, wall = _project_with_one_wall(_wall_polygon(*NOTCHED_WALL), scaled, other)
    scaled.scale(0.5)

    for _ in range(2):  # -- The second export changes nothing
        fill_gaps_around_scaled_windows(project)

        assert _corners(wall.polygons[0]) == [(0, 0), (5, 0), (5, 3), (0, 3)]
        assert sorted(wall.polygons[0].child_polygon_ids) == sorted([scaled.id_num, other.id_num])
        assert wall.get_total_gross_component_area() == pytest.approx(15.0)
        assert wall.get_total_net_component_area() == pytest.approx(15.0 - 0.25 - 1.0)


def test_a_window_that_does_not_touch_the_wall_leaves_it_unchanged_with_a_message(caplog):
    """The rest of the gap is not known to be wall."""
    window = _wall_polygon((1.25, 0.5), (1.75, 0.5), (1.75, 1.5), (1.25, 1.5))
    project, wall = _project_with_one_wall(_wall_polygon(*NOTCHED_WALL), window)
    window.scale(0.5)

    with caplog.at_level(logging.WARNING, "PHX.model.transforms"):
        fill_gaps_around_scaled_windows(project)

    assert _corners(wall.polygons[0]) == list(NOTCHED_WALL)
    assert wall.polygons[0].child_polygon_ids == []
    (message,) = caplog.messages
    assert str(window.id_num) in message
    assert "hole" in message


@pytest.mark.parametrize("clockwise", [False, True])
def test_a_filled_outline_keeps_its_direction_first_corner_and_vertices(clockwise):
    corners = [(2, 0), (5, 0), (5, 3), (0, 3), (0, 0), (1, 0), (1, 2), (2, 2)]
    corners = corners[1:] + corners[:1]
    wall = _wall_polygon(*(reversed(corners) if clockwise else corners))
    window = _wall_polygon((1, 0), (2, 0), (2, 2), (1, 2))
    before = list(wall.vertices)
    wall.add_gap_opening(window)

    assert wall.fill_gaps() == [window.id_num]

    kept = [vertex for vertex in before if (vertex.x, vertex.z) in {(0, 0), (5, 0), (5, 3), (0, 3)}]
    assert all(vertex is other for vertex, other in zip(wall.vertices, kept, strict=True))
    assert Polygon2D(wall._corners_in_plane_of_self(wall)).is_clockwise == clockwise
    assert wall.area == pytest.approx(15.0)


def test_a_window_that_only_touches_other_windows_is_joined_too():
    """Nine windows in a 3 x 3 grid. The outline reaches them all through one cut from the edge of the wall."""
    outline = [(0, 0), (5, 0), (5, 5), (0, 5), (0, 1), (1, 1), (1, 4), (4, 4), (4, 1), (1, 1), (0, 1)]
    wall = _wall_polygon(*outline)
    windows = [_wall_polygon((x, z), (x + 1, z), (x + 1, z + 1), (x, z + 1)) for x in range(1, 4) for z in range(1, 4)]
    for window in windows:
        wall.add_gap_opening(window)

    assert sorted(wall.fill_gaps()) == sorted(window.id_num for window in windows)
    assert _corners(wall) == [(0, 0), (5, 0), (5, 5), (0, 5)]


@pytest.mark.parametrize("offset", [0.0005, 0.008])
def test_an_end_window_out_of_the_plane_of_the_wall_does_not_bend_it(tmp_path, offset):
    """The import takes the plane of a polygon from its first edge, here 20 mm long, so a bent outline loses area."""
    window = _wall_polygon((3, 0.02), (4, 0.02), (4, 2.02), (3, 2.02))
    for vertex in window.vertices:
        vertex.y = offset
    project, wall = _project_with_one_wall(_wall_polygon((4, 0), (8, 0), (8, 3), (4, 3)), window)
    window.scale(0.5)

    exported = _round_trip(project, tmp_path)

    assert _areas(exported)[wall.id_num] == pytest.approx((14.0, 13.5))
    assert {vertex.y for vertex in exported.opaque_components[0].polygons[0].vertices} == {0.0}


def test_the_areas_of_gap_openings_are_read_only():
    wall, window = _wall_polygon(*NOTCHED_WALL), _wall_polygon((1, 0), (2, 0), (2, 2), (1, 2))
    with pytest.raises(TypeError):
        wall.gap_opening_areas[window.id_num] = 2.0

    wall.add_gap_opening(window)

    assert wall.gap_opening_areas == {window.id_num: 2.0}
    assert wall.component_area == pytest.approx(15.0)


def test_a_window_a_little_smaller_than_its_gap_is_joined():
    """The strip around the window becomes wall."""
    wall, window = _wall_polygon(*NOTCHED_WALL), _wall_polygon((1.008, 0), (1.992, 0), (1.992, 1.992), (1.008, 1.992))
    wall.add_gap_opening(window)

    assert wall.component_area == pytest.approx(13.0 + 0.984 * 1.992)

    assert wall.fill_gaps() == [window.id_num]
    assert _corners(wall) == [(0, 0), (5, 0), (5, 3), (0, 3)]
    assert wall.component_area == pytest.approx(15.0)


def test_a_wall_with_a_second_hole_is_not_joined():
    """The outline also goes around a hole with no window. Joined, the wall would be two polygons."""
    outline = [(0, 0), (3, 0), (3, 2), (4, 2), (4, 0), (5, 0), (5, 3), (0, 3)]
    outline += [(0, 1), (1, 1), (1, 2), (2, 2), (2, 1), (1, 1), (0, 1)]
    wall, window = _wall_polygon(*outline), _wall_polygon((3, 0), (4, 0), (4, 2), (3, 2))
    wall.add_gap_opening(window)

    assert wall.fill_gaps() == []
    assert _corners(wall) == outline
    assert wall.gap_openings.keys() == {window.id_num}
