"""The width and height of a polygon that is not a PhxPolygonRectangular, such as a window from a WUFI file (#467)."""

import math

import pytest
from honeybee.aperture import Aperture
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.from_HBJSON.create_geometry import create_PhxPolygonRectangular_from_hb_Face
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


DIAGONAL = [(0.0, 0.0, 0.0), (2.0, 0.0, 2.0), (1.0, 0.0, 3.0), (-1.0, 0.0, 1.0)]
RISE_ALONG_X = [(0.0, 0.0, 0.0), (2.0, 0.0, 0.006), (2.0, 1.0, 0.006), (0.0, 1.0, 0.0)]
RISE_ALONG_Y = [(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 1.0, 0.006), (0.0, 1.0, 0.006)]


@pytest.mark.parametrize(
    "normal, vertices, size",
    [
        pytest.param(SOUTH, WALL, (2.0, 1.0), id="wall"),
        pytest.param(UP, FLAT, (2.0, 1.0), id="flat-roof"),
        pytest.param((0.0, -HALF_SQRT, HALF_SQRT), SLOPE, (2.0, 1.0), id="sloped-roof"),
        pytest.param(SOUTH, TURNED, (2.0, 1.0), id="turned-in-the-wall"),
        pytest.param(SOUTH, DIAGONAL, (math.sqrt(8), math.sqrt(2)), id="turned-by-45-degrees"),
        pytest.param(UP, RISE_ALONG_X, (2.0, 1.0), id="almost-flat-rise-along-x"),
        pytest.param(UP, RISE_ALONG_Y, (2.0, 1.0), id="almost-flat-rise-along-y"),
        pytest.param(SOUTH, [WALL[0], (0.7, 0.0, 0.0), *WALL[1:], (0.0, 0.0, 0.5)], (2.0, 1.0), id="extra-corners"),
    ],
)
def test_a_rectangle_has_the_same_size_as_from_an_hbjson_file_from_any_first_corner(normal, vertices, size):
    for i in range(len(vertices)):
        corners = [*vertices[i:], *vertices[:i]]
        from_hbjson = create_PhxPolygonRectangular_from_hb_Face(
            Aperture("window", Face3D([Point3D(*corner) for corner in corners]))
        )

        width_and_height = _polygon(normal, *corners).calculate_width_and_height()

        assert width_and_height == pytest.approx(size, abs=1e-4)
        assert width_and_height == pytest.approx((from_hbjson.width, from_hbjson.height))


ARCH = [(1 - i / 128, 0.0, 1 + 0.05 * (1 - (1 - i / 128) ** 2)) for i in range(257)]


@pytest.mark.parametrize(
    "vertices, width",
    [
        pytest.param([(-1.0, 0.0, 0.0), (1.0, 0.0, 0.0), *ARCH], 2.0, id="arch-of-256-parts"),
        pytest.param([(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (1.98, 0.0, 1.0), (0.0, 0.0, 1.0)], 2.0, id="tapered"),
        # -- The top edge times the left edge is the area of this one
        pytest.param([(0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (2.75, 0.0, 1.0), (0.75, 0.0, 1.0)], 3.0, id="trapezoid"),
        pytest.param([(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.04, 0.0, 1.0), (0.04, 0.0, 1.0)], 2.04, id="slanted"),
    ],
)
def test_a_shape_that_is_not_a_rectangle_keeps_its_full_width_and_its_area(vertices, width):
    polygon = _polygon(SOUTH, *vertices)

    result = polygon.calculate_width_and_height()

    assert result[0] == pytest.approx(width)
    assert result[0] * result[1] == pytest.approx(polygon.area)


def test_an_aperture_element_has_the_width_and_height_of_its_polygon():
    element = components.PhxApertureElement(components.PhxComponentAperture(components.PhxComponentOpaque()))
    element.polygon = _polygon(SOUTH, (0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (1.0, 0.0, 3.0))

    assert (element.width, element.height) == pytest.approx((2.0, 1.5))
    assert element.width * element.height == pytest.approx(element.area)


def test_a_polygon_without_corners_has_no_width_and_height():
    polygon = _polygon(SOUTH, *WALL)
    polygon.vertices.clear()

    assert polygon.calculate_width_and_height() == (0.0, 0.0)
