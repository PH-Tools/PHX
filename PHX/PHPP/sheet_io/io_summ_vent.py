# -*- Python Version: 3.10 -*-

"""Controller class for the PHPP 'SummVent' worksheet."""

from __future__ import annotations

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model import summ_vent_data
from PHX.PHPP.sheet_io.io_exceptions import FindSectionMarkerException
from PHX.xl import xl_app


class SummVentInputLocation:
    """Location of the summer heat-recovery checkbox group in 'SummVent'."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.SummVent):
        self.xl = _xl
        self.shape = _shape

    def find_input_row(self, _row_start: int = 1, _row_end: int = 150) -> int:
        """Return the row of the summer heat-recovery header in column Q."""
        if not (input_shape := self.shape.columns.hrv_summer_mode):
            raise summ_vent_data.SummVentExportError(
                f"The '{self.shape.name}' worksheet layout is not mapped for this PHPP."
            )

        row = self.xl.get_row_num_of_value_in_column(
            self.shape.name,
            _row_start,
            _row_end,
            input_shape.locator_col,
            input_shape.locator_string,
        )
        if row is not None:
            return row

        raise FindSectionMarkerException(input_shape.locator_string, self.shape.name, input_shape.locator_col)


class SummVent:
    """IO controller for the PHPP 'SummVent' worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.SummVent):
        self.xl = _xl
        self.shape = _shape
        self.io_hrv_summer_mode = SummVentInputLocation(_xl, _shape)

    def write_summer_hrv_mode(self, _phpp_model_obj: summ_vent_data.SummerHrvMode) -> None:
        """Write one selected summer heat-recovery mode and clear its three siblings."""
        header_row = self.io_hrv_summer_mode.find_input_row()
        for xl_item in _phpp_model_obj.create_xl_items(self.shape.name, header_row):
            self.xl.write_xl_item(xl_item)

    def _find_label_row(self, _shape: shape_model.SummVentWindowInputItem | shape_model.SummVentPhppResult) -> int:
        """Return the row of a window ventilation label."""
        row = self.xl.get_row_num_of_value_in_column(self.shape.name, 1, 150, _shape.locator_col, _shape.locator_string)
        if row is None:
            raise FindSectionMarkerException(_shape.locator_string, self.shape.name, _shape.locator_col)
        return row

    def write_window_air_change(
        self, _phpp_model_obj: summ_vent_data.WindowAirChange, *, clear_stale: bool = False
    ) -> None:
        """Write a modeled window air change rate. Without one, leave the cell to PHPP.

        PHPP calculates the rate itself from the window openings, through a formula in the same cell. An
        export replaces that formula, so without a modeled rate a number above zero in place of a formula
        comes from an earlier export or from the user: warn, and with 'clear_stale' put back what an empty
        PHPP has.
        """
        input_shape = _phpp_model_obj.shape
        if _phpp_model_obj.is_modeled:
            row = self._find_label_row(input_shape)
            self.xl.write_xl_item(_phpp_model_obj.create_xl_item(self.shape.name, row))
            return

        try:
            row = self._find_label_row(input_shape)
        except FindSectionMarkerException:
            return  # -- No cell that an earlier export could have written.

        address = f"{input_shape.input_column}{row}"
        value = self.xl.get_single_data_item(self.shape.name, address)
        if not isinstance(value, (int, float)) or value <= 0:
            return
        formula = self.xl.get_formula(self.shape.name, address)
        if formula is not None and formula.startswith("="):
            return

        cell = f"'{self.shape.name}' worksheet cell {address} ('{input_shape.locator_string}')"
        if formula is None:
            self.xl.warn(
                f"Warning: {cell} holds {value:g}, and the model has no window ventilation rate. PHX cannot see here "
                "whether PHPP calculated it or a previous export left it. It was not changed and should be verified."
            )
            return

        self.xl.warn(
            f"Warning: {cell} holds {value:g} in place of PHPP's own value, and the model has no window ventilation "
            "rate. It is left from a previous export or was typed by hand, and should be cleared or verified."
        )
        if clear_stale:
            result = input_shape.phpp_result
            result_row = self._find_label_row(result) if result else None
            self.xl.write_xl_item(_phpp_model_obj.create_empty_phpp_xl_item(self.shape.name, row, result_row))
