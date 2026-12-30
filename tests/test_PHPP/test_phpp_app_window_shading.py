# -*- Python Version: 3.10 -*-

"""Tests for PHPPConnection window-shading row construction and name matching."""

import pathlib
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.model import components, geometry
from PHX.PHPP.phpp_app import PHPPConnection, get_ap_element_from_dict
from PHX.PHPP.phpp_model.windows_rows import WindowRow
from PHX.PHPP.sheet_io.io_shading import Shading
from PHX.PHPP.sheet_io.io_windows import Windows
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

APERTURE_HBJSON_FILE = pathlib.Path("tests", "test_xl_replay", "fixtures", "Multi_Room_Apertures.hbjson")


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


def _project_with(*elements: components.PhxApertureElement, shades: tuple[str, ...] = ()) -> SimpleNamespace:
    """Return a project whose windows each sit in a Wall of their own."""
    opaque_components = []
    for i, element in enumerate(elements):
        host_component = element.host.host
        wall = _rect_polygon(f"Wall {i}")
        wall.child_polygon_ids = [e.polygon.id_num for a in host_component.apertures for e in a.elements if e.polygon]
        host_component.add_polygons(wall)
        opaque_components.append(host_component)
    shading_components = [SimpleNamespace(display_name=name) for name in shades]
    variant = SimpleNamespace(
        building=SimpleNamespace(opaque_components=opaque_components, shading_components=shading_components, zones=[])
    )
    window_types = {element.host.window_type.identifier: element.host.window_type for element in elements}
    return SimpleNamespace(variants=[variant], window_types=window_types, shade_types={})


def _connection(_window_rows: int = 152) -> PHPPConnection:
    connection = object.__new__(PHPPConnection)
    connection.shape = SimpleNamespace(SHADING=SimpleNamespace(name="Shading"))
    connection.xl = SimpleNamespace(warn=Mock())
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
    assert _written_factors(connection) == []


def test_only_the_windows_that_fit_on_the_windows_worksheet_get_a_shading_row() -> None:
    elements = [_aperture_element(_polygon_name=name) for name in ("W-1", "W-2", "W-3")]
    connection = _connection(_window_rows=2)
    connection.write_project_window_shading(_project_with(*elements))
    assert len(_written_factors(connection)) == 2


def test_one_warning_names_the_shade_geometry_that_phpp_does_not_get() -> None:
    connection = _connection()
    shades = tuple(f"Tree {i}" for i in range(1, 8))
    connection.write_project_window_shading(_project_with(_aperture_element(_polygon_name="W-1"), shades=shades))
    [warning] = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert "PHPPShadeGeometryWarning: the geometry of 7 shading objects" in warning
    assert "'Tree 5', and 2 more" in warning


# -----------------------------------------------------------------------------
# -- The reveal of a window with an installation depth


def _reveal_written(_element: components.PhxApertureElement) -> tuple[float | None, float | None]:
    window_type = _element.host.window_type
    for frame, width in zip(window_type.frames, (0.2, 0.08, 0.3, 0.06), strict=True):  # -- top, right, bottom, left
        frame.width = width
    connection = _connection()
    connection.write_project_window_shading(_project_with(_element))
    ((row,),) = connection.shading.write_shading.call_args.args
    return row.shading_dims.o_reveal, row.shading_dims.d_reveal


def test_a_window_with_only_an_install_depth_gets_a_reveal_with_the_mean_width_of_its_side_frames() -> None:
    element = _aperture_element(_polygon_name="W-1")
    element.host.install_depth = 0.21
    element.shading_dimensions.o_over = 0.9

    assert _reveal_written(element) == (0.21, pytest.approx(0.07))
    # -- The WUFI and METr exports read these too.
    assert element.shading_dimensions.o_reveal is None and element.shading_dimensions.d_reveal is None


@pytest.mark.parametrize("reveal", [(0.3, 0.05), (0.3, None), (None, 0.05), (0.0, 0.0)])
def test_an_authored_reveal_wins_over_the_install_depth(reveal) -> None:
    element = _aperture_element(_polygon_name="W-1")
    element.shading_dimensions.o_reveal, element.shading_dimensions.d_reveal = reveal
    assert _reveal_written(element) == reveal


@pytest.mark.parametrize("factors", [(0.6, 0.5), (0.6, None), (None, 0.5)])
def test_a_window_with_authored_factors_gets_no_reveal_from_its_install_depth(factors) -> None:
    # -- The factors of the honeybee-ph radiation component already hold the reveal, and PHPP multiplies the two.
    element = _aperture_element(_polygon_name="W-1")
    element.winter_shading_factor, element.summer_shading_factor = factors
    assert _reveal_written(element) == (None, None)


@pytest.mark.parametrize("depth", [0.0, -0.05])
def test_a_window_flush_with_or_outside_the_wall_gets_no_reveal(depth) -> None:
    # -- A depth of 0 would count as 'shading entered', and PHPP would drop its winter default of 0.75.
    element = _aperture_element(_polygon_name="W-1")
    element.host.install_depth = depth
    assert _reveal_written(element) == (None, None)


def test_the_install_depth_of_an_hbjson_aperture_is_written_as_its_reveal() -> None:
    hb_json_dict = read_HBJSON_file.read_hb_json_from_file(APERTURE_HBJSON_FILE)
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)
    apertures = {a.display_name: a.properties.ph for room in hb_model.rooms for f in room.faces for a in f.apertures}
    apertures["Win_A"].install_depth = 0.21

    connection = _connection()
    connection.write_project_window_shading(create_project.convert_hb_model_to_PhxProject(hb_model))

    (rows,) = connection.shading.write_shading.call_args.args
    depths = [row.shading_dims.o_reveal for row in rows]  # -- Win_A to Win_E: B, C and D have authored shading
    assert depths == [0.21, None, 0.16, 0.11, 0.1016]


# -----------------------------------------------------------------------------
# -- Final cells of the 'Shading' worksheet

FEET, INCHES = 3.280839895, 39.37007874
# -- Written out here, not read from the shape files, so that a wrong column in a shape file fails too.
FIELDS = ("h_hori", "d_hori", "o_reveal", "d_reveal", "o_over", "d_over", "r_other_winter", "r_other_summer")
PHPP_9_COLUMNS = dict(zip(FIELDS, ("Z", "AA", "AB", "AC", "AD", "AE", "AF", "AG"), strict=True))
PHPP_10_COLUMNS = dict(zip(FIELDS, ("AB", "AC", "AD", "AE", "AF", "AG", "AH", "AI"), strict=True))


def _shaded_element(
    _name: str, _winter: float | None, _summer: float | None, **_dims: float
) -> components.PhxApertureElement:
    element = _aperture_element(_name, _name)
    element.winter_shading_factor = _winter
    element.summer_shading_factor = _summer
    for field_name, value in _dims.items():
        assert hasattr(element.shading_dimensions, field_name)
        setattr(element.shading_dimensions, field_name, value)
    return element


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_shading_cells_hold_the_values_of_the_window_beside_them(shape_filename: str) -> None:
    """Every shading value has its own number, so a swapped column, row or unit changes a cell."""
    shape = load_shape(shape_filename)
    columns = PHPP_9_COLUMNS if shape_filename.startswith("EN_9") else PHPP_10_COLUMNS
    windows, shading = shape.WINDOWS, shape.SHADING
    fake_xl = FakeXLFramework(
        sheet_names=[windows.name, shading.name],
        seed={
            windows.name: {
                f"{windows.window_rows.locator_col_entry}10": windows.window_rows.locator_string_entry,
                f"{windows.window_rows_end.locator_col_entry}20": windows.window_rows_end.locator_string_entry,
            },
            shading.name: {
                f"{shading.shading_rows.locator_col_entry}30": shading.shading_rows.locator_string_entry,
                f"{shading.shading_rows_end.locator_col_entry}40": shading.shading_rows_end.locator_string_entry,
                # -- An earlier export, whose values must not show through where a window has none.
                **{f"{column}{row}": 9.9 for column in columns.values() for row in range(32, 37)},
            },
        },
    )
    connection = object.__new__(PHPPConnection)
    connection.shape = shape
    connection.xl = XLConnection(xl_framework=fake_xl)
    connection.areas = SimpleNamespace(surfaces=SimpleNamespace(row_capacity=100))
    connection.windows = Windows(connection.xl, windows)
    connection.shading = Shading(connection.xl, shading)

    shaded = _shaded_element(
        "W-1", 0.61, 0.42, h_hori=4.5, d_hori=21.0, o_reveal=0.11, d_reveal=0.07, o_over=0.95, d_over=0.31
    )
    unshaded = _aperture_element("W-2", "W-2")
    reveal_only = _shaded_element("W-3", 0.83, 0.56, o_reveal=0.16, d_reveal=0.09)
    reveal_no_factors = _shaded_element("W-4", None, None, o_reveal=0.13, d_reveal=0.08)
    factors_only = _shaded_element("W-5", 0.77, 0.66)
    elements = (shaded, unshaded, reveal_only, reveal_no_factors, factors_only)

    for element in elements:
        element.polygon.vertix_upper_left = geometry.PhxVertix(0, 1, 0)
        element.polygon.vertix_lower_left = geometry.PhxVertix(0, 0, 0)
        element.polygon.vertix_lower_right = geometry.PhxVertix(1, 0, 0)
        element.polygon.vertix_upper_right = geometry.PhxVertix(1, 1, 0)

    # -- The worksheet order differs from the model order.
    connection.windows.write_windows([WindowRow(windows, e.polygon, e, None, None, None, None) for e in elements])
    connection.write_project_window_shading(
        _project_with(reveal_no_factors, factors_only, reveal_only, shaded, unshaded)
    )

    is_ip = shape_filename.endswith("IP.json")
    horizon, edge = (FEET, INCHES) if is_ip else (1.0, 1.0)
    expected = {
        12: ("W-1", 4.5 * horizon, 21.0 * horizon, 0.11 * edge, 0.07 * edge, 0.95 * edge, 0.31 * edge, 0.61, 0.42),
        # -- An empty factor is PHPP's own 'not set': 0.75 in winter and 1.0 in summer.
        # -- With no reveal of its own, a window gets the installation depth and the frame width.
        13: ("W-2", None, None, 0.1016 * edge, 0.1 * edge, None, None, None, None),
        14: ("W-3", None, None, 0.16 * edge, 0.09 * edge, None, None, 0.83, 0.56),
        15: ("W-4", None, None, 0.13 * edge, 0.08 * edge, None, None, None, None),
        16: ("W-5", None, None, None, None, None, None, 0.77, 0.66),
    }
    sheets = fake_xl.books.active.sheets
    for window_row, (name, *values) in expected.items():
        assert sheets[windows.name].range(f"{windows.window_rows.inputs.description.column}{window_row}").value == name
        for (field_name, column), value in zip(columns.items(), values, strict=True):
            cell = sheets[shading.name].range(f"{column}{window_row + 20}").value
            assert cell == (None if value is None else pytest.approx(value, rel=1e-6)), field_name
