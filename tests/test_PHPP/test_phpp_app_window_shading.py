# -*- Python Version: 3.10 -*-

"""Tests for PHPPConnection window-shading row construction and name matching."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PHX.model import components, geometry
from PHX.PHPP.phpp_app import PHPPConnection, get_ap_element_from_dict


def _rect_polygon(_display_name: str = "") -> geometry.PhxPolygonRectangular:
    return geometry.PhxPolygonRectangular(
        _display_name=_display_name,
        _area=1.0,
        _center=geometry.PhxVertix(0.5, 0.5, 0.0),
        normal_vector=geometry.PhxVector(0.0, 0.0, 1.0),
        plane=geometry.PhxPlane(
            geometry.PhxVector(0, 0, 1),
            geometry.PhxVertix(0, 0, 0),
            geometry.PhxVector(1, 0, 0),
            geometry.PhxVector(0, 1, 0),
        ),
    )


def _aperture_element(
    _element_name: str = "",
    _polygon_name: str = "",
) -> components.PhxApertureElement:
    host_component = components.PhxComponentOpaque()
    aperture = components.PhxComponentAperture(_host=host_component)
    element = components.PhxApertureElement(_host=aperture)
    element.display_name = _element_name
    element.polygon = _rect_polygon(_polygon_name)
    aperture.add_elements((element,))
    host_component.add_aperture(aperture)
    return element


def _project_with(*elements: components.PhxApertureElement) -> SimpleNamespace:
    """Return a project whose windows each sit in a Wall of their own."""
    opaque_components = []
    for i, element in enumerate(elements):
        host_component = element.host.host
        wall = _rect_polygon(f"Wall {i}")
        wall.child_polygon_ids = [e.polygon.id_num for a in host_component.apertures for e in a.elements if e.polygon]
        host_component.add_polygons(wall)
        opaque_components.append(host_component)
    return SimpleNamespace(variants=[SimpleNamespace(building=SimpleNamespace(opaque_components=opaque_components))])


def _connection(_window_rows: int = 152) -> PHPPConnection:
    connection = object.__new__(PHPPConnection)
    connection.shape = SimpleNamespace(SHADING=object())
    connection.areas = SimpleNamespace(surfaces=SimpleNamespace(row_capacity=100))
    connection.windows = SimpleNamespace(row_capacity=_window_rows)
    connection.shading = SimpleNamespace(write_shading=Mock())
    return connection


def _written_factors(_connection: PHPPConnection) -> list[tuple[float, float]]:
    (rows,) = _connection.shading.write_shading.call_args.args
    return [(row.winter_shading_factor, row.summer_shading_factor) for row in rows]


# -----------------------------------------------------------------------------
# -- get_ap_element_from_dict


def test_lookup_string_name() -> None:
    element = _aperture_element("W-101")
    assert get_ap_element_from_dict("W-101", {"W-101": element}) is element


def test_lookup_numeric_name_read_back_as_float() -> None:
    # Excel converts a numeric-cell name '106' to 106.0 on read-back
    element = _aperture_element("106")
    assert get_ap_element_from_dict("106.0", {"106": element}) is element


def test_lookup_float_name_read_back_as_int() -> None:
    element = _aperture_element("106.0")
    assert get_ap_element_from_dict("106", {"106.0": element}) is element


def test_lookup_missing_numeric_name_raises_key_error() -> None:
    with pytest.raises(KeyError, match="'100'.*not found in the PHX-Model"):
        get_ap_element_from_dict("100", {"W-101": _aperture_element("W-101")})


def test_lookup_missing_non_numeric_name_raises_key_error_not_value_error() -> None:
    with pytest.raises(KeyError, match="'W-999'.*not found in the PHX-Model"):
        get_ap_element_from_dict("W-999", {"W-101": _aperture_element("W-101")})


# -----------------------------------------------------------------------------
# -- PHPPConnection.write_project_window_shading


def test_shading_rows_follow_the_order_of_the_windows_worksheet() -> None:
    # 'Windows' rows are sorted by window name, ignoring case, whatever order the model has.
    elements = [_aperture_element(_polygon_name=name) for name in ("w-3", "W-1", "106", "W-2")]
    for i, element in enumerate(elements):
        element.winter_shading_factor, element.summer_shading_factor = i / 10, i / 100

    connection = _connection()
    connection.write_project_window_shading(_project_with(*elements))

    assert _written_factors(connection) == [(0.2, 0.02), (0.1, 0.01), (0.3, 0.03), (0.0, 0.0)]


def test_windows_with_the_same_name_keep_their_own_shading() -> None:
    first, second = _aperture_element(_polygon_name="W-1"), _aperture_element(_polygon_name="W-1")
    first.winter_shading_factor, second.winter_shading_factor = 0.1, 0.9

    connection = _connection()
    connection.write_project_window_shading(_project_with(first, second))

    assert [winter for winter, _ in _written_factors(connection)] == [0.1, 0.9]


def test_write_shading_includes_apertures_with_no_display_name() -> None:
    element = _aperture_element(_element_name="", _polygon_name="")
    element.winter_shading_factor, element.summer_shading_factor = 0.5, 0.25

    connection = _connection()
    connection.write_project_window_shading(_project_with(element))

    assert _written_factors(connection) == [(0.5, 0.25)]


def test_write_shading_skips_elements_without_polygons() -> None:
    # Elements with no polygon get no row on the Windows sheet.
    element = _aperture_element(_polygon_name="100")
    no_polygon_element = _aperture_element(_element_name="200")
    no_polygon_element.polygon = None

    connection = _connection()
    connection.write_project_window_shading(_project_with(element, no_polygon_element))

    assert len(_written_factors(connection)) == 1


def test_a_project_with_no_windows_does_not_touch_the_shading_worksheet() -> None:
    connection = _connection()
    connection.write_project_window_shading(_project_with())
    connection.shading.write_shading.assert_not_called()


def test_only_the_windows_that_fit_on_the_windows_worksheet_get_a_shading_row() -> None:
    elements = [_aperture_element(_polygon_name=name) for name in ("W-1", "W-2", "W-3")]
    connection = _connection(_window_rows=2)
    connection.write_project_window_shading(_project_with(*elements))
    assert len(_written_factors(connection)) == 2
