"""The cells of the hot water tanks on 'DHW+Distribution', in each PHPP version."""

import pytest

from PHX.model.enums.hvac import PhxHotWaterTankType
from PHX.model.hvac.water import PhxHotWaterTank
from PHX.PHPP.phpp_model.hot_water_tank import TankInput
from PHX.PHPP.sheet_io.io_hot_water import HotWater
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.private_templates import load_fake_workbook, load_formulas, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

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


def _write_two_tanks(_book: FakeXLFramework, _shape_filename: str) -> dict[str, object]:
    """Return {cell: value} of the cells that were written."""
    shape = load_shape(_shape_filename).DHW
    hot_water = HotWater(XLConnection(xl_framework=_book, output=lambda _: None), shape)
    hot_water.write_tanks([TankInput(shape, _tank(200.0 * number), number) for number in (1, 2)])
    return _book.written_state()[shape.name]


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
