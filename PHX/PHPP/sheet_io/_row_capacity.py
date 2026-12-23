# -*- Python Version: 3.10 -*-

"""Shared helpers for finding the end of a PHPP entry block and keeping a list writer inside it."""

from collections.abc import Sequence
from typing import TypeVar

from PHX.PHPP.sheet_io._stale_rows import _read_column_with_integrity_guard
from PHX.xl import xl_app

# -- A user can extend any entry block with inserted rows, so a scan for its end gives up only at this row.
ROW_SEARCH_LIMIT = 10_000

T = TypeVar("T")


def find_last_numbered_row(_xl: xl_app.XLConnection, _sheet_name: str, _col: str, _first_row: int) -> int:
    """Return the last row of the unbroken run of numbered rows that starts at '_first_row'."""
    for block_start in range(_first_row, ROW_SEARCH_LIMIT, 500):
        values = _read_column_with_integrity_guard(_xl, _sheet_name, _col, block_start, block_start + 499)
        for row, value in enumerate(values, start=block_start):
            try:
                int(value)  # type: ignore
            except (TypeError, ValueError):
                return row - 1
    raise Exception(
        f"\n\tError: Not able to find the last numbered row below {_col}{_first_row} on the '{_sheet_name}' worksheet?"
    )


def rows_that_fit(
    _xl: xl_app.XLConnection,
    _rows: Sequence[T],
    *,
    _warning: str,
    _sheet_name: str,
    _section_name: str,
    _capacity: int,
) -> Sequence[T]:
    """Return the rows an entry block has room for, with a warning when some are left out."""
    if _capacity < 1:
        raise ValueError(
            f"The '{_section_name}' section of worksheet '{_sheet_name}' ends above its first entry row. "
            "Its first-row or end marker has been moved or overwritten; please restore it from a blank PHPP."
        )
    if len(_rows) <= _capacity:
        return _rows
    _xl.output(
        f"\n{_warning}: worksheet '{_sheet_name}' section '{_section_name}' has {len(_rows)} entries but "
        f"capacity is {_capacity}; truncating to {_capacity} rows. Use PHPP's Tools workbook to add rows.\n"
    )
    return _rows[:_capacity]
