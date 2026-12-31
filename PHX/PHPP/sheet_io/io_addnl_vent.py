# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP "Additional Vent" worksheet."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from itertools import groupby

from ph_units.unit_type import Unit

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model import exhaust_vent, vent_ducts, vent_space, vent_units
from PHX.PHPP.sheet_io._row_capacity import ROW_SEARCH_LIMIT, _is_number, rows_that_fit
from PHX.PHPP.sheet_io._stale_rows import (
    _cell_has_value,
    _read_column_with_integrity_guard,
    clear_rows,
    input_columns,
    warn_or_clear_stale_rows,
)
from PHX.xl import xl_app, xl_data
from PHX.xl.xl_data import col_offset, xl_writable

# Blank PHPP workbooks for all seven supported EN shapes were checked on 2026-09-13;
# these input fields contain template defaults on every entry row and must be preserved.
_TEMPLATE_DEFAULT_FIELDS_BY_SECTION: dict[str, frozenset[str]] = {
    "Rooms": frozenset({"period_high_speed", "period_high_time"}),
    "Ventilation units": frozenset({"frost_protection_type"}),
    "Ducts": frozenset(),
}


def _is_empty(_value: object) -> bool:
    return _value is None


def _find_row_in_column(
    _xl: xl_app.XLConnection,
    _sheet_name: str,
    _col: str,
    _row_start: int,
    _first_block_rows: int,
    _matches: Callable[[object], bool],
) -> int | None:
    """Return the first row at or below '_row_start' whose value matches, or None before ROW_SEARCH_LIMIT.

    The first read spans '_first_block_rows'; later reads continue in 500-row blocks.
    """
    block_start, block_rows = _row_start, _first_block_rows
    while block_start <= ROW_SEARCH_LIMIT:
        block_end = min(block_start + block_rows, ROW_SEARCH_LIMIT)
        values = _xl.get_single_column_data(
            _sheet_name=_sheet_name,
            _col=_col,
            _row_start=block_start,
            _row_end=block_end,
        )
        for row, value in enumerate(values, start=block_start):
            if _matches(value):
                return row
        block_start, block_rows = block_end + 1, 500
    return None


class Spaces:
    """Reads and writes ventilation space data in the PHPP 'Additional Vent' worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.AddnlVent) -> None:
        self.xl = _xl
        self.shape = _shape
        self.section_header_row: int | None = None
        self.section_first_entry_row: int | None = None
        self.section_last_entry_row: int | None = None

    def find_section_header_row(self, _row_start: int = 1, _row_end: int = 100) -> int:
        """Return the row number of the 'Rooms' section header."""

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.rooms.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        # -- The data begins at '_row_start', so enumerate from there: the
        # -- caller wants a worksheet row number, not an index into the block.
        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.rooms.locator_string_header in str(val):
                return i

        raise Exception(
            f'\nError: Not able to find the "Rooms" input section of '
            f'the "{self.shape.name}" worksheet? Please be sure the section '
            f'begins with the "{self.shape.rooms.locator_string_header}" '
            f'flag in column "{self.shape.rooms.locator_col_header}"?'
        )

    def find_section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the 'Rooms' section."""

        if not self.section_header_row:
            self.section_header_row = self.find_section_header_row()

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.rooms.locator_col_entry,
            _row_start=self.section_header_row,
            _row_end=self.section_header_row + 25,
        )

        for i, val in enumerate(xl_data, start=self.section_header_row):
            try:
                val = str(int(val))  # Value comes in as  "1.0" from Excel? # type: ignore
            except:
                continue

            if val == self.shape.rooms.locator_string_entry:
                return i

        raise Exception(
            f"\n\tError: Not able to find the first room entry row in the"
            f'"Rooms" section of the "{self.shape.name}" worksheet?'
        )

    def find_section_shape(self) -> None:
        self.section_header_row = self.find_section_header_row()
        self.section_first_entry_row = self.find_section_first_entry_row()
        self.section_last_entry_row = self.find_section_last_entry_row()

    def find_section_last_entry_row(self, _read_length: int = 50) -> int:
        """Return the row number of the last user-input entry row in the 'Rooms' section."""
        if not self.section_first_entry_row:
            self.section_first_entry_row = self.find_section_first_entry_row()

        # -- The Rooms block ends at the first empty cell in the locator column
        first_empty_row = _find_row_in_column(
            self.xl,
            self.shape.name,
            self.shape.rooms.locator_col_header,
            self.section_first_entry_row,
            _read_length,
            _is_empty,
        )
        if first_empty_row is None:
            raise Exception(
                f'Error: Unable to locate the end of the "Rooms" section of the "{self.shape.name}" worksheet in '
                f"{self.shape.rooms.locator_col_header}{self.section_first_entry_row}:"
                f"{self.shape.rooms.locator_col_header}{ROW_SEARCH_LIMIT}?"
            )
        return first_empty_row - 1


@dataclass
class VentilatorDeviceUsage:
    """Convenience class for organizing and cleaning the data."""

    display_name: str = "-"
    vent_unit_type_name: str = "-"
    quantity: int = 0
    hr_efficiency: Unit = field(default_factory=Unit)
    mr_efficiency: Unit = field(default_factory=Unit)

    @classmethod
    def from_phpp_data_row(cls, row: Sequence) -> VentilatorDeviceUsage:
        """Create a new instance from a row of data from PHPP."""
        obj = cls()

        if not row:
            return obj

        if row[1] not in ["-", "", "None", None]:
            # split off the "01ud-" prefix...
            obj.display_name = str(row[1]).strip()

        if row[2] not in ["-", "", "None", None]:
            # split off the "01ud-" prefix...
            obj.vent_unit_type_name = str(row[2]).split("-", 1)[-1].strip()

        if row[0] not in ["-", "", "None", None]:
            # split off the "01ud-" prefix...
            obj.quantity = int(float(row[0]))

        if row[14] not in ["-", "", "None", None, "N/A"]:
            obj.hr_efficiency = Unit(row[14], "-")

        if row[16] not in ["-", "", "None", None, "N/A"]:
            obj.mr_efficiency = Unit(row[16], "-")

        return obj


class VentUnits:
    """Reads and writes ventilation unit data in the PHPP 'Additional Vent' worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.AddnlVent):
        self.xl = _xl
        self.shape = _shape
        self._section_header_row: int | None = None
        self._section_first_entry_row: int | None = None
        self._section_last_entry_row: int | None = None

    @property
    def section_header_row(self) -> int:
        """Return the row number of the 'Area input' section header."""
        if not self._section_header_row:
            self._section_header_row = self.find_section_header_row()
        return self._section_header_row

    @property
    def section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the 'Area input' section."""
        if not self._section_first_entry_row:
            self._section_first_entry_row = self.find_section_first_entry_row()
        return self._section_first_entry_row

    @property
    def section_last_entry_row(self) -> int:
        """Return the row number of the last user-input entry row in the 'Area input' section."""
        if not self._section_last_entry_row:
            self._section_last_entry_row = self.find_section_last_entry_row()
        return self._section_last_entry_row

    def find_section_header_row(self, _row_start: int = 50, _row_end: int = 200) -> int:
        """Return the row number of the 'Vent-Units' section header."""
        RECURSION_LIMIT = 10_000

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.units.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.units.locator_string_header in str(val):
                return i

        # -- If the section is not found, try again with a larger read-block
        if _row_end < RECURSION_LIMIT:
            return self.find_section_header_row(_row_start=_row_end, _row_end=_row_end + 200)
        # -- If the section is still not found, raise an exception
        raise Exception(
            f'\nError: Not able to find the "Ventilation-Units" input section '
            f'of the "{self.shape.name}" worksheet? Please be sure the section '
            f'begins with the "{self.shape.units.locator_string_header}" '
            f'flag in column "{self.shape.units.locator_col_header}?" '
        )

    def find_section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the 'Vent Unit' section."""

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.units.locator_col_entry,
            _row_start=self.section_header_row,
            _row_end=self.section_header_row + 25,
        )

        for i, val in enumerate(xl_data, start=self.section_header_row):
            try:
                val = str(int(val))  # Value comes in as  "1.0" from Excel? # type: ignore
            except:
                continue

            if val == self.shape.units.locator_string_entry:
                return i

        raise Exception(
            f"\nError: Not able to find the first vent-unit entry row on the " f'"{self.shape.name}" worksheet?'
        )

    def find_section_last_entry_row(self, _rows: int = 50) -> int:
        """Return the row number of the very last user-input entry row in the 'Vent Unit' section."""

        # -- The units block ends at the first empty cell in the locator column
        first_empty_row = _find_row_in_column(
            self.xl,
            self.shape.name,
            self.shape.units.locator_col_entry,
            self.section_first_entry_row,
            _rows,
            _is_empty,
        )
        if first_empty_row is None:
            raise Exception(
                f"\nError: Not able to find the last vent-unit entry row on the "
                f'"{self.shape.name}" worksheet before row {ROW_SEARCH_LIMIT}?'
            )
        return first_empty_row - 1

    def find_section_shape(self) -> None:
        try:
            self._section_header_row = self.find_section_header_row()
        except Exception:
            # Try one more time using a larger read-block
            self._section_header_row = self.find_section_header_row(_row_start=1, _row_end=1000)
        self._section_first_entry_row = self.find_section_first_entry_row()
        self._section_last_entry_row = self.find_section_last_entry_row()

    def count_entry_rows(self) -> int:
        """Return the number of unit rows on the worksheet, including rows the user added.

        Locates the section again each time, because a user can add rows between two exports.
        """
        self.xl.forget_column_reads(self.shape.name)
        self.find_section_shape()
        return self.section_last_entry_row - self.section_first_entry_row + 1

    def get_unit_numbers_in_row_order(self, _count: int) -> list[xl_writable]:
        """Return the PHPP number of the first '_count' unit rows, or of all of them if there are fewer."""
        last_row = min(self.section_first_entry_row + _count - 1, self.section_last_entry_row)
        return _read_column_with_integrity_guard(  # type: ignore[return-value]
            self.xl, self.shape.name, self.shape.units.locator_col_entry, self.section_first_entry_row, last_row
        )

    def get_vent_unit_num_by_phpp_id(self, _phpp_id: str) -> xl_writable:
        """Return the phpp-number of the Ventilation unit from the Additional Ventilation worksheet.

        Arguments:
        ---------
            * _phpp_id: (str): The phpp style id name (ie: "01ud-MyVentUnit") of
                the ventilation unit to find.

        Returns:
        --------
            * (xl_writable): The value from the PHPP indicating the number of
                the Ventilation unit.
        """

        search_column = str(self.shape.units.inputs.unit_selected.column)

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=search_column,
            _row_start=self.section_first_entry_row,
            _row_end=self.section_last_entry_row,
        )

        for i, val in enumerate(xl_data, start=self.section_first_entry_row):
            if val == _phpp_id:
                num_col = col_offset(str(search_column), -3)
                return self.xl.get_data(self.shape.name, f"{num_col}{i}")

        raise Exception(
            f"Error: Cannot locate the Ventilation Unit: '{_phpp_id}' in"
            f" the '{self.shape.name}' worksheet Units section, column {search_column}?"
            f" Ensure that you enter the Ventilator-unit data into the '{self.shape.name}'"
            " worksheet before writing the spaces and ducts."
        )

    def get_ventilation_units(self) -> tuple[VentilatorDeviceUsage, ...]:
        """Return a tuple of VentilatorDeviceUsage objects from the PHPP worksheet."""
        input_shape = self.shape.units.inputs
        range_start = f"{input_shape.quantity.column}{self.section_first_entry_row}"
        range_end = f"{input_shape.temperature_below_defrost_used.column}{self.section_last_entry_row}"

        data = self.xl.get_data(
            self.shape.name,
            f"{range_start}:{range_end}",
        )
        if not isinstance(data, Collection):
            raise ValueError(
                f"There was a problem reading the ventilator-unit data from the "
                f"PHPP worksheet '{self.shape.name}', range: '{range_start}:{range_end}'?"
            )

        return tuple(VentilatorDeviceUsage.from_phpp_data_row(row) for row in data)


class VentDucts:
    """Reads and writes ventilation duct data in the PHPP 'Additional Vent' worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.AddnlVent) -> None:
        self.xl = _xl
        self.shape = _shape
        self.section_header_row: int | None = None
        self.section_first_entry_row: int | None = None
        self.section_last_entry_row: int | None = None

    def find_section_header_row(self, _row_start: int = 1, _row_end: int = 300) -> int:
        """Return the row number of the ventilation-duct section header."""
        SEARCH_ROW_LIMIT = 10_000

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.ducts.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.ducts.locator_string_header in str(val) and not self._is_numbered(i):
                return i

        # The Rooms section can be extended with inserted rows, which pushes the
        # downstream Units and Ducts sections beyond the initial search block.
        if _row_end < SEARCH_ROW_LIMIT:
            return self.find_section_header_row(
                _row_start=_row_end + 1,
                _row_end=min(_row_end + 300, SEARCH_ROW_LIMIT),
            )

        raise Exception(
            f'\n\tError: Not able to find the "Vent-Ducts" input section '
            f'of the "{self.shape.name}" worksheet? Please be sure the section '
            f'begins with the "{self.shape.ducts.locator_string_header}" '
            f"flag in column {self.shape.ducts.locator_col_header}?"
        )

    def _is_numbered(self, _row: int) -> bool:
        """Return True for the row of a Space or a unit. Their names are in the column that has the header text too."""
        return _is_number(self.xl.get_data(self.shape.name, f"{self.shape.units.locator_col_entry}{_row}"))

    def find_section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the 'Ducts' section."""

        if not self.section_header_row:
            self.section_header_row = self.find_section_header_row()

        # -- Duct entry rows carry no number or marker to locate by, so the first one sits a fixed,
        # -- per-shape offset below the header (verified against each version's blank workbook).
        return self.section_header_row + self.shape.ducts.first_entry_row_offset

    def find_section_last_entry_row(self, _rows: int = 100) -> int:
        """Return the row number of the very last user-input entry row in the 'Ducts' section."""

        if not self.section_first_entry_row:
            self.section_first_entry_row = self.find_section_first_entry_row()

        # -- The duct rows carry no numbers, but instruction text follows the last entry row;
        # -- use it as the end-of-section flag.
        end_marker_row = _find_row_in_column(
            self.xl,
            self.shape.name,
            self.shape.ducts.locator_col_entry,
            self.section_first_entry_row,
            _rows,
            lambda _value: self.shape.ducts.locator_string_end in str(_value),
        )
        if end_marker_row is None:
            raise Exception(
                f"\nError: Not able to find the last duct entry row on the "
                f'"{self.shape.name}" worksheet before row {ROW_SEARCH_LIMIT}?'
            )
        return end_marker_row - 1

    def find_section_shape(self) -> None:
        self.section_header_row = self.find_section_header_row()
        self.section_first_entry_row = self.find_section_first_entry_row()
        self.section_last_entry_row = self.find_section_last_entry_row()

    def count_entry_rows(self) -> int:
        """Return the number of duct rows on the worksheet, including rows the user added."""
        self.xl.forget_column_reads(self.shape.name)
        self.find_section_shape()
        assert self.section_first_entry_row and self.section_last_entry_row
        return self.section_last_entry_row - self.section_first_entry_row + 1


class AddnlVent:
    """IO Controller for the PHPP Additional Vent worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.AddnlVent) -> None:
        self.xl = _xl
        self.shape = _shape
        self.spaces = Spaces(self.xl, self.shape)
        self.vent_units = VentUnits(self.xl, self.shape)
        self.vent_ducts = VentDucts(self.xl, self.shape)
        # -- The unit rows 'write_vent_units' wrote, and if each is for exhaust devices. None if it did not run.
        self._written_unit_rows: dict[int, bool] | None = None

    def _write_section_rows(
        self,
        _rows: Sequence[
            vent_space.VentSpaceRow | vent_space.ExhaustVentRow | vent_units.VentUnitRow | vent_ducts.VentDuctRow
        ],
        _section: Spaces | VentUnits | VentDucts,
        _section_name: str,
        _input_block: (
            shape_model.AddnlVentRoomsInputBlockRooms
            | shape_model.AddnlVentRoomsInputBlockUnits
            | shape_model.AddnlVentRoomsInputBlockDucts
        ),
        *,
        _clear_stale: bool,
        _rows_at_end: Sequence[exhaust_vent.ExhaustDuctRow] = (),
        _unit_count: int = 0,
    ) -> int:
        """Locate a section's capacity, then write only rows that fit within it. Return the number of rows written.

        '_rows_at_end' go in the last rows of the section, and are not counted.
        """
        if not _rows and not _rows_at_end and not _clear_stale:
            return 0

        _section.find_section_shape()
        first_entry_row = _section.section_first_entry_row
        last_entry_row = _section.section_last_entry_row
        if first_entry_row is None or last_entry_row is None:
            raise ValueError(f"Unable to locate the {_section_name} entry rows on worksheet '{self.shape.name}'.")
        last_entry_row -= len(_rows_at_end)

        rows = rows_that_fit(
            self.xl,
            _rows,
            _warning="PHPPAddlVentCapacityWarning",
            _sheet_name=self.shape.name,
            _section_name=_section_name,
            _capacity=last_entry_row - first_entry_row + 1,
        )
        first_row_below = first_entry_row + len(rows)
        clear_columns = input_columns(_input_block.inputs, _TEMPLATE_DEFAULT_FIELDS_BY_SECTION[_section_name])
        if _section is self.vent_ducts:
            # -- A duct row leaves out the cells that do not apply to it (the other units, the other air
            # -- direction, the other duct shape), so an earlier duct in the same row would show through.
            marks = [name for name in type(_input_block.inputs).model_fields if name.startswith("duct_assign_")]
            columns = clear_columns if _clear_stale else input_columns(_input_block.inputs, marks)
            clear_rows(self.xl, self.shape.name, columns, list(range(first_entry_row, first_row_below)))
            if not _clear_stale:
                self._clear_marks_of_other_units(rows, first_entry_row, _unit_count)
                if _rows_at_end:
                    self._warn_replaced_ducts(last_entry_row + 1, last_entry_row + len(_rows_at_end))

        for start_row, block in ((first_entry_row, rows), (last_entry_row + 1, _rows_at_end)):
            row_items = [row.create_xl_items(self.shape.name, _row_num=i) for i, row in enumerate(block, start_row)]
            for item in xl_data.merge_xl_item_rows(row_items):
                self.xl.write_xl_item(item)
        warn_or_clear_stale_rows(
            self.xl,
            _sheet_name=self.shape.name,
            _section_name=_section_name,
            _search_columns=[str(_input_block.inputs.quantity.column)],
            _clear_columns=clear_columns,
            _row_start=first_row_below,
            _row_end=last_entry_row,
            _clear_stale=_clear_stale,
        )
        return len(rows)

    def _clear_marks_of_other_units(
        self, _duct_rows: Sequence[vent_ducts.VentDuctRow], _first_row: int, _unit_count: int
    ) -> None:
        """Clear the marks of the other units of this export in the rows that the ducts are about to be written to.

        A duct row writes only the marks of its own units, so with an earlier mark the duct would be theirs too. The
        marks of a unit that an earlier export left below the units of this one stay: without two of them, PHPP leaves
        out the heat recovery of the whole building.
        """
        if not _unit_count:
            return None
        columns = {
            number: getattr(self.shape.ducts.inputs, f"duct_assign_{number}").column
            for number in range(1, min(_unit_count, exhaust_vent.MAX_UNITS_WITH_DUCTS) + 1)
        }
        numbered_rows = enumerate(_duct_rows, start=_first_row)
        for own_numbers, group in groupby(numbered_rows, key=lambda item: set(item[1].phpp_vent_unit_numbers)):
            others = [column for number, column in columns.items() if number not in own_numbers]
            clear_rows(self.xl, self.shape.name, others, [row for row, _ in group])

    def _warn_replaced_ducts(self, _row_start: int, _row_end: int) -> None:
        """Warn if there is a duct in the rows that an ExhaustDuctRow is about to replace."""
        inputs = self.shape.ducts.inputs
        quantities, lengths = (
            _read_column_with_integrity_guard(self.xl, self.shape.name, str(column), _row_start, _row_end)
            for column in (inputs.quantity.column, inputs.duct_length.column)
        )
        cells = enumerate(zip(quantities, lengths, strict=True), start=_row_start)
        if rows := [str(row) for row, (quantity, length) in cells if quantity or _cell_has_value(length)]:
            self.xl.warn(
                f"\nPHPPExhaustVentWarning: PHX replaced the ducts in rows {', '.join(rows)} of worksheet "
                f"'{self.shape.name}'. It needs the last two duct rows for the marks of the exhaust devices.\n"
            )

    def write_spaces(
        self, _spaces: Sequence[vent_space.VentSpaceRow | vent_space.ExhaustVentRow], *, clear_stale: bool = False
    ) -> int:
        """Write VentSpaceRow and ExhaustVentRow objects to the Additional Vent worksheet. Return how many fit.

        Warns if filled rows remain below the written block in the Rooms section;
        pass clear_stale=True to blank those rows' non-default input columns as well.
        Also warns about the Spaces whose area is not the modeled one.
        """
        row_count = self._write_section_rows(
            _spaces,
            self.spaces,
            "Rooms",
            self.shape.rooms,
            _clear_stale=clear_stale,
        )
        if names := [
            row.phx_room_vent.display_name
            for row in _spaces[:row_count]
            if not isinstance(row, vent_space.ExhaustVentRow) and row.has_area_in_place_of_zero
        ]:
            self.xl.warn(
                f"\nPHPPAddlVentAreaWarning: these Spaces have an airflow but no floor area (TFA): {', '.join(names)}. "
                "PHPP cannot calculate the air change rate of a room with an area of 0, so their area on worksheet "
                f"'{self.shape.name}' is {vent_space.AREA_IN_PLACE_OF_ZERO} m2. Their airflow is not changed. "
                "Ignore the air change rates in these rows.\n"
            )
        return row_count

    def write_vent_units(self, _vent_units: list[vent_units.VentUnitRow], *, clear_stale: bool = False) -> None:
        """Write VentUnitRow objects to the PHPP Additional Vent worksheet.

        Warns if filled rows remain below the written block in the Ventilation units section;
        pass clear_stale=True to blank those rows' non-default input columns as well.
        """
        self._write_section_rows(
            _vent_units,
            self.vent_units,
            "Ventilation units",
            self.shape.units,
            _clear_stale=clear_stale,
        )
        first_row = self.vent_units.section_first_entry_row if _vent_units else 0
        self._written_unit_rows = {row: unit.is_exhaust for row, unit in enumerate(_vent_units, first_row)}

    def write_vent_ducts(
        self,
        _vent_ducts: Sequence[vent_ducts.VentDuctRow | exhaust_vent.ExhaustDuctRow],
        *,
        clear_stale: bool = False,
        unit_count: int | None = None,
    ) -> int:
        """Write VentDuctRow objects to the PHPP Additional Vent worksheet, and any ExhaustDuctRow in the last rows.

        Return how many VentDuctRow objects fit.

        Always clears the inputs of the rows it writes, except the marks that assign a duct to a unit. Of
        those, it clears the ones of the first 'unit_count' units, those of this export, and with
        clear_stale=True all of them. Default is the number of units that 'write_vent_units' wrote.

        Warns if filled rows remain below the written block in the Ducts section; pass
        clear_stale=True to blank those rows' input columns as well.
        """
        if unit_count is None:
            unit_count = len(self._written_unit_rows or ())
        return self._write_section_rows(
            [row for row in _vent_ducts if not isinstance(row, exhaust_vent.ExhaustDuctRow)],
            self.vent_ducts,
            "Ducts",
            self.shape.ducts,
            _clear_stale=clear_stale,
            _rows_at_end=[row for row in _vent_ducts if isinstance(row, exhaust_vent.ExhaustDuctRow)],
            _unit_count=unit_count,
        )

    def activate_variants(self, variants_worksheet_name: str, vent_unit_range: str) -> None:
        """Link the ventilation unit to the Variants worksheet, if there is only one unit.

        Variants has one ventilator selection for the whole project. Several units each keep their own
        ventilator, with a warning. Rows with no unit are not linked, and neither are the exhaust devices
        that 'write_vent_units' wrote: they are not ventilators to choose from.
        """
        self.vent_units.find_section_shape()
        inputs = self.shape.units.inputs
        first_row = self.vent_units.section_first_entry_row
        quantities = _read_column_with_integrity_guard(
            self.xl, self.shape.name, str(inputs.quantity.column), first_row, self.vent_units.section_last_entry_row
        )
        # -- PHX writes a quantity on every unit row, and it can be 0
        written_rows = self._written_unit_rows or {}
        unit_rows = [
            row
            for row, quantity in enumerate(quantities, start=first_row)
            if _cell_has_value(quantity) and not written_rows.get(row)
        ]
        if len(unit_rows) > 1:
            self.xl.warn(
                f"\nPHPPVariantsWarning: PHX did not link the {len(unit_rows)} ventilation units to worksheet "
                f"'{variants_worksheet_name}', which has one ventilator selection for the whole project. "
                f"Their selections on worksheet '{self.shape.name}' are not changed.\n"
            )
            return None

        for row in unit_rows:
            if self._written_unit_rows is not None and row not in written_rows:
                continue  # -- Left by an earlier export, so it can be for an exhaust device
            self.xl.write_xl_item(
                xl_data.XlItem(
                    self.shape.name,
                    f"{inputs.unit_selected.column}{row}",
                    f"={variants_worksheet_name}!{vent_unit_range}",
                )
            )

        return None

    def get_ventilation_units(self) -> tuple[VentilatorDeviceUsage, ...]:
        """Return a list of Ventilation Units found in the Worksheet."""
        return self.vent_units.get_ventilation_units()

    def read_space_data(self) -> list[list]:
        """Return all of the Space data from the worksheet.

        Data is returned 'by column' from the results section of the worksheet.
        """

        if not self.spaces.section_first_entry_row:
            self.spaces.section_first_entry_row = self.spaces.find_section_first_entry_row()

        if not self.spaces.section_last_entry_row:
            self.spaces.section_last_entry_row = self.spaces.find_section_last_entry_row()

        rng_start = f"{self.shape.rooms.locator_col_entry}{self.spaces.section_first_entry_row-3}"
        rng_end = f"{self.shape.rooms.last_col}{self.spaces.section_last_entry_row}"
        data = self.xl.get_data_by_columns(
            _sheet_name=self.shape.name,
            _range_address=f"{rng_start}:{rng_end}",
        )
        return data
