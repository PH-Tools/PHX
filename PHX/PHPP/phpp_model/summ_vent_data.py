# -*- Python Version: 3.10 -*-

"""Model classes for the PHPP 'SummVent' summer heat-recovery mode and window ventilation."""

from __future__ import annotations

from dataclasses import dataclass

from PHX.model.enums.hvac import PhxSummerBypassMode
from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model.xl_checkbox_group import checkbox_group_items
from PHX.xl import xl_data


class SummVentExportError(ValueError):
    """Raised when a summer heat-recovery mode cannot be mapped to PHPP."""


@dataclass
class SummerHrvMode:
    """A PHX summer heat-recovery mode mapped to the PHPP 'SummVent' checkbox group.

    Attributes:
        shape (shape_model.SummVent): The localized PHPP 'SummVent' worksheet shape.
        mode (PhxSummerBypassMode): The summer heat-recovery mode to select.
    """

    shape: shape_model.SummVent
    mode: PhxSummerBypassMode

    def create_xl_items(self, _sheet_name: str, _header_row: int) -> list[xl_data.XlItem]:
        """Return the four checkbox XlItems located relative to the section header row."""
        if not (input_shape := self.shape.columns.hrv_summer_mode):
            raise SummVentExportError(f"The '{self.shape.name}' worksheet layout is not mapped for this PHPP.")

        try:
            selected_index = input_shape.options[str(self.mode.value)]
        except (AttributeError, KeyError) as exc:
            raise SummVentExportError(
                f"The summer heat-recovery mode '{self.mode}' is not mapped for the '{self.shape.name}' worksheet."
            ) from exc

        addresses = [
            f"{input_shape.input_column}{_header_row + row_offset}" for row_offset in input_shape.option_row_offsets
        ]
        return checkbox_group_items(_sheet_name, addresses, selected_index)


@dataclass
class WindowAirChange:
    """A window ventilation air change rate for one PHPP 'SummVent' input cell.

    Attributes:
        shape (shape_model.SummVentWindowInputItem): The localized input cell.
        ach (float | None): The modeled air change rate (1/h). None or 0 if the model has no window ventilation.
    """

    shape: shape_model.SummVentWindowInputItem
    ach: float | None

    @property
    def is_modeled(self) -> bool:
        return self.ach is not None and self.ach > 0

    def create_xl_item(self, _sheet_name: str, _row: int) -> xl_data.XlItem:
        """Return the XlItem with the modeled air change rate."""
        return xl_data.XlItem(_sheet_name, f"{self.shape.input_column}{_row}", self.ach)

    def create_empty_phpp_xl_item(self, _sheet_name: str, _row: int, _result_row: int | None) -> xl_data.XlItem:
        """Return the XlItem with what an empty PHPP of this version has: a link to PHPP's own result, or 0."""
        result = self.shape.phpp_result
        value = f"={result.column}{_result_row}" if result else 0
        return xl_data.XlItem(_sheet_name, f"{self.shape.input_column}{_row}", value)
