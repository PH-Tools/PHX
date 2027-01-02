# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP "Variants" worksheet."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from string import ascii_lowercase

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.sheet_io._stale_rows import _cell_has_value, _read_column_with_integrity_guard
from PHX.xl import xl_app, xl_data
from PHX.xl.xl_data import col_offset


@dataclass
class VariantAssemblyLayerName:
    """Variants Assembly PHPP ID."""

    prefix: str
    display_name: str

    @property
    def phpp_id(self) -> str:
        return f"{self.prefix}-{self.display_name}"


@dataclass
class VariantWindowTypeName:
    """Variants Window Type PHPP ID."""

    prefix: str
    display_name: str

    @property
    def phpp_id(self) -> str:
        return f"{self.prefix}-{self.display_name}"


@dataclass
class VariantSlot:
    """One slot for an Assembly or a Window Type, as it is on the Variants worksheet."""

    prefix: str  # -- PHPP's own ID letter. PHPP finds the values of a slot by this letter alone.
    row: int
    name: str
    has_values: bool  # -- True if the user typed a value for any variant


class _VariantSectionMissingError(Exception):
    """An expected section marker was not present on the Variants worksheet."""


class Variants:
    """IO Controller for the PHPP "Variants" worksheet."""

    # -- The Building Assembly Layers section has a slot every other row, in every PHPP version.
    ASSEMBLY_LAYER_SLOTS = 26
    VARIANT_COLUMNS = 99

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Variants):
        self.xl = _xl
        self.shape = _shape
        self.results_section_start_row: int | None = None
        self.user_input_section_start_row: int | None = None
        self.start_assembly_layers: int | None = None
        self.start_window_types: int | None = None
        self.start_ventilation: int | None = None

    def get_results_section_start(self, _start_row: int = 1, _read_length: int = 50) -> int:
        """Return the row number of the results section header."""
        # -- Get the data from Excel in one operation
        end_row = _start_row + _read_length
        col_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.results_header.locator_col_header,
            _row_start=_start_row,
            _row_end=end_row,
        )

        for i, column_val in enumerate(col_data, start=_start_row):
            if column_val == self.shape.results_header.locator_string_header:
                return i

        if end_row < 10_000:
            return self.get_results_section_start(_start_row=end_row, _read_length=500)

        raise Exception(
            f'Error: Unable to locate the "{self.shape.results_header.locator_string_header}" '
            f'section of the "{self.shape.name}" worksheet in '
            f"{self.shape.results_header.locator_col_header}{_start_row}:{self.shape.results_header.locator_col_header}{end_row}?"
        )

    def get_user_input_section_start(self, _start_row: int = 1, _read_length: int = 500) -> int:
        """Return the row number of the user-input section header."""
        # -- Get the data from Excel in one operation
        end_row = _start_row + _read_length
        col_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.input_header.locator_col_header,
            _row_start=_start_row,
            _row_end=end_row,
        )

        for i, column_val in enumerate(col_data, start=_start_row):
            if column_val == self.shape.input_header.locator_string_header:
                return i

        if end_row < 10_000:
            return self.get_user_input_section_start(_start_row=end_row, _read_length=500)

        raise _VariantSectionMissingError(
            f'Error: Unable to locate the "{self.shape.input_header.locator_string_header}" '
            f'section of the "{self.shape.name}" worksheet in '
            f"{self.shape.input_header.locator_col_header}{_start_row}:{self.shape.input_header.locator_col_header}{end_row}?"
        )

    def get_assembly_layers_start(self, _row_start: int | None = None, _rows: int = 100) -> int:
        """Return the row number of the start of the Building Assembly Layers variant section."""
        if not self.user_input_section_start_row:
            self.user_input_section_start_row = self.get_user_input_section_start()

        # -- Get the data from Excel in one operation
        row_start = _row_start or self.user_input_section_start_row
        col_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.assemblies.locator_col_header,
            _row_start=row_start,
            _row_end=row_start + _rows,
        )

        for i, column_val in enumerate(col_data, start=row_start):
            if column_val == self.shape.assemblies.locator_string_header:
                return i

        raise _VariantSectionMissingError(
            f'Error: Unable to locate the "{self.shape.assemblies.locator_string_header}" '
            f'section of the "{self.shape.name}" worksheet in column '
            f'"{self.shape.assemblies.locator_col_header}"?'
        )

    def get_window_types_start(self, _row_start: int | None = None, _rows: int = 300) -> int:
        """Return the row number of the start of the Window Types input section."""
        if not self.start_assembly_layers:
            self.start_assembly_layers = self.get_assembly_layers_start()

        # -- Get the data from Excel in one operation
        row_start = _row_start or self.start_assembly_layers
        col_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.windows.locator_col_header,
            _row_start=row_start,
            _row_end=row_start + _rows,
        )

        for i, column_val in enumerate(col_data, start=row_start):
            if column_val == self.shape.windows.locator_string_header:
                return i

        raise _VariantSectionMissingError(
            f'Error: Unable to locate the "{self.shape.windows.locator_string_header}" '
            f'section of the "{self.shape.name}" worksheet in column '
            f'"{self.shape.windows.locator_col_header}"?'
        )

    def get_ventilation_start(self, _row_start: int | None = None, _rows: int = 300) -> int:
        """Return the row number of the start of the Ventilation input section."""
        # -- Search below the last window type: its name is free text and could match the header.
        slots = self.get_window_type_slots()
        section_start = slots[-1][1] if slots else self.get_window_types_start()

        # -- Get the data from Excel in one operation
        row_start = _row_start or section_start + 1
        col_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.ventilation.locator_col_header,
            _row_start=row_start,
            _row_end=row_start + _rows,
        )

        for i, column_val in enumerate(col_data, start=row_start):
            if column_val == self.shape.ventilation.locator_string_header:
                return i

        raise Exception(
            f'Error: Unable to locate the "{self.shape.ventilation.locator_string_header}" '
            f'section of the "{self.shape.name}" worksheet in column '
            f'"{self.shape.ventilation.locator_col_header}"?'
        )

    def get_ventilation_input_item_rows(self) -> dict[str, int]:
        """Return a dict of the input items and their row-numbers for the ventilation items."""
        if not self.start_ventilation:
            self.start_ventilation = self.get_ventilation_start()

        read_data = self.xl.get_single_column_data(
            self.shape.name,
            self.shape.ventilation.input_col,
            self.start_ventilation + 1,
            self.start_ventilation + 10,
        )

        return {str(_): i for i, _ in enumerate(read_data, start=self.start_ventilation + 1)}

    def write_assembly_layer(self, _assembly_name: str, _assembly_num: int) -> None:
        """Write a new assembly layer to the Variants worksheet."""

        if not self.start_assembly_layers:
            self.start_assembly_layers = self.get_assembly_layers_start()

        # -- Variants assemblies are input every other row
        row_offset = (_assembly_num * 2) + 1
        self._write_name(self.shape.assemblies.input_col, self.start_assembly_layers + row_offset, _assembly_name)

        return None

    def _write_name(self, _column: str, _row: int, _name: str) -> None:
        # -- The leading apostrophe makes Excel keep the name as text, so that it matches the PHPP ID.
        # -- Without it, a name like '1-2' is stored as a date.
        self.xl.write_xl_item(xl_data.XlItem(self.shape.name, f"{_column}{_row}", f"'{_name}"))

    def _read_slots(self, _name_column: str, _prefixes: list[tuple[str, int]], _rows: int) -> list[VariantSlot]:
        """Return the slots at the (ID letter, row number) of '_prefixes', each '_rows' rows high."""
        if not _prefixes:
            return []

        first_row, last_row = _prefixes[0][1], _prefixes[-1][1] + _rows - 1
        self.xl.forget_column_reads(self.shape.name)  # -- a user can change a name between two calls
        names = _read_column_with_integrity_guard(self.xl, self.shape.name, _name_column, first_row, last_row)
        filled_rows = self._rows_with_typed_values(first_row, last_row)
        return [
            VariantSlot(
                prefix=prefix,
                row=row,
                name=str(names[row - first_row]) if _cell_has_value(names[row - first_row]) else "",
                has_values=not filled_rows.isdisjoint(range(row, row + _rows)),
            )
            for prefix, row in _prefixes
        ]

    def read_window_component_choices(self) -> set[str]:
        """Read literal choices within the window slots, excluding the active and formula columns."""
        if self.shape.name.upper() not in self.xl.worksheet_names:
            return set()

        try:
            slots = self.get_window_type_slots()
        except _VariantSectionMissingError:
            return set()
        if not slots:
            return set()

        rows_per_slot = slots[1][1] - slots[0][1] if len(slots) > 1 else 9
        rows = self._read_typed_values(slots[0][1], slots[-1][1] + rows_per_slot - 1)
        return {value for row in rows for value in row if isinstance(value, str) and value}

    def _read_typed_values(self, _first_row: int, _last_row: int) -> list[Sequence[object]]:
        """Read what was typed, including formulas whose values cannot be read on macOS."""
        # -- The first column after the active value belongs to PHPP: it holds formulas.
        first_column = col_offset(self.shape.active_value_column, 2)
        last_column = col_offset(self.shape.active_value_column, 1 + self.VARIANT_COLUMNS)

        rows = (
            self.xl.get_sheet_by_name(self.shape.name)
            .range(f"{first_column}{_first_row}:{last_column}{_last_row}")
            .formula
        )
        if not isinstance(rows, (list, tuple)):
            return []
        return [row for row in rows if isinstance(row, (list, tuple))]

    def _rows_with_typed_values(self, _first_row: int, _last_row: int) -> set[int]:
        """Return the rows where the user typed a value for any variant."""
        rows = self._read_typed_values(_first_row, _last_row)
        all_rows = range(_first_row, _last_row + 1)
        if len(rows) != len(all_rows) or any(len(row) != self.VARIANT_COLUMNS for row in rows):
            return set(all_rows)  # -- Excel left cells out: take no slot for an empty one
        return {row for row, typed in zip(all_rows, rows, strict=True) if any(map(_cell_has_value, typed))}

    def _assign_names(
        self, _names: Iterable[str], _slots: list[VariantSlot], _name_column: str, _kind: str
    ) -> tuple[list[VariantSlot], list[str]]:
        """Give each name a slot, and write the names that are not on the worksheet yet.

        A name that is on the worksheet stays in its slot, because the user types values for it there. New
        names go, in alphabetical order, to the slots that are empty or hold only an unused name. An unused
        name with typed values stays, with a warning: under another name, its values would be wrong.

        Arguments:
        ----------
            * _names (Iterable[str]): One entry for each slot needed. Assemblies can share a name.
            * _slots (list[VariantSlot]): Every slot of the section, from the top down.
            * _kind (str): What the names are, for the warnings. ie: "Assemblies"

        Returns:
        --------
            * tuple[list[VariantSlot], list[str]]: The slots in use, from the top down, and the names with no slot.
        """
        not_placed = Counter(_names)
        used: list[VariantSlot] = []
        free: list[VariantSlot] = []
        left_over: list[VariantSlot] = []
        for slot in _slots:
            if not_placed[slot.name]:
                not_placed[slot.name] -= 1
                used.append(slot)
            elif slot.name and slot.has_values:
                left_over.append(slot)
            else:
                free.append(slot)

        new_names = sorted(not_placed.elements())
        new_slots = free[: len(new_names)]
        for slot, name in zip(new_slots, new_names, strict=False):
            slot.name = name
            self._write_name(_name_column, slot.row, name)

        if left_over:
            self.xl.warn(
                f"\nPHPPVariantsLeftoverWarning: worksheet '{self.shape.name}' holds typed values for {_kind} that "
                f"are not in this model: {self._list_slots(left_over)}. PHX did not change these slots. If one was "
                "renamed, move its values to the slot of the new name. To free a slot, clear its name and values.\n"
            )
        if filled := [slot for slot in new_slots if slot.has_values]:
            self.xl.warn(
                f"\nPHPPVariantsValuesWarning: worksheet '{self.shape.name}' already held values, with no name, in "
                f"the slots that these {_kind} now use: {self._list_slots(filled)}. Check these values.\n"
            )
        if same_name := [slot for slot in new_slots if slot.name in {kept.name for kept in used if kept.has_values}]:
            self.xl.warn(
                f"\nPHPPVariantsSameNameWarning: this model has more {_kind} with the same name than worksheet "
                f"'{self.shape.name}' had, and PHX cannot tell them apart. New: {self._list_slots(same_name)}. Check "
                "that the values in each slot with this name are for the right one.\n"
            )
        return sorted(used + new_slots, key=lambda slot: slot.row), new_names[len(new_slots) :]

    @staticmethod
    def _list_slots(_slots: list[VariantSlot]) -> str:
        return ", ".join(f"'{slot.name}' (slot {slot.prefix})" for slot in _slots)

    def write_assembly_layers(self, _assembly_names: Iterable[str]) -> list[VariantAssemblyLayerName]:
        """Write the Assembly names to the Variants worksheet. A name that is already there keeps its slot.

        Arguments:
        ----------
            * _assembly_names (Iterable[str]): The name of every Assembly. Two that share a name get two slots.

        Returns:
        --------
            * list[VariantAssemblyLayerName]: The PHPP ID of each Assembly with a slot, from the top down.
        """
        if not self.start_assembly_layers:
            self.start_assembly_layers = self.get_assembly_layers_start()

        name_column = self.shape.assemblies.input_col
        first_row = self.start_assembly_layers + 1
        prefixes = _read_column_with_integrity_guard(
            self.xl,
            self.shape.name,
            col_offset(name_column, -1),
            first_row,
            first_row + 2 * self.ASSEMBLY_LAYER_SLOTS - 1,
        )
        slots = self._read_slots(
            name_column,
            [(str(prefix), row) for row, prefix in enumerate(prefixes, start=first_row) if _cell_has_value(prefix)],
            _rows=2,
        )
        used, _ = self._assign_names(_assembly_names, slots, name_column, "Assemblies")
        return [VariantAssemblyLayerName(slot.prefix, slot.name) for slot in used]

    def get_window_type_slots(self, _rows: int = 300) -> list[tuple[str, int]]:
        """Return the (ID letter, row number) of every slot in the Window Types input section, in order.

        PHPP marks the slots 'a', 'b', 'c' ... in the column left of the name. They are read from
        the workbook because their spacing is not fixed: 8 rows in PHPP 9, 9 rows in PHPP 10.
        """
        if not self.start_window_types:
            self.start_window_types = self.get_window_types_start()

        first_row = self.start_window_types + 1
        id_column = _read_column_with_integrity_guard(
            self.xl,
            self.shape.name,
            col_offset(self.shape.windows.input_col, -1),
            first_row,
            first_row + _rows,
        )

        slots: list[tuple[str, int]] = []
        for row, value in enumerate(id_column, start=first_row):
            if not (isinstance(value, str) and value in ascii_lowercase and len(value) == 1):
                continue
            if value != ascii_lowercase[len(slots)]:
                break  # -- a letter out of sequence belongs to the next section
            slots.append((value, row))
            if len(slots) == len(ascii_lowercase):
                break
        return slots

    def write_window_type(self, _window_type_name: str, _window_type_num: int) -> None:
        """Write a Window Type name to one slot on the Variants worksheet, counting slots from 0."""
        slots = self.get_window_type_slots()
        if not 0 <= _window_type_num < len(slots):
            raise ValueError(
                f"Cannot write window type '{_window_type_name}' to slot {_window_type_num} of the "
                f"'{self.shape.name}' worksheet: it has {len(slots)} slots, numbered from 0."
            )
        self._write_name(self.shape.windows.input_col, slots[_window_type_num][1], _window_type_name)

    def write_window_types(self, _window_type_names: Iterable[str]) -> dict[str, VariantWindowTypeName]:
        """Write each distinct Window Type name to its own slot on the Variants worksheet.

        A name that is already there keeps its slot. Warns, and leaves out the last new names, if there are
        more than free slots.

        Arguments:
        ----------
            * _window_type_names (Iterable[str]): The names to write. Repeats are written once,
                and blank names are ignored.

        Returns:
        --------
            * dict[str, VariantWindowTypeName]: The PHPP ID of each name written, keyed by name.
                ie: {'Casement': VariantWindowTypeName('a', 'Casement'), ...}
        """
        names = {name for name in _window_type_names if name}
        prefixes = self.get_window_type_slots()
        rows_per_slot = prefixes[1][1] - prefixes[0][1] if len(prefixes) > 1 else 9
        name_column = self.shape.windows.input_col
        slots = self._read_slots(name_column, prefixes, rows_per_slot)
        used, not_written = self._assign_names(names, slots, name_column, "window types")
        if not_written:
            self.xl.warn(
                f"\nPHPPVariantsCapacityWarning: the model has {len(names)} window types but worksheet "
                f"'{self.shape.name}' has {len(slots)} slots, and room for {len(used)} of them. Not written, and "
                f"left blank on their windows: {', '.join(not_written)}.\n"
            )
        return {slot.name: VariantWindowTypeName(slot.prefix, slot.name) for slot in used}

    def get_window_type_phpp_ids(self) -> dict[str, VariantWindowTypeName]:
        """Return the PHPP ID of every Window Type now on the Variants worksheet, keyed by name.

        ie: {'Casement': VariantWindowTypeName('a', 'Casement'), ...}
        """
        window_type_ids: dict[str, VariantWindowTypeName] = {}
        for id_letter, row in self.get_window_type_slots():
            name = self.xl.get_single_data_item(self.shape.name, f"{self.shape.windows.input_col}{row}")
            if name:
                window_type_ids[str(name)] = VariantWindowTypeName(id_letter, str(name))
        return window_type_ids

    def get_assembly_layer_phpp_ids(self) -> list[VariantAssemblyLayerName]:
        """Return a list of the Variants PHPP-ids for all assembly layers."""
        if not self.start_assembly_layers:
            self.start_assembly_layers = self.get_assembly_layers_start()

        # -- Get the data from Excel in one operation
        col_data = self.xl.get_multiple_column_data(
            _sheet_name=self.shape.name,
            _col_start=col_offset(self.shape.assemblies.input_col, -1),
            _col_end=self.shape.assemblies.input_col,
            _row_start=self.start_assembly_layers + 1,
            _row_end=self.start_assembly_layers + 2 * self.ASSEMBLY_LAYER_SLOTS,
        )

        return [
            VariantAssemblyLayerName(str(data_list[0]), str(data_list[1])) for data_list in col_data if all(data_list)
        ]

    def get_variant_results_data(self, _num_variants=5) -> list[list]:
        """Return the data from the Variants worksheet.

        Data is returned 'by column' from the results section of the worksheet.
        """
        if not self.results_section_start_row:
            self.results_section_start_row = self.get_results_section_start()

        if not self.user_input_section_start_row:
            self.user_input_section_start_row = self.get_user_input_section_start()

        start_column = col_offset(self.shape.results_header.locator_col_header, 1)
        end_column = col_offset(self.shape.assemblies.input_col, _num_variants + 3)
        rng = f"{start_column}{self.results_section_start_row-1}:{end_column}{self.user_input_section_start_row-1}"
        data = self.xl.get_data_by_columns(
            _sheet_name=self.shape.name,
            _range_address=rng,
        )
        return data
