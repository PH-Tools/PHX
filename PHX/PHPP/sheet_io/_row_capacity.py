# -*- Python Version: 3.10 -*-

"""Shared helpers for finding the end of a PHPP entry block and keeping a list writer inside it."""

import re
from collections.abc import Callable, Sequence
from typing import TypeVar

from PHX.PHPP.sheet_io._stale_rows import _read_column_with_integrity_guard
from PHX.xl import xl_app

# -- A user can extend any entry block with inserted rows, so a scan for its end gives up only at this row.
ROW_SEARCH_LIMIT = 10_000

_USER_DEFINED_ID = re.compile(r"^\d+ud$")

T = TypeVar("T")


def _find_last_row_of_run(
    _xl: xl_app.XLConnection,
    _sheet_name: str,
    _col: str,
    _first_row: int,
    _is_entry_row: Callable[[object], bool],
    _description: str,
) -> int:
    """Return the last row of the unbroken run of matching cells that starts at '_first_row'."""
    for block_start in range(_first_row, ROW_SEARCH_LIMIT, 500):
        values = _read_column_with_integrity_guard(_xl, _sheet_name, _col, block_start, block_start + 499)
        for row, value in enumerate(values, start=block_start):
            if not _is_entry_row(value):
                return row - 1
    raise Exception(
        f"\n\tError: Not able to find the last {_description} row below {_col}{_first_row} on the "
        f"'{_sheet_name}' worksheet?"
    )


def _is_number(_value: object) -> bool:
    try:
        int(_value)  # type: ignore
    except (TypeError, ValueError):
        return False
    return True


def _is_user_defined_id(_value: object) -> bool:
    return _USER_DEFINED_ID.match(str(_value)) is not None


def find_last_numbered_row(_xl: xl_app.XLConnection, _sheet_name: str, _col: str, _first_row: int) -> int:
    """Return the last row of the unbroken run of numbered rows that starts at '_first_row'."""
    return _find_last_row_of_run(_xl, _sheet_name, _col, _first_row, _is_number, "numbered")


def find_last_user_defined_row(_xl: xl_app.XLConnection, _sheet_name: str, _col: str, _first_row: int) -> int:
    """Return the last row of the 'Components' user-defined block ('01ud', '02ud', ...) that starts at '_first_row'.

    PHPP 10 has a text label in the ID column straight below the last one. It is not an entry row.
    """
    return _find_last_row_of_run(_xl, _sheet_name, _col, _first_row, _is_user_defined_id, "user-defined")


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
