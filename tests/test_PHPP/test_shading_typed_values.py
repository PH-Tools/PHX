# -*- Python Version: 3.10 -*-

"""What a second export does with values on the 'Shading' worksheet that the model does not have.

PHPP keeps a window and its shading on matching rows, and the rows move when the model changes. A value typed by
hand stays only while its row holds the same window.

See: https://github.com/PH-Tools/PHX/issues/465
"""

import copy
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch

import pytest

from PHX.model import components, geometry
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_localization.shape_model import PhppShape
from PHX.PHPP.sheet_io.io_shading import Shading
from PHX.PHPP.sheet_io.io_windows import Windows
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_phpp_app_window_shading import _aperture_element, _project_with
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

WINDOWS_ROW, SHADING_ROW = 12, 32
Window = components.PhxApertureElement


def _window(_name: str, _wall: str = "South", _width: float = 1.0) -> Window:
    window = _aperture_element(_name, _name)
    window.host.host.display_name = _wall
    window.host.install_depth = 0.2
    window.polygon.vertix_upper_left = geometry.PhxVertix(0, 1, 0)
    window.polygon.vertix_lower_left = geometry.PhxVertix(0, 0, 0)
    window.polygon.vertix_lower_right = geometry.PhxVertix(_width, 0, 0)
    window.polygon.vertix_upper_right = geometry.PhxVertix(_width, 1, 0)
    return window


class Workbook:
    """The 'Windows' and 'Shading' worksheets of one PHPP, which several exports write to."""

    def __init__(self, _shape: PhppShape) -> None:
        windows, shading = _shape.WINDOWS, _shape.SHADING
        self.shape = _shape
        self.book = FakeXLFramework(
            sheet_names=[windows.name, shading.name],
            seed={
                windows.name: {
                    f"{windows.window_rows.locator_col_entry}10": windows.window_rows.locator_string_entry,
                    f"{windows.window_rows_end.locator_col_entry}24": windows.window_rows_end.locator_string_entry,
                },
                shading.name: {
                    f"{shading.shading_rows.locator_col_entry}30": shading.shading_rows.locator_string_entry,
                    f"{shading.shading_rows_end.locator_col_entry}43": shading.shading_rows_end.locator_string_entry,
                },
            },
        )

    def cell(self, _field: str, _index: int) -> Any:
        column = getattr(self.shape.SHADING.shading_rows.inputs, _field).column
        return self.book.books.active.sheets[self.shape.SHADING.name].range(f"{column}{SHADING_ROW + _index}")

    def export(self, *_windows: Window, first_surface: int = 1, clear_stale: bool = False) -> list[str]:
        """Write the windows as a new export does. Return the warnings."""
        warnings: list[str] = []
        connection = object.__new__(PHPPConnection)
        connection.shape = self.shape
        connection.xl = XLConnection(xl_framework=self.book, warn=warnings.append)
        connection.variants = SimpleNamespace(write_window_types=Mock(return_value={}))
        connection.areas = SimpleNamespace(
            surfaces=SimpleNamespace(
                row_capacity=100,
                get_phpp_ids_in_row_order=lambda names: [f"{i}-{n}" for i, n in enumerate(names, start=first_surface)],
            )
        )
        connection.components = SimpleNamespace(
            frames=None, glazings=None, get_phpp_ids_in_row_order=lambda _, names: [f"01ud-{name}" for name in names]
        )
        connection.windows = Windows(connection.xl, self.shape.WINDOWS)
        connection.shading = Shading(connection.xl, self.shape.SHADING)

        phx_project = _project_with(*_windows)
        for component in phx_project.variants[0].building.opaque_components:
            component.polygons[0].display_name = component.display_name
        connection.write_project_window_surfaces(phx_project, clear_stale=clear_stale)
        connection.write_project_window_shading(phx_project, clear_stale=clear_stale)
        return [warning for warning in warnings if "PHPPShading" in warning]


@pytest.fixture
def workbook() -> Workbook:
    return Workbook(load_shape())


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_typed_values_survive_a_second_export_of_the_same_model(shape_filename: str) -> None:
    workbook = Workbook(load_shape(shape_filename))
    assert workbook.export(_window("W-1"), _window("W-2")) == []
    typed = {"h_hori": 9.0, "d_hori": 30.0, "r_other_summer": "=0.5*0.9", "temp_z": 0.3, "regulated": "x"}
    for field, value in typed.items():
        workbook.cell(field, 1).value = value

    [warning] = workbook.export(_window("W-1"), _window("W-2"))

    assert {field: workbook.cell(field, 1).value for field in typed} == typed
    assert "PHPPShadingKeptWarning" in warning and f"row {SHADING_ROW + 1}." in warning


def test_the_model_wins_where_it_has_a_value(workbook: Workbook) -> None:
    workbook.export(_window("W-1"))
    workbook.cell("r_other_winter", 0).value = 0.9
    window = _window("W-1")
    window.winter_shading_factor, window.summer_shading_factor = 0.6, 0.5
    workbook.export(window)
    assert workbook.cell("r_other_winter", 0).value == 0.6


SOUTH = _window("W-5")
TWO_SIZES = [_window("W-5"), _window("W-5", _width=2.0)]
THREE_EQUAL = [_window("W-5"), _window("W-5"), _window("W-5")]


@pytest.mark.parametrize(
    "before, after, row, stays",
    [
        ([SOUTH], [_window("W-5", _width=1.4)], 0, True),
        (THREE_EQUAL, THREE_EQUAL, 1, True),
        (TWO_SIZES, TWO_SIZES, 1, True),
        ([SOUTH], [_window("W-1"), SOUTH], 0, False),
        ([SOUTH], [_window("W-5", _wall="North")], 0, False),
        (TWO_SIZES, TWO_SIZES[::-1], 0, False),
        (THREE_EQUAL, THREE_EQUAL[1:], 0, False),
        ([SOUTH], [SOUTH, _window("W-5", _width=2.0)], 0, False),
    ],
    ids=[
        "new size",
        "equal windows",
        "one name, two sizes",
        "a window was added above",
        "same name in another wall",
        "same name, other order",
        "one of three equal windows is gone",
        "a second window with the same name",
    ],
)
def test_typed_values_stay_only_with_their_window(workbook: Workbook, before, after, row: int, stays: bool) -> None:
    workbook.export(*copy.deepcopy(before))
    for field in ("h_hori", "d_hori", "temp_z"):
        workbook.cell(field, row).value = 9.0

    [warning] = workbook.export(*copy.deepcopy(after))

    expected = 9.0 if stays else None
    assert [workbook.cell(field, row).value for field in ("h_hori", "d_hori", "temp_z")] == [expected] * 3
    assert ("PHPPShadingKeptWarning" if stays else "PHPPShadingEmptiedWarning") in warning
    assert f"row {SHADING_ROW + row}." in warning


@pytest.mark.parametrize("new_width, stays", [(1.0, True), (2.0, False)])
def test_with_a_new_number_of_the_host_surface_the_size_must_match(workbook: Workbook, new_width, stays) -> None:
    # -- The number changes when a surface is added. Two surfaces can also have one name.
    workbook.export(_window("W-1"))
    workbook.cell("r_other_winter", 0).value = 0.9
    workbook.export(_window("W-1", _width=new_width), first_surface=7)
    assert workbook.cell("r_other_winter", 0).value == (0.9 if stays else None)


def test_sun_protection_cells_that_look_empty_are_cleared_beside_another_window(workbook: Workbook) -> None:
    # -- A formula with an empty result reads back as None, so PHX cannot see it.
    workbook.export(_window("W-5"))
    sheet, inputs = workbook.shape.SHADING.name, workbook.shape.SHADING.shading_rows.inputs
    clear = Mock()
    with patch.object(XLConnection, "clear_range_data", clear):
        workbook.export(_window("W-5"))
        clear.assert_not_called()
        workbook.export(_window("W-1"))
    clear.assert_called_once_with(sheet, f"{inputs.temp_z.column}{SHADING_ROW}:{inputs.regulated.column}{SHADING_ROW}")


def _remove_the_overhang(_window: Window) -> None:
    _window.shading_dimensions.o_over = _window.shading_dimensions.d_over = None


@pytest.mark.parametrize("clear_stale", [False, True])
def test_a_value_removed_from_the_model_stays_until_clear_stale(workbook: Workbook, clear_stale: bool) -> None:
    # -- PHPP does not show who filled a cell, so PHX cannot tell its own old value from a typed one.
    window = _window("W-1")
    window.shading_dimensions.o_over, window.shading_dimensions.d_over = 1.5, 0.3
    assert workbook.export(window) == []
    _remove_the_overhang(window)

    [warning] = workbook.export(window, clear_stale=clear_stale)

    assert workbook.cell("o_over", 0).value == (None if clear_stale else 1.5)
    assert ("'clear_stale' is on" if clear_stale else "PHPPShadingKeptWarning") in warning


@pytest.mark.parametrize("shape_filename", ["EN_10_6.json", "EN_10_6IP.json"])
def test_factors_added_to_the_model_replace_the_reveal_of_the_earlier_export(shape_filename: str) -> None:
    # -- Such factors can already hold the reveal, and PHPP multiplies the two.
    workbook, window = Workbook(load_shape(shape_filename)), _window("W-1")
    workbook.export(window)
    assert workbook.cell("o_reveal", 0).value > 0
    window.winter_shading_factor, window.summer_shading_factor = 0.6, 0.5

    [warning] = workbook.export(window)
    assert "PHPPShadingRevealWarning" in warning and f"row {SHADING_ROW}," in warning
    assert [workbook.cell(field, 0).value for field in ("o_reveal", "d_reveal")] == [None, None]

    workbook.cell("o_reveal", 0).value, workbook.cell("d_reveal", 0).value = 9.0, 1.0  # -- typed by hand
    [warning] = workbook.export(window)
    assert "PHPPShadingKeptWarning" in warning
    assert [workbook.cell(field, 0).value for field in ("o_reveal", "d_reveal")] == [9.0, 1.0]


def _with(**_values: float) -> Callable[[Workbook], None]:
    def fill(_workbook: Workbook) -> None:
        for field, value in _values.items():
            _workbook.cell(field, 0).value = value

    return fill


@pytest.mark.parametrize(
    "fill, warns",
    [
        (_with(), True),
        (_with(r_other_winter=0.9), True),
        (_with(h_hori=5.0), True),
        (_with(r_other_winter=0.9, r_other_summer=0.8), False),
        (_with(h_hori=5.0, d_hori=20.0), False),
    ],
    ids=["nothing", "winter only", "half a pair", "both factors", "a horizon"],
)
def test_a_window_that_gets_the_default_factors_of_phpp_is_reported(workbook: Workbook, fill, warns: bool) -> None:
    window = _window("W-1")
    window.host.install_depth = 0.0
    workbook.export(window)
    fill(workbook)
    warnings = [warning for warning in workbook.export(window) if "PHPPShadingDefaultWarning" in warning]
    assert len(warnings) == warns
