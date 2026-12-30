# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP "DHW+Distribution" worksheet."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from ph_units.unit_type import Unit

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model import hot_water_piping, hot_water_tank
from PHX.PHPP.sheet_io._stale_rows import _cell_has_value, _read_column_with_integrity_guard, clear_rows
from PHX.PHPP.sheet_io.io_exceptions import PipeHeaderNotFoundException
from PHX.xl import xl_app
from PHX.xl.xl_data import XlItem, col_offset

# -- PHPP has a column for each of five branch pipes, and for each of five circulation pipes.
PIPE_COLUMN_COUNT = 5
# -- The pipe inputs that are blank in an unused column. The others hold a formula or a default of the template.
_BLANK_PIPE_FIELDS = ("total_length", "diameter", "insul_thickness", "insul_reflective", "insul_conductivity")
# -- The tank inputs that are blank in an unused column. The type and the location have a default text there.
_BLANK_TANK_FIELDS = ("standby_losses", "storage_capacity", "standby_fraction", "water_temp")


class RecircPiping:
    """The Recirculation Piping Section Group"""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Dhw):
        self.xl = _xl
        self.shape = _shape
        self._header_row: int | None = None

    @property
    def pipe_shape(self) -> shape_model.DhwRecircPiping:
        """The locations of the inputs in this section."""
        return self.shape.recirc_piping

    @property
    def header_row(self) -> int:
        if not self._header_row:
            self._header_row = self.find_header_row()
        return self._header_row

    def find_header_row(self, _row_start: int = 100, _rows: int = 100) -> int:
        xl_data = _read_column_with_integrity_guard(
            self.xl, self.shape.name, self.shape.recirc_piping.locator_col_entry, _row_start, _row_start + _rows
        )

        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.recirc_piping.locator_string_entry == val:
                return i

        raise PipeHeaderNotFoundException(
            f"Error: Cannot find the '{self.shape.recirc_piping.locator_string_entry}' "
            f"header on the '{self.shape.name}' sheet, column {self.shape.recirc_piping.locator_string_entry}?"
        )


class BranchPiping:
    """The Branch Piping Section Group"""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Dhw):
        self.xl = _xl
        self.shape = _shape
        self._header_row: int | None = None

    @property
    def pipe_shape(self) -> shape_model.DhwBranchPiping:
        """The locations of the inputs in this section."""
        return self.shape.branch_piping

    @property
    def header_row(self) -> int:
        if not self._header_row:
            self._header_row = self.find_header_row()
        return self._header_row

    def find_header_row(self, _row_start: int = 100, _rows: int = 100) -> int:
        xl_data = _read_column_with_integrity_guard(
            self.xl, self.shape.name, self.shape.branch_piping.locator_col_entry, _row_start, _row_start + _rows
        )

        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.branch_piping.locator_string_entry == val:
                return i

        raise PipeHeaderNotFoundException(
            f"Error: Cannot find the '{self.shape.branch_piping.locator_string_entry}' "
            f"header on the '{self.shape.name}' sheet, column {self.shape.branch_piping.locator_string_entry}?"
        )


class DHWPiping:
    """The DHW Piping Section Group"""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Dhw):
        self.xl = _xl
        self.shape = _shape
        self._header_row: int | None = None
        self.recirc_piping = RecircPiping(self.xl, self.shape)
        self.branch_piping = BranchPiping(self.xl, self.shape)

    def find_header_row(self, _row_start: int = 100, _row_end: int = 200) -> int:
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.branch_piping.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.branch_piping.locator_string_header == val:
                return i

        raise Exception(
            f"Error: Cannot find the '{self.shape.branch_piping.locator_string_header}' "
            f"header on the '{self.shape.name}' sheet, column {self.shape.branch_piping.locator_string_header}?"
        )

    @property
    def header_row(self) -> int:
        if not self._header_row:
            self._header_row = self.find_header_row()
        return self._header_row

    def find_recirc_piping_start_row(self) -> int:
        return self.recirc_piping.header_row

    def find_branch_piping_start_row(self) -> int:
        return self.branch_piping.header_row


@dataclass
class TankData:
    """Convenience Wrapper for Tank Data read in from the PHPP."""

    type: str = ""
    heat_loss_rate: Unit = field(default_factory=Unit)
    volume: Unit = field(default_factory=Unit)

    @classmethod
    def from_phpp_data(cls, _d: dict[str, Any]) -> TankData:
        return cls(
            type=_d["type"],
            heat_loss_rate=Unit(_d["heat_loss_rate"], _d["heat_loss_rate_unit"]),
            volume=Unit(_d["volume"], _d["volume_unit"]),
        )


class Tank:
    """An individual tank entry item."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Dhw):
        self.xl = _xl
        self.shape = _shape
        self._entry_row_start: int | None = None

    @property
    def entry_row_start(self) -> int:
        """The row where the tank entry starts."""
        if not self._entry_row_start:
            self._entry_row_start = self.find_entry_row_start()
        return self._entry_row_start

    def find_entry_row_start(self) -> int:
        """Find the row where the tank entry starts."""
        return self.shape.tanks.entry_row_start

    def get_phpp_data(self, _tank_num: int) -> TankData:
        """Get the PHPP data for the specified tank number."""
        shape = self.shape.tanks
        rows = shape.input_rows
        col = getattr(shape.input_columns, f"tank_{_tank_num}")

        phpp_data = {
            "type": self.xl.get_data(
                self.shape.name,
                f"{col}{self.entry_row_start + rows.tank_type.row}",
            ),
            "heat_loss_rate": self.xl.get_data(
                self.shape.name,
                f"{col}{self.entry_row_start + rows.standby_losses.row}",
            ),
            "heat_loss_rate_unit": rows.standby_losses.unit,
            "volume": self.xl.get_data(
                self.shape.name,
                f"{col}{self.entry_row_start + rows.storage_capacity.row}",
            ),
            "volume_unit": rows.storage_capacity.unit,
        }

        return TankData.from_phpp_data(phpp_data)


class Tanks:
    """The Tanks (Storage Heat Loss) Section Group"""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Dhw) -> None:
        self.xl = _xl
        self.shape = _shape
        self._header_row: int | None = None

        self.tank_1 = Tank(self.xl, self.shape)
        self.tank_2 = Tank(self.xl, self.shape)

    @property
    def header_row(self) -> int:
        """The row where the tank header starts."""
        if not self._header_row:
            self._header_row = self.find_header_row()
        return self._header_row

    def find_header_row(self, _row_start: int = 150, _row_end: int = 200) -> int:
        """Find the row where the tank header starts."""
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.tanks.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        for i, val in enumerate(xl_data, start=_row_start):
            if self.shape.tanks.locator_string_header == val:
                return i

        raise Exception(
            f"Error: Cannot find the '{self.shape.tanks.locator_string_header}' "
            f"header on the '{self.shape.name}' sheet, column {self.shape.tanks.locator_string_header}?"
        )

    def get_all_tank_device_data(self) -> list[TankData]:
        """Get all the tank data from the spreadsheet."""
        return [
            self.tank_1.get_phpp_data(1),
            self.tank_2.get_phpp_data(2),
        ]


class HotWater:
    """IO Controller for the PHPP 'DHW+Distribution' PHPP worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Dhw):
        self.xl = _xl
        self.shape = _shape
        self.tanks = Tanks(self.xl, self.shape)
        self.dhw_piping = DHWPiping(self.xl, self.shape)

    def write_tanks(self, _phpp_hw_tanks: list[hot_water_tank.TankInput], *, clear_stale: bool = False) -> None:
        """Write the tank data to the spreadsheet.

        Warns about the tanks that an earlier export left in the other columns, and clears them if 'clear_stale'.
        """
        written: set[str] = set()
        for phpp_Tank_input in _phpp_hw_tanks:
            for item in phpp_Tank_input.create_xl_items(self.shape.name, self.tanks.tank_1.entry_row_start):
                self.xl.write_xl_item(item)
            written.add(phpp_Tank_input.input_column)
        self._warn_or_clear_stale_tanks(written, clear_stale)

    def _warn_or_clear_stale_tanks(self, _written: set[str], _clear_stale: bool) -> None:
        """Warn about the tanks in the columns that were not just written, and clear them if '_clear_stale'."""
        shape = self.shape.tanks
        rows = shape.input_rows
        start_row = self.tanks.tank_1.entry_row_start
        no_tank = shape.tank_type.options["0"]
        blank_offsets = sorted(getattr(rows, name).row for name in _BLANK_TANK_FIELDS)

        self.xl.forget_column_reads(self.shape.name)  # -- The user can have typed a tank since the last export
        # -- PHX never writes to the buffer tank column, so a tank there is the user's own.
        stale: list[str] = []
        for column in (shape.input_columns.tank_1, shape.input_columns.tank_2):
            if column in _written:
                continue
            values = _read_column_with_integrity_guard(
                self.xl, self.shape.name, column, start_row, start_row + blank_offsets[-1]
            )
            tank_type = values[rows.tank_type.row]
            if (_cell_has_value(tank_type) and tank_type != no_tank) or any(
                _cell_has_value(values[offset]) for offset in blank_offsets
            ):
                stale.append(column)
        if not stale:
            return None

        self.xl.warn(
            f"Warning: '{self.shape.name}' worksheet storage tanks section contains stale columns "
            f"{', '.join(stale)}. These are leftover entries from a previous export that should be cleared or "
            f"verified. PHPP counts the heat losses of a tank unless its type is '{no_tank}'."
        )
        if _clear_stale:
            clear_rows(self.xl, self.shape.name, stale, [start_row + offset for offset in blank_offsets])
            for column in stale:
                for row, text in (
                    (start_row + rows.tank_type.row, no_tank),
                    (start_row + rows.tank_location.row, shape.tank_location.options["1"]),
                ):
                    self.xl.write_xl_item(XlItem(self.shape.name, f"{column}{row}", text))
        return None

    def write_branch_piping(
        self, _phpp_branch_piping: list[hot_water_piping.BranchPipingInput], *, clear_stale: bool = False
    ) -> None:
        """Write the branch piping data to the spreadsheet.

        Warns about the pipes that an earlier export left in the other columns, and clears them if 'clear_stale'.
        """
        self._write_pipes("branch pipes", self.dhw_piping.branch_piping, _phpp_branch_piping, clear_stale)

    def write_recirc_piping(
        self, _phpp_recirc_piping: list[hot_water_piping.RecircPipingInput], *, clear_stale: bool = False
    ) -> None:
        """Write the recirc piping data to the spreadsheet.

        Warns about the pipes that an earlier export left in the other columns, and clears them if 'clear_stale'.
        """
        self._write_pipes("circulation pipes", self.dhw_piping.recirc_piping, _phpp_recirc_piping, clear_stale)

    def _write_pipes(
        self,
        _section_name: str,
        _section: BranchPiping | RecircPiping,
        _pipes: Sequence[hot_water_piping.BranchPipingInput | hot_water_piping.RecircPipingInput],
        _clear_stale: bool,
    ) -> None:
        """Write one column for each pipe group, and check the columns after them."""
        try:
            header_row = _section.header_row
        except PipeHeaderNotFoundException:
            if _pipes:
                raise
            return None  # -- Nothing to write, and no place where an earlier export can have written

        written: set[str] = set()
        for pipe_inputs in _pipes:
            for item in pipe_inputs.create_xl_items(self.shape.name, header_row):
                self.xl.write_xl_item(item)
                written.add(pipe_inputs.input_column)
        self._warn_or_clear_stale_pipes(_section_name, _section.pipe_shape, header_row, written, _clear_stale)
        return None

    def _warn_or_clear_stale_pipes(
        self,
        _section_name: str,
        _section: shape_model.DhwRecircPiping | shape_model.DhwBranchPiping,
        _header_row: int,
        _written: set[str],
        _clear_stale: bool,
    ) -> None:
        """Warn about the pipes in the columns that were not just written, and clear them if '_clear_stale'."""
        offsets = _section.input_rows_offset
        length_row = _header_row + offsets.total_length.row
        columns = [col_offset(_section.input_col_start, i) for i in range(PIPE_COLUMN_COUNT)]
        stale = [
            column
            for column in columns
            if column not in _written and _cell_has_value(self.xl.get_data(self.shape.name, f"{column}{length_row}"))
        ]
        if not stale:
            return None

        self.xl.warn(
            f"Warning: '{self.shape.name}' worksheet {_section_name} section contains stale columns "
            f"{', '.join(stale)}. These are leftover entries from a previous export that should be cleared or "
            "verified. PHPP counts their heat losses."
        )
        if _clear_stale:
            blank_fields = [name for name in _BLANK_PIPE_FIELDS if name in type(offsets).model_fields]
            rows = sorted(_header_row + getattr(offsets, name).row for name in blank_fields)
            clear_rows(self.xl, self.shape.name, stale, rows)
        return None

    def get_all_tank_device_data(self) -> list[TankData]:
        """Get all the tank data from the PHPP worksheet."""
        return self.tanks.get_all_tank_device_data()
