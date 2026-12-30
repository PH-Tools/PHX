# -*- Python Version: 3.10 -*-

"""Model class for a PHPP Shading/Shading-Entry row"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass

from PHX.model import components, window_reveal
from PHX.PHPP.phpp_localization import shape_model
from PHX.xl import xl_data

# -- Published in this module before it moved to the model, so its old name stays.
installation_reveal = window_reveal.installation_reveal


@dataclass(slots=True)
class ShadingRow:
    """Model class for a single Window's Shading entry row.

    A factor of None is written as an empty cell. PHPP then uses the shading dimensions, or its
    own default if there are none.
    """

    shape: shape_model.Shading
    shading_dims: components.PhxApertureShadingDimensions
    winter_shading_factor: float | None
    summer_shading_factor: float | None
    # -- The reveal that is not written, because the authored factors can already hold it.
    left_out_reveal: tuple[float, float] | None = None

    @classmethod
    def from_aperture_element(cls, _shape: shape_model.Shading, _element: components.PhxApertureElement) -> ShadingRow:
        """Create the row of a window. Its installation depth is the reveal, if none is authored."""
        dimensions, left_out_reveal = window_reveal.dimensions_with_reveal(_element)
        return cls(
            _shape,
            dimensions,
            _element.winter_shading_factor,
            _element.summer_shading_factor,
            left_out_reveal=left_out_reveal,
        )

    def _create_range(self, _field_name: str, _row_num: int) -> str:
        """Return the XL Range ("P12",...) for the specific field name."""
        col = getattr(self.shape.shading_rows.inputs, _field_name).column
        return f"{col}{_row_num}"

    def _get_target_unit(self, _field_name: str) -> str | None:
        "Return the right target unit for the PHPP item writing (IP | SI)"
        return getattr(self.shape.shading_rows.inputs, _field_name).unit

    @property
    def values(self) -> dict[str, float | None]:
        """The value of each input PHX writes, by its field name in the shape file. None if the model has none."""
        dims = self.shading_dims
        return {
            "h_hori": dims.h_hori,
            "d_hori": dims.d_hori,
            "o_reveal": dims.o_reveal,
            "d_reveal": dims.d_reveal,
            "o_over": dims.o_over,
            "d_over": dims.d_over,
            "r_other_winter": self.winter_shading_factor,
            "r_other_summer": self.summer_shading_factor,
        }

    def reveal_from_earlier_export(self, _cells: Mapping[str, object]) -> set[str]:
        """Return the reveal fields, if the cells hold the reveal that is now left out. PHX wrote them, not the user."""
        if self.left_out_reveal is None:
            return set()
        for field_name, value in zip(("o_reveal", "d_reveal"), self.left_out_reveal, strict=True):
            written = self._create_xl_item("", field_name, 1, value).write_value
            found = _cells.get(field_name)
            if not isinstance(found, float) or not math.isclose(found, float(str(written)), abs_tol=1e-6):
                return set()
        return {"o_reveal", "d_reveal"}

    def _create_xl_item(
        self, _sheet_name: str, _field_name: str, _row_num: int, _value: float | None
    ) -> xl_data.XlItem:
        target_unit = self._get_target_unit(_field_name)
        input_unit = "M" if target_unit else None
        return xl_data.XlItem(_sheet_name, self._create_range(_field_name, _row_num), _value, input_unit, target_unit)

    def create_xl_items(self, _sheet_name: str, _row_num: int, _leave: Collection[str] = ()) -> list[xl_data.XlItem]:
        """Returns a list of the XL Items to write for this Surface Entry

        Arguments:
        ----------
            * _sheet_name: (str) The name of the worksheet to write to.
            * _row_num: (int) The row number to build the XlItems for
            * _leave: (Collection[str]) The fields whose cells must stay as they are.
        Returns:
        --------
            * (List[XlItem]): The XlItems to write to the sheet.
        """
        return xl_data.merge_xl_item_row(
            [
                self._create_xl_item(_sheet_name, field_name, _row_num, value)
                for field_name, value in self.values.items()
                if field_name not in _leave
            ]
        )
