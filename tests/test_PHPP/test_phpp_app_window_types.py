# -*- Python Version: 3.10 -*-

"""Tests that PHPPConnection links each window to its type on the 'Variants' and 'Components' worksheets."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PHX.model.components import PhxApertureElement, PhxComponentOpaque
from PHX.model.constructions import PhxConstructionWindow
from PHX.model.geometry import PhxVertix, PolygonEdgeError
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_components import Components
from PHX.PHPP.sheet_io.io_exceptions import WindowTypeCapacityException
from PHX.PHPP.sheet_io.io_variants import Variants, VariantWindowTypeName
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import col_offset
from tests.test_PHPP.test_phpp_app_window_shading import _aperture_element, _project_with
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeRange, FakeXLFramework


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
        write_window_types=Mock(return_value={"Casement": VariantWindowTypeName("a", "Casement")}),
        read_window_component_choices=set,
    )
    connection.areas = SimpleNamespace(
        surfaces=SimpleNamespace(
            row_capacity=_surface_rows,
            get_phpp_ids_in_row_order=lambda names: [
                f"{i}-{name}" for i, name in enumerate(names[:_surface_rows], start=1)
            ],
        )
    )
    connection.components = _components(_frame_rows, _glazing_rows)
    connection.windows = SimpleNamespace(
        write_windows=Mock(), row_capacity=_window_rows, get_windows_in_rows=lambda: []
    )
    connection.xl = SimpleNamespace(output=Mock(), warn=Mock())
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
    connection.xl.warn.assert_not_called()


def test_a_window_is_left_out_when_its_host_surface_did_not_fit() -> None:
    # The Walls are 'Wall 0' to 'Wall 2' in model order; the 'Areas' worksheet has room for two.
    windows = [_aperture_element(_polygon_name=name) for name in ("W3", "W2", "W1")]
    connection = _connection(_surface_rows=2)

    connection.write_project_window_surfaces(_project_with(*windows))

    rows = connection.windows.write_windows.call_args.args[0]
    assert [row.phx_polygon.display_name for row in rows] == ["W2", "W3"]
    (warning,) = connection.xl.warn.call_args.args
    assert "PHPPWindowsCapacityWarning: 1 windows are not written" in warning
    assert "'Areas'" in warning


def test_windows_in_two_surfaces_with_one_name_each_refer_to_their_own_row() -> None:
    phx_project = _project_with(_aperture_element(_polygon_name="W1"), _aperture_element(_polygon_name="W2"))
    for phx_component in phx_project.variants[0].building.opaque_components:
        phx_component.polygons[0].display_name = "Wall"
    connection = _connection()

    connection.write_project_window_surfaces(phx_project)

    rows = connection.windows.write_windows.call_args.args[0]
    assert [(row.phx_polygon.display_name, row.phpp_host_surface_id_name) for row in rows] == [
        ("W1", "1-Wall"),
        ("W2", "2-Wall"),
    ]


def test_a_window_in_a_surface_of_two_components_refers_to_the_first_row() -> None:
    phx_project = _project_with(_aperture_element(_polygon_name="W1"))
    opaque_components = phx_project.variants[0].building.opaque_components
    second = PhxComponentOpaque()
    second.add_polygons(opaque_components[0].polygons)
    opaque_components.append(second)
    connection = _connection()

    connection.write_project_window_surfaces(phx_project)

    [row] = connection.windows.write_windows.call_args.args[0]
    assert row.phpp_host_surface_id_name == "1-Wall 0"


def test_a_window_is_left_out_when_its_host_shares_a_name_with_a_surface_that_fits() -> None:
    fits, too_many = _aperture_element(_polygon_name="W1"), _aperture_element(_polygon_name="W2")
    phx_project = _project_with(fits, too_many)
    for phx_component in phx_project.variants[0].building.opaque_components:
        phx_component.polygons[0].display_name = "Wall"
    connection = _connection(_surface_rows=1)

    connection.write_project_window_surfaces(phx_project)

    rows = connection.windows.write_windows.call_args.args[0]
    assert [row.phx_polygon.display_name for row in rows] == ["W1"]
    assert "1 windows are not written" in connection.xl.warn.call_args.args[0]


def test_only_the_types_of_windows_that_get_a_row_take_a_slot_on_the_variants_worksheet() -> None:
    # The Walls are 'Wall 0' to 'Wall 2'; the last does not fit, and 'Windows' has room for one window.
    windows = [_aperture_element(_polygon_name=name) for name in ("W1", "W2", "W0")]
    for element, type_name in zip(windows, ("Kept", "No row", "No host"), strict=True):
        element.host.variant_type_name = type_name
    connection = _connection(_surface_rows=2, _window_rows=1)

    connection.write_project_window_surfaces(_project_with(*windows))

    assert list(connection.variants.write_window_types.call_args.args[0]) == ["Kept"]


def _window_with_type(
    _window_name: str, _type_name: str, *, u_frame: float = 1.0, u_glass: float = 1.0, width: float = 1.0
) -> PhxApertureElement:
    """A window with a type of its own, 1 m high. '_type_name' is the name of its frame and of its glazing."""
    element = _aperture_element(_polygon_name=_window_name)
    corners = (("upper_left", 0, 1), ("lower_left", 0, 0), ("lower_right", width, 0), ("upper_right", width, 1))
    for corner, x, y in corners:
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
    connection.xl.warn.assert_not_called()


def _with_variant_choices(_connection: PHPPConnection, _choice: str) -> tuple[FakeXLFramework, str]:
    """Seed one typed, synthetic window type slot, plus a choice outside its block."""
    shape = _connection.shape.VARIANTS
    name_column = shape.windows.input_col
    choice_column = col_offset(shape.active_value_column, 2)
    id_column = col_offset(name_column, -1)
    choice_address = f"{choice_column}22"
    seed = {
        f"{shape.input_header.locator_col_header}5": shape.input_header.locator_string_header,
        f"{shape.assemblies.locator_col_header}10": shape.assemblies.locator_string_header,
        f"{shape.windows.locator_col_header}20": shape.windows.locator_string_header,
        f"{id_column}21": "a",
        f"{name_column}21": "Casement",
        choice_address: _choice,
        f"{choice_column}11": "01ud-First",
    }
    book = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    _connection.variants = Variants(XLConnection(xl_framework=book), shape)
    return book, choice_address


@pytest.mark.parametrize(
    "second_name, u_frame, u_glass, affected",
    (
        ("Second", 9.9, 9.9, ("frame", "glazing")),
        ("First", 9.9, 1.0, ("frame",)),
        ("First", 1.0, 9.9, ("glazing",)),
    ),
)
def test_reassigning_a_component_chosen_on_variants_warns(
    second_name: str, u_frame: float, u_glass: float, affected: tuple[str, ...]
) -> None:
    connection = _connection()
    book, address = _with_variant_choices(connection, "01ud-First")
    first = _window_with_type("W1", "First")
    second = _window_with_type("W2", second_name, u_frame=u_frame, u_glass=u_glass)
    original = _project_with(first, second)

    connection.write_project_window_components(original)
    connection.write_project_window_components(original)
    connection.xl.warn.assert_not_called()

    connection.write_project_window_components(_project_with(second, first))

    connection.xl.warn.assert_called_once()
    (warning,) = connection.xl.warn.call_args.args
    assert "PHPPVariantsComponentsWarning" in warning
    assert tuple(kind for kind in ("frame", "glazing") if f"{kind} '01ud-First'" in warning) == affected
    assert book.books.active.sheets["Variants"].range(address).value == "01ud-First"


def test_clearing_a_component_chosen_on_variants_warns() -> None:
    connection = _connection()
    _with_variant_choices(connection, "02ud-Second")
    first = _window_with_type("W1", "First")
    second = _window_with_type("W2", "Second")
    connection.write_project_window_components(_project_with(first, second))

    connection.write_project_window_components(_project_with(first), clear_stale=True)

    connection.xl.warn.assert_called_once()
    (warning,) = connection.xl.warn.call_args.args
    assert "PHPPVariantsComponentsWarning" in warning
    assert "frame '02ud-Second'" in warning
    assert "glazing '02ud-Second'" in warning


def test_reassigning_components_that_a_variant_does_not_choose_does_not_warn() -> None:
    connection = _connection()
    _with_variant_choices(connection, "02ud-Second")
    first = _window_with_type("W1", "First")
    second = _window_with_type("W2", "Second")
    third = _window_with_type("W3", "Third")
    connection.write_project_window_components(_project_with(first, second, third))

    connection.write_project_window_components(_project_with(third, second, first))

    connection.xl.warn.assert_not_called()


@pytest.mark.parametrize("locator, row", (("input_header", 5), ("assemblies", 10), ("windows", 20)))
def test_standalone_component_write_allows_missing_variant_markers(locator: str, row: int) -> None:
    connection = _connection()
    book, _ = _with_variant_choices(connection, "01ud-First")
    column = getattr(connection.shape.VARIANTS, locator).locator_col_header
    book.books.active.sheets["Variants"].range(f"{column}{row}").value = None

    connection.write_project_window_components(_project_with(_window_with_type("W1", "First")))

    assert connection.components.frames.get_frame_phpp_id_by_row_num(13) == "01ud-First"
    connection.xl.warn.assert_not_called()


@pytest.mark.parametrize("formula_rows, warns", ((None, False), ([None, ["01ud-First"], []], True)))
def test_a_partial_read_of_typed_variants_still_allows_export(monkeypatch, formula_rows, warns: bool) -> None:
    connection = _connection()
    _with_variant_choices(connection, "01ud-First")
    first = _window_with_type("W1", "First")
    second = _window_with_type("W2", "Second")
    connection.write_project_window_components(_project_with(first, second))

    read = FakeRange.__getattr__

    def read_partial(self, name: str):
        return formula_rows if name == "formula" else read(self, name)

    monkeypatch.setattr(FakeRange, "__getattr__", read_partial)
    connection.write_project_window_components(_project_with(second, first))

    assert connection.components.frames.get_frame_phpp_id_by_row_num(13) == "01ud-Second"
    assert connection.xl.warn.call_count == int(warns)


def test_variant_sheet_read_errors_still_propagate() -> None:
    connection = _connection()
    _with_variant_choices(connection, "01ud-First")
    connection.variants.get_window_type_slots = Mock(side_effect=OSError("worksheet read failed"))

    with pytest.raises(OSError, match="worksheet read failed"):
        connection.write_project_window_components(_project_with(_window_with_type("W1", "First")))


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
    connection.xl.warn.assert_not_called()


def _window_with_uneven_psi(_window_name: str, _width: float) -> PhxApertureElement:
    """A window whose frame has a glazing-edge psi and a psi-install of 0.08 at top and bottom, and 0 at the sides."""
    element = _window_with_type(_window_name, "Same", width=_width)
    window_type = element.host.window_type
    for frame in window_type.frames:
        frame.width = 0.1
    for frame in (window_type.frame_top, window_type.frame_bottom):
        frame.psi_glazing = frame.psi_install = 0.08
    return element


@pytest.mark.parametrize(
    "frame_rows, psi_glazing, psi_install",
    [
        (3, [0.08 * 1.6 / 3.2, 0.08 * 3.6 / 5.2, None], [0.08 * 2 / 4, 0.08 * 4 / 6, None]),
        (1, [0.08 * 5.2 / 8.4, None, None], [0.08 * 6 / 10, None, None]),
    ],
)
def test_a_shared_frame_row_is_weighted_with_the_windows_of_every_type_that_uses_it(
    frame_rows: int, psi_glazing: list[float | None], psi_install: list[float | None]
) -> None:
    connection = _connection(_frame_rows=frame_rows)
    # -- PHPP has one column for the glazing-edge psi. None has one for all four psi-installs, so make one here:
    # -- where only left and right share a column, their lengths are equal and the weights change nothing.
    inputs = connection.shape.COMPONENTS.frames.inputs
    for side in (inputs.psi_i_left, inputs.psi_i_right, inputs.psi_i_bottom, inputs.psi_i_top):
        side.column = "JZ"

    ids = _written_component_ids(
        connection, _window_with_uneven_psi("W1", _width=1.0), _window_with_uneven_psi("W2", _width=2.0)
    )

    assert [frame for frame, _ in ids] == ["01ud-Same", "02ud-Same" if frame_rows > 1 else "01ud-Same"]
    sheet = connection.components.xl.wb.sheets["Components"]
    assert sheet.range("IR13:IR15").value == [value and pytest.approx(value) for value in psi_glazing]
    assert sheet.range("JZ13:JZ15").value == [value and pytest.approx(value) for value in psi_install]


def test_types_with_the_same_identifier_are_counted_once_on_a_shared_frame_row() -> None:
    windows = [_window_with_uneven_psi(name, _width=width) for name, width in (("W1", 1.0), ("W2", 1.0), ("W3", 2.0))]
    windows[1].host.window_type.identifier = windows[0].host.window_type.identifier
    phx_project = _project_with(*windows)
    phx_project.window_types = {window.polygon.display_name: window.host.window_type for window in windows}
    connection = _connection(_frame_rows=1)

    connection.write_project_window_components(phx_project)

    psi_glazing = connection.components.xl.wb.sheets["Components"].range("IR13").value
    assert psi_glazing == pytest.approx(0.08 * 6.8 / 11.6)


def test_a_window_with_a_missing_corner_is_refused_before_components_is_written() -> None:
    window = _window_with_type("W1", "First")
    window.polygon.vertix_upper_right = None
    connection = _connection()

    with pytest.raises(PolygonEdgeError):
        connection.write_project_window_components(_project_with(window))

    assert connection.components.xl.wb.sheets["Components"].written == {}


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_only_phpp_9_7_ip_warns_that_its_psi_install_cells_hold_si_values(shape_filename: str) -> None:
    connection = _connection()
    connection.shape = load_shape(shape_filename)
    phx_project = _project_with(_window_with_type("W1", "First"), _window_with_type("W2", "Second"))

    connection.write_project_window_surfaces(phx_project)

    warnings = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert len(warnings) == (shape_filename == "EN_9_7IP.json")
    assert all("AA, AB, AC, AD of worksheet 'Windows' hold W/(mK)" in warning for warning in warnings)


@pytest.mark.parametrize("window_rows, windows", [(152, []), (0, [("W1", "First")])])
def test_phpp_9_7_ip_does_not_warn_about_psi_install_if_no_window_is_written(window_rows, windows) -> None:
    connection = _connection(_window_rows=window_rows)
    connection.shape = load_shape("EN_9_7IP.json")

    connection.write_project_window_surfaces(_project_with(*[_window_with_type(*names) for names in windows]))

    connection.xl.warn.assert_not_called()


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
    (warning,) = connection.xl.warn.call_args.args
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
