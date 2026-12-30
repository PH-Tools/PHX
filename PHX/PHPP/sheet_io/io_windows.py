# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP Windows worksheet."""

from __future__ import annotations

from collections import Counter
from collections.abc import Generator
from typing import NamedTuple

from ph_units.unit_type import Unit

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model.windows_rows import WindowRow, get_name_from_glazing_id
from PHX.PHPP.sheet_io._row_capacity import rows_that_fit
from PHX.PHPP.sheet_io._stale_rows import _read_column_with_integrity_guard, warn_or_clear_stale_rows
from PHX.xl import xl_app
from PHX.xl.xl_data import XlItem, col_offset, merge_xl_item_rows

# -- The end marker sits this many rows below the last row with window formulas, in every supported
# -- version (checked by 'test_export_to_blank_templates.py'). Rows a user inserts go above both.
END_MARKER_OFFSET = 3

# -- The inputs 'WindowRow' writes. The others in the shape file are PHPP formulas, and must not be cleared.
WRITTEN_FIELDS = ("variant_input", "quantity", "description", "host", "glazing_id", "frame_id", "width", "height")
PSI_INSTALL_FIELDS = ("psi_i_left", "psi_i_right", "psi_i_bottom", "psi_i_top")


class WindowInRow(NamedTuple):
    """The window that an entry row holds, as far as the worksheet shows it."""

    name: object
    host_number: str
    host_name: str
    size: tuple
    place: tuple[int, int] | None  # -- If others share both names: its number among those of its size, and their count

    def is_same_window(self, _other: WindowInRow) -> bool:
        """Return True if a later export has the same window here. In doubt, return False.

        PHPP's number of the host surface changes when a surface is added, and a window can get a new size. Not both
        at once: that can be a window in another surface with the same name.
        """
        if (self.name, self.host_name, self.place) != (_other.name, _other.host_name, _other.place):
            return False
        if self.place is not None:
            return self.size == _other.size
        return self.size == _other.size or self.host_number == _other.host_number


class Windows:
    """IO Controller Class for PHPP "Windows" worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, shape: shape_model.Windows):
        self.xl = _xl
        self.shape = shape
        self._header_row: int | None = None
        self._first_entry_row: int | None = None
        self._last_entry_row: int | None = None

    @property
    def header_row(self) -> int:
        """The row number for the Window entry 'Header'."""
        if not self._header_row:
            self._header_row = self.find_header_row()
        return self._header_row

    @property
    def first_entry_row(self) -> int:
        """Return the starting row for the window data entry block."""
        if not self._first_entry_row:
            self._first_entry_row = self.find_first_entry_row()
        return self._first_entry_row

    @property
    def last_entry_row(self) -> int:
        """Return the last usable row of the window data entry block."""
        if not self._last_entry_row:
            self._last_entry_row = self.find_last_entry_row()
        return self._last_entry_row

    @property
    def row_capacity(self) -> int:
        """Return the number of window rows on the open worksheet, including rows the user added."""
        return self.last_entry_row - self.first_entry_row + 1

    @property
    def entry_range_start(self) -> str:
        return f"{self.shape.window_rows.locator_col_entry}{self.first_entry_row}"

    @property
    def entry_range_end(self) -> str:
        return f"{self.shape.window_rows.locator_col_entry}{self.last_entry_row}"

    @property
    def entry_range(self) -> str:
        """Return the range for the window data entry block."""
        return f"{self.entry_range_start}:{self.entry_range_end}"

    @property
    def windows_row_numbers(self) -> list[int]:
        """Return a list of all the window row numbers."""
        return list(range(self.first_entry_row, self.last_entry_row + 1))

    @property
    def used_window_row_numbers(self) -> Generator[int, None, None]:
        def has_window_data(_item) -> bool:
            return not (_item == "-" or _item == "<End of designPH import!>" or _item is None)

        data = self.xl.get_single_column_data(
            self.shape.name,
            str(self.shape.window_rows.inputs.description.column),
            self.first_entry_row,
            self.last_entry_row,
        )
        return (i for i, val in enumerate(data, start=self.first_entry_row) if has_window_data(val))

    def find_header_row(self, _row_start: int = 1, _read_length: int = 100) -> int:
        """Return the row number for the Window entry section 'Header'"""

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.window_rows.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_start + _read_length,
        )

        for i, val in enumerate(xl_data):
            if self.shape.window_rows.locator_string_header == val:
                return i

        raise Exception(
            f"Error: Cannot find the '{self.shape.window_rows.locator_string_header}' "
            f"header on the '{self.shape.name}' sheet, column {self.shape.window_rows.locator_string_header}?"
        )

    def find_first_entry_row(self, _start_row: int = 1, _read_length: int = 100) -> int:
        """Return the starting row for the window data entry block."""

        end_row = _start_row + _read_length
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.window_rows.locator_col_entry,
            _row_start=_start_row,
            _row_end=end_row,
        )

        for i, val in enumerate(xl_data, start=_start_row):
            if self.shape.window_rows.locator_string_entry in str(val):
                return i + 2

        if end_row < 10_000:
            return self.find_first_entry_row(_start_row=end_row, _read_length=1_000)

        raise Exception(
            f"Error: Cannot find the '{self.shape.window_rows.locator_string_entry}' "
            f"marker on the '{self.shape.name}' sheet, column {self.shape.window_rows.locator_col_entry}?"
        )

    def find_last_entry_row(self, _start_row: int | None = None) -> int:
        """Return the last usable row of the Window input section: the last one PHPP calculates."""
        if not _start_row:
            _start_row = self.first_entry_row
        elif _start_row > 10_000:
            raise Exception(
                f"Error: Cannot find the last row in the '{self.shape.name}' sheet, column {self.shape.window_rows_end.locator_col_entry}?"
            )

        _row_end = _start_row + 500
        xl_data = _read_column_with_integrity_guard(
            self.xl, self.shape.name, self.shape.window_rows_end.locator_col_entry, _start_row, _row_end
        )

        for i, val in enumerate(xl_data, start=_start_row):
            if self.shape.window_rows_end.locator_string_entry in str(val):
                return i - END_MARKER_OFFSET
        else:
            return self.find_last_entry_row(_row_end)

    def set_single_window_construction_ids(
        self,
        _row_num: int,
        _glazing_construction_id: str,
        _frame_construction_id: str,
    ) -> None:
        """Set the glazing and frame construction IDs for a single window.

        Arguments:
        ---------
            * _row_num: int
                The row number for the window to set the construction IDs for.
            * _glazing_construction_id: str
                The glazing construction ID to set.
            * _frame_construction_id: str
                The frame construction ID to set.

        Returns:
        --------
            * None
        """
        glazing_col = str(self.shape.window_rows.inputs.glazing_id.column)
        glazing_range = f"{glazing_col}{_row_num}"
        self.xl.write_xl_item(XlItem(self.shape.name, glazing_range, _glazing_construction_id))

        frame_col = str(self.shape.window_rows.inputs.frame_id.column)
        frame_range = f"{frame_col}{_row_num}"
        self.xl.write_xl_item(XlItem(self.shape.name, frame_range, _frame_construction_id))

    def write_single_window(self, _row_num: int, _window_row: WindowRow) -> None:
        """Write a single WindowRow object to the Windows worksheet."""
        for item in _window_row.create_xl_items(self.shape.name, _row_num=_row_num):
            self.xl.write_xl_item(item)

    def write_windows(self, _window_rows: list[WindowRow], *, clear_stale: bool = False) -> None:
        """Write a list of WindowRow objects to the Windows worksheet.

        Windows past the last entry row are left out, with a warning. Also warns if filled
        rows remain below the written ones; pass clear_stale=True to clear those rows as well.
        """
        if not _window_rows and not clear_stale:
            return

        rows = rows_that_fit(
            self.xl,
            _window_rows,
            _warning="PHPPWindowsCapacityWarning",
            _sheet_name=self.shape.name,
            _section_name="Windows",
            _capacity=self.row_capacity,
        )
        start = self.first_entry_row
        row_items = [row.create_xl_items(self.shape.name, _row_num=i) for i, row in enumerate(rows, start=start)]
        for item in merge_xl_item_rows(row_items):
            self.xl.write_xl_item(item)

        cleared_rows = warn_or_clear_stale_rows(
            self.xl,
            _sheet_name=self.shape.name,
            _section_name="Windows",
            _search_columns=self._columns("quantity"),
            _clear_columns=self._columns(*WRITTEN_FIELDS, *PSI_INSTALL_FIELDS),
            _row_start=start + len(rows),
            _row_end=self.last_entry_row,
            _clear_stale=clear_stale,
        )
        if (psi_install := self.shape.window_rows.empty_row_psi_install) is not None:
            columns = self._columns(*PSI_INSTALL_FIELDS)
            row_items = [
                [XlItem(self.shape.name, f"{col}{row}", psi_install) for col in columns] for row in cleared_rows
            ]
            for item in merge_xl_item_rows(row_items):
                self.xl.write_xl_item(item)

    def _columns(self, *_field_names: str) -> list[str]:
        """Return the column letter of each window-row input."""
        return [str(getattr(self.shape.window_rows.inputs, name).column) for name in _field_names]

    def get_windows_in_rows(self, _row_count: int | None = None) -> list[WindowInRow | None]:
        """Return the window in each entry row, or None for an empty row.

        With '_row_count', only the first rows count: those below them can be left from a longer export.
        """
        columns = [
            _read_column_with_integrity_guard(
                self.xl, self.shape.name, column, self.first_entry_row, self.last_entry_row
            )[:_row_count]
            for column in self._columns("description", "host", "width", "height")
        ]
        rows = []
        for name, host, *size in zip(*columns, strict=True):
            number, _, host_name = str(host or "").partition("-")
            rows.append((name, number, host_name, tuple(round(x, 3) if isinstance(x, float) else x for x in size)))

        count = Counter((name, host_name) for name, _, host_name, _ in rows)
        count_of_size = Counter((name, host_name, size) for name, _, host_name, size in rows)
        seen: Counter[tuple] = Counter()
        windows: list[WindowInRow | None] = []
        for name, number, host_name, size in rows:
            place = None
            if count[(name, host_name)] > 1:
                seen[(name, host_name, size)] += 1
                place = seen[(name, host_name, size)], count_of_size[(name, host_name, size)]
            windows.append(WindowInRow(name, number, host_name, size, place) if name or host_name else None)
        return windows

    def get_all_window_names(self) -> list[str]:
        """Return a list of all the window names found in the worksheet."""

        # -- Get all the window names from the description row
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.window_rows.inputs.description.column,  # type: ignore
            _row_start=self.first_entry_row,
            _row_end=self.last_entry_row,
        )

        return [str(_) for _ in xl_data if _]

    def get_total_window_area(self, _tolerance: float = 1.0) -> Unit:
        """Return the total window area from the PHPP Windows worksheet."""
        angle_data = self.xl.get_single_column_data(
            self.shape.name,
            str(self.shape.window_rows.inputs.vertical_angle.column),
            self.first_entry_row,
            self.last_entry_row,
        )
        area_data = self.xl.get_single_column_data(
            self.shape.name,
            str(self.shape.window_rows.inputs.window_area.column),
            self.first_entry_row,
            self.last_entry_row,
        )

        areas = []
        for angle, area in zip(angle_data, area_data, strict=False):
            if angle is None or area is None:
                continue
            if abs(90 - float(angle)) < _tolerance:
                areas.append(float(area))

        return Unit(sum(areas), str(self.shape.window_rows.inputs.window_area.unit))

    def get_total_skylight_area(self, _tolerance: float = 1.0) -> Unit:
        """Return the total skylight area from the PHPP Windows worksheet."""
        angle_data = self.xl.get_single_column_data(
            self.shape.name,
            str(self.shape.window_rows.inputs.vertical_angle.column),
            self.first_entry_row,
            self.last_entry_row,
        )
        area_data = self.xl.get_single_column_data(
            self.shape.name,
            str(self.shape.window_rows.inputs.window_area.column),
            self.first_entry_row,
            self.last_entry_row,
        )

        areas = []
        for angle, area in zip(angle_data, area_data, strict=False):
            if angle is None or area is None:
                continue
            if abs(90 - float(angle)) > _tolerance:
                areas.append(float(area))

        return Unit(sum(areas), str(self.shape.window_rows.inputs.window_area.unit))

    def get_all_glazing_names(self) -> set[str]:
        """Return a set of all the construction names used in the Areas worksheet."""
        glazing_data = self.xl.get_single_column_data(
            self.shape.name,
            str(self.shape.window_rows.inputs.glazing_id.column),
            self.first_entry_row,
            self.last_entry_row,
        )
        return {get_name_from_glazing_id(_d) for _d in glazing_data}

    def activate_variants(self) -> None:
        """Set the frame and glass values to link to the Variants worksheet."""

        # -- A window with no type keeps its own glazing and frame: PHPP returns blanks for a blank type.
        # -- This happens when the model has more window types than the Variants worksheet has room for.
        inputs = self.shape.window_rows.inputs
        quantities, types = (
            _read_column_with_integrity_guard(
                self.xl, self.shape.name, str(column), self.first_entry_row, self.last_entry_row
            )
            for column in (inputs.quantity.column, inputs.variant_input.column)
        )
        keeps_own_components = {
            row
            for row, (quantity, type_) in enumerate(zip(quantities, types, strict=True), start=self.first_entry_row)
            if quantity and not type_
        }

        for row_num in self.windows_row_numbers:
            if row_num in keeps_own_components:
                continue

            # -- Link Glazing to the variants type
            self.xl.write_xl_item(
                XlItem(
                    self.shape.name,
                    f"{self.shape.window_rows.inputs.glazing_id.column}{row_num}",
                    f"={col_offset(str(self.shape.window_rows.inputs.variant_input.column), 1)}{row_num}",
                )
            )

            # -- Link Frame to the variants type
            self.xl.write_xl_item(
                XlItem(
                    self.shape.name,
                    f"{self.shape.window_rows.inputs.frame_id.column}{row_num}",
                    f"={col_offset(str(self.shape.window_rows.inputs.variant_input.column), 2)}{row_num}",
                )
            )

    def scale_window_size(self, _row_num: int, _scale_factor: float) -> None:
        """Scale the size of a single window based on an overall scale-factor.

        This is used during baseline model generation to scale the size of the windows
        in order to set the total WWR to the specified code-required value (40%).

        Arguments:
        ----------
            * _row_num: int
                The row number of the window to scale.
            * _scale_factor: float
                The factor to scale the window by.
        """

        # -- Current dimensions of the rectangle
        # -- Get the length and width from the PHPP Windows worksheet
        width = self.xl.get_data(
            self.shape.name,
            f"{self.shape.window_rows.inputs.width.column}{_row_num}",
        )
        height = self.xl.get_data(
            self.shape.name,
            f"{self.shape.window_rows.inputs.height.column}{_row_num}",
        )

        # -- Calculate current area
        current_area = float(height) * float(width)  # type: ignore
        desired_area = current_area * _scale_factor

        # -- Calculate scaling factor
        # ** 0.5 is equivalent to taking the square root of the expression on the
        # left-hand side. This is because raising a number to the power of 1/2 is
        # the same as taking the square root of that number.
        edge_scaling_factor = (desired_area / current_area) ** 0.5

        # -- Scale the dimensions
        new_width = width * edge_scaling_factor
        new_height = height * edge_scaling_factor

        # -- Set the new dimensions
        self.xl.write_xl_item(
            XlItem(
                self.shape.name,
                f"{self.shape.window_rows.inputs.width.column}{_row_num}",
                new_width,
            )
        )
        self.xl.write_xl_item(
            XlItem(
                self.shape.name,
                f"{self.shape.window_rows.inputs.height.column}{_row_num}",
                new_height,
            )
        )

    def row_is_window(self, _row_num: int, _tolerance: float = 5.0) -> bool:
        """Return True if the row is a window, False otherwise."""
        col = str(self.shape.window_rows.inputs.vertical_angle.column)
        _range = f"{col}{_row_num}"
        v = self.xl.get_data(self.shape.name, _range)

        return abs(90.0 - float(v)) < _tolerance

    def row_is_skylight(self, _row_num: int, _tolerance: float = 5.0) -> bool:
        """Return True if the row is a skylight, False otherwise."""
        col = str(self.shape.window_rows.inputs.vertical_angle.column)
        _range = f"{col}{_row_num}"
        v = self.xl.get_data(self.shape.name, _range)

        return not abs(90.0 - float(v)) < _tolerance
