# -*- Python Version: 3.10 -*-

"""A second, shorter export into the same 'Areas', 'Windows' or 'Shading' block (see also the Components
and 'Addl vent' ones)."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

from PHX.model import components, geometry
from PHX.PHPP.phpp_localization.shape_model import PhppShape
from PHX.PHPP.phpp_model.areas_surface import SurfaceRow
from PHX.PHPP.phpp_model.areas_thermal_bridges import ThermalBridgeRow
from PHX.PHPP.phpp_model.shading_rows import ShadingRow
from PHX.PHPP.phpp_model.version import PHPPVersion
from PHX.PHPP.phpp_model.windows_rows import WindowRow
from PHX.PHPP.sheet_io.io_areas import Areas
from PHX.PHPP.sheet_io.io_shading import Shading
from PHX.PHPP.sheet_io.io_windows import Windows
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_phpp_app_window_shading import _aperture_element, _rect_polygon
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_PHPP.test_sheet_io.test_io_entry_block_capacity import FIRST_ROW, _marked_block, _numbered_block
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

CAPACITY = 8
PSI_FIELDS = ("psi_i_left", "psi_i_right", "psi_i_bottom", "psi_i_top")
# -- Written out here, not read from the shape files, so that a wrong value in a shape file fails too.
SHAPES_WITH_A_PSI_SELECTOR = {"EN_10_3.json", "EN_10_4A.json", "EN_10_6.json", "EN_10_6IP.json"}


@dataclass
class Section:
    sheet: Callable[[PhppShape], str]
    seed: Callable[[PhppShape], dict[str, object]]
    rows: Callable[[PhppShape, int], list[Any]]
    write: Callable[[XLConnection, PhppShape, list[Any], dict[str, bool]], None]


def _set_corners(_polygon: geometry.PhxPolygonRectangular) -> geometry.PhxPolygonRectangular:
    corners = ("vertix_upper_left", "vertix_lower_left", "vertix_lower_right", "vertix_upper_right")
    for corner, (x, y) in zip(corners, ((0, 1), (0, 0), (1, 0), (1, 1)), strict=True):
        setattr(_polygon, corner, geometry.PhxVertix(x, y, 0))
    return _polygon


def _surface_rows(_shape: PhppShape, _count: int) -> list[Any]:
    return [
        SurfaceRow(
            _shape.AREAS,
            _set_corners(_rect_polygon(f"Wall {i}")),
            components.PhxComponentOpaque(),
            "01ud-Wall",
            PHPPVersion("10", "6", "EN"),
        )
        for i in range(_count)
    ]


def _thermal_bridge_rows(_shape: PhppShape, _count: int) -> list[Any]:
    rows = []
    for i in range(_count):
        thermal_bridge = components.PhxComponentThermalBridge()
        thermal_bridge.display_name, thermal_bridge.length = f"TB {i}", 1.0 + i
        rows.append(ThermalBridgeRow(_shape.AREAS, thermal_bridge))
    return rows


def _window_rows(_shape: PhppShape, _count: int) -> list[Any]:
    elements = [_aperture_element(_polygon_name=f"W{i}") for i in range(_count)]
    for element in elements:
        _set_corners(element.polygon)
    return [WindowRow(_shape.WINDOWS, e.polygon, e, "1-Wall", "01ud-F", "01ud-G", "a-Type") for e in elements]


def _shading_rows(_shape: PhppShape, _count: int) -> list[Any]:
    dimensions = components.PhxApertureShadingDimensions()
    dimensions.h_hori, dimensions.d_hori, dimensions.o_over, dimensions.d_over = 1.0, 2.0, 3.0, 4.0
    return [ShadingRow(_shape.SHADING, dimensions, 0.5, 0.25) for _ in range(_count)]


def _write_surfaces(_xl: XLConnection, _shape: PhppShape, _rows: list[Any], _kwargs: dict[str, bool]) -> None:
    areas = Areas(_xl, _shape.AREAS)
    areas.surfaces._section_header_row = FIRST_ROW - 5
    areas.write_surfaces(_rows, **_kwargs)


def _windows_seed(_shape: PhppShape) -> dict[str, object]:
    seed = _marked_block(_shape.WINDOWS.window_rows, _shape.WINDOWS.window_rows_end, CAPACITY, 3)
    if _shape in [load_shape(name) for name in SHAPES_WITH_A_PSI_SELECTOR]:
        for field in PSI_FIELDS:
            column = getattr(_shape.WINDOWS.window_rows.inputs, field).column
            seed |= {f"{column}{row}": 1.0 for row in range(FIRST_ROW, FIRST_ROW + CAPACITY)}
    return seed


def _with_formulas(_seed: dict[str, object], _inputs: Any, *_fields: str) -> dict[str, object]:
    """Fill the columns that PHPP calculates: a clear must leave them alone."""
    columns = [getattr(_inputs, field).column for field in _fields]
    rows = range(FIRST_ROW, FIRST_ROW + CAPACITY)
    return _seed | {f"{column}{row}": "FORMULA" for column in columns if column for row in rows}


SECTIONS = {
    "surfaces": Section(
        lambda s: s.AREAS.name,
        lambda s: _numbered_block(s.AREAS.surface_rows, CAPACITY),
        _surface_rows,
        _write_surfaces,
    ),
    "thermal-bridges": Section(
        lambda s: s.AREAS.name,
        lambda s: _numbered_block(s.AREAS.thermal_bridge_rows, CAPACITY),
        _thermal_bridge_rows,
        lambda xl, s, rows, kwargs: Areas(xl, s.AREAS).write_thermal_bridges(rows, **kwargs),
    ),
    "windows": Section(
        lambda s: s.WINDOWS.name,
        lambda s: _with_formulas(
            _windows_seed(s),
            s.WINDOWS.window_rows.inputs,
            *("orientation_angle", "vertical_angle", "orientation_label", "window_area", "glazing_area"),
            *("glazing_fraction", "u_w", "u_w_installed", "comfort_exempt", "comfort_temp"),
        ),
        _window_rows,
        lambda xl, s, rows, kwargs: Windows(xl, s.WINDOWS).write_windows(rows, **kwargs),
    ),
    "shading": Section(
        lambda s: s.SHADING.name,
        lambda s: _marked_block(s.SHADING.shading_rows, s.SHADING.shading_rows_end, CAPACITY, 2),
        _shading_rows,
        lambda xl, s, rows, kwargs: Shading(xl, s.SHADING).write_shading(rows, **kwargs),
    ),
}


def _workbook(_section: Section, _shape: PhppShape) -> FakeXLFramework:
    sheet = _section.sheet(_shape)
    return FakeXLFramework(sheet_names=[sheet], seed={sheet: _section.seed(_shape)})


def _export(_section: Section, _shape: PhppShape, _book: FakeXLFramework, _count: int, **_kwargs: bool) -> list[str]:
    """Write '_count' rows with a new connection, as a new export does. Return the warnings."""
    messages: list[str] = []
    xl = XLConnection(xl_framework=_book, output=messages.append)
    _section.write(xl, _shape, _section.rows(_shape, _count), _kwargs)
    return [message for message in messages if "leftover entries from a previous export" in message]


def _cells(_section: Section, _shape: PhppShape, _book: FakeXLFramework) -> dict[tuple[int, int], Any]:
    return _book.books.active.sheets[_section.sheet(_shape)].cells


each_shape = pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
each_section = pytest.mark.parametrize("section", SECTIONS.values(), ids=SECTIONS)


@each_shape
@each_section
@pytest.mark.parametrize("second_count", [2, 0], ids=["shorter", "empty"])
def test_a_shorter_export_with_clear_stale_leaves_what_a_first_export_would(
    section: Section, shape_filename: str, second_count: int
) -> None:
    shape = load_shape(shape_filename)
    reused, new = _workbook(section, shape), _workbook(section, shape)

    _export(section, shape, reused, 5)
    assert _cells(section, shape, reused) != _cells(section, shape, new)
    _export(section, shape, reused, second_count, clear_stale=True)
    _export(section, shape, new, second_count)

    assert _cells(section, shape, reused) == _cells(section, shape, new)


@each_shape
@each_section
def test_a_shorter_export_warns_and_clears_nothing_by_default(section: Section, shape_filename: str) -> None:
    shape = load_shape(shape_filename)
    book = _workbook(section, shape)
    _export(section, shape, book, 5)
    before = dict(_cells(section, shape, book))

    (warning,) = _export(section, shape, book, 2)

    assert f"'{section.sheet(shape)}' worksheet" in warning
    assert f"rows {FIRST_ROW + 2}, {FIRST_ROW + 3}, {FIRST_ROW + 4}" in warning
    after = _cells(section, shape, book)
    assert {key: value for key, value in after.items() if key[1] >= FIRST_ROW + 2} == {
        key: value for key, value in before.items() if key[1] >= FIRST_ROW + 2
    }


@each_shape
@each_section
def test_an_export_into_a_blank_block_gives_no_stale_row_warning(section: Section, shape_filename: str) -> None:
    shape = load_shape(shape_filename)
    assert _export(section, shape, _workbook(section, shape), 2, clear_stale=True) == []


def test_shading_left_without_its_seasonal_factors_is_still_stale() -> None:
    # -- PHX always writes the two factors, but a row typed by hand can hold the dimensions alone.
    section, shape = SECTIONS["shading"], load_shape()
    book = _workbook(section, shape)
    inputs = shape.SHADING.shading_rows.inputs
    cells = book.books.active.sheets[shape.SHADING.name]
    cells.range(f"{inputs.d_over.column}{FIRST_ROW + 3}").value = 1.5
    cells.range(f"{inputs.temp_z.column}{FIRST_ROW + 3}").value = 0.3

    (warning,) = _export(section, shape, book, 1, clear_stale=True)

    assert f"row {FIRST_ROW + 3}" in warning
    new = _workbook(section, shape)
    _export(section, shape, new, 1)
    assert _cells(section, shape, book) == _cells(section, shape, new)


def test_a_surface_that_moved_up_is_looked_up_again() -> None:
    shape = load_shape()
    areas = Areas(XLConnection(xl_framework=_workbook(SECTIONS["surfaces"], shape)), shape.AREAS)
    areas.surfaces._section_header_row = FIRST_ROW - 5
    rows = _surface_rows(shape, 2)

    areas.write_surfaces(rows, clear_stale=True)
    assert areas.surfaces.get_surface_phpp_id_by_name("Wall 1", _use_cache=True) == "2-Wall 1"
    areas.write_surfaces(rows[1:], clear_stale=True)
    assert areas.surfaces.get_surface_phpp_id_by_name("Wall 1", _use_cache=True) == "1-Wall 1"
