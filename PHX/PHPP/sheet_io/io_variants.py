# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP "Variants" worksheet."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from string import ascii_lowercase

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.sheet_io._stale_rows import _read_column_with_integrity_guard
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


class Variants:
    """IO Controller for the PHPP "Variants" worksheet."""

    # -- The Building Assembly Layers section has a slot every other row, in every PHPP version.
    ASSEMBLY_LAYER_SLOTS = 26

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

        raise Exception(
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

        raise Exception(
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

        raise Exception(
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
        self.xl.write_xl_item(
            xl_data.XlItem(
                self.shape.name,
                f"{self.shape.assemblies.input_col}{self.start_assembly_layers + row_offset}",
                f"'{_assembly_name}",  # -- text, so that Excel does not turn a name like '1-2' into a date
            )
        )

        return None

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
        self._write_window_type_name(_window_type_name, slots[_window_type_num][1])

    def _write_window_type_name(self, _window_type_name: str, _row: int) -> None:
        # -- The leading apostrophe makes Excel keep the name as text, so that it matches the PHPP ID.
        # -- Without it, a name like '1-2' is stored as a date.
        self.xl.write_xl_item(
            xl_data.XlItem(self.shape.name, f"{self.shape.windows.input_col}{_row}", f"'{_window_type_name}")
        )

    def write_window_types(self, _window_type_names: Iterable[str]) -> dict[str, VariantWindowTypeName]:
        """Write each distinct Window Type name to its own slot on the Variants worksheet.

        Names already on the sheet keep their slots; new names take empty slots.

        Arguments:
        ----------
            * _window_type_names (Iterable[str]): The names to write. Repeats are written once,
                and blank names are ignored.

        Returns:
        --------
            * dict[str, VariantWindowTypeName]: The PHPP ID of each name written, keyed by name.
                ie: {'Casement': VariantWindowTypeName('a', 'Casement'), ...}
        """
        names = sorted({name for name in _window_type_names if name})
        slots = self.get_window_type_slots()
        assigned, new, overflow = self._plan_window_type_slots(names, slots)

        # -- Warn about names that did not fit in the empty slots
        if overflow:
            self.xl.warn(
                f"\nPHPPVariantsCapacityWarning: the model has {len(names)} window types but worksheet "
                f"'{self.shape.name}' has room for {len(slots)}. Not written, and left blank on their "
                f"windows: {', '.join(overflow)}.\n"
            )

        window_type_ids: dict[str, VariantWindowTypeName] = {}
        for name, (id_letter, row) in assigned.items():
            self._write_window_type_name_if_new(name, row, new)
            window_type_ids[name] = VariantWindowTypeName(id_letter, name)
        return window_type_ids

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

    @staticmethod
    def _clean_variant_slot_name(_name) -> str:
        """Return a slot name as written, without surrounding whitespace."""
        return str(_name).strip() if _name else ""

    @classmethod
    def _plan_variant_slots(cls, _names, _existing):
        """Assign names to variant slots, keeping the slots names already hold.

        A name already on the sheet keeps its slot, so the values entered
        under it stay with it on a re-export. New names take the empty
        slots. Slots holding names that are not in this export are never
        reused, so their values are not handed to another name.

        Arguments:
        ----------
            * _names: The sorted, de-duplicated names in this export.
            * _existing: (slot, name-or-None) pairs for every slot on the
                sheet, in slot order.

        Returns:
        --------
            * (assigned, new, stale, overflow): name -> slot for every name
                that got a slot (in name order), the subset of those written
                for the first time, the names left on the sheet from an
                earlier export, and the names that did not fit in the
                empty slots.
        """
        existing_by_name = {}
        for slot, name in _existing:
            cleaned = cls._clean_variant_slot_name(name)
            if cleaned and cleaned not in existing_by_name:
                cls._remember_variant_slot(existing_by_name, cleaned, slot)

        assigned = {  # -- names already on the sheet keep their slots
            name: existing_by_name[name] for name in _names if name in existing_by_name
        }
        empty_slots = [  # -- empty slots, in sheet order
            slot for slot, name in _existing if not cls._clean_variant_slot_name(name)
        ]
        new = {}
        overflow = []
        for name in _names:
            if name in assigned:
                continue
            if empty_slots:
                new[name] = empty_slots.pop(0)
                assigned[name] = new[name]
            else:
                overflow.append(name)

        stale = []
        for slot, name in _existing:
            cleaned = cls._clean_variant_slot_name(name)
            if cleaned and cls._is_stale_variant_slot(assigned, cleaned, slot):
                stale.append((slot, cleaned))

        assigned = {name: assigned[name] for name in _names if name in assigned}
        return assigned, new, stale, overflow

    def _warn_stale_variant_slots(self, _kind: str, _stale: list[str]) -> None:
        """Warn about variant slots still holding names from an earlier export."""
        if _stale:
            self.xl.warn(
                f"\nPHPPVariantsStaleWarning: worksheet '{self.shape.name}' still holds "
                f"{_kind} that are not in this export: {', '.join(_stale)}. They were "
                f"left in place; clear them in PHPP to free their slots.\n"
            )

    def _existing_window_type_slots(self, _slots):
        """Return (slot, name-or-None) for each window-type slot on the sheet."""
        return [
            (
                slot,
                self.xl.get_single_data_item(
                    self.shape.name, f"{self.shape.windows.input_col}{slot[1]}",
                ),
            )
            for slot in _slots
        ]

    def write_assembly_layers(
        self, _assembly_names: Iterable[str],
    ) -> list[VariantAssemblyLayerName]:
        """Write each distinct Assembly name to its own slot on the Variants worksheet.

        A name already on the sheet keeps its slot, so re-exporting does not
        move the values entered under it to another assembly. New names take
        the empty slots. Warns about names left on the sheet from an earlier
        export, and about names that do not fit in the empty slots.

        Arguments:
        ----------
            * _assembly_names (Iterable[str]): The names to write. Repeats are
                written once, and blank names are ignored.

        Returns:
        --------
            * list[VariantAssemblyLayerName]: The PHPP ID of each name written
                or kept, in name order.
        """
        names = sorted({name for name in _assembly_names if name})
        if not self.start_assembly_layers:
            self.start_assembly_layers = self.get_assembly_layers_start()

        col_data = self.xl.get_multiple_column_data(
            _sheet_name=self.shape.name,
            _col_start=col_offset(self.shape.assemblies.input_col, -1),
            _col_end=self.shape.assemblies.input_col,
            _row_start=self.start_assembly_layers + 1,
            _row_end=self.start_assembly_layers + 2 * self.ASSEMBLY_LAYER_SLOTS,
        )
        existing = []
        prefixes = {}
        for slot in range(self.ASSEMBLY_LAYER_SLOTS):
            row_index = 2 * slot
            prefix = col_data[row_index][0] if row_index < len(col_data) else None
            name = col_data[row_index][1] if row_index < len(col_data) else None
            existing.append((slot, name))
            prefixes[slot] = prefix

        assigned, new, stale, overflow = self._plan_assemblies(names, existing, prefixes)
        if overflow:
            self.xl.warn(
                f"\nPHPPVariantsCapacityWarning: the model has {len(names)} assemblies "
                f"but worksheet '{self.shape.name}' has room for "
                f"{self.ASSEMBLY_LAYER_SLOTS}. Not written, and left with their "
                f"standard (non-variant) values: {', '.join(overflow)}.\n"
            )
        self._warn_stale_variant_slots("assemblies", self._stale_labels(stale, prefixes))

        for name, slot in new.items():
            self.write_assembly_layer(name, slot)
        return [
            VariantAssemblyLayerName(prefix=str(prefixes[slot]), display_name=name)
            for name, slot in assigned.items()
            if prefixes.get(slot)
        ]

    def _plan_window_type_slots(self, _names, _slots):
        """Plan window-type slots against the names already on the sheet.

        Warns about names left on the sheet from an earlier export.

        Returns:
        --------
            * (assigned, new, overflow): name -> slot for every name that got
                a slot, the subset written for the first time, and the names
                that did not fit in the empty slots.
        """
        existing = self._existing_window_type_slots(_slots)
        assigned, new, stale, overflow = self._plan_variant_slots(_names, existing)
        self._warn_stale_variant_slots("window types", self._stale_labels(stale))
        return assigned, new, overflow

    def _write_window_type_name_if_new(self, _name, _row, _new) -> None:
        """Write a window-type name to its slot, unless it already holds it."""
        if _name in _new:
            self._write_window_type_name(_name, _row)

    @staticmethod
    def _remember_variant_slot(_existing_by_name, _cleaned: str, _slot) -> None:
        """Remember a slot by its name, with or without Excel's text marker."""
        _existing_by_name.setdefault(_cleaned, _slot)
        _existing_by_name.setdefault(_cleaned.lstrip("'").strip(), _slot)

    @staticmethod
    def _is_stale_variant_slot(_assigned, _cleaned: str, _slot) -> bool:
        """Return True if a slot holds a name that is not in this export."""
        if _assigned.get(_cleaned) == _slot:
            return False
        return _assigned.get(_cleaned.lstrip("'").strip()) != _slot

    @staticmethod
    def _stale_labels(_stale, _prefixes=None) -> list[str]:
        """Return 'name (slot X)' labels for stale variant slots."""
        labels = []
        for slot, name in _stale:
            if isinstance(slot, tuple):
                label = slot[0]
            elif _prefixes and _prefixes.get(slot):
                label = _prefixes[slot]
            else:
                label = slot
            labels.append(f"{name} (slot {label})")
        return labels

    def _plan_assemblies(self, _names, _existing, _prefixes):
        """Plan assembly slots, ignoring rows without a PHPP prefix.

        Rows without a prefix are section labels, not assembly slots.
        """
        if any(_prefixes.values()):
            _existing = [(slot, name) for slot, name in _existing if _prefixes.get(slot)]
        return self._plan_variant_slots(_names, _existing)
