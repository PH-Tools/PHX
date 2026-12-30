# -*- Python Version: 3.10 -*-

"""Capacity tests for PHPP Additional Ventilation list sections."""

from dataclasses import dataclass
from unittest.mock import Mock

import pytest

from PHX.model.schedules.ventilation import PhxScheduleVentilation
from PHX.model.spaces import PhxSpace
from PHX.PHPP.phpp_model.vent_space import VentSpaceRow
from PHX.PHPP.sheet_io.io_addnl_vent import AddnlVent, Spaces
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import XlItem
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, parse_cell


@dataclass
class SyntheticRow:
    value: int
    has_area_in_place_of_zero: bool = False
    is_exhaust: bool = False

    def create_xl_items(self, _sheet_name: str, _row_num: int) -> list[XlItem]:
        return [XlItem(_sheet_name, f"D{_row_num}", self.value)]


def _connect(_seed: dict[str, object]) -> tuple[FakeXLFramework, AddnlVent, list[str]]:
    shape = load_shape().ADDNL_VENT
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: _seed})
    outputs: list[str] = []
    connection = XLConnection(xl_framework=fake_xl, output=outputs.append)
    return fake_xl, AddnlVent(connection, shape), outputs


def _numbered_rows(_start: int, _count: int) -> dict[str, int]:
    return {f"C{row}": row - _start + 1 for row in range(_start, _start + _count)}


def _synthetic_rows(_count: int) -> list[SyntheticRow]:
    return [SyntheticRow(i) for i in range(1, _count + 1)]


def _written_rows(_fake_xl: FakeXLFramework) -> list[int]:
    written = _fake_xl.written_state().get("Addl vent", {})
    return sorted({parse_cell(address)[1] for address in written})


def _capacity_warnings(_outputs: list[str]) -> list[str]:
    return [message for message in _outputs if "PHPPAddlVentCapacityWarning" in message]


def test_spaces_over_capacity_warns_and_stops_at_last_entry_row():
    seed = {"C28": "Room", **_numbered_rows(31, 30)}
    fake_xl, addnl_vent, outputs = _connect(seed)

    addnl_vent.write_spaces(_synthetic_rows(31))  # type: ignore[arg-type]

    assert _written_rows(fake_xl) == list(range(31, 61))
    warning = _capacity_warnings(outputs)
    assert len(warning) == 1
    assert "worksheet 'Addl vent' section 'Rooms'" in warning[0]
    assert "31 entries but capacity is 30" in warning[0]
    assert "PHPP's Tools workbook" in warning[0]


def test_user_extended_spaces_block_writes_all_rows_without_warning():
    seed = {"C28": "Room", **_numbered_rows(31, 40)}
    fake_xl, addnl_vent, outputs = _connect(seed)
    addnl_vent.spaces.section_header_row = 10
    addnl_vent.spaces.section_first_entry_row = 13
    addnl_vent.spaces.section_last_entry_row = 42

    addnl_vent.write_spaces(_synthetic_rows(35))  # type: ignore[arg-type]

    assert _written_rows(fake_xl) == list(range(31, 66))
    assert _capacity_warnings(outputs) == []
    assert addnl_vent.spaces.section_header_row == 28
    assert addnl_vent.spaces.section_last_entry_row == 70


def test_the_user_is_told_which_written_spaces_get_an_area_in_place_of_zero(reset_class_counters):
    _, addnl_vent, outputs = _connect({"C28": "Room", **_numbered_rows(31, 3)})
    rows = []
    for name, area, flow in (
        ("Living", 20.0, 50.0),
        ("Shaft", 0.0, 50.0),
        ("Closet", 0.0, 0.0),
        ("Left out", 0.0, 50.0),
    ):
        space = PhxSpace(display_name=name, floor_area=20.0, weighted_floor_area=area)
        space.ventilation.load.flow_extract = flow
        rows.append(VentSpaceRow(addnl_vent.shape, space, 1, PhxScheduleVentilation()))

    addnl_vent.write_spaces(rows)

    [warning] = [message for message in outputs if "PHPPAddlVentAreaWarning" in message]
    assert "no floor area (TFA): Shaft. " in warning
    assert "worksheet 'Addl vent' is 0.001 m2" in warning


def test_ventilation_units_over_capacity_warns_and_truncates():
    seed = {"C64": "Venti-", **_numbered_rows(70, 10)}
    fake_xl, addnl_vent, outputs = _connect(seed)

    addnl_vent.write_vent_units(_synthetic_rows(11))  # type: ignore[arg-type]

    assert _written_rows(fake_xl) == list(range(70, 80))
    warning = _capacity_warnings(outputs)
    assert len(warning) == 1
    assert "section 'Ventilation units'" in warning[0]
    assert "11 entries but capacity is 10" in warning[0]


def test_a_space_can_use_the_last_unit_row_of_an_extended_workbook():
    units = {f"F{69 + i}": f"{i:02d}ud-Unit {i}" for i in range(1, 41)}
    _, addnl_vent, _ = _connect({"C64": "Venti-", **_numbered_rows(70, 40), **units})

    assert addnl_vent.vent_units.get_vent_unit_num_by_phpp_id("40ud-Unit 40") == 40


@pytest.mark.parametrize(
    "unit_count, expected_links, expected_warnings",
    [(0, {}, 0), (1, {"F70": "=Variants!E842"}, 0), (3, {}, 1)],
)
def test_only_a_single_unit_is_linked_to_the_variants_worksheet(
    unit_count: int, expected_links: dict[str, str], expected_warnings: int
):
    # -- 'Variants' has one ventilator selection for the whole project
    units = {f"D{69 + i}": i - 1 for i in range(1, unit_count + 1)}  # -- a unit can have quantity 0
    units |= {f"F{69 + i}": f"{i:02d}ud-Unit {i}" for i in range(1, unit_count + 1)}
    fake_xl, addnl_vent, outputs = _connect({"C64": "Venti-", **_numbered_rows(70, 10), **units})

    addnl_vent.activate_variants("Variants", "E842")

    assert fake_xl.written_state().get("Addl vent", {}) == expected_links
    warnings = [message for message in outputs if "PHPPVariantsWarning" in message]
    assert len(warnings) == expected_warnings
    assert all("PHX did not link the 3 ventilation units to worksheet 'Variants'" in warning for warning in warnings)


def test_ventilation_ducts_use_shared_capacity_guard():
    seed = {"E86": "Round duct diameter", "D115": "Additional lines"}
    fake_xl, addnl_vent, outputs = _connect(seed)

    addnl_vent.write_vent_ducts(_synthetic_rows(21))  # type: ignore[arg-type]

    assert _written_rows(fake_xl) == list(range(95, 115))
    warning = _capacity_warnings(outputs)
    assert len(warning) == 1
    assert "section 'Ducts'" in warning[0]
    assert "21 entries but capacity is 20" in warning[0]


def test_read_space_data_stops_at_last_entry_row():
    seed = {"C28": "Room", **_numbered_rows(31, 30)}
    _, addnl_vent, _ = _connect(seed)
    addnl_vent.xl.get_data_by_columns = Mock(return_value=[])

    assert addnl_vent.read_space_data() == []
    addnl_vent.xl.get_data_by_columns.assert_called_once_with(
        _sheet_name="Addl vent",
        _range_address="C28:Z60",
    )


def test_spaces_locator_class_returns_last_entry_row_directly():
    shape = load_shape().ADDNL_VENT
    seed = {"C28": "Room", **_numbered_rows(31, 30)}
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    connection = XLConnection(xl_framework=fake_xl)

    assert Spaces(connection, shape).find_section_last_entry_row() == 60


def test_unit_rows_added_after_a_refused_export_are_counted():
    fake_xl, addnl_vent, _ = _connect({"C64": "Venti-", **_numbered_rows(70, 10)})
    assert addnl_vent.vent_units.count_entry_rows() == 10

    fake_xl.books.active.sheets["Addl vent"].cells[parse_cell("C80")] = 11

    assert addnl_vent.vent_units.count_entry_rows() == 11
