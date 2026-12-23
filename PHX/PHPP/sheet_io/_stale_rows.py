# -*- Python Version: 3.10 -*-

"""Shared helpers for detecting and clearing stale PHPP list rows."""

from collections.abc import Collection, Sequence

from pydantic import BaseModel

from PHX.xl import xl_app
from PHX.xl.xl_data import xl_chr, xl_ord


def _cell_has_value(_value: object) -> bool:
    """Return True when an Excel cell value represents a filled user entry."""
    return _value is not None and _value != ""


def _format_stale_rows(_row_numbers: list[int]) -> str:
    """Return a compact row-number label for a stale-row warning."""
    if len(_row_numbers) == 1:
        return f"row {_row_numbers[0]}"
    if len(_row_numbers) > 10:
        return f"rows {_row_numbers[0]}-{_row_numbers[-1]} ({len(_row_numbers)})"
    return f"rows {', '.join(str(row) for row in _row_numbers)}"


def _contiguous_row_groups(_row_numbers: list[int]) -> list[tuple[int, int]]:
    """Return inclusive contiguous row spans from sorted worksheet row numbers."""
    if not _row_numbers:
        return []

    groups: list[tuple[int, int]] = []
    start = previous = _row_numbers[0]
    for row in _row_numbers[1:]:
        if row == previous + 1:
            previous = row
            continue
        groups.append((start, previous))
        start = previous = row
    groups.append((start, previous))
    return groups


def _contiguous_column_groups(_columns: list[str]) -> list[tuple[str, str]]:
    """Return inclusive contiguous column spans from Excel column letters."""
    if not _columns:
        return []

    column_numbers = sorted({xl_ord(col) for col in _columns})
    groups: list[tuple[str, str]] = []
    start = previous = column_numbers[0]
    for column in column_numbers[1:]:
        if column == previous + 1:
            previous = column
            continue
        groups.append((xl_chr(start), xl_chr(previous)))
        start = previous = column
    groups.append((xl_chr(start), xl_chr(previous)))
    return groups


def _range_address(_col_start: str, _col_end: str, _row_start: int, _row_end: int) -> str:
    """Return an Excel range address for a column span and row span."""
    start = f"{_col_start}{_row_start}"
    end = f"{_col_end}{_row_end}"
    if start == end:
        return start
    return f"{start}:{end}"


def _read_column_with_integrity_guard(
    _xl: xl_app.XLConnection,
    _sheet_name: str,
    _col: str,
    _row_start: int,
    _row_end: int,
) -> list[object]:
    """Read one column block, falling back per-cell if xlwings drops error cells."""
    data = _xl.get_single_column_data(
        _sheet_name=_sheet_name,
        _col=_col,
        _row_start=_row_start,
        _row_end=_row_end,
    )
    if not isinstance(data, list):
        data = [data]

    expected_len = _row_end - _row_start + 1
    if len(data) == expected_len:
        return list(data)

    return [_xl.get_data(_sheet_name, f"{_col}{row}") for row in range(_row_start, _row_end + 1)]


def input_columns(_inputs: BaseModel, _leave_out: Collection[str] = ()) -> list[str]:
    """Return the column of each input in a shape-file 'inputs' block, without the '_leave_out' fields."""
    return [
        input_item.column
        for field_name in type(_inputs).model_fields
        if field_name not in _leave_out
        if (input_item := getattr(_inputs, field_name)).column is not None
    ]


def clear_rows(_xl: xl_app.XLConnection, _sheet_name: str, _columns: list[str], _row_numbers: list[int]) -> None:
    """Clear the given columns of the given rows, and no cell between them."""
    for row_start, row_end in _contiguous_row_groups(_row_numbers):
        for col_start, col_end in _contiguous_column_groups(_columns):
            _xl.clear_range_data(_sheet_name, _range_address(col_start, col_end, row_start, row_end))


def warn_or_clear_stale_rows(
    _xl: xl_app.XLConnection,
    *,
    _sheet_name: str,
    _section_name: str,
    _search_columns: Sequence[str],
    _clear_columns: list[str],
    _row_start: int,
    _row_end: int,
    _clear_stale: bool,
    _stop_at_empty_row: bool = False,
) -> list[int]:
    """Warn about the filled rows below the ones just written, and clear them if '_clear_stale'.

    Arguments:
    ----------
        * _search_columns (Sequence[str]): A row is filled if any of these columns has a value.
        * _clear_columns (list[str]): The columns to clear. Leave out formulas and template defaults.
        * _row_start (int): The first row below the ones just written.
        * _row_end (int): The last row of the entry block.
        * _stop_at_empty_row (bool): Only count the unbroken run of filled rows that starts at '_row_start'.

    Returns:
    --------
        * list[int]: The rows that were cleared.
    """
    if _row_start > _row_end:
        return []

    columns = [
        _read_column_with_integrity_guard(_xl, _sheet_name, column, _row_start, _row_end) for column in _search_columns
    ]
    stale_rows: list[int] = []
    for row, values in enumerate(zip(*columns, strict=True), start=_row_start):
        if any(_cell_has_value(value) for value in values):
            stale_rows.append(row)
        elif _stop_at_empty_row:
            break
    if not stale_rows:
        return []

    _xl.output(
        f"Warning: '{_sheet_name}' worksheet {_section_name} section contains stale "
        f"{_format_stale_rows(stale_rows)}. These are leftover entries from a previous export "
        "that should be cleared or verified."
    )
    if not _clear_stale:
        return []

    clear_rows(_xl, _sheet_name, _clear_columns, stale_rows)
    return stale_rows
