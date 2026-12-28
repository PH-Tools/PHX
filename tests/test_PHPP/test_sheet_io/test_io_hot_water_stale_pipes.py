"""Hot water pipes that an earlier export left in the columns after the ones just written (#473)."""

from collections.abc import Callable

import pytest

from PHX.model.hvac.piping import PhxHotWaterPipingMaterial, PhxPipeSegment
from PHX.PHPP.phpp_model.hot_water_piping import BranchPipingInput, RecircPipingInput
from PHX.PHPP.sheet_io.io_exceptions import PipeHeaderNotFoundException
from PHX.PHPP.sheet_io.io_hot_water import HotWater
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.private_templates import load_fake_workbook, load_formulas, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

HEADER_ROWS = {"recirc_piping": 146, "branch_piping": 168}
# -- The inputs that hold a formula or a default in an unused column of the template
KEPT_FIELDS = {"water_temp", "daily_period", "num_taps"}


def _workbook() -> FakeXLFramework:
    shape = load_shape().DHW
    sections = [(getattr(shape, name), row) for name, row in HEADER_ROWS.items()]
    seed = {f"{section.locator_col_entry}{row}": section.locator_string_entry for section, row in sections}
    return FakeXLFramework([shape.name], seed={shape.name: seed})


def _export(_book: FakeXLFramework, _section: str, _count: int, _clear_stale: bool = False) -> list[str]:
    """Write this many pipe groups and return the warnings."""
    warnings: list[str] = []
    shape = load_shape().DHW
    hot_water = HotWater(XLConnection(xl_framework=_book, output=lambda _: None, warn=warnings.append), shape)
    pipes = [[PhxPipeSegment.from_length("", i + 1.0, PhxHotWaterPipingMaterial.COPPER_K, 0.02)] for i in range(_count)]
    for [segment] in pipes:
        segment.insulation_reflective = True
    if _section == "recirc_piping":
        hot_water.write_recirc_piping(
            [RecircPipingInput(shape, pipe, i) for i, pipe in enumerate(pipes)], clear_stale=_clear_stale
        )
    else:
        hot_water.write_branch_piping(
            [BranchPipingInput(shape, pipe, i, 1) for i, pipe in enumerate(pipes)], clear_stale=_clear_stale
        )
    return warnings


def _cells(_book: FakeXLFramework, _section: str, _use_field: Callable[[str], bool]) -> dict[str, object]:
    """The input cells of the five pipe columns, for the chosen fields."""
    shape = load_shape().DHW
    offsets = getattr(shape, _section).input_rows_offset
    sheet = _book.books.active.sheets[shape.name]
    rows = {
        name: HEADER_ROWS[_section] + getattr(getattr(offsets, name), "row", getattr(offsets, name))
        for name in type(offsets).model_fields
        if _use_field(name)
    }
    return {f"{name} {col}": sheet.range(f"{col}{row}").value for name, row in rows.items() for col in "JKLMN"}


@pytest.mark.parametrize("n_left", [0, 1])
@pytest.mark.parametrize("section", HEADER_ROWS)
def test_fewer_pipes_warn_and_are_cleared_only_if_asked(section: str, n_left: int) -> None:
    book = _workbook()
    assert _export(book, section, 3) == []
    before = _cells(book, section, lambda _: True)
    stale = ", ".join("JKL"[n_left:])

    (warning,) = _export(book, section, n_left)
    assert f"stale columns {stale}." in warning
    assert _cells(book, section, lambda _: True) == before

    assert len(_export(book, section, n_left, _clear_stale=True)) == 1
    after = _cells(book, section, lambda _: True)
    cleared = {cell for cell in before if cell[-1] in "JKL"[n_left:] and cell.split()[0] not in KEPT_FIELDS}
    assert cleared and all(before[cell] is not None for cell in cleared)
    assert after == {cell: None if cell in cleared else value for cell, value in before.items()}
    assert _export(book, section, n_left) == []


def test_the_columns_that_were_written_count_and_not_the_number_of_pipes() -> None:
    shape, book, warnings = load_shape().DHW, _workbook(), []
    _export(book, "recirc_piping", 1)
    hot_water = HotWater(XLConnection(xl_framework=book, output=lambda _: None, warn=warnings.append), shape)
    empty, pipe = ([PhxPipeSegment.from_length("", m, PhxHotWaterPipingMaterial.COPPER_K, 0.02)] for m in (0.0, 4.0))

    hot_water.write_recirc_piping(
        [RecircPipingInput(shape, empty, 0), RecircPipingInput(shape, pipe, 1)], clear_stale=True
    )

    lengths = _cells(book, "recirc_piping", lambda name: name == "total_length")
    assert list(lengths.values()) == [None, 4.0, None, None, None]
    assert "stale columns J." in warnings[0]


@pytest.mark.parametrize("section", HEADER_ROWS)
def test_a_missing_header_is_an_error_only_if_there_are_pipes_to_write(section: str) -> None:
    name = load_shape().DHW.name

    assert _export(FakeXLFramework([name]), section, 0, _clear_stale=True) == []
    with pytest.raises(PipeHeaderNotFoundException):
        _export(FakeXLFramework([name]), section, 1)


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_the_cells_that_are_cleared_are_blank_in_the_template(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")
    shape = load_shape(shape_filename).DHW
    book, formulas = load_fake_workbook(path, {shape.name}), load_formulas(path, shape.name)
    warnings: list[str] = []
    hot_water = HotWater(XLConnection(xl_framework=book, output=lambda _: None, warn=warnings.append), shape)

    for section, header_row in (
        (shape.recirc_piping, hot_water.dhw_piping.recirc_piping.header_row),
        (shape.branch_piping, hot_water.dhw_piping.branch_piping.header_row),
    ):
        offsets = section.input_rows_offset
        for name in set(type(offsets).model_fields) - KEPT_FIELDS:
            for column in "JKLMN":
                address = f"{column}{header_row + getattr(offsets, name).row}"
                assert book.books.active.sheets[shape.name].range(address).value is None, address
                assert address not in formulas

    hot_water.write_branch_piping([])
    hot_water.write_recirc_piping([])
    assert warnings == []
