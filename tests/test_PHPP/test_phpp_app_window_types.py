# -*- Python Version: 3.10 -*-

"""Tests that PHPPConnection links each window to its type on the 'Variants' and 'Components' worksheets."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PHX.model.components import PhxApertureElement
from PHX.model.constructions import PhxConstructionWindow
from PHX.model.geometry import PhxVertix
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_components import Components
from PHX.PHPP.sheet_io.io_exceptions import WindowTypeCapacityException
from PHX.PHPP.sheet_io.io_variants import VariantWindowTypeName
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_phpp_app_window_shading import _aperture_element, _project_with
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework


def _components(_frame_rows: int, _glazing_rows: int) -> Components:
    """An empty 'Components' worksheet with room for this many frames and glazings above PHPP's own entries."""
    shape = load_shape("EN_10_6.json").COMPONENTS
    seed = {"IO8": shape.frames.locator_string_header}
    seed |= {f"IO{12 + i}": f"{i:02d}ud" for i in range(1, _frame_rows + shape.frames.supplied_rows + 1)}
    seed |= {f"IH{12 + i}": f"{i:02d}ud" for i in range(1, _glazing_rows + shape.glazings.supplied_rows + 1)}
    # -- One of PHPP's own frames, and one of its own glazings, has the name of a type that may not fit.
    seed |= {f"IP{13 + _frame_rows}": "Second", f"II{13 + _glazing_rows}": "Second"}
    book = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    return Components(XLConnection(xl_framework=book, output=Mock()), shape)


def _connection(
    _surface_rows: int = 100, _window_rows: int = 152, _frame_rows: int = 50, _glazing_rows: int = 90
) -> PHPPConnection:
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape("EN_10_6.json")
    connection.variants = SimpleNamespace(
        write_window_types=Mock(return_value={"Casement": VariantWindowTypeName("a", "Casement")})
    )
    connection.areas = SimpleNamespace(
        surfaces=SimpleNamespace(row_capacity=_surface_rows, get_surface_phpp_id_by_name=Mock(return_value="1-Wall"))
    )
    connection.components = _components(_frame_rows, _glazing_rows)
    connection.windows = SimpleNamespace(write_windows=Mock(), row_capacity=_window_rows)
    output = Mock()
    connection.xl = SimpleNamespace(output=output, warn=output)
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


def _window_with_type(
    _window_name: str, _type_name: str, *, u_frame: float = 1.0, u_glass: float = 1.0
) -> PhxApertureElement:
    """A window with a type of its own. '_type_name' is the name of its frame and of its glazing."""
    element = _aperture_element(_polygon_name=_window_name)
    for corner, x, y in (("upper_left", 0, 1), ("lower_left", 0, 0), ("lower_right", 1, 0), ("upper_right", 1, 1)):
        setattr(element.polygon, f"vertix_{corner}", PhxVertix(x, y, 0))
    window_type = PhxConstructionWindow(
        _glazing_type_display_name=_type_name, _frame_type_display_name=_type_name, u_value_glass=u_glass
    )
    window_type.set_all_frames_u_value(u_frame)
    element.host.window_type = window_type
    return element


def _written_component_ids(_connection: PHPPConnection, *_windows: PhxApertureElement) -> list[tuple]:
    """Export the windows and their types. Return the frame and glazing ID of each window."""
    phx_project = _project_with(*_windows)
    _connection.write_project_window_components(phx_project)
    _connection.write_project_window_surfaces(phx_project)
    rows = _connection.windows.write_windows.call_args.args[0]
    assert [row.phx_polygon.display_name for row in rows] == [window.polygon.display_name for window in _windows]
    return [(row.phpp_id_frame, row.phpp_id_glazing) for row in rows]


@pytest.mark.parametrize("second_type", [{"u_frame": 9.9}, {"u_glass": 9.9}])
def test_two_types_that_share_a_name_keep_their_own_values(second_type: dict[str, float]) -> None:
    connection = _connection()

    ids = _written_component_ids(
        connection,
        _window_with_type("W1", "Same"),
        _window_with_type("W2", "Same", **second_type),
    )

    assert ids == [("01ud-Same", "01ud-Same"), ("02ud-Same", "02ud-Same")]
    connection.xl.output.assert_not_called()


def test_two_types_with_the_same_identifier_keep_their_own_rows() -> None:
    # -- A copied type keeps the identifier of the original. PHX gives it an 'id_num' of its own.
    windows = [_window_with_type("W1", "First"), _window_with_type("W2", "Second")]
    windows[1].host.window_type.identifier = windows[0].host.window_type.identifier
    connection = _connection()
    phx_project = _project_with(*windows)
    phx_project.window_types = {window.polygon.display_name: window.host.window_type for window in windows}

    connection.write_project_window_components(phx_project)
    connection.write_project_window_surfaces(phx_project)

    rows = connection.windows.write_windows.call_args.args[0]
    assert [row.phpp_id_frame for row in rows] == ["01ud-First", "02ud-Second"]
    assert [row.phpp_id_glazing for row in rows] == ["01ud-First", "02ud-Second"]


def test_a_type_that_did_not_fit_uses_the_row_of_a_type_with_the_same_name_and_values() -> None:
    connection = _connection(_frame_rows=2, _glazing_rows=2)

    ids = _written_component_ids(
        connection,
        _window_with_type("W1", "Same"),
        _window_with_type("W2", "Same", u_frame=9.9, u_glass=9.9),
        _window_with_type("W3", "Same", u_frame=9.9, u_glass=9.9),
    )

    assert ids == [("01ud-Same", "01ud-Same"), ("02ud-Same", "02ud-Same"), ("02ud-Same", "02ud-Same")]
    connection.xl.output.assert_not_called()


def _51_windows(_last_type: PhxApertureElement) -> list[PhxApertureElement]:
    """50 windows with a type each, 'Type 1' to 'Type 50', and one more."""
    return [_window_with_type(f"W{i}", f"Type {i}") for i in range(1, 51)] + [_last_type]


@pytest.mark.parametrize(
    "rows, last_type, refused_by",
    [
        ({"_frame_rows": 50, "_glazing_rows": 51}, {"_type_name": "Type 51"}, "frame"),
        ({"_frame_rows": 51, "_glazing_rows": 50}, {"_type_name": "Type 51"}, "glazing"),
        # -- The name of a type that has a row, but other values.
        ({"_frame_rows": 50, "_glazing_rows": 50}, {"_type_name": "Type 1", "u_frame": 9.9}, "frame"),
        ({"_frame_rows": 50, "_glazing_rows": 50}, {"_type_name": "Type 1", "u_glass": 9.9}, "glazing"),
    ],
)
def test_a_project_is_refused_if_a_window_would_have_no_frame_or_glazing(rows, last_type, refused_by) -> None:
    connection = _connection(**rows)
    phx_project = _project_with(*_51_windows(_window_with_type("W51", **last_type)))
    cells = connection.components.xl.wb.sheets["Components"].cells
    cells_before = dict(cells)

    message = rf"51 window types.* {refused_by} list .*'Components'.* room for 50.* 1 of them"
    for refuse in (connection.check_project_window_types, connection.write_project_window_components):
        with pytest.raises(WindowTypeCapacityException, match=message):
            refuse(phx_project)

    assert cells == cells_before


def test_a_project_is_not_refused_for_a_type_that_can_use_the_row_of_an_identical_one() -> None:
    connection = _connection(_frame_rows=50, _glazing_rows=50)

    connection.check_project_window_types(_project_with(*_51_windows(_window_with_type("W51", "Type 1"))))


def test_a_project_is_not_refused_for_a_type_that_no_window_uses() -> None:
    connection = _connection(_frame_rows=50, _glazing_rows=50)
    phx_project = _project_with(*_51_windows(_window_with_type("W51", "Type 51")))
    phx_project.variants[0].building.opaque_components.pop()

    connection.check_project_window_types(phx_project)


def test_a_project_is_not_refused_for_the_type_of_an_aperture_with_no_geometry() -> None:
    connection = _connection(_frame_rows=50, _glazing_rows=50)
    phx_project = _project_with(*_51_windows(_window_with_type("W51", "Type 51")))
    [aperture] = phx_project.variants[0].building.opaque_components[-1].apertures
    for element in aperture.elements:
        element.polygon = None

    connection.check_project_window_types(phx_project)


def test_a_window_whose_type_is_not_in_the_project_is_written_with_a_warning() -> None:
    connection = _connection()
    phx_project = _project_with(_window_with_type("W1", "First"), _window_with_type("W2", "Second"))
    phx_project.window_types.popitem()

    connection.write_project_window_components(phx_project)
    connection.write_project_window_surfaces(phx_project)

    rows = connection.windows.write_windows.call_args.args[0]
    assert [row.phpp_id_frame for row in rows] == ["01ud-First", None]
    (warning,) = connection.xl.output.call_args.args
    assert "PHPPWindowsCapacityWarning: 1 windows are written without a frame or glazing" in warning


def test_rows_added_after_a_refused_export_are_counted() -> None:
    connection = _connection(_frame_rows=50, _glazing_rows=50)
    phx_project = _project_with(*_51_windows(_window_with_type("W51", "Type 51")))
    with pytest.raises(WindowTypeCapacityException):
        connection.check_project_window_types(phx_project)

    sheet = connection.components.xl.wb.sheets["Components"]
    supplied = connection.shape.COMPONENTS
    sheet.range(f"IO{13 + 50 + supplied.frames.supplied_rows}").value = "100ud"
    sheet.range(f"IH{13 + 50 + supplied.glazings.supplied_rows}").value = "100ud"

    connection.check_project_window_types(phx_project)


def test_window_types_that_fit_in_every_blank_workbook_need_no_check_of_the_rows() -> None:
    connection = _connection()
    connection.components = None  # -- has no worksheet to read

    connection.check_project_window_types(_project_with(*_51_windows(_window_with_type("W51", "Type 51"))[:50]))
