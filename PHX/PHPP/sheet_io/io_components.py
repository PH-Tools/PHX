# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP 'Components' worksheet."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ph_units.unit_type import Unit

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model.component_frame import FrameRow
from PHX.PHPP.phpp_model.component_glazing import GlazingRow
from PHX.PHPP.phpp_model.component_vent import VentilatorRow
from PHX.PHPP.sheet_io._row_capacity import find_last_user_defined_row, rows_that_fit
from PHX.PHPP.sheet_io._stale_rows import _read_column_with_integrity_guard, input_columns, warn_or_clear_stale_rows
from PHX.PHPP.sheet_io.io_exceptions import ResolveComponentIDException
from PHX.xl import xl_app
from PHX.xl.xl_data import col_offset, merge_xl_item_rows


def _build_phpp_id(_xl: xl_app.XLConnection, _sheet_name: str, _id_address: str, _name: str) -> str:
    """Return "<prefix>-<name>", raising if the ID cell at '_id_address' is empty.

    Formatting an empty ID cell into the string would yield "None-<name>": a selection
    that PHPP cannot resolve, and that shows no error on the worksheets that use it.
    """
    prefix = _xl.get_data(_sheet_name, _id_address)
    if prefix is None or not str(prefix).strip():
        raise ResolveComponentIDException(_name, _sheet_name, _id_address)
    return f"{prefix}-{_name}"


@dataclass
class ExistingGlazingTypeData:
    """Stores name, g-value, and U-value for an existing PHPP glazing type."""

    name: str
    g_value: Unit
    u_value: Unit

    @property
    def key(self) -> str:
        return f"{self.name}-{self.g_value}-{self.u_value}"


class Glazings:
    """Reads and writes glazing component data in the PHPP 'Components' worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Components):
        self.xl = _xl
        self.shape = _shape
        self._section_header_row: int | None = None
        self._section_first_entry_row: int | None = None
        self._section_last_entry_row: int | None = None
        self.cache = {}

    @property
    def section_header_row(self) -> int:
        """Return the row number of the Glazings section header."""
        if not self._section_header_row:
            self._section_header_row = self.find_section_header_row()
        return self._section_header_row

    @property
    def section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the Glazing input section."""
        if not self._section_first_entry_row:
            self._section_first_entry_row = self.find_section_first_entry_row()
        return self._section_first_entry_row

    @property
    def section_last_entry_row(self) -> int:
        """Return the row number of the very last user-input entry row in the Glazing input section."""
        if not self._section_last_entry_row:
            self._section_last_entry_row = self.find_section_last_entry_row()
        return self._section_last_entry_row

    def find_section_header_row(self, _row_start: int = 1, _row_end: int = 100) -> int:
        """Return the row number of the Glazings section header."""
        # -- Note: this is done differently for glazing than everywhere else because
        # -- in PHPP10, there is a potential Excel formula error in cell IH9 where it
        # -- references the climate data. If the climate is NOT already set, this will
        # -- Error. Then because of a bug in MacOS AppleScript:
        # -- (https://github.com/xlwings/xlwings/issues/1924) XL-Wings will silently pass
        # -- by this cell, which then throws off the row count. Therefor to avoid,
        # -- just hard-coding the start row in this case.
        return self.shape.glazings.entry_start_row

    def find_section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the Glazing input section."""
        # -- Note: this is done differently for glazing than everywhere else because
        # -- in PHPP10, there is a potential Excel formula error in cell IH9 where it
        # -- references the climate data. If the climate is NOT already set, this will
        # -- Error. Then because of a bug in MacOS AppleScript:
        # -- (https://github.com/xlwings/xlwings/issues/1924) XL-Wings will silently pass
        # -- by this cell, which then throws off the row count. Therefor to avoid,
        # -- just hard-coding the start row in this case.

        return self.shape.glazings.entry_start_row

    def find_section_last_entry_row(self, _start_row: int | None = None) -> int:
        """Return the last row of the glazing input section."""
        return find_last_user_defined_row(
            self.xl, self.shape.name, self.shape.glazings.entry_column, _start_row or self.section_first_entry_row
        )

    @property
    def row_capacity(self) -> int:
        """Return the number of rows PHX can fill: those above PHPP's own entries, including rows the user added."""
        rows = self.section_last_entry_row - self.section_first_entry_row + 1
        return rows - self.shape.glazings.supplied_rows

    def measure_row_capacity(self) -> int:
        """Return 'row_capacity' after locating the section again, because a user can add rows between two exports."""
        self.xl.forget_column_reads(self.shape.name)
        self._section_header_row = self._section_first_entry_row = self._section_last_entry_row = None
        return self.row_capacity

    def find_first_empty_row(self) -> int:
        """Return the first empty row in the glazing input section."""
        search_col = str(self.shape.glazings.inputs.description.column)
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=search_col,
            _row_start=self.section_first_entry_row,
            _row_end=self.section_last_entry_row,
        )

        for i, val in enumerate(xl_data, start=self.section_first_entry_row):
            if not val:
                return i

        raise Exception(
            f"Error: Cannot find the first empty row in the '{self.shape.name}' sheet, column {search_col}?"
        )

    def get_glazing_phpp_id_by_name(self, _name: str, _use_cache: bool = False) -> str | None:
        """Return the PHPP ID of the first glazing with this name in the entry section, or None if there is none.

        Raises ResolveComponentIDException if its ID cell is empty.
        """
        if _use_cache:
            try:
                return self.cache[_name]
            except KeyError:
                pass

        row = self.xl.get_row_num_of_value_in_column(
            sheet_name=self.shape.name,
            row_start=self.section_first_entry_row,
            row_end=self.section_last_entry_row,
            col=str(self.shape.glazings.inputs.description.column),
            find=_name,
        )

        if not row:
            return

        id_address = f"{col_offset(str(self.shape.glazings.inputs.description.column), -1)}{row}"
        name_with_id = _build_phpp_id(self.xl, self.shape.name, id_address, _name)

        self.cache[_name] = name_with_id

        return name_with_id

    def get_glazing_phpp_id_by_row_num(self, _row_num: int) -> str:
        """Return the PHPP Glazing ID ("01ud-MyGlass", etc..) for the given row number."""
        name_col = str(self.shape.glazings.inputs.description.column)
        id_name = self.xl.get_data(self.shape.name, f"{name_col}{_row_num}")
        id_col = str(self.shape.glazings.inputs.id.column)
        return _build_phpp_id(self.xl, self.shape.name, f"{id_col}{_row_num}", str(id_name))

    def get_all_glazing_types(self) -> list[ExistingGlazingTypeData]:
        """Return a set of all glazing types in the Glazing input section."""
        glazing_types: dict[str, ExistingGlazingTypeData] = {}
        unit_type = str(self.shape.glazings.inputs.u_value.unit)
        start = f"{self.shape.glazings.inputs.description.column}{self.section_first_entry_row}"
        end = f"{self.shape.glazings.inputs.u_value.column}{self.section_last_entry_row}"

        data = self.xl.get_data(self.shape.name, f"{start}:{end}")

        if not data:
            return []

        for row in data:
            if "None" in row or None in row:
                continue

            exiting_glazing_type = ExistingGlazingTypeData(
                str(row[0]),
                Unit(row[1], "-"),
                Unit(row[2], unit_type),
            )
            glazing_types[exiting_glazing_type.key] = exiting_glazing_type

        return [glazing_types[k] for k in sorted(glazing_types.keys())]


class Frames:
    """Reads and writes frame component data in the PHPP 'Components' worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Components):
        self.xl = _xl
        self.shape = _shape
        self._section_header_row: int | None = None
        self._section_first_entry_row: int | None = None
        self._section_last_entry_row: int | None = None
        self.cache = {}

    @property
    def section_header_row(self) -> int:
        """Return the row number of the 'Frames' section header."""
        if not self._section_header_row:
            self._section_header_row = self.find_section_header_row()
        return self._section_header_row

    @property
    def section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the Frames input section."""
        if not self._section_first_entry_row:
            self._section_first_entry_row = self.find_section_first_entry_row()
        return self._section_first_entry_row

    @property
    def section_last_entry_row(self) -> int:
        """Return the row number of the very last user-input entry row in the Frames input section."""
        if not self._section_last_entry_row:
            self._section_last_entry_row = self.find_section_last_entry_row()
        return self._section_last_entry_row

    def find_section_header_row(self, _row_start: int = 1, _row_end: int = 100) -> int:
        """Return the row number of the 'Frames' section header."""
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.frames.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        # -- The data begins at '_row_start', so enumerate from there: the
        # -- caller wants a worksheet row number, not an index into the block.
        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.frames.locator_string_header == val:
                return i

        raise Exception(
            f"Error: Cannot find the '{self.shape.frames.locator_string_header}' "
            f"header on the '{self.shape.name}' sheet, column {self.shape.frames.locator_col_header}?"
        )

    def find_section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the Frames input section."""
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.frames.locator_col_entry,
            _row_start=self.section_header_row,
            _row_end=self.section_header_row + 25,
        )

        for i, val in enumerate(xl_data, start=self.section_header_row):
            if val == self.shape.frames.locator_string_entry:
                return i

        raise Exception(
            f"Error: Cannot find the '{self.shape.frames.locator_string_entry}'"
            f"entry start on the 'Components' sheet, column {self.shape.frames.locator_col_entry}?"
        )

    def find_section_last_entry_row(self, _start_row: int | None = None) -> int:
        """Return the last row of the Frames input section."""
        return find_last_user_defined_row(
            self.xl, self.shape.name, self.shape.frames.locator_col_entry, _start_row or self.section_first_entry_row
        )

    @property
    def row_capacity(self) -> int:
        """Return the number of rows PHX can fill: those above PHPP's own entries, including rows the user added."""
        rows = self.section_last_entry_row - self.section_first_entry_row + 1
        return rows - self.shape.frames.supplied_rows

    def measure_row_capacity(self) -> int:
        """Return 'row_capacity' after locating the section again, because a user can add rows between two exports."""
        self.xl.forget_column_reads(self.shape.name)
        self._section_header_row = self._section_first_entry_row = self._section_last_entry_row = None
        return self.row_capacity

    def find_first_empty_row(self) -> int:
        """Return the first empty row in the frames input section."""
        search_col = str(self.shape.frames.inputs.description.column)
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=search_col,
            _row_start=self.section_first_entry_row,
            _row_end=self.section_last_entry_row,
        )

        for i, val in enumerate(xl_data, start=self.section_first_entry_row):
            if not val:
                return i

        raise Exception(
            f"Error: Cannot find the first empty row in the '{self.shape.name}' sheet, column {search_col}?"
        )

    def get_frame_phpp_id_by_name(
        self,
        _name: str,
        _row_start: int | None = None,
        _row_end: int | None = None,
        _use_cache: bool = False,
    ) -> str:
        """Return the PHPP ID of the first frame with this name.

        Searches the entry section, unless '_row_start' or '_row_end' is given.
        Raises ResolveComponentIDException if its ID cell is empty.
        """
        # -- Try and use the Cached value first
        if _use_cache:
            try:
                return self.cache[_name]
            except KeyError:
                pass

        row = self.xl.get_row_num_of_value_in_column(
            sheet_name=self.shape.name,
            row_start=_row_start or self.section_first_entry_row,
            row_end=_row_end or self.section_last_entry_row,
            col=str(self.shape.frames.inputs.description.column),
            find=_name,
        )

        if not row:
            msg = (
                f'Error: Cannot find a Frame component named: "{_name}" in'
                f"column {self.shape.frames.inputs.description.column}?"
            )
            raise Exception(msg)
        id_address = f"{col_offset(str(self.shape.frames.inputs.description.column), -1)}{row}"
        name_with_id = _build_phpp_id(self.xl, self.shape.name, id_address, _name)
        self.cache[_name] = name_with_id

        return name_with_id

    def get_frame_phpp_id_by_row_num(self, _row_num: int) -> str:
        """Return the PHPP Frame ID ("01ud-MyFrame", etc..) for the given row number."""
        name_col = str(self.shape.frames.inputs.description.column)
        id_name = self.xl.get_data(self.shape.name, f"{name_col}{_row_num}")
        id_col = str(self.shape.frames.inputs.id.column)
        return _build_phpp_id(self.xl, self.shape.name, f"{id_col}{_row_num}", str(id_name))


class Ventilators:
    """Reads and writes ventilator component data in the PHPP 'Components' worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Components):
        self.xl = _xl
        self.shape = _shape
        self.cache: dict[str, str] = {}
        self._section_header_row: int | None = None
        self._section_first_entry_row: int | None = None
        self._section_last_entry_row: int | None = None

    @property
    def section_header_row(self) -> int:
        """Return the row number of the 'Ventilators' section header."""
        if not self._section_header_row:
            self._section_header_row = self.find_section_header_row()
        return self._section_header_row

    @property
    def section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the Ventilators input section."""
        if not self._section_first_entry_row:
            self._section_first_entry_row = self.find_section_first_entry_row()
        return self._section_first_entry_row

    @property
    def section_last_entry_row(self) -> int:
        """Return the row number of the very last user-input entry row in the Ventilators input section."""
        if not self._section_last_entry_row:
            self._section_last_entry_row = self.find_section_last_entry_row()
        return self._section_last_entry_row

    def find_section_last_entry_row(self, _start_row: int | None = None) -> int:
        """Return the last row of the Ventilators input section."""
        return find_last_user_defined_row(
            self.xl,
            self.shape.name,
            self.shape.ventilators.locator_col_entry,
            _start_row or self.section_first_entry_row,
        )

    @property
    def row_capacity(self) -> int:
        """Return the number of rows PHX can fill: those above PHPP's own entries, including rows the user added."""
        rows = self.section_last_entry_row - self.section_first_entry_row + 1
        return rows - self.shape.ventilators.supplied_rows

    def measure_row_capacity(self) -> int:
        """Return 'row_capacity' after locating the section again, because a user can add rows between two exports."""
        self.xl.forget_column_reads(self.shape.name)
        self._section_header_row = self._section_first_entry_row = self._section_last_entry_row = None
        return self.row_capacity

    def find_section_header_row(self, _row_start: int = 1, _row_end: int = 100) -> int:
        """Return the row number of the 'Ventilators' section header."""
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.ventilators.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        # -- The data begins at '_row_start', so enumerate from there: the
        # -- caller wants a worksheet row number, not an index into the block.
        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.ventilators.locator_string_header == val:
                return i

        raise Exception(
            f"Error: Cannot find the '{self.shape.ventilators.locator_string_header}' header on the "
            f"'{self.shape.name}' sheet, column {self.shape.ventilators.locator_col_header}?"
        )

    def find_section_first_entry_row(self) -> int:
        """Return the first row of the Ventilators input section."""
        # -- PHPP 10 has a formula between the header and the entry rows that is an error until the climate
        # -- is set. xlwings on macOS leaves error cells out of a block read, which shifts the rows below.
        xl_data = _read_column_with_integrity_guard(
            self.xl,
            self.shape.name,
            self.shape.ventilators.locator_col_entry,
            self.section_header_row,
            self.section_header_row + 25,
        )

        for i, val in enumerate(xl_data, start=self.section_header_row):
            if val == self.shape.ventilators.locator_string_entry:
                return i

        raise Exception(
            f"Error: Cannot find the '{self.shape.ventilators.locator_string_entry}' entry start on "
            f"the '{self.shape.name}' sheet, column {self.shape.ventilators.locator_col_entry}?"
        )

    def find_first_empty_row(self) -> int:
        """Return the first empty row in the Ventilators input section."""
        search_col = str(self.shape.ventilators.inputs.display_name.column)
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=search_col,
            _row_start=self.section_first_entry_row,
            _row_end=self.section_last_entry_row,
        )

        for i, val in enumerate(xl_data, start=self.section_first_entry_row):
            if not val:
                return i

        raise Exception(
            f"Error: Cannot find the first empty row in the '{self.shape.name}' sheet, column {search_col}?"
        )

    def get_ventilator_phpp_id_by_name(
        self,
        _name: str,
        _row_start: int | None = None,
        _row_end: int | None = None,
        _use_cache: bool = False,
    ) -> str:
        """Return the PHPP ID ("01ud-MyVentilator") of a Ventilator component, by name.

        The search is bounded to the ventilator entry section. PHPP resolves the
        'Addl vent' unit selection against the entry rows only
        ('Components!LQ13:MF914'), so a name matched in a header, label, or note
        row above the section could never resolve in the workbook anyway.

        Arguments:
        ----------
            * _name: (str) The Ventilator display-name to search for.
            * _row_start: (int | None) default=None. Overrides the first row
                searched. Defaults to the first entry row of the section.
            * _row_end: (int | None) default=None. Overrides the last row
                searched. Defaults to the last entry row of the section.
            * _use_cache: (bool) default=False. Re-use a previously resolved ID
                for this name instead of re-reading the worksheet. Safe once the
                ventilator section has been written, and worth it for a caller
                that asks for the same names many times.

        Returns:
        --------
            * (str): The PHPP ID of the Ventilator component.
        """
        if _use_cache and _name in self.cache:
            return self.cache[_name]

        name_col = str(self.shape.ventilators.inputs.display_name.column)
        row = self.xl.get_row_num_of_value_in_column(
            sheet_name=self.shape.name,
            row_start=_row_start or self.section_first_entry_row,
            row_end=_row_end or self.section_last_entry_row,
            col=name_col,
            find=_name,
        )

        if not row:
            raise Exception(
                f'Error: Cannot find a Ventilator component named: "{_name}" '
                f"in column {name_col} of the '{self.shape.name}' worksheet?"
            )

        phpp_id = _build_phpp_id(self.xl, self.shape.name, f"{col_offset(name_col, -1)}{row}", _name)
        self.cache[_name] = phpp_id
        return phpp_id

    def get_ventilator_phpp_id_by_row_num(self, _row_num: int) -> str:
        """Return the PHPP Ventilator ID ("01ud-MyVentilator", etc..) for the given row number."""
        name_col = str(self.shape.ventilators.inputs.display_name.column)
        id_name = self.xl.get_data(self.shape.name, f"{name_col}{_row_num}")
        id_col = str(self.shape.ventilators.inputs.id.column)
        return _build_phpp_id(self.xl, self.shape.name, f"{id_col}{_row_num}", str(id_name))


class Components:
    """IO Controller for PHPP "Components" worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, shape: shape_model.Components):
        self.xl = _xl
        self.shape = shape
        self.glazings = Glazings(self.xl, self.shape)
        self.frames = Frames(self.xl, self.shape)
        self.ventilators = Ventilators(self.xl, self.shape)

    @property
    def first_empty_glazing_row_num(self) -> int:
        """Return the row number of the first empty row in the Glazings section."""
        return self.glazings.find_first_empty_row()

    @property
    def first_empty_frame_row_num(self) -> int:
        """Return the row number of the first empty row in the Frames section."""
        return self.frames.find_first_empty_row()

    def _write_block_rows(
        self,
        _rows: Sequence[GlazingRow | FrameRow | VentilatorRow],
        _block: Glazings | Frames | Ventilators,
        _section_name: str,
        _clear_columns: list[str],
        _clear_stale: bool,
    ) -> None:
        """Write the rows that fit above PHPP's own entries, then check the rows below them.

        PHX fills a block from its first row down with no gaps, so what a longer earlier export left is the
        unbroken run of filled rows straight below the new ones. Rows below a gap were added by someone else.
        '_clear_columns' starts with the name column.
        """
        rows = rows_that_fit(
            self.xl,
            _rows,
            _warning="PHPPComponentsCapacityWarning",
            _sheet_name=self.shape.name,
            _section_name=_section_name,
            _capacity=_block.row_capacity,
        )
        _block.cache.clear()  # -- an entry can move to another row, which changes its PHPP id
        start = _block.section_first_entry_row
        row_items = [row.create_xl_items(self.shape.name, _row_num=i) for i, row in enumerate(rows, start=start)]
        for item in merge_xl_item_rows(row_items):
            self.xl.write_xl_item(item)

        warn_or_clear_stale_rows(
            self.xl,
            _sheet_name=self.shape.name,
            _section_name=_section_name,
            _search_columns=_clear_columns[:1],
            _clear_columns=_clear_columns,
            _row_start=start + len(rows),
            _row_end=start + _block.row_capacity - 1,
            _clear_stale=_clear_stale,
            _stop_at_empty_row=True,
        )

    def selected_window_entries(self, _choices: set[str]) -> dict[tuple[str, str], tuple[object, ...]]:
        """Snapshot user-defined frame and glazing inputs for selected PHPP IDs."""
        selections = {}
        if not _choices:
            return selections

        self.xl.forget_column_reads(self.shape.name)
        for name, block, inputs in (
            ("frame", self.frames, self.shape.frames.inputs),
            ("glazing", self.glazings, self.shape.glazings.inputs),
        ):
            start = block.section_first_entry_row
            end = start + block.row_capacity - 1
            if end < start:
                continue

            prefixes = _read_column_with_integrity_guard(self.xl, self.shape.name, str(inputs.id.column), start, end)
            labels = _read_column_with_integrity_guard(
                self.xl, self.shape.name, str(inputs.description.column), start, end
            )
            entries = {
                row: f"{prefix}-{label}"
                for row, (prefix, label) in enumerate(zip(prefixes, labels, strict=True), start=start)
                if prefix and label
            }
            selected_rows = {row: choice for row, choice in entries.items() if choice in _choices}
            if not selected_rows:
                continue

            first, last = min(selected_rows), max(selected_rows)
            columns = dict.fromkeys(input_columns(inputs, ("id", "description")))
            values_by_column = [
                _read_column_with_integrity_guard(self.xl, self.shape.name, column, first, last) for column in columns
            ]
            for row, choice in selected_rows.items():
                selections[name, choice] = tuple(values[row - first] for values in values_by_column)
        return selections

    def get_phpp_ids_in_row_order(self, _block: Glazings | Frames | Ventilators, _names: Sequence[str]) -> list[str]:
        """Return the PHPP ID ("01ud-MyFrame", etc..) of each entry, from the first entry row down.

        '_names' are the names of the entries in the order they were written. The result is shorter
        than '_names' if they do not all fit in the block. Raises ResolveComponentIDException for an
        empty ID cell: PHPP cannot resolve "None-MyFrame", and shows no error.
        """
        if not _names:
            return []
        names = _names[: _block.row_capacity]
        if isinstance(_block, Glazings):
            id_column = self.shape.glazings.inputs.id.column
        elif isinstance(_block, Frames):
            id_column = self.shape.frames.inputs.id.column
        else:
            id_column = self.shape.ventilators.inputs.id.column
        start = _block.section_first_entry_row
        prefixes = _read_column_with_integrity_guard(
            self.xl, self.shape.name, str(id_column), start, start + len(names) - 1
        )
        for row, (prefix, name) in enumerate(zip(prefixes, names, strict=True), start=start):
            if prefix is None or not str(prefix).strip():
                raise ResolveComponentIDException(name, self.shape.name, f"{id_column}{row}")
        return [f"{prefix}-{name}" for prefix, name in zip(prefixes, names, strict=True)]

    def write_single_glazing(self, _row_num: int, _glazing_row: GlazingRow) -> str:
        """Write a single GlazingRow object to the PHPP "Components" worksheet.

        Return:
        ------
            * (str): The PHPP ID-name of the glazing component written to the PHPP.
        """

        for item in _glazing_row.create_xl_items(self.shape.name, _row_num=_row_num):
            self.xl.write_xl_item(item)
        return self.glazings.get_glazing_phpp_id_by_row_num(_row_num)

    def write_glazings(self, _glazing_rows: list[GlazingRow], *, clear_stale: bool = False) -> None:
        """Write a list of GlazingRow objects to the PHPP "Components" worksheet.

        Rows that would reach PHPP's own entries at the end of the block are left out, with a warning.
        Also warns if an earlier export left filled rows straight below the written ones; pass
        clear_stale=True to clear those rows' input columns as well.
        """
        self._write_block_rows(
            _glazing_rows,
            self.glazings,
            "glazings",
            _clear_columns=[
                str(self.shape.glazings.inputs.description.column),
                str(self.shape.glazings.inputs.g_value.column),
                str(self.shape.glazings.inputs.u_value.column),
            ],
            _clear_stale=clear_stale,
        )

    def write_single_frame(self, _row_num: int, _frame_row: FrameRow) -> str:
        """Write a single FrameRow object to the PHPP "Components" worksheet.

        Return:
        ------
            * (str): The PHPP ID-name of the frame component written to the PHPP.
        """
        for item in _frame_row.create_xl_items(self.shape.name, _row_num=_row_num):
            self.xl.write_xl_item(item)
        return self.frames.get_frame_phpp_id_by_row_num(_row_num)

    def write_frames(self, _frame_row: list[FrameRow], *, clear_stale: bool = False) -> None:
        """Write a list of FrameRow objects to the PHPP "Components" worksheet.

        Rows that would reach PHPP's own entries at the end of the block are left out, with a warning.
        Also warns if an earlier export left filled rows straight below the written ones; pass
        clear_stale=True to clear those rows' input columns as well.
        """
        self._write_block_rows(
            _frame_row,
            self.frames,
            "frames",
            _clear_columns=[
                str(self.shape.frames.inputs.description.column),
                str(self.shape.frames.inputs.u_value_left.column),
                str(self.shape.frames.inputs.u_value_right.column),
                str(self.shape.frames.inputs.u_value_bottom.column),
                str(self.shape.frames.inputs.u_value_top.column),
                str(self.shape.frames.inputs.width_left.column),
                str(self.shape.frames.inputs.width_right.column),
                str(self.shape.frames.inputs.width_bottom.column),
                str(self.shape.frames.inputs.width_top.column),
                str(self.shape.frames.inputs.psi_g_left.column),
                str(self.shape.frames.inputs.psi_g_right.column),
                str(self.shape.frames.inputs.psi_g_bottom.column),
                str(self.shape.frames.inputs.psi_g_top.column),
                str(self.shape.frames.inputs.psi_i_left.column),
                str(self.shape.frames.inputs.psi_i_right.column),
                str(self.shape.frames.inputs.psi_i_bottom.column),
                str(self.shape.frames.inputs.psi_i_top.column),
            ],
            _clear_stale=clear_stale,
        )

    def write_single_ventilator(self, _row_num: int, _ventilator_row: VentilatorRow) -> str:
        """Write a single VentilatorRow object to the PHPP "Components" worksheet.

        Return:
        ------
            * (str): The PHPP ID-name of the ventilator component written to the PHPP.
        """
        for item in _ventilator_row.create_xl_items(self.shape.name, _row_num=_row_num):
            self.xl.write_xl_item(item)
        return self.ventilators.get_ventilator_phpp_id_by_row_num(_row_num)

    def write_ventilators(self, _ventilator_row: list[VentilatorRow], *, clear_stale: bool = False) -> None:
        """Write a list of VentilatorRow objects to the PHPP "Components" worksheet.

        Rows that would reach PHPP's own entries at the end of the block are left out, with a warning.
        Also warns if an earlier export left filled rows straight below the written ones; pass
        clear_stale=True to clear those rows' input columns as well.
        """
        self._write_block_rows(
            _ventilator_row,
            self.ventilators,
            "ventilators",
            _clear_columns=[
                str(self.shape.ventilators.inputs.display_name.column),
                str(self.shape.ventilators.inputs.sensible_heat_recovery.column),
                str(self.shape.ventilators.inputs.latent_heat_recovery.column),
                str(self.shape.ventilators.inputs.electric_efficiency.column),
                str(self.shape.ventilators.inputs.frost_protection_reqd.column),
            ],
            _clear_stale=clear_stale,
        )
