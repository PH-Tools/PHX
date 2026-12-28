"""The width and height of a polygon that is not a PhxPolygonRectangular, such as a window from a WUFI file (#467)."""

import math

import pytest

from PHX.model import components, geometry

HALF_SQRT = math.sqrt(0.5)  # -- 1 m up a slope of 45 degrees


def _polygon(_normal: tuple[float, float, float], *_vertices: tuple[float, float, float]) -> geometry.PhxPolygon:
    normal = geometry.PhxVector(*_normal)
    origin, second = geometry.PhxVertix(*_vertices[0]), geometry.PhxVertix(*_vertices[1])
    x_axis = geometry.PhxVector.from_2_points(origin, second)
    x_axis.unitize()
    plane = geometry.PhxPlane(normal, origin, x_axis, x_axis.rotate_around(normal, 90))
    polygon = geometry.PhxPolygon("window", None, None, normal, plane)
    for vertex in _vertices:
        polygon.add_vertix(geometry.PhxVertix(*vertex))
    return polygon


SOUTH, UP = (0.0, -1.0, 0.0), (0.0, 0.0, 1.0)
# -- A window 2 m wide and 1 m high
WALL = [(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 0.0, 1.0), (0.0, 0.0, 1.0)]
FLAT = [(0.0, 0.0, 3.0), (2.0, 0.0, 3.0), (2.0, 1.0, 3.0), (0.0, 1.0, 3.0)]
SLOPE = [(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, HALF_SQRT, HALF_SQRT), (0.0, HALF_SQRT, HALF_SQRT)]
TURNED = [(0.0, 0.0, 0.0), (2 * 0.8, 0.0, 2 * 0.6), (1.6 - 0.6, 0.0, 1.2 + 0.8), (-0.6, 0.0, 0.8)]


@pytest.mark.parametrize(
    "normal, vertices",
    [
        pytest.param(SOUTH, WALL, id="wall"),
        pytest.param(UP, FLAT, id="flat-roof"),
        pytest.param((0.0, -HALF_SQRT, HALF_SQRT), SLOPE, id="sloped-roof"),
        pytest.param(SOUTH, TURNED, id="turned-in-the-wall"),
        pytest.param(SOUTH, [WALL[0], (0.7, 0.0, 0.0), *WALL[1:], (0.0, 0.0, 0.5)], id="extra-corners-on-edges"),
    ],
)
def test_a_rectangle_has_the_lengths_of_its_edges_from_any_first_corner(normal, vertices):
    for i in range(len(vertices)):
        polygon = _polygon(normal, *vertices[i:], *vertices[:i])

        assert polygon.calculate_width_and_height() == pytest.approx((2.0, 1.0))


def test_a_window_that_is_not_a_rectangle_keeps_its_width_and_area():
    element = components.PhxApertureElement(components.PhxComponentAperture(components.PhxComponentOpaque()))
    element.polygon = _polygon(SOUTH, (0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (1.0, 0.0, 3.0))

    assert (element.width, element.height) == pytest.approx((2.0, 1.5))
    assert element.width * element.height == pytest.approx(element.area)


def test_a_polygon_without_corners_has_no_width_and_height():
    polygon = _polygon(SOUTH, *WALL)
    polygon.vertices.clear()

    assert polygon.calculate_width_and_height() == (0.0, 0.0)
