# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP Shading worksheet."""

from __future__ import annotations

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model import shading_rows
from PHX.PHPP.sheet_io._row_capacity import rows_that_fit
from PHX.PHPP.sheet_io._stale_rows import (
    _read_column_with_integrity_guard,
    input_columns,
    warn_or_clear_stale_rows,
)
from PHX.xl import xl_app

# -- The end marker sits this many rows below the last row with a full set of shading formulas, in every
# -- supported version (checked by 'test_export_to_blank_templates.py').
END_MARKER_OFFSET = 2


class Shading:
    """IO Controller Class for PHPP "Shading" worksheet."""

    _header_row: int | None = None
    _entry_row_start: int | None = None
    _entry_row_end: int | None = None

    def __init__(self, _xl: xl_app.XLConnection, shape: shape_model.Shading):
        self.xl = _xl
        self.shape = shape

    @property
    def header_row(self) -> int:
        """The row number for the Window entry 'Header'."""
        if not self._header_row:
            self._header_row = self.find_header_row()
        return self._header_row

    @property
    def entry_row_start(self) -> int:
        if not self._entry_row_start:
            self._entry_row_start = self.find_entry_block_start()
        return self._entry_row_start

    @property
    def entry_row_end(self) -> int:
        """The last usable row of the shading entry block."""
        if not self._entry_row_end:
            self._entry_row_end = self.find_entry_block_end()
        return self._entry_row_end

    @property
    def row_capacity(self) -> int:
        """Return the number of shading rows on the open worksheet, including rows the user added."""
        return self.entry_row_end - self.entry_row_start + 1

    def find_header_row(self, _row_start: int = 1, _row_end: int = 100) -> int:
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.shading_rows.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        for i, val in enumerate(xl_data):
            if self.shape.shading_rows.locator_string_header == val:
                return i

        raise Exception(
            f"Error: Cannot find the '{self.shape.shading_rows.locator_string_header}' "
            f"header on the '{self.shape.name}' sheet, column {self.shape.shading_rows.locator_string_header}?"
        )

    def find_entry_block_start(self, _start_row: int = 1, _read_length: int = 100) -> int:
        """Return the starting row for the window data entry block."""

        end_row = _start_row + _read_length
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.shading_rows.locator_col_entry,
            _row_start=_start_row,
            _row_end=end_row,
        )

        for i, val in enumerate(xl_data, start=_start_row):
            if self.shape.shading_rows.locator_string_entry in str(val):
                return i + 2

        if end_row < 10_000:
            return self.find_entry_block_start(_start_row=end_row, _read_length=1_000)

        raise Exception(
            f"Error: Cannot find the '{self.shape.shading_rows.locator_string_entry}' "
            f"marker on the '{self.shape.name}' sheet, column {self.shape.shading_rows.locator_col_entry}?"
        )

    def find_entry_block_end(self, _start_row: int = 1, _read_length: int = 100) -> int:
        """Return the last usable row of the shading entry block: the last one PHPP calculates."""

        end_row = _start_row + _read_length
        xl_data = _read_column_with_integrity_guard(
            self.xl, self.shape.name, self.shape.shading_rows_end.locator_col_entry, _start_row, end_row
        )

        for i, val in enumerate(xl_data, start=_start_row):
            if self.shape.shading_rows_end.locator_string_entry in str(val):
                return i - END_MARKER_OFFSET

        if end_row < 10_000:
            return self.find_entry_block_end(_start_row=end_row, _read_length=1_000)

        raise Exception(
            f"Error: Cannot find the '{self.shape.shading_rows_end.locator_string_entry}' "
            f"marker on the '{self.shape.name}' sheet, column {self.shape.shading_rows_end.locator_col_entry}?"
        )

    def write_shading(self, _shading_rows: list[shading_rows.ShadingRow], *, clear_stale: bool = False) -> None:
        """Write a list of ShadingRow objects to the Shading worksheet.

        Rows past the last entry row are left out, with a warning. Also warns if filled
        rows remain below the written ones; pass clear_stale=True to clear those rows as well.
        """
        if not _shading_rows and not clear_stale:
            return

        rows = rows_that_fit(
            self.xl,
            _shading_rows,
            _warning="PHPPShadingCapacityWarning",
            _sheet_name=self.shape.name,
            _section_name="Shading",
            _capacity=self.row_capacity,
        )
        for i, shading_row in enumerate(rows, start=self.entry_row_start):
            for item in shading_row.create_xl_items(self.shape.name, _row_num=i):
                self.xl.write_xl_item(item)

        # -- A shading row has no quantity, and a user may fill in any of its inputs, so search them all.
        columns = input_columns(self.shape.shading_rows.inputs)
        warn_or_clear_stale_rows(
            self.xl,
            _sheet_name=self.shape.name,
            _section_name="Shading",
            _search_columns=columns,
            _clear_columns=columns,
            _row_start=self.entry_row_start + len(rows),
            _row_end=self.entry_row_end,
            _clear_stale=clear_stale,
        )
