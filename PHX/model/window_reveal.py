# -*- Python Version: 3.10 -*-

"""The shading dimensions of a window as PHPP needs them, for the PHPP and the PPP export."""

from __future__ import annotations

import copy

from PHX.model import components


def installation_reveal(_element: components.PhxApertureElement) -> tuple[float, float] | None:
    """Return the reveal of a window that its installation depth gives, as (depth, distance from the glazing edge).

    PHPP has one pair of reveal cells for the two sides of a window, so the distance is the mean width of the
    side frames. The reveal above the glazing is not part of it. None if the window is not behind the wall
    surface: PHPP would take a depth of 0 for entered shading.
    """
    depth = _element.host.install_depth or 0.0
    if depth <= 0:
        return None
    window_type = _element.host.window_type
    return depth, (window_type.frame_left.width + window_type.frame_right.width) / 2


def dimensions_with_reveal(
    _element: components.PhxApertureElement,
) -> tuple[components.PhxApertureShadingDimensions, tuple[float, float] | None]:
    """Return the shading dimensions of a window. Its installation depth is the reveal, if none is authored.

    The second value is the reveal that is left out, because the authored factors can already hold it.
    """
    dimensions = _element.shading_dimensions
    is_authored = dimensions.o_reveal is not None or dimensions.d_reveal is not None
    reveal = None if is_authored else installation_reveal(_element)
    if reveal is None:
        return dimensions, None
    # -- PHPP multiplies the reveal and the factors. Authored factors can already hold the reveal: those from
    # -- the honeybee-ph radiation component do.
    if (_element.winter_shading_factor, _element.summer_shading_factor) != (None, None):
        return dimensions, reveal
    with_reveal = copy.copy(dimensions)  # -- The WUFI and METr exports read the original
    with_reveal.o_reveal, with_reveal.d_reveal = reveal
    return with_reveal, None
