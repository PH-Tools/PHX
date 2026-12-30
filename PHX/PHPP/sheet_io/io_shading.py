# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP Shading worksheet."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model import shading_rows
from PHX.PHPP.sheet_io._row_capacity import rows_that_fit
from PHX.PHPP.sheet_io._stale_rows import (
    _cell_has_value,
    _format_stale_rows,
    _read_column_with_integrity_guard,
    clear_rows,
    input_columns,
    warn_or_clear_stale_rows,
)
from PHX.xl import xl_app

# -- The end marker sits this many rows below the last row with a full set of shading formulas, in every
# -- supported version (checked by 'test_export_to_blank_templates.py').
END_MARKER_OFFSET = 2


def _uses_phpp_default(_values: Mapping[str, object]) -> bool:
    """Return True if PHPP has no shading data of a window for the winter or the summer, and uses its own default."""
    pairs = (("h_hori", "d_hori"), ("o_reveal", "d_reveal"), ("o_over", "d_over"))
    if any(all(_cell_has_value(_values.get(name)) for name in pair) for pair in pairs):
        return False
    return not all(_cell_has_value(_values.get(name)) for name in ("r_other_winter", "r_other_summer"))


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

    def write_shading(
        self,
        _shading_rows: list[shading_rows.ShadingRow],
        *,
        clear_stale: bool = False,
        same_window: Sequence[bool] = (),
    ) -> None:
        """Write a list of ShadingRow objects to the Shading worksheet.

        A cell can hold a value that the model does not have, such as one the user typed. It stays only if
        'same_window' is True for its row: the row held the same window before this export. Otherwise it is
        emptied, because it belongs to another window. 'clear_stale=True' empties it in every row.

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
        self._write_rows(rows, () if clear_stale else same_window, clear_stale)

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

    def _write_rows(
        self, _rows: Sequence[shading_rows.ShadingRow], _same_window: Sequence[bool], _clear_stale: bool
    ) -> None:
        """Write the rows, and tell the user what happened to the values that the model does not have."""
        emptied: list[int] = []
        kept: list[int] = []
        not_kept: list[int] = []
        without_data: list[int] = []
        without_reveal: list[int] = []
        for i, (shading_row, found) in enumerate(zip(_rows, self._read_inputs(len(_rows)), strict=True)):
            row_num = self.entry_row_start + i
            values = shading_row.values
            own = shading_row.reveal_from_earlier_export(found)
            not_in_model = {name: v for name, v in found.items() if values.get(name) is None and name not in own}
            keep = i < len(_same_window) and _same_window[i]
            leave = {name for name, value in values.items() if value is None and name not in own} if keep else ()
            for item in shading_row.create_xl_items(self.shape.name, row_num, leave):
                self.xl.write_xl_item(item)

            if not keep:
                not_kept.append(row_num)
            if own:
                without_reveal.append(row_num)
            if not_in_model and not keep:
                emptied.append(row_num)
            elif not_in_model.keys() & values.keys():  # -- PHX never writes the other inputs: no doubt who did
                kept.append(row_num)
            if _uses_phpp_default({**values, **not_in_model} if keep else values):
                without_data.append(row_num)

        # -- Temporary sun protection, which PHX does not write. The loop above emptied the other inputs. Not only
        # -- the filled cells: a formula with an empty result reads back as None, like an empty cell.
        inputs = self.shape.shading_rows.inputs
        clear_rows(self.xl, self.shape.name, [str(inputs.temp_z.column), str(inputs.regulated.column)], not_kept)
        self._warn_values_not_in_model(emptied, kept, _clear_stale)
        if without_reveal:
            self.xl.warn(
                f"\nPHPPShadingRevealWarning: on worksheet '{self.shape.name}', the reveal from the installation depth "
                f"was emptied in {_format_stale_rows(without_reveal)}, because the model has shading factors for these "
                "windows. Such factors can already include the reveal, and PHPP multiplies the two.\n"
            )
        if without_data:
            self.xl.warn(
                f"\nPHPPShadingDefaultWarning: worksheet '{self.shape.name}' has no shading data for one or both "
                f"seasons in {_format_stale_rows(without_data)}. PHPP then uses its own factors: 0.75 in winter and "
                "1.0 in summer.\n"
            )

    def _read_inputs(self, _row_count: int) -> list[dict[str, object]]:
        """Return the filled inputs of the first entry rows, by field name, as they are before the export."""
        if not _row_count:
            return []
        inputs = self.shape.shading_rows.inputs
        names = list(type(inputs).model_fields)
        start = self.entry_row_start
        columns = [
            _read_column_with_integrity_guard(
                self.xl, self.shape.name, str(getattr(inputs, name).column), start, start + _row_count - 1
            )
            for name in names
        ]
        return [
            {name: value for name, value in zip(names, values, strict=True) if _cell_has_value(value)}
            for values in zip(*columns, strict=True)
        ]

    def _warn_values_not_in_model(self, _emptied: list[int], _kept: list[int], _clear_stale: bool) -> None:
        """Tell the user which rows had values that are not in the model."""
        if _emptied:
            reason = "'clear_stale' is on" if _clear_stale else "another window may be in the row now"
            self.xl.warn(
                f"\nPHPPShadingEmptiedWarning: worksheet '{self.shape.name}' had values that are not in the model, "
                f"typed by hand or from an earlier export, in {_format_stale_rows(_emptied)}. They were emptied, "
                f"because {reason}.\n"
            )
        if _kept:
            self.xl.warn(
                f"\nPHPPShadingKeptWarning: worksheet '{self.shape.name}' has values that are not in the model, "
                f"typed by hand or from an earlier export, in {_format_stale_rows(_kept)}. They were kept. Please "
                "empty the ones you do not want, or export with 'clear_stale'.\n"
            )
