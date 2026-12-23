# -*- Python Version: 3.10 -*-

"""Tests that PHPPConnection links each window to its type on the 'Variants' worksheet."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PHX.model.constructions import PhxConstructionWindow
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_variants import VariantWindowTypeName
from tests.test_PHPP.test_phpp_app_window_shading import _aperture_element, _project_with
from tests.test_PHPP.test_sheet_io.conftest import load_shape


def _connection(_surface_rows: int = 100, _window_rows: int = 152) -> PHPPConnection:
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape("EN_10_6.json")
    connection.variants = SimpleNamespace(
        write_window_types=Mock(return_value={"Casement": VariantWindowTypeName("a", "Casement")})
    )
    connection.areas = SimpleNamespace(
        surfaces=SimpleNamespace(row_capacity=_surface_rows, get_surface_phpp_id_by_name=Mock(return_value="1-Wall"))
    )
    connection.components = SimpleNamespace(
        frames=SimpleNamespace(get_frame_phpp_id_by_name=Mock(return_value="01ud-F"), row_capacity=50),
        glazings=SimpleNamespace(get_glazing_phpp_id_by_name=Mock(return_value="01ud-G"), row_capacity=90),
    )
    connection.windows = SimpleNamespace(write_windows=Mock(), row_capacity=_window_rows)
    connection.xl = SimpleNamespace(output=Mock())
    return connection


def test_window_references_its_type_or_nothing_if_the_type_did_not_fit() -> None:
    fits, too_many = _aperture_element(_polygon_name="W1"), _aperture_element(_polygon_name="W2")
    for element, type_name in ((fits, "Casement"), (too_many, "Fixed")):
        element.host.variant_type_name = type_name

    connection = _connection()
    connection.write_project_window_surfaces(_project_with(fits, too_many))

    rows = connection.windows.write_windows.call_args.args[0]
    assert [(row.phx_polygon.display_name, row.phpp_id_variant_type) for row in rows] == [
        ("W1", "a-Casement"),
        ("W2", None),
    ]
    connection.xl.output.assert_not_called()


def test_a_window_is_left_out_when_its_host_surface_did_not_fit() -> None:
    # The Walls are 'Wall 0' to 'Wall 2' in model order; the 'Areas' worksheet has room for two.
    windows = [_aperture_element(_polygon_name=name) for name in ("W3", "W2", "W1")]
    connection = _connection(_surface_rows=2)

    connection.write_project_window_surfaces(_project_with(*windows))

    rows = connection.windows.write_windows.call_args.args[0]
    assert [row.phx_polygon.display_name for row in rows] == ["W2", "W3"]
    (warning,) = connection.xl.output.call_args.args
    assert "PHPPWindowsCapacityWarning: 1 windows are not written" in warning
    assert "'Areas'" in warning


def test_a_window_is_left_out_when_its_host_shares_a_name_with_a_surface_that_fits() -> None:
    fits, too_many = _aperture_element(_polygon_name="W1"), _aperture_element(_polygon_name="W2")
    phx_project = _project_with(fits, too_many)
    for phx_component in phx_project.variants[0].building.opaque_components:
        phx_component.polygons[0].display_name = "Wall"
    connection = _connection(_surface_rows=1)

    connection.write_project_window_surfaces(phx_project)

    rows = connection.windows.write_windows.call_args.args[0]
    assert [row.phx_polygon.display_name for row in rows] == ["W1"]
    assert "1 windows are not written" in connection.xl.output.call_args.args[0]


def test_only_the_types_of_windows_that_get_a_row_take_a_slot_on_the_variants_worksheet() -> None:
    # The Walls are 'Wall 0' to 'Wall 2'; the last does not fit, and 'Windows' has room for one window.
    windows = [_aperture_element(_polygon_name=name) for name in ("W1", "W2", "W0")]
    for element, type_name in zip(windows, ("Kept", "No row", "No host"), strict=True):
        element.host.variant_type_name = type_name
    connection = _connection(_surface_rows=2, _window_rows=1)

    connection.write_project_window_surfaces(_project_with(*windows))

    assert list(connection.variants.write_window_types.call_args.args[0]) == ["Kept"]


@pytest.mark.parametrize(
    "block, expected",
    [("frames", [("01ud-F", "01ud-G"), (None, "01ud-G")]), ("glazings", [("01ud-F", "01ud-G"), ("01ud-F", None)])],
)
def test_a_window_whose_type_did_not_fit_is_written_without_it(block: str, expected: list) -> None:
    # -- The lookups always find an ID here, as they would if one of PHPP's own entries had the same name.
    fits, too_many = _aperture_element(_polygon_name="W1"), _aperture_element(_polygon_name="W2")
    phx_project = _project_with(fits, too_many)
    for element, name in ((fits, "First"), (too_many, "Second")):
        window_type = PhxConstructionWindow(_glazing_type_display_name=name, _frame_type_display_name=name)
        element.host.window_type = window_type
        phx_project.window_types[name] = window_type
    connection = _connection()
    getattr(connection.components, block).row_capacity = 1

    connection.write_project_window_surfaces(phx_project)

    rows = connection.windows.write_windows.call_args.args[0]
    assert [row.phx_polygon.display_name for row in rows] == ["W1", "W2"]
    assert [(row.phpp_id_frame, row.phpp_id_glazing) for row in rows] == expected
    (warning,) = connection.xl.output.call_args.args
    assert "PHPPWindowsCapacityWarning: 1 windows are written without a frame or glazing" in warning
    assert "'Components'" in warning
