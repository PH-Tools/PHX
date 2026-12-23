# -*- Python Version: 3.10 -*-

"""Tests that PHPPConnection links each window to its type on the 'Variants' worksheet."""

from types import SimpleNamespace
from unittest.mock import Mock

from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_variants import VariantWindowTypeName
from tests.test_PHPP.test_phpp_app_window_shading import _aperture_element, _project_with
from tests.test_PHPP.test_sheet_io.conftest import load_shape


def _connection(_surface_rows: int = 100) -> PHPPConnection:
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape("EN_10_6.json")
    connection.variants = SimpleNamespace(
        write_window_types=Mock(return_value={"Casement": VariantWindowTypeName("a", "Casement")})
    )
    connection.areas = SimpleNamespace(
        surfaces=SimpleNamespace(row_capacity=_surface_rows, get_surface_phpp_id_by_name=Mock(return_value="1-Wall"))
    )
    connection.components = SimpleNamespace(
        frames=SimpleNamespace(get_frame_phpp_id_by_name=Mock(return_value="01ud-F")),
        glazings=SimpleNamespace(get_glazing_phpp_id_by_name=Mock(return_value="01ud-G")),
    )
    connection.windows = SimpleNamespace(write_windows=Mock())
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
