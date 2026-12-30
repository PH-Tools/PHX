"""The cells of the hot water tanks on 'DHW+Distribution', in each PHPP version.

Also the tanks that an earlier export left in a column that was not just written (#474).
"""

import copy

import pytest

from PHX.model.enums.hvac import PhxHotWaterTankType
from PHX.model.hvac.water import PhxHotWaterTank
from PHX.PHPP.phpp_model.hot_water_tank import TankInput
from PHX.PHPP.sheet_io.io_hot_water import HotWater
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.private_templates import load_fake_workbook, load_formulas, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, cell_name

# -- The label of each input, in column E of the worksheet
LABELS = {
    "tank_type": "Selection of storage tank",
    "standby_losses": "Heat loss rate",
    "storage_capacity": "Storage volume",
    "standby_fraction": "Standby fraction",
    "tank_location": "Location of storage tank",
    "water_temp": "Manual entry of storage temperature",
}
# -- How column H of the worksheet writes each unit of the shape files.
PHPP_UNITS = {"W/K": "W/K", "BTU/HR-F": "BTU/hr.°F", "L": "litre", "GA": "gallons", "C": "°C", "F": "°F"}


def _tank(_volume: float) -> PhxHotWaterTank:
    tank = PhxHotWaterTank()
    tank.quantity = 1
    tank.params.tank_type = PhxHotWaterTankType.DHW_ONLY
    tank.params.in_conditioned_space = False
    tank.params.standby_losses = 4.0
    tank.params.storage_capacity = _volume
    tank.params.standby_fraction = 0.3
    tank.params.water_temp = 55.0
    return tank


def _export(_book: FakeXLFramework, _shape_filename: str, _count: int, *, clear_stale: bool = False) -> list[str]:
    """Write this many tanks and return the warnings."""
    warnings: list[str] = []
    shape = load_shape(_shape_filename).DHW
    hot_water = HotWater(XLConnection(xl_framework=_book, output=lambda _: None, warn=warnings.append), shape)
    hot_water.write_tanks(
        [TankInput(shape, _tank(200.0 * i), i) for i in range(1, _count + 1)], clear_stale=clear_stale
    )
    return warnings


def _write_two_tanks(_book: FakeXLFramework, _shape_filename: str) -> dict[str, object]:
    """Return {cell: value} of the cells that were written."""
    _export(_book, _shape_filename, 2)
    return _book.written_state()[load_shape(_shape_filename).DHW.name]


def _book_without_tanks(_shape_filename: str) -> FakeXLFramework:
    """The tank cells of an empty PHPP: only the type and the location hold a text."""
    shape = load_shape(_shape_filename).DHW
    first_row, rows = shape.tanks.entry_row_start, shape.tanks.input_rows
    texts = {rows.tank_type.row: "0-No storage tank", rows.tank_location.row: "1-Inside"}
    seed = {f"{column}{first_row + row}": text for column in "JMP" for row, text in texts.items()}
    return FakeXLFramework([shape.name], seed={shape.name: seed})


def _cells(_book: FakeXLFramework, _shape_filename: str) -> dict[tuple[int, int], object]:
    """Every cell of the worksheet that is not blank."""
    sheet = _book.books.active.sheets[load_shape(_shape_filename).DHW.name]
    return {key: value for key, value in sheet.cells.items() if value is not None}


def _assert_a_shorter_export_can_be_cleared(_empty: FakeXLFramework, _shape_filename: str) -> None:
    for n_left, stale in ((0, "J, M"), (1, "M")):
        new, reused = copy.deepcopy(_empty), copy.deepcopy(_empty)
        assert _export(new, _shape_filename, n_left) == []
        assert _export(reused, _shape_filename, 2) == []
        before = _cells(reused, _shape_filename)

        (warning,) = _export(reused, _shape_filename, n_left)
        assert f"stale columns {stale}." in warning
        assert _cells(reused, _shape_filename) == before

        assert len(_export(reused, _shape_filename, n_left, clear_stale=True)) == 1
        assert _cells(reused, _shape_filename) == _cells(new, _shape_filename)
        assert _export(reused, _shape_filename, n_left) == []


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_each_tank_value_goes_to_its_own_row_in_the_right_unit(shape_filename: str) -> None:
    written = _write_two_tanks(FakeXLFramework([load_shape(shape_filename).DHW.name]), shape_filename)

    rows = (186, 191, 192, 193, 195, 198) if shape_filename.startswith("EN_9") else (191, 196, 197, 198, 200, 203)
    losses, volume, temperature = (7.582536, 52.834410, 131.0) if "IP" in shape_filename else (4.0, 200.0, 55.0)
    assert written == {
        f"{column}{row}": pytest.approx(value) if isinstance(value, float) else value
        for column, tank_volume in (("J", volume), ("M", 2 * volume))
        for row, value in zip(rows, ("2-DHW only", losses, tank_volume, 0.3, "2-Outside", temperature), strict=True)
    }


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_the_tank_rows_are_the_rows_with_those_labels_in_the_workbook(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename).DHW
    tanks, book = shape.tanks, load_fake_workbook(path, {shape.name})
    cells = book.books.active.sheets[shape.name]
    for name, label in LABELS.items():
        item = getattr(tanks.input_rows, name)
        row = tanks.entry_row_start + item.row
        assert str(cells.range(f"E{row}").value).startswith(label), f"{name}: row {row}"
        if name in ("standby_losses", "storage_capacity", "water_temp"):
            assert cells.range(f"H{row}").value == PHPP_UNITS[str(item.unit)], f"{name}: row {row}"

    # -- The two titles that the shape file names are above the first row
    for column, text in (
        (tanks.locator_col_header, tanks.locator_string_header),
        (tanks.locator_col_entry, tanks.locator_string_entry),
    ):
        titles = cells.range(f"{column}{tanks.entry_row_start - 5}:{column}{tanks.entry_row_start}").value
        assert text in titles, f"'{text}' is not in {titles}"

    assert set(_write_two_tanks(book, shape_filename)).isdisjoint(load_formulas(path, shape.name))


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_fewer_tanks_warn_and_are_cleared_only_if_asked(shape_filename: str) -> None:
    _assert_a_shorter_export_can_be_cleared(_book_without_tanks(shape_filename), shape_filename)


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_a_cleared_tank_column_is_as_in_the_blank_workbook(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    name = load_shape(shape_filename).DHW.name
    book = load_fake_workbook(path, {name})
    _assert_a_shorter_export_can_be_cleared(book, shape_filename)

    # -- The comparison above does not see a formula with no saved value, so check the addresses too
    _export(book, shape_filename, 2)
    _export(book, shape_filename, 0, clear_stale=True)
    cleared = {cell_name(*key) for key in book.books.active.sheets[name].cleared}
    assert (set(book.written_state()[name]) | cleared).isdisjoint(load_formulas(path, name))


def test_only_a_filled_tank_column_is_stale() -> None:
    book = _book_without_tanks("EN_10_6.json")
    sheet = book.books.active.sheets[load_shape("EN_10_6.json").DHW.name]

    sheet.range("P191").value, sheet.range("P196").value = "1-Heating", 3.0
    assert _export(book, "EN_10_6.json", 0, clear_stale=True) == [], "the buffer tank is the user's own"
    assert sheet.range("P196").value == 3.0

    sheet.range("J191").value = None
    assert _export(book, "EN_10_6.json", 0) == [], "no type is no tank"

    for cell, value in (("J191", "2-DHW only"), ("M197", 200.0)):
        sheet.range(cell).value = value
        (warning,) = _export(book, "EN_10_6.json", 0, clear_stale=True)
        assert f"stale columns {cell[0]}." in warning


def test_a_tank_typed_in_between_two_exports_on_one_connection_is_found() -> None:
    book, warnings = _book_without_tanks("EN_10_6.json"), []
    shape = load_shape("EN_10_6.json").DHW
    hot_water = HotWater(XLConnection(xl_framework=book, output=lambda _: None, warn=warnings.append), shape)
    hot_water.write_tanks([])
    assert warnings == []

    book.books.active.sheets[shape.name].range("M191").value = "2-DHW only"
    hot_water.write_tanks([])
    assert "stale columns M." in warnings[0]
