# -*- Python Version: 3.10 -*-

"""Capacity tests for the 'Areas', 'Windows' and 'Shading' entry blocks (see also the 'Addl vent' ones)."""

from collections.abc import Callable
from dataclasses import dataclass

import pytest

from PHX.PHPP.phpp_localization.shape_model import PhppShape
from PHX.PHPP.sheet_io._row_capacity import find_last_numbered_row
from PHX.PHPP.sheet_io.io_areas import Areas
from PHX.PHPP.sheet_io.io_exceptions import ResolveComponentIDException
from PHX.PHPP.sheet_io.io_shading import Shading
from PHX.PHPP.sheet_io.io_windows import Windows
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import XlItem
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, parse_cell

FIRST_ROW = 210


@dataclass
class SyntheticRow:
    value: int

    # -- The 'Shading' writer reads the two methods below.
    @property
    def values(self) -> dict[str, int]:
        return {"r_other_winter": self.value, "r_other_summer": self.value}

    def reveal_from_earlier_export(self, _cells) -> set[str]:
        return set()

    def create_xl_items(self, _sheet_name: str, _row_num: int, _leave=()) -> list[XlItem]:
        return [XlItem(_sheet_name, f"BZ{_row_num}", self.value)]


def _numbered_block(_rows, _capacity: int) -> dict[str, object]:
    """A header, then rows numbered from 1, then the label PHPP puts straight below them."""
    seed: dict[str, object] = {f"{_rows.locator_col_header}{FIRST_ROW - 5}": _rows.locator_string_header}
    seed |= {f"{_rows.locator_col_entry}{FIRST_ROW + i}": float(i + 1) for i in range(_capacity)}
    seed[f"{_rows.locator_col_entry}{FIRST_ROW + _capacity}"] = "end"
    return seed


def _marked_block(_rows, _rows_end, _capacity: int, _marker_offset: int) -> dict[str, object]:
    return {
        f"{_rows.locator_col_entry}{FIRST_ROW - 2}": _rows.locator_string_entry,
        f"{_rows_end.locator_col_entry}{FIRST_ROW + _capacity - 1 + _marker_offset}": _rows_end.locator_string_entry,
    }


@dataclass
class Section:
    sheet: Callable[[PhppShape], str]
    seed: Callable[[PhppShape, int], dict[str, object]]
    write: Callable[[XLConnection, PhppShape, list[SyntheticRow]], None]
    warning: str


def _write_surfaces(_xl: XLConnection, _shape: PhppShape, _rows: list[SyntheticRow]) -> None:
    areas = Areas(_xl, _shape.AREAS)
    # -- The header search for surfaces covers rows 1 to 100; this block sits lower to use one layout for all.
    areas.surfaces._section_header_row = FIRST_ROW - 5
    areas.write_surfaces(_rows)  # type: ignore[arg-type]


SECTIONS = {
    "surfaces": Section(
        lambda s: s.AREAS.name,
        lambda s, n: _numbered_block(s.AREAS.surface_rows, n),
        _write_surfaces,
        "PHPPAreasCapacityWarning: worksheet 'Areas' section 'Surfaces'",
    ),
    "thermal-bridges": Section(
        lambda s: s.AREAS.name,
        lambda s, n: _numbered_block(s.AREAS.thermal_bridge_rows, n),
        lambda xl, s, rows: Areas(xl, s.AREAS).write_thermal_bridges(rows),  # type: ignore[arg-type]
        "PHPPAreasCapacityWarning: worksheet 'Areas' section 'Thermal bridges'",
    ),
    "windows": Section(
        lambda s: s.WINDOWS.name,
        lambda s, n: _marked_block(s.WINDOWS.window_rows, s.WINDOWS.window_rows_end, n, 3),
        lambda xl, s, rows: Windows(xl, s.WINDOWS).write_windows(rows),  # type: ignore[arg-type]
        "PHPPWindowsCapacityWarning: worksheet 'Windows' section 'Windows'",
    ),
    "shading": Section(
        lambda s: s.SHADING.name,
        lambda s, n: _marked_block(s.SHADING.shading_rows, s.SHADING.shading_rows_end, n, 2),
        lambda xl, s, rows: Shading(xl, s.SHADING).write_shading(rows),  # type: ignore[arg-type]
        "PHPPShadingCapacityWarning: worksheet 'Shading' section 'Shading'",
    ),
}


def _export(_section: Section, _shape: PhppShape, _capacity: int, _n_rows: int) -> tuple[list[int], list[str]]:
    """Write '_n_rows' to a block with '_capacity' rows; return the rows written to and the warnings."""
    sheet = _section.sheet(_shape)
    fake_xl = FakeXLFramework(sheet_names=[sheet], seed={sheet: _section.seed(_shape, _capacity)})
    outputs: list[str] = []
    xl = XLConnection(xl_framework=fake_xl, output=outputs.append)
    _section.write(xl, _shape, [SyntheticRow(i) for i in range(_n_rows)])
    cells = fake_xl.written_state().get(sheet, {})
    written = sorted(parse_cell(address)[1] for address, value in cells.items() if value is not None)
    return written, [message for message in outputs if "Warning" in message]


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
@pytest.mark.parametrize("section", SECTIONS.values(), ids=SECTIONS)
def test_rows_that_fit_exactly_are_all_written(section: Section, shape_filename: str) -> None:
    written, warnings = _export(section, load_shape(shape_filename), _capacity=6, _n_rows=6)

    assert written == list(range(FIRST_ROW, FIRST_ROW + 6))
    assert warnings == []


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
@pytest.mark.parametrize("section", SECTIONS.values(), ids=SECTIONS)
def test_one_row_too_many_is_left_out_with_a_warning(section: Section, shape_filename: str) -> None:
    written, warnings = _export(section, load_shape(shape_filename), _capacity=6, _n_rows=7)

    assert written == list(range(FIRST_ROW, FIRST_ROW + 6))
    assert len(warnings) == 1
    assert section.warning in warnings[0]
    assert "7 entries but capacity is 6" in warnings[0]


@pytest.mark.parametrize("section", SECTIONS.values(), ids=SECTIONS)
def test_a_block_the_user_extended_past_one_read_is_used_in_full(section: Section) -> None:
    written, warnings = _export(section, load_shape(), _capacity=620, _n_rows=621)

    assert (written[0], written[-1], len(written)) == (FIRST_ROW, FIRST_ROW + 619, 620)
    assert "621 entries but capacity is 620" in warnings[0]


@pytest.mark.parametrize("section", SECTIONS.values(), ids=SECTIONS)
def test_nothing_to_write_leaves_the_worksheet_untouched(section: Section) -> None:
    assert _export(section, load_shape(), _capacity=6, _n_rows=0) == ([], [])


def test_a_numbered_block_with_no_end_is_an_error() -> None:
    fake_xl = FakeXLFramework(sheet_names=["Areas"], seed={"Areas": {f"K{row}": 1.0 for row in range(1, 10_600)}})
    with pytest.raises(Exception, match="last numbered row below K41 on the 'Areas'"):
        find_last_numbered_row(XLConnection(xl_framework=fake_xl), "Areas", "K", 41)


@pytest.mark.parametrize("section", ["windows", "shading"])
def test_an_end_marker_above_the_first_row_is_an_error_and_writes_nothing(section: str) -> None:
    with pytest.raises(ValueError, match="ends above its first entry row"):
        _export(SECTIONS[section], load_shape(), _capacity=0, _n_rows=3)


def _areas_with_numbered_rows(_count: int) -> Areas:
    shape = load_shape().AREAS
    fake_xl = FakeXLFramework([shape.name], seed={shape.name: _numbered_block(shape.surface_rows, _count)})
    areas = Areas(XLConnection(xl_framework=fake_xl), shape)
    areas.surfaces._section_header_row = FIRST_ROW - 5
    return areas


def test_surfaces_with_one_name_have_the_phpp_id_of_their_own_row() -> None:
    surfaces = _areas_with_numbered_rows(3).surfaces

    assert surfaces.get_phpp_ids_in_row_order(["Roof", "Wall", "Wall", "Too many"]) == ["1-Roof", "2-Wall", "3-Wall"]
    assert surfaces.get_phpp_ids_in_row_order([]) == []


def test_a_surface_row_without_a_number_is_an_error() -> None:
    areas = _areas_with_numbered_rows(3)
    assert areas.surfaces.row_capacity == 3
    id_column = areas.shape.surface_rows.locator_col_entry
    areas.xl.wb.sheets[areas.shape.name].range(f"{id_column}{FIRST_ROW + 1}").value = None

    with pytest.raises(ResolveComponentIDException, match=f"{id_column}{FIRST_ROW + 1}"):
        areas.surfaces.get_phpp_ids_in_row_order(["Roof", "Wall"])


def test_the_last_surface_of_an_extended_block_can_be_looked_up_and_listed() -> None:
    shape = load_shape().AREAS
    seed = _numbered_block(shape.surface_rows, 620)
    seed[f"{shape.surface_rows.inputs.description.column}{FIRST_ROW + 619}"] = "Last Wall"
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    areas = Areas(XLConnection(xl_framework=fake_xl), shape)
    areas.surfaces._section_header_row = FIRST_ROW - 5

    assert areas.surfaces.get_surface_phpp_id_by_name("Last Wall") == "620-Last Wall"
    assert [row for row, _ in areas.surfaces.all_surface_rows][-1] == FIRST_ROW + 619
