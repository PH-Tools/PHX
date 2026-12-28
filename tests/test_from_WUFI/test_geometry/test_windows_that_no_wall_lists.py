"""A WUFI XML file can leave a window out of the child polygons of every wall and roof (#463)."""

import logging
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.phx_schemas import _give_each_window_one_host
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model.building import PhxBuilding
from PHX.model.components import PhxComponentOpaque
from PHX.model.enums.building import ComponentExposureExterior
from PHX.model.geometry import OpeningFit, PhxPlane, PhxPolygon, PhxVector, PhxVertix
from PHX.model.project import PhxProject
from PHX.PHPP.phpp_app import _find_host_surface
from tests.test_model.test_building.test_component_with_wall_and_roof_windows import (
    SEVERAL_WALLS_XML,
    SOURCE_XML,
    _write_shared,
)

IMPORT_LOGGER = "PHX.from_WUFI_XML.phx_schemas"

# -- In this file, the outline of one wall goes around six windows. The last one is in a component of its own.
GAPPED_WALL_ID = 10000808
GAP_WINDOW_IDS = {10000807, 10000809, 10000810, 10000811, 10000819, 10000812}


def _read_project(_path: Path) -> PhxProject:
    return convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(_path)))


def _window_hosts(_building: PhxBuilding) -> dict[int, int]:
    """The ID of the Component that each window is in, by the polygon ID of the window."""
    hosted = [(e.polygon.id_num, c.id_num) for c in _building.opaque_components for e in c.hosted_aperture_elements]
    assert len(hosted) == len(dict(hosted))
    return dict(hosted)


def _host_messages(_caplog: pytest.LogCaptureFixture) -> list[str]:
    return [message for message in _caplog.messages if "window polygon" in message]


def _write_separate(_path: Path, _unlisted_id: int, _raise_by: float = 0.0) -> Path:
    """Write the model with a window left out of its host's list, and moved up. Each component stays as it is."""
    tree = ET.parse(SOURCE_XML)
    for children in tree.iter("IdentNrPolygonsInside"):
        for child in [c for c in children if c.text == str(_unlisted_id)]:
            children.remove(child)
            children.set("count", str(len(children)))
    [window] = [p for p in tree.iter("Polygon") if p.findtext("IdentNr") == str(_unlisted_id)]
    corner_ids = {corner.text for corner in window.find("IdentNrPoints")}
    for vertex in tree.iter("Vertix"):
        if vertex.findtext("IdentNr") in corner_ids:
            vertex.find("Z").text = str(float(vertex.findtext("Z")) + _raise_by)
    tree.write(_path, encoding="utf-8")
    return _path


@pytest.fixture
def listed() -> PhxBuilding:
    return _read_project(SOURCE_XML).variants[0].building


@pytest.fixture
def skylight_id(listed) -> int:
    [roof] = listed.roof_components
    [skylight] = roof.hosted_aperture_elements
    return skylight.polygon.id_num


@pytest.mark.parametrize("write_file", [_write_separate, _write_shared])
def test_an_unlisted_skylight_is_in_the_roof(listed, skylight_id, tmp_path, caplog, write_file):
    """In a component of its own, no message said that it was lost. With wall windows, it counted as one."""
    path = write_file(tmp_path / "unlisted.xml", str(skylight_id))
    with caplog.at_level(logging.WARNING, IMPORT_LOGGER):
        unlisted = _read_project(path).variants[0].building

    assert _window_hosts(unlisted) == _window_hosts(listed)
    assert unlisted.get_total_roof_aperture_area() == pytest.approx(listed.get_total_roof_aperture_area())
    assert unlisted.get_total_net_roof_area() == pytest.approx(listed.get_total_net_roof_area())
    assert unlisted.get_total_net_wall_area() == pytest.approx(listed.get_total_net_wall_area())
    assert _host_messages(caplog) == []


def test_a_window_in_no_surface_is_left_out_with_a_message(skylight_id, tmp_path, caplog):
    with caplog.at_level(logging.WARNING, IMPORT_LOGGER):
        project = _read_project(_write_separate(tmp_path / "raised.xml", skylight_id, _raise_by=1.0))

    assert skylight_id not in _window_hosts(project.variants[0].building)
    (message,) = _host_messages(caplog)
    assert str(skylight_id) in message
    assert "left out" in message


@pytest.mark.parametrize("lists_wall_windows", [True, False])
def test_a_window_in_no_surface_stays_with_the_windows_of_its_component(
    listed, skylight_id, tmp_path, caplog, lists_wall_windows
):
    path = _write_shared(tmp_path / "shared.xml", str(skylight_id))
    tree = ET.parse(path)
    [window] = [p for p in tree.iter("Polygon") if p.findtext("IdentNr") == str(skylight_id)]
    corner_ids = {corner.text for corner in window.find("IdentNrPoints")}
    for vertex in tree.iter("Vertix"):
        if vertex.findtext("IdentNr") in corner_ids:
            vertex.find("Z").text = str(float(vertex.findtext("Z")) + 1.0)
    # -- First in its component, so that the import looks at it before a window that has a host
    [window_ids] = [ids for ids in tree.iter("IdentNrPolygons") if str(skylight_id) in [i.text for i in ids]]
    [skylight] = [i for i in window_ids if i.text == str(skylight_id)]
    window_ids.remove(skylight)
    window_ids.insert(0, skylight)
    if not lists_wall_windows:
        for children in tree.iter("IdentNrPolygonsInside"):
            children.clear()
            children.set("count", "0")
    tree.write(path, encoding="utf-8")

    with caplog.at_level(logging.WARNING, IMPORT_LOGGER):
        hosts = _window_hosts(_read_project(path).variants[0].building)

    [wall] = listed.above_grade_wall_components
    assert hosts[skylight_id] == wall.id_num
    (message,) = _host_messages(caplog)
    assert str(skylight_id) in message
    assert f"counted in '{wall.display_name}'" in message


def test_windows_in_a_gap_of_a_wall_are_in_that_wall_and_take_nothing_off_it(caplog):
    with caplog.at_level(logging.WARNING, IMPORT_LOGGER):
        building = _read_project(SEVERAL_WALLS_XML).variants[0].building

    [first_components, *_] = ET.parse(SEVERAL_WALLS_XML).iter("Components")
    window_components = [c for c in first_components if c.findtext("Type") == "2"]
    assert len(building.aperture_elements) == sum(len(c.find("IdentNrPolygons")) for c in window_components)
    [(wall, surface)] = [(c, p) for c in building.opaque_components for p in c.polygons if p.id_num == GAPPED_WALL_ID]
    hosts = _window_hosts(building)
    assert {hosts[window_id] for window_id in GAP_WINDOW_IDS} == {wall.id_num}
    assert _host_messages(caplog) == []

    windows = {e.polygon.id_num: e.polygon for e in wall.hosted_aperture_elements}
    gap_area = sum(windows[window_id].area for window_id in GAP_WINDOW_IDS)
    assert surface.component_area == pytest.approx(surface.area + gap_area)
    listed_area = sum(polygon.area for window_id, polygon in windows.items() if window_id not in GAP_WINDOW_IDS)
    assert wall.get_total_net_component_area() == pytest.approx(sum(p.area for p in wall.polygons) - listed_area)

    # -- The PHPP export writes these windows with the surface whose area includes them, also if they are smaller
    for scale_factor in (1.0, 0.5):
        building.scale_all_wall_aperture_components(scale_factor)
        assert all(_find_host_surface(wall, windows[window_id]) is surface for window_id in GAP_WINDOW_IDS)
        assert surface.component_area == pytest.approx(surface.area + gap_area)


def _wall_polygon(*_corners: tuple[float, float]) -> PhxPolygon:
    """A polygon in the XZ plane that faces south."""
    vertices = [PhxVertix(x, 0.0, z) for x, z in _corners]
    normal = PhxVector(0.0, -1.0, 0.0)
    plane = PhxPlane(normal, vertices[0], PhxVector(1.0, 0.0, 0.0), PhxVector(0.0, 0.0, 1.0))
    polygon = PhxPolygon("", None, None, normal, plane)
    for vertex in vertices:
        polygon.add_vertix(vertex)
    return polygon


@pytest.mark.parametrize(
    ("window", "expected"),
    [
        ([(5, 1), (6, 1), (6, 2), (5, 2)], (OpeningFit.INSIDE, 0.0)),
        ([(1, 0), (2, 0), (2, 2), (1, 2)], (OpeningFit.IN_GAP, -5.0)),
        ([(6, 0), (7, 0), (7, 2), (6, 2)], (OpeningFit.BESIDE, -2.0)),
        ([(1.25, 0.5), (1.75, 0.5), (1.75, 1.5), (1.25, 1.5)], (OpeningFit.SURROUNDED, pytest.approx(0.5))),
        ([(6, 3), (7, 3), (7, 4), (6, 4)], (OpeningFit.APART, pytest.approx(0.5 * 2**0.5))),
    ],
    ids=["inside", "door in a gap", "beside", "small in a gap", "touches a corner only"],
)
def test_the_fit_of_a_window_in_a_wall_with_a_door_gap(window, expected):
    wall = _wall_polygon((0, 0), (1, 0), (1, 2), (2, 2), (2, 0), (6, 0), (6, 3), (0, 3))

    assert wall.fit_of_opening(_wall_polygon(*window)) == expected


def test_an_l_shaped_window_in_an_l_shaped_wall_is_inside_it():
    """The average of its corners is outside the wall."""
    wall = _wall_polygon((0, 0), (6, 0), (6, 2), (2, 2), (2, 6), (0, 6))
    window = _wall_polygon((0.25, 0.25), (5.75, 0.25), (5.75, 1.75), (1.75, 1.75), (1.75, 5.75), (0.25, 5.75))

    assert wall.fit_of_opening(window) == (OpeningFit.INSIDE, 0.0)


def test_a_window_in_no_surface_goes_with_the_walls_and_not_with_the_roof(listed):
    window = listed.aperture_components[0]
    window.elements[1:] = []
    window.elements[0].polygon = _wall_polygon((50, 50), (51, 50), (51, 51), (50, 51))
    hosts = [*listed.roof_components, *listed.above_grade_wall_components]
    for host in hosts:
        host.apertures = []
        host.add_aperture(window)

    _give_each_window_one_host(window, hosts)

    assert [len(host.hosted_aperture_elements) for host in hosts] == [0, 1]


def test_the_fit_follows_a_window_that_was_moved():
    """The center that the polygon keeps does not change when its corners are moved in place."""
    wall, window = _wall_polygon((0, 0), (4, 0), (4, 3), (0, 3)), _wall_polygon((1, 1), (2, 1), (2, 2), (1, 2))
    assert window.center.x == 1.5
    for vertex in window.vertices:
        vertex.x += 5.0

    assert wall.fit_of_opening(window)[0] == OpeningFit.APART


def test_a_triangular_window_beside_a_triangular_roof_is_not_inside_it():
    """The middle of its bounding box is on the edge that they share."""
    roof, window = _wall_polygon((0, 0), (4, 0), (0, 4)), _wall_polygon((0, 4), (4, 0), (4, 4))

    assert roof.fit_of_opening(window) == (OpeningFit.BESIDE, pytest.approx(-(32**0.5)))


@pytest.mark.parametrize(("distance", "fits"), [(0.0099, True), (0.01005, False)])
def test_the_distance_to_the_plane_does_not_depend_on_the_length_of_the_normal(distance, fits):
    wall = _wall_polygon((0, 0), (4, 0), (4, 3), (0, 3))
    wall.normal_vector = PhxVector(0.0, -0.99, 0.0)
    window = _wall_polygon((1, 1), (2, 1), (2, 2), (1, 2))
    for vertex in window.vertices:
        vertex.y = distance

    assert (wall.fit_of_opening(window) is not None) == fits


def test_a_window_fits_a_sloped_roof_when_the_file_rounds_their_normals():
    roof = _wall_polygon((0, 0), (4, 0), (4, 3), (0, 3))
    window = _wall_polygon((1, 1), (2, 1), (2, 2), (1, 2))
    for polygon in (roof, window):
        for vertex in polygon.vertices:
            vertex.y = vertex.z
        polygon.normal_vector = PhxVector(0.0, -0.707, 0.707)
        polygon.plane.y = PhxVector(0.0, 0.5**0.5, 0.5**0.5)

    assert roof.fit_of_opening(window) == (OpeningFit.INSIDE, 0.0)


def test_a_surface_with_two_corners_holds_no_window():
    line = _wall_polygon((0, 0), (4, 0))

    assert line.fit_of_opening(_wall_polygon((1, 0), (2, 0), (2, 1), (1, 1))) is None


def test_a_window_that_faces_the_other_way_does_not_fit():
    wall = _wall_polygon((0, 0), (4, 0), (4, 3), (0, 3))
    window = _wall_polygon((1, 1), (2, 1), (2, 2), (1, 2))
    window.normal_vector = PhxVector(0.0, 1.0, 0.0)

    assert wall.fit_of_opening(window) is None


@pytest.mark.parametrize("other", ["shade", "inner partition"])
def test_a_window_in_no_surface_is_counted_in_the_envelope(listed, other):
    """Also if the other Component has the face type of the window, and the envelope Component does not."""
    window = listed.aperture_components[0]
    window.elements[1:] = []
    window.elements[0].polygon = _wall_polygon((50, 50), (51, 50), (51, 51), (50, 51))
    [roof] = listed.roof_components
    wall = PhxComponentOpaque()
    if other == "shade":
        wall.exposure_interior = -1
    else:
        wall.exposure_exterior = ComponentExposureExterior(wall.exposure_interior)
    assert wall.is_shade or wall.is_inner_partition
    roof.apertures = []
    for component in (wall, roof):
        component.add_aperture(window)

    _give_each_window_one_host(window, [wall, roof])

    assert wall.hosted_aperture_elements == []
    assert roof.hosted_aperture_elements == window.elements


def test_a_window_between_two_walls_is_in_the_one_with_the_longer_edge_and_reported(listed, caplog):
    window = listed.aperture_components[0]
    window.elements[0].polygon = _wall_polygon((4, 0), (5, 0), (5, 3), (4, 3))
    window.elements[1:] = []
    left, right = PhxComponentOpaque(), PhxComponentOpaque()
    left.display_name, right.display_name = "Left", "Right"
    left.add_polygons(_wall_polygon((0, 0), (4, 0), (4, 2), (0, 2)))
    right.add_polygons(_wall_polygon((5, 0), (9, 0), (9, 3), (5, 3)))

    with caplog.at_level(logging.WARNING, IMPORT_LOGGER):
        _give_each_window_one_host(window, [left, right])

    assert (len(left.hosted_aperture_elements), len(right.hosted_aperture_elements)) == (0, 1)
    assert right.get_total_net_component_area() == pytest.approx(12.0)
    (message,) = _host_messages(caplog)
    assert "'Right'" in message
    assert "'Left'" in message


def test_phpp_keeps_the_surface_of_a_window_that_was_scaled_down(listed):
    """The window touches both surfaces of one Component. When it is smaller, it is as far from one as the other."""
    window = listed.aperture_components[0]
    window.elements[1:] = []
    [element] = window.elements
    element.polygon = _wall_polygon((4, 0), (5, 0), (5, 3), (4, 3))
    wall = PhxComponentOpaque()
    left, right = _wall_polygon((0, 0), (4, 0), (4, 2), (0, 2)), _wall_polygon((5, 0), (9, 0), (9, 3), (5, 3))
    wall.add_polygons([left, right])
    _give_each_window_one_host(window, [wall])
    assert (left.component_area, right.component_area) == (8.0, 15.0)

    element.scale(0.9)

    assert left.fit_of_opening(element.polygon) == right.fit_of_opening(element.polygon)
    assert _find_host_surface(wall, element.polygon) is right
    assert wall.get_total_gross_component_area() == pytest.approx(23.0)
    assert wall.get_total_net_component_area() == pytest.approx(23.0 - 3.0 * 0.9**2)
