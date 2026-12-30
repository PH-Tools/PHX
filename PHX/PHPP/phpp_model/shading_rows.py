# -*- Python Version: 3.10 -*-

"""Model class for a PHPP Shading/Shading-Entry row"""

import copy
from dataclasses import dataclass
from functools import partial

from PHX.model import components
from PHX.PHPP.phpp_localization import shape_model
from PHX.xl import xl_data


def shading_dimensions_with_reveal(
    _element: components.PhxApertureElement,
) -> components.PhxApertureShadingDimensions:
    """Return the shading dimensions of a window, with its installation depth as the reveal if none is authored.

    PHPP has one pair of reveal cells for the two sides of a window, so the distance from the glazing edge is
    the mean width of the side frames. The reveal above the glazing is not part of it.
    """
    dimensions = _element.shading_dimensions
    depth = _element.host.install_depth or 0.0
    # -- PHPP multiplies the reveal and the factors. Authored factors can already hold the reveal: those from
    # -- the honeybee-ph radiation component do.
    if (
        dimensions.o_reveal is not None
        or dimensions.d_reveal is not None
        or _element.winter_shading_factor is not None
        or _element.summer_shading_factor is not None
        or depth <= 0  # -- Not behind the wall surface. PHPP would take a 0 for entered shading
    ):
        return dimensions

    window_type = _element.host.window_type
    with_reveal = copy.copy(dimensions)  # -- The WUFI and METr exports read the original
    with_reveal.o_reveal = depth
    with_reveal.d_reveal = (window_type.frame_left.width + window_type.frame_right.width) / 2
    return with_reveal


@dataclass
class ShadingRow:
    """Model class for a single Window's Shading entry row.

    A factor of None is written as an empty cell. PHPP then uses the shading dimensions, or its
    own default if there are none.
    """

    __slots__ = (
        "shape",
        "shading_dims",
        "winter_shading_factor",
        "summer_shading_factor",
    )
    shape: shape_model.Shading
    shading_dims: components.PhxApertureShadingDimensions
    winter_shading_factor: float | None
    summer_shading_factor: float | None

    def _create_range(self, _field_name: str, _row_num: int) -> str:
        """Return the XL Range ("P12",...) for the specific field name."""
        col = getattr(self.shape.shading_rows.inputs, _field_name).column
        return f"{col}{_row_num}"

    def _get_target_unit(self, _field_name: str) -> str:
        "Return the right target unit for the PHPP item writing (IP | SI)"
        return getattr(self.shape.shading_rows.inputs, _field_name).unit

    def create_xl_items(self, _sheet_name: str, _row_num: int) -> list[xl_data.XlItem]:
        """Returns a list of the XL Items to write for this Surface Entry

        Arguments:
        ----------
            * _sheet_name: (str) The name of the worksheet to write to.
            * _row_num: (int) The row number to build the XlItems for
        Returns:
        --------
            * (List[XlItem]): The XlItems to write to the sheet.
        """
        create_range = partial(self._create_range, _row_num=_row_num)
        XLItemShading = partial(xl_data.XlItem, _sheet_name)
        items: list[xl_data.XlItem] = [
            XLItemShading(
                create_range("h_hori"),
                self.shading_dims.h_hori,
                "M",
                self._get_target_unit("h_hori"),
            ),
            XLItemShading(
                create_range("d_hori"),
                self.shading_dims.d_hori,
                "M",
                self._get_target_unit("d_hori"),
            ),
            XLItemShading(
                create_range("o_reveal"),
                self.shading_dims.o_reveal,
                "M",
                self._get_target_unit("o_reveal"),
            ),
            XLItemShading(
                create_range("d_reveal"),
                self.shading_dims.d_reveal,
                "M",
                self._get_target_unit("d_reveal"),
            ),
            XLItemShading(
                create_range("o_over"),
                self.shading_dims.o_over,
                "M",
                self._get_target_unit("o_over"),
            ),
            XLItemShading(
                create_range("d_over"),
                self.shading_dims.d_over,
                "M",
                self._get_target_unit("d_over"),
            ),
            XLItemShading(create_range("r_other_winter"), self.winter_shading_factor),
            XLItemShading(create_range("r_other_summer"), self.summer_shading_factor),
        ]

        items_merged = xl_data.merge_xl_item_row(items)

        return items_merged
