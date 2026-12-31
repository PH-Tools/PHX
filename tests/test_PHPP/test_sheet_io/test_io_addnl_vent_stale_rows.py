# -*- Python Version: 3.10 -*-

"""Tests for stale trailing rows in PHPP Additional Vent-section writes."""

from collections.abc import Callable
from dataclasses import dataclass
from unittest.mock import Mock

import pytest

from PHX.model.enums.hvac import PhxVentDuctType
from PHX.model.hvac.ducting import PhxDuctElement
from PHX.PHPP.phpp_model.vent_ducts import VentDuctRow
from PHX.PHPP.sheet_io.io_addnl_vent import AddnlVent
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import XlItem
from tests.test_PHPP.test_phpp_model.test_vent_ducts import _segment
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework


@dataclass
class SyntheticRow:
    value: int
    has_area_in_place_of_zero: bool = False
    is_exhaust: bool = False

    def create_xl_items(self, _sheet_name: str, _row_num: int) -> list[XlItem]:
        return [XlItem(_sheet_name, f"D{_row_num}", self.value)]


@dataclass(frozen=True)
class SectionCase:
    section_name: str
    first_entry_row: int
    last_entry_row: int
    rows_written: int
    stale_rows: tuple[int, ...]
    write_rows: Callable[[AddnlVent, list[SyntheticRow], bool], None]
    expected_clear_ranges: tuple[str, ...]
    untouched_cells: tuple[str, ...]

    @property
    def capacity(self) -> int:
        return self.last_entry_row - self.first_entry_row + 1

    def rewritten_clear_ranges(self, _rows_written: int, *, clear_stale: bool = True) -> tuple[str, ...]:
        """Only the duct rows are cleared before they are written again: with clear_stale=True, also the marks."""
        if self.section_name != "Ducts":
            return ()
        first, last = self.first_entry_row, self.first_entry_row + _rows_written - 1
        columns = (("D", "J"), ("L", "N"), ("Q", "Z")) if clear_stale else (("D", "J"), ("L", "N"))
        return tuple(f"{start}{first}:{end}{last}" for start, end in columns)


def _numbered_rows(_start: int, _count: int) -> dict[str, int]:
    return {f"C{row}": row - _start + 1 for row in range(_start, _start + _count)}


def _base_seed() -> dict[str, object]:
    seed: dict[str, object] = {
        "C28": "Room",
        "C65": "Venti-",
        "E86": "Round duct diameter",
        "D115": "Additional rows can be added with PHPP's Tools workbook",
    }
    seed.update(_numbered_rows(31, 30))
    seed.update(_numbered_rows(70, 10))
    seed.update({f"Q{row}": 1 for row in range(31, 61)})
    seed.update({f"R{row}": 1 for row in range(31, 61)})
    seed.update({f"Z{row}": "2-Elec." for row in range(70, 80)})
    return seed


def _connect(_seed: dict[str, object]) -> tuple[FakeXLFramework, XLConnection, AddnlVent, list[str]]:
    shape = load_shape("EN_10_6.json").ADDNL_VENT
    output: list[str] = []
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: _seed})
    connection = XLConnection(xl_framework=fake_xl, output=output.append)
    return fake_xl, connection, AddnlVent(connection, shape), output


def _cleared_ranges(_connection: XLConnection) -> list[tuple[str, str]]:
    return [call.args for call in _connection.clear_range_data.call_args_list]  # type: ignore[attr-defined]


def _synthetic_rows(_count: int) -> list[SyntheticRow]:
    return [SyntheticRow(value) for value in range(1, _count + 1)]


def _section_cases() -> tuple[SectionCase, ...]:
    return (
        SectionCase(
            section_name="Rooms",
            first_entry_row=31,
            last_entry_row=60,
            rows_written=5,
            stale_rows=(36, 37, 38),
            write_rows=lambda addnl_vent, rows, clear: addnl_vent.write_spaces(  # type: ignore[arg-type]
                rows,
                clear_stale=clear,
            ),
            expected_clear_ranges=("D36:H38", "J36:L38", "N36:P38", "S36:V38"),
            untouched_cells=("C36", "C37", "C38", "Q36", "R36"),
        ),
        SectionCase(
            section_name="Ventilation units",
            first_entry_row=70,
            last_entry_row=79,
            rows_written=3,
            stale_rows=(73, 74, 75, 76, 77),
            write_rows=lambda addnl_vent, rows, clear: addnl_vent.write_vent_units(  # type: ignore[arg-type]
                rows,
                clear_stale=clear,
            ),
            expected_clear_ranges=("D73:F77", "K73:M77", "Q73:Q77", "X73:X77", "AA73:AA77"),
            untouched_cells=("C73", "C74", "C75", "C76", "C77", "Z73", "Z77"),
        ),
        SectionCase(
            section_name="Ducts",
            first_entry_row=95,
            last_entry_row=114,
            rows_written=4,
            stale_rows=(99, 100, 101, 102),
            write_rows=lambda addnl_vent, rows, clear: addnl_vent.write_vent_ducts(  # type: ignore[arg-type]
                rows,
                clear_stale=clear,
            ),
            expected_clear_ranges=("D99:J102", "L99:N102", "Q99:Z102"),
            untouched_cells=("K99", "O99", "P99"),
        ),
    )


def _stale_seed(_section_case: SectionCase) -> dict[str, object]:
    seed = _base_seed()
    seed.update({f"D{row}": f"OLD-{row}" for row in _section_case.stale_rows})
    if _section_case.section_name == "Ducts":
        seed.update({"K99": "FORMULA", "O99": "FORMULA", "P99": "FORMULA"})
    return seed


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_addnl_vent_write_warns_on_stale_trailing_rows_by_default(section_case: SectionCase) -> None:
    _, connection, addnl_vent, output = _connect(_stale_seed(section_case))
    connection.clear_range_data = Mock(wraps=connection.clear_range_data)  # type: ignore[method-assign]

    section_case.write_rows(addnl_vent, _synthetic_rows(section_case.rows_written), False)

    warnings = [message for message in output if "leftover entries from a previous export" in message]
    assert len(warnings) == 1
    assert "'Addl vent' worksheet" in warnings[0]
    assert section_case.section_name in warnings[0]
    assert f"rows {', '.join(str(row) for row in section_case.stale_rows)}" in warnings[0]
    assert "should be cleared or verified" in warnings[0]
    rewritten = section_case.rewritten_clear_ranges(section_case.rows_written, clear_stale=False)
    assert _cleared_ranges(connection) == [("Addl vent", cleared) for cleared in rewritten]


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_addnl_vent_write_can_clear_stale_rows_with_opt_in_flag(section_case: SectionCase) -> None:
    fake_xl, connection, addnl_vent, _ = _connect(_stale_seed(section_case))
    connection.clear_range_data = Mock(wraps=connection.clear_range_data)  # type: ignore[method-assign]

    section_case.write_rows(addnl_vent, _synthetic_rows(section_case.rows_written), True)

    expected_ranges = (
        *section_case.rewritten_clear_ranges(section_case.rows_written),
        *section_case.expected_clear_ranges,
    )
    assert _cleared_ranges(connection) == [("Addl vent", expected_range) for expected_range in expected_ranges]
    worksheet = fake_xl._book.sheets["Addl vent"]
    for address in section_case.untouched_cells:
        assert worksheet.range(address).value is not None


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_addnl_vent_write_on_clean_section_does_not_warn_or_clear(section_case: SectionCase) -> None:
    _, connection, addnl_vent, output = _connect(_base_seed())
    connection.clear_range_data = Mock(wraps=connection.clear_range_data)  # type: ignore[method-assign]

    section_case.write_rows(addnl_vent, _synthetic_rows(section_case.rows_written), True)

    warnings = [message for message in output if "leftover entries from a previous export" in message]
    assert warnings == []
    assert _cleared_ranges(connection) == [
        ("Addl vent", cleared) for cleared in section_case.rewritten_clear_ranges(section_case.rows_written)
    ]


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_addnl_vent_over_capacity_write_does_not_report_stale_rows(section_case: SectionCase) -> None:
    _, connection, addnl_vent, output = _connect(_base_seed())
    connection.clear_range_data = Mock(wraps=connection.clear_range_data)  # type: ignore[method-assign]

    section_case.write_rows(addnl_vent, _synthetic_rows(section_case.capacity + 1), True)

    capacity_warnings = [message for message in output if "PHPPAddlVentCapacityWarning" in message]
    stale_warnings = [message for message in output if "leftover entries from a previous export" in message]
    assert len(capacity_warnings) == 1
    assert stale_warnings == []
    assert _cleared_ranges(connection) == [
        ("Addl vent", cleared) for cleared in section_case.rewritten_clear_ranges(section_case.capacity)
    ]


# -----------------------------------------------------------------------------
# -- An empty list, and rows that are written again


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_an_empty_list_with_clear_stale_clears_the_whole_section(section_case: SectionCase) -> None:
    seed = _base_seed()
    rows = range(section_case.first_entry_row, section_case.first_entry_row + 3)
    fake_xl, _, addnl_vent, output = _connect(seed | {f"D{row}": 1 for row in rows})

    section_case.write_rows(addnl_vent, [], True)

    assert len([message for message in output if "leftover entries from a previous export" in message]) == 1
    blank, _, _, _ = _connect(seed)
    assert fake_xl._book.sheets["Addl vent"].cells == blank._book.sheets["Addl vent"].cells


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_an_empty_list_without_clear_stale_touches_nothing(section_case: SectionCase) -> None:
    fake_xl, _, addnl_vent, output = _connect(_stale_seed(section_case))
    output.clear()  # -- the message about the connection itself

    section_case.write_rows(addnl_vent, [], False)

    assert output == []  # -- every read and write is reported
    assert fake_xl.written_state() == {}


def _duct_row(_type: PhxVentDuctType, _units: tuple[int, ...], *, rectangular: bool, reflective: bool) -> VentDuctRow:
    duct = PhxDuctElement("duct", "Duct", 1)
    duct.duct_type = _type
    height, width = (0.2, 0.3) if rectangular else (None, None)
    duct.add_segment(_segment("a", 2.0, 0.16, height, width, 0.02, 0.04, reflective))
    return VentDuctRow(load_shape("EN_10_6.json").ADDNL_VENT, duct, _units[0], _units[1:])


def _export_ducts(_fake_xl: FakeXLFramework, *_rows: VentDuctRow, clear_stale: bool) -> dict[tuple[int, int], object]:
    connection = XLConnection(xl_framework=_fake_xl)
    AddnlVent(connection, load_shape("EN_10_6.json").ADDNL_VENT).write_vent_ducts(list(_rows), clear_stale=clear_stale)
    return _fake_xl._book.sheets["Addl vent"].cells


def test_a_rewritten_duct_row_keeps_nothing_of_the_earlier_duct(reset_class_counters) -> None:
    supply = _duct_row(PhxVentDuctType.SUPPLY, (1, 3), rectangular=True, reflective=True)
    exhaust = _duct_row(PhxVentDuctType.EXHAUST, (2,), rectangular=False, reflective=False)
    formulas = {"K95": "FORMULA", "O95": "FORMULA", "P95": "FORMULA"}
    reused, new = _connect(_base_seed() | formulas)[0], _connect(_base_seed() | formulas)[0]

    _export_ducts(reused, supply, clear_stale=True)
    cells = _export_ducts(reused, exhaust, clear_stale=True)

    assert cells == _export_ducts(new, exhaust, clear_stale=False)


@pytest.mark.parametrize("round_first", [True, False])
def test_a_rewritten_duct_row_keeps_no_flag_or_shape_without_clear_stale(reset_class_counters, round_first) -> None:
    ducts = [
        _duct_row(PhxVentDuctType.SUPPLY, (1,), rectangular=False, reflective=True),
        _duct_row(PhxVentDuctType.EXHAUST, (1,), rectangular=True, reflective=False),
    ]
    earlier, later = ducts if round_first else reversed(ducts)
    formulas = {"K95": "FORMULA", "O95": "FORMULA", "P95": "FORMULA"}
    reused, new = _connect(_base_seed() | formulas)[0], _connect(_base_seed() | formulas)[0]

    _export_ducts(reused, earlier, clear_stale=False)

    assert _export_ducts(reused, later, clear_stale=False) == _export_ducts(new, later, clear_stale=False)


def test_a_rewritten_duct_row_loses_the_marks_of_the_other_units_the_writer_wrote(reset_class_counters) -> None:
    fake_xl, _, addnl_vent, _ = _connect(_base_seed() | {"Q95": 1, "R95": 1, "S95": 1, "T95": 1})
    addnl_vent.write_vent_units(_synthetic_rows(3))  # type: ignore[arg-type]

    addnl_vent.write_vent_ducts([_duct_row(PhxVentDuctType.SUPPLY, (1,), rectangular=False, reflective=False)])

    # -- The fourth unit is not one of this export
    assert fake_xl._book.sheets["Addl vent"].range("Q95:T95").value == [1.0, None, None, 1.0]


def test_a_rewritten_duct_row_keeps_the_marks_if_the_number_of_units_is_not_known(reset_class_counters) -> None:
    fake_xl, _, addnl_vent, _ = _connect(_base_seed())
    for units in ((1,), (2,)):
        row = _duct_row(PhxVentDuctType.SUPPLY, units, rectangular=False, reflective=False)
        addnl_vent.write_vent_ducts([row], clear_stale=False)

    assert fake_xl._book.sheets["Addl vent"].range("Q95:R95").value == [1.0, 1.0]
