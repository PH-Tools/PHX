# -*- Python Version: 3.10 -*-

"""PHX Component (Face, Aperture) Classes"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import ClassVar

from PHX.model import constructions, geometry
from PHX.model.enums.building import (
    ComponentColor,
    ComponentExposureExterior,
    ComponentFaceOpacity,
    ComponentFaceType,
    ThermalBridgeType,
)
from PHX.model.identity import IdentityNamespaces, allocate_identity


class PhxComponentBase:
    """Base class providing numeric identity for all PHX building components.

    Components built in a project identity scope share that project's component
    namespace. Standalone construction retains the session-level class counter
    as a backwards-compatible fallback.

    Attributes:
        _count (ClassVar[int]): Legacy standalone counter shared across subclasses.
    """

    _count: ClassVar[int] = 0

    def __init__(self):
        self._id_num: int = allocate_identity(IdentityNamespaces.COMPONENTS, PhxComponentBase)

    @property
    def id_num(self) -> int:
        return self._id_num

    def __str__(self):
        return f"{self.__class__.__name__}(id_num={self.id_num})"


class PhxComponentOpaque(PhxComponentBase):
    """An opaque building-envelope surface (wall, roof, or floor).

    Groups one or more polygons that share the same assembly construction,
    exposure conditions, and face type. May host child aperture components
    (windows/doors) that punch through the opaque area.

    Attributes:
        display_name (str): User-facing name for this component. Default: "".
        face_type (ComponentFaceType): Surface orientation category (wall, roof, floor).
            Default: ComponentFaceType.WALL.
        face_opacity (ComponentFaceOpacity): Opacity classification.
            Default: ComponentFaceOpacity.OPAQUE.
        color_interior (ComponentColor): Interior-side display color.
            Default: ComponentColor.EXT_WALL_INNER.
        color_exterior (ComponentColor): Exterior-side display color.
            Default: ComponentColor.EXT_WALL_INNER.
        exposure_exterior (ComponentExposureExterior): Exterior boundary condition
            (exterior air, ground, etc.). Default: ComponentExposureExterior.EXTERIOR.
        exposure_interior (int): Interior zone attachment number. Default: 1.
        interior_attachment_id (int): ID of the adjacent interior zone, or -1 if none.
            Default: -1.
        assembly (PhxConstructionOpaque): The opaque construction assembly assigned
            to this component. Default: new PhxConstructionOpaque().
        assembly_type_id_num (int): ID reference to the assembly type, or -1 if unset.
            Default: -1.
        apertures (list[PhxComponentAperture]): Child aperture components hosted on
            this surface. Default: [].
        polygons (list[PhxPolygon]): Geometry polygons defining this component's area.
            Default: [].
        aperture_polygon_ids_elsewhere (set[int]): IDs of the Aperture Element polygons which are in one of
            this Component's Apertures, but in another Component. A WUFI window component may hold the windows
            of a wall and of a roof, and both then have the same Aperture. Default: set().
        is_exterior_door (bool): True for an opaque door which people use to enter or leave the
            building. Default: False.
        opaque_shading_factor (float): Share of the incident solar radiation which reaches the opaque surface,
            from 0.0 (fully shaded) to 1.0 (no reduction). It has no effect on the apertures. Only METr gets it.
            Default: 1.0.
    """

    def __init__(self):
        super().__init__()

        self.display_name: str = ""
        self.is_exterior_door: bool = False
        self.opaque_shading_factor: float = 1.0
        self.face_type: ComponentFaceType = ComponentFaceType.WALL
        self.face_opacity: ComponentFaceOpacity = ComponentFaceOpacity.OPAQUE
        self.color_interior: ComponentColor = ComponentColor.EXT_WALL_INNER
        self.color_exterior: ComponentColor = ComponentColor.EXT_WALL_INNER
        self.exposure_exterior: ComponentExposureExterior = ComponentExposureExterior.EXTERIOR
        self.exposure_interior: int = 1
        self.interior_attachment_id: int = -1

        self.assembly: constructions.PhxConstructionOpaque = constructions.PhxConstructionOpaque()
        self.assembly_type_id_num: int = -1

        self.apertures: list[PhxComponentAperture] = []
        self.polygons: list[geometry.PhxPolygon] = []
        self.aperture_polygon_ids_elsewhere: set[int] = set()

    def __eq__(self, other: PhxComponentOpaque) -> bool:
        if (
            self.display_name != other.display_name
            or self.face_type != other.face_type
            or self.face_opacity != other.face_opacity
            or self.color_interior != other.color_interior
            or self.color_exterior != other.color_exterior
            or self.exposure_exterior != other.exposure_exterior
            or self.exposure_interior != other.exposure_interior
            or self.interior_attachment_id != other.interior_attachment_id
            or self.assembly_type_id_num != other.assembly_type_id_num
            or self.is_exterior_door != other.is_exterior_door
            or self.opaque_shading_factor != other.opaque_shading_factor
        ):
            return False

        # -- check the apertures
        if len(self.apertures) != len(other.apertures):
            return False
        for this_ap in self.apertures:
            if not any(this_ap == other_ap for other_ap in other.apertures):
                return False

        # -- check the polygons
        if len(self.polygons) != len(other.polygons):
            return False
        return all(any(this_poly == other_poly for other_poly in other.polygons) for this_poly in self.polygons)

    @property
    def u_value(self) -> float:
        """Whole-assembly U-value (W/m2K) from the assigned opaque construction."""
        return self.assembly.u_value

    @property
    def polygon_ids(self) -> set[int]:
        """Return a Set of all the Polygon-id numbers found in the Component's Polygon group."""
        return {polygon.id_num for polygon in self.polygons}

    @property
    def unique_key(self) -> str:
        """Returns a unique text key,. Useful for sorting / grouping / merging components."""
        key = (
            f"{self.face_type.value}-{self.face_opacity.value}-{self.exposure_interior}-{self.interior_attachment_id}-"
            f"{self.exposure_exterior.value}-{self.assembly_type_id_num}-{self.is_exterior_door}"
        )
        return key if self.opaque_shading_factor == 1.0 else f"{key}-{self.opaque_shading_factor}"

    @property
    def is_shade(self) -> bool:
        """True if this component is an opaque shading element (no interior zone attachment)."""
        if self.face_opacity != ComponentFaceOpacity.OPAQUE:
            return False
        return self.exposure_interior == -1

    @property
    def is_above_grade_wall(self) -> bool:
        """True if this component is a wall exposed to exterior air (above grade)."""
        if self.is_shade or self.face_type != ComponentFaceType.WALL:
            return False
        return self.exposure_exterior == ComponentExposureExterior.EXTERIOR

    @property
    def is_below_grade_wall(self) -> bool:
        """True if this component is a wall exposed to ground (below grade)."""
        if self.is_shade or self.face_type != ComponentFaceType.WALL:
            return False
        return self.exposure_exterior == ComponentExposureExterior.GROUND

    @property
    def is_above_grade_floor(self) -> bool:
        """True if this component is a floor exposed to exterior air (e.g. cantilever)."""
        if self.is_shade or self.face_type != ComponentFaceType.FLOOR:
            return False
        return self.exposure_exterior == ComponentExposureExterior.EXTERIOR

    @property
    def is_below_grade_floor(self) -> bool:
        """True if this component is a floor exposed to ground (slab-on-grade or basement)."""
        if self.is_shade or self.face_type != ComponentFaceType.FLOOR:
            return False
        return self.exposure_exterior == ComponentExposureExterior.GROUND

    @property
    def is_roof(self) -> bool:
        """True if this component is a roof or ceiling surface."""
        if self.is_shade:
            return False
        return self.face_type == ComponentFaceType.ROOF_CEILING

    @property
    def is_inner_partition(self) -> bool:
        """True if this component separates the same thermal zone on both sides (idIC == idEC > 0)."""
        return self.exposure_interior > 0 and self.exposure_exterior.value == self.exposure_interior

    def add_polygons(self, _input: Collection[geometry.PhxPolygon] | geometry.PhxPolygon) -> None:
        """Adds a new Polygon or Polygons to the Component's collection.

        Arguments:
        ----------
            * _input (Union[Collection[geometry.PhxPolygon], geometry.PhxPolygon]): The polygon or
                polygons to add to the component's collection.

        Returns:
        --------
            * None
        """
        if not isinstance(_input, Collection):
            _input = (_input,)

        for polygon in _input:
            self.polygons.append(polygon)

    @property
    def aperture_ids(self) -> set[int]:
        """Return a Set of all the Aperture-id numbers found in the Component's Aperture group."""
        return {aperture.id_num for aperture in self.apertures}

    @property
    def aperture_elements(self) -> list[PhxApertureElement]:
        """Return a list of all the Aperture Elements found in the Component's Aperture group."""
        return [element for aperture in self.apertures for element in aperture.elements]

    @property
    def hosted_aperture_elements(self) -> list[PhxApertureElement]:
        """Return the Aperture Elements which are in this Component.

        This leaves out the Elements which are in another Component that has the same Aperture.
        """
        return [
            element
            for element in self.aperture_elements
            if element.polygon is None or element.polygon.id_num not in self.aperture_polygon_ids_elsewhere
        ]

    def __add__(self, other: PhxComponentOpaque) -> PhxComponentOpaque:
        """Merge with another Component into a single new Component.

        Arguments:
        ----------
            * other (PhxComponentOpaque): The other PhxComponentOpaque to merge with.

        Returns:
        --------
            * (PhxComponentOpaque): A new Component with attributes merged.

        Raises:
        -------
            * ValueError: If the two have different opaque shading factors.
        """
        if self.opaque_shading_factor != other.opaque_shading_factor:
            raise ValueError(
                f"Cannot merge '{self.display_name}' and '{other.display_name}': their opaque shading factors are "
                f"{self.opaque_shading_factor} and {other.opaque_shading_factor}."
            )

        # -- Before the apertures are merged, since the new Component shares the list of this one
        hosted = self.hosted_aperture_elements + other.hosted_aperture_elements
        hosted_ids = {element.polygon.id_num for element in hosted if element.polygon}
        ids_elsewhere = (self.aperture_polygon_ids_elsewhere | other.aperture_polygon_ids_elsewhere) - hosted_ids

        new_compo = self.__class__()
        for attr_name, attr_val in vars(self).items():
            if attr_name.startswith("_"):
                continue
            setattr(new_compo, attr_name, attr_val)
        new_compo.aperture_polygon_ids_elsewhere = ids_elsewhere

        new_compo.display_name = f"{self.face_type.name} [{self.assembly.display_name}]"
        new_compo.polygons = self.polygons + other.polygons
        for phx_aperture in new_compo.apertures:
            phx_aperture.host = new_compo
        for phx_aperture in other.apertures:
            new_compo.add_aperture(phx_aperture)

        return new_compo

    def add_aperture(self, _aperture: PhxComponentAperture) -> None:
        """Add a new child PhxComponentAperture to the Component.

        Arguments:
        ----------
            * _aperture: (PhxComponentAperture): The new PhxComponentAperture to
                add as a child.
        Returns:
        --------
            * None
        """
        if _aperture.id_num not in self.aperture_ids:
            _aperture.host = self
            self.apertures.append(_aperture)

    def get_host_polygon_by_child_id_num(self, _id_num: int) -> geometry.PhxPolygon:
        """Return a single Polygon from the collection if it has the specified ID as a 'child'.

        If the specified ID number is not found, an Exception is raised.

        Arguments:
        ----------
            * _id_num: (int) The Polygon id-number to search the Component's collection for.
        Returns:
        -------
            * (PhxPolygon): The PhxPolygon with the specified id-number.
        """
        for polygon in self.polygons:
            if _id_num in polygon.child_polygon_ids:
                return polygon
        raise Exception(f"Error: Cannot find a host polygon for the child id_num: {_id_num}")

    def get_aperture_polygon_by_id_num(self, _id_num: int) -> geometry.PhxPolygon:
        """Return a single Polygon from the collection if it has the specified ID as a 'child'.

        If the specified ID number is not found, an Exception is raised.

        Arguments:
        ----------
            * _id_num: (int) The Polygon id-number to search the Component's collection for.
        Returns:
        -------
            * (PhxPolygon): The PhxPolygon with the specified id-number.
        """
        for aperture in self.apertures:
            for polygon in aperture.polygons:
                if polygon.id_num == _id_num:
                    return polygon
        raise Exception(f"Error: Cannot find an aperture polygon for the id_num: {_id_num}")

    def get_aperture_element_by_polygon_id_num(self, _id_num: int) -> PhxApertureElement:
        """Return a single Aperture Element from the collection if it has the specified ID.

        If the specified ID number is not found, an Exception is raised.

        Arguments:
        ----------
            * _id_num: (int) The Polygon id-number to search the Component's collection for.
        Returns:
        -------
            * (PhxApertureElement): The PhxApertureElement with the specified id-number.
        """
        for aperture in self.apertures:
            for element in aperture.elements:
                if not element.polygon:
                    continue

                if element.polygon.id_num == _id_num:
                    return element
        raise Exception(f"Error: Cannot find an aperture element for the id_num: {_id_num}")

    def set_assembly_type(self, _phx_construction: constructions.PhxConstructionOpaque):
        """Set the Assembly Type for the Component.

        Arguments:
        ----------
            * _phx_construction (constructions.PhxConstructionOpaque): The Construction to
                set as the Assembly Type.
        Returns:
        --------
            * None
        """
        self.assembly = _phx_construction
        self.assembly_type_id_num = _phx_construction.id_num

    def get_total_gross_component_area(self) -> float:
        """Return the total Gross area of the Component, apertures included.

        An opaque door is a Component of its own, so its area counts there and not in its host.
        """
        return sum([polygon.component_area for polygon in self.polygons])

    def get_total_aperture_area(self) -> float:
        """Return the total Gross area of the Aperture Elements which are in the Component."""
        return sum(element.area for element in self.hosted_aperture_elements)

    def get_total_net_component_area(self) -> float:
        """Return the total net area of the Component (gross - apertures)."""
        return self.get_total_gross_component_area() - self.get_total_aperture_area()

    def __str__(self):
        return f"{self.__class__.__name__}(id_num={self.id_num}, display_name={self.display_name})"


class PhxApertureShadingDimensions(PhxComponentBase):
    """PHPP old-style shading dimensions for an aperture element.

    Stores horizon, reveal, and overhang geometry used by PHPP's simplified
    shading factor calculation. All distances are in meters.

    Attributes:
        d_hori (float | None): Horizontal distance from the glass to the horizon
            shading object. Default: None.
        h_hori (float | None): Vertical distance from the glass bottom edge to the
            top of the horizon shading object. Default: None.
        d_reveal (float | None): Lateral reveal distance from the glass edge.
            Default: None.
        o_reveal (float | None): Reveal depth (perpendicular to the glass plane).
            Default: None.
        d_over (float | None): Vertical distance from the glass top edge up to the
            overhang. Default: None.
        o_over (float | None): Overhang depth (perpendicular to the glass plane).
            Default: None.
    """

    def __init__(self) -> None:
        super().__init__()

        # -- Horizon Objects
        self.d_hori: float | None = None  # Horizontal distance to the shading
        self.h_hori: float | None = None  # Vertical distance to the shading top

        # -- Shading to the sides (reveal)
        self.d_reveal: float | None = None  # Reveal distance 'over' from glass
        self.o_reveal: float | None = None  # Reveal depth from glass

        # -- Overhand Shading
        self.d_over: float | None = None  # Overhang height 'up' from glass
        self.o_over: float | None = None  # Overhang Depth from glass


@dataclass
class PhxApertureElementPsiInstall:
    """Resolved per-edge psi-install values (W/mK) for a single aperture element.

    Values are the *effective* installation psi-values for the element's four edges,
    resolved upstream (honeybee-ph Install Types over construction defaults). When an
    element carries no resolved values, consumers fall back to the host window-type's
    per-edge ``frame_*.psi_install`` values (see PhxApertureElement.resolved_psi_install).
    """

    top: float = 0.0
    right: float = 0.0
    bottom: float = 0.0
    left: float = 0.0

    @property
    def values(self) -> tuple[float, float, float, float]:
        """The four edge values in (top, right, bottom, left) order."""
        return (self.top, self.right, self.bottom, self.left)

    @property
    def unique_key(self) -> str:
        """A stable, content-keyed identity string for grouping / variant synthesis."""
        return "psi({:.4f},{:.4f},{:.4f},{:.4f})".format(*self.values)


class PhxApertureElement(PhxComponentBase):
    """A single sash or glazing unit within an aperture component.

    Each aperture (window/door) contains one or more elements representing
    individual panes or operable sashes. The element carries its own polygon
    geometry, shading factors, and PHPP-style shading dimensions.

    Attributes:
        host (PhxComponentAperture): The parent aperture component that owns this element.
        display_name (str): User-facing name. Default: "".
        polygon (PhxPolygonRectangular | PhxPolygon | None): The element's planar
            geometry. None if not yet assigned. Default: None.
        winter_shading_factor (float | None): Additional shading reduction factor for the
            heating season (0-1), or None if it is not set. Default: None.
        summer_shading_factor (float | None): Additional shading reduction factor for the
            cooling season (0-1), or None if it is not set. Default: None.
        shading_dimensions (PhxApertureShadingDimensions): PHPP-style horizon, reveal,
            and overhang dimensions. Default: new PhxApertureShadingDimensions().
        install_psi (PhxApertureElementPsiInstall | None): The element's resolved
            per-edge psi-install values, or None to use the window-type's values.
            Default: None.
    """

    def __init__(self, _host: PhxComponentAperture):
        super().__init__()

        self.host: PhxComponentAperture = _host
        self.display_name: str = ""
        self.polygon: geometry.PhxPolygonRectangular | geometry.PhxPolygon | None = None
        self.winter_shading_factor: float | None = None
        self.summer_shading_factor: float | None = None
        self.shading_dimensions = PhxApertureShadingDimensions()
        self.install_psi: PhxApertureElementPsiInstall | None = None

    @property
    def resolved_psi_install(self) -> PhxApertureElementPsiInstall:
        """The element's effective per-edge psi-install values (W/mK).

        The element's own resolved values when set, otherwise the host
        window-type's per-edge frame psi-install values.
        """
        if self.install_psi is not None:
            return self.install_psi
        window_type = self.host.window_type
        return PhxApertureElementPsiInstall(
            top=window_type.frame_top.psi_install,
            right=window_type.frame_right.psi_install,
            bottom=window_type.frame_bottom.psi_install,
            left=window_type.frame_left.psi_install,
        )

    @property
    def area(self) -> float:
        """Return the area of the element's polygon."""
        if self.polygon is None:
            return 0.0
        return self.polygon.area

    @property
    def width(self) -> float:
        """Width of the element's polygon. See PhxPolygon.calculate_width_and_height for other shapes."""
        if not self.polygon:
            return 0.0
        if isinstance(self.polygon, geometry.PhxPolygonRectangular):
            return self.polygon.width
        return self.polygon.calculate_width_and_height()[0]

    @property
    def height(self) -> float:
        """Height of the element's polygon. See PhxPolygon.calculate_width_and_height for other shapes."""
        if not self.polygon:
            return 0.0
        if isinstance(self.polygon, geometry.PhxPolygonRectangular):
            return self.polygon.height
        return self.polygon.calculate_width_and_height()[1]

    @property
    def frame_element_areas(self) -> list[tuple[constructions.PhxWindowFrameElement, float]]:
        """Return the (frame-element, area) pairs for the four sides of the Aperture Element.

        The corner squares are assigned to the top/bottom edges (the left/right edges
        are shortened by the top and bottom frame-widths), matching the convention used
        by ``frame_area``. Returns an empty list if the element has no polygon geometry.
        """
        if not self.polygon:
            return []

        # -- Get the frame elements and widths
        window_type = self.host.window_type
        frame_w_top = window_type.frame_top.width
        frame_w_bottom = window_type.frame_bottom.width

        # -- Get the frame lengths (remove the top/bottom frame width from the sides)
        frame_l_side = self.height - (frame_w_top + frame_w_bottom)
        return [
            (window_type.frame_top, self.width * frame_w_top),
            (window_type.frame_bottom, self.width * frame_w_bottom),
            (window_type.frame_left, frame_l_side * window_type.frame_left.width),
            (window_type.frame_right, frame_l_side * window_type.frame_right.width),
        ]

    @property
    def frame_area(self) -> float:
        """Return the area of the frame in the Aperture Element."""
        if not self.polygon:
            return 1.0

        return sum(area for _, area in self.frame_element_areas)

    @property
    def frame_factor(self) -> float:
        """Return the % of the Aperture Element which is frame (as opposed to glazing)."""
        try:
            return self.frame_area / self.area
        except ZeroDivisionError:
            return 0.0

    @property
    def glazing_area(self) -> float:
        """Return the area of the glazing in the Aperture Element."""
        return self.area * self.glazing_factor

    @property
    def glazing_factor(self) -> float:
        """Return the % of the Aperture Element which is glazing (as opposed to frame)."""
        return 1 - self.frame_factor

    def is_equivalent(self, other: PhxApertureElement) -> bool:
        """Return True if the two elements are equivalent."""
        TOLERANCE = 0.001
        for this_factor, other_factor in (
            (self.winter_shading_factor, other.winter_shading_factor),
            (self.summer_shading_factor, other.summer_shading_factor),
        ):
            if this_factor is None or other_factor is None:
                if this_factor is not other_factor:
                    return False
            elif abs(this_factor - other_factor) > TOLERANCE:
                return False

        if self.resolved_psi_install.unique_key != other.resolved_psi_install.unique_key:
            return False

        return self.polygon == other.polygon

    def polygons_are_equivalent(self, other: PhxApertureElement) -> bool:
        """Return True if the two elements have equivalent polygons."""
        return self.polygon == other.polygon

    def scale(self, _scale_factor: float) -> None:
        """Scale the element's polygon by the specified factor."""
        if self.polygon:
            self.polygon.scale(_scale_factor)


class PhxComponentAperture(PhxComponentBase):
    """A transparent building-envelope component (window or door) with one or more sash elements.

    An aperture is always hosted on a parent ``PhxComponentOpaque`` surface. It
    references a ``PhxConstructionWindow`` for frame/glazing properties and contains
    one or more ``PhxApertureElement`` objects representing individual sashes or
    fixed panes.

    Attributes:
        host (PhxComponentOpaque): The parent opaque component this aperture is installed in.
        display_name (str): User-facing name. Default: "".
        face_type (ComponentFaceType): Surface type classification.
            Default: ComponentFaceType.WINDOW.
        face_opacity (ComponentFaceOpacity): Opacity classification.
            Default: ComponentFaceOpacity.TRANSPARENT.
        color_interior (ComponentColor): Interior-side display color.
            Default: ComponentColor.WINDOW.
        color_exterior (ComponentColor): Exterior-side display color.
            Default: ComponentColor.WINDOW.
        exposure_interior (int): Interior zone attachment number. Default: 1.
        exposure_exterior (ComponentExposureExterior): Exterior boundary condition.
            Default: ComponentExposureExterior.EXTERIOR.
        interior_attachment_id (int): ID of the adjacent interior zone, or -1 if none.
            Default: -1.
        window_type (PhxConstructionWindow): Window construction (frame and glazing
            properties). Default: new PhxConstructionWindow().
        shade_type_id_num (int): ID of the Aperture's own shade type, or -1 for no shade.
            If it is not set, the window type's 'id_num_shade' applies. Default: not set.
        variant_type_name (str): Name key used to group apertures by window-type variant.
            Default: "_unnamed_type_".
        elements (list[PhxApertureElement]): Child sash/pane elements. Default: [].
    """

    def __init__(self, _host: PhxComponentOpaque) -> None:
        super().__init__()

        self.host = _host

        self.display_name: str = ""
        self.face_type: ComponentFaceType = ComponentFaceType.WINDOW
        self.face_opacity: ComponentFaceOpacity = ComponentFaceOpacity.TRANSPARENT
        self.color_interior: ComponentColor = ComponentColor.WINDOW
        self.color_exterior: ComponentColor = ComponentColor.WINDOW
        self.exposure_interior: int = 1
        self.exposure_exterior: ComponentExposureExterior = ComponentExposureExterior.EXTERIOR
        self.interior_attachment_id: int = -1

        self.window_type: constructions.PhxConstructionWindow = constructions.PhxConstructionWindow()
        self._shade_type_id_num: int | None = None

        self.variant_type_name: str = "_unnamed_type_"
        self._install_depth: float = 0.1016  # m
        self._default_monthly_shading_correction_factor: float = 0.5

        self.elements: list[PhxApertureElement] = []

    @property
    def install_depth(self) -> float:
        """Return the installation depth of the Aperture."""
        return self._install_depth

    @install_depth.setter
    def install_depth(self, _depth: float | None) -> None:
        """Set the installation depth of the Aperture."""
        if _depth is not None:
            self._install_depth = _depth

    @property
    def average_shading_d_reveal(self) -> float | None:
        """The average shading 'reveal' distance of the Aperture's Elements from the glass."""
        if not all(e.shading_dimensions.d_reveal for e in self.elements):
            return None

        try:
            total_d_reveal = sum(e.shading_dimensions.d_reveal or 0.0 for e in self.elements)
            return total_d_reveal / len(self.elements)
        except ZeroDivisionError:
            return 0.0

    @property
    def default_monthly_shading_correction_factor(self) -> float:
        """Return the default monthly shading correction factor."""
        return self._default_monthly_shading_correction_factor

    @default_monthly_shading_correction_factor.setter
    def default_monthly_shading_correction_factor(self, _factor: float | None) -> None:
        """Set the default monthly shading correction factor."""
        if _factor is not None:
            self._default_monthly_shading_correction_factor = _factor

    @property
    def shade_type_id_num(self) -> int:
        """Return the ID-Number of the Aperture's Shade-Type (its own, or else its Window-Type's), or -1 if None."""
        if self._shade_type_id_num is None:
            return self.window_type.id_num_shade
        return self._shade_type_id_num

    @shade_type_id_num.setter
    def shade_type_id_num(self, _id_num: int | None) -> None:
        """Set the ID-Number of the Aperture's own Shade-Type. Use -1 for no shade."""
        if _id_num is not None:
            self._shade_type_id_num = _id_num

    @property
    def window_type_id_num(self) -> int:
        """ID number of the assigned window construction type."""
        return self.window_type.id_num

    @property
    def polygons(
        self,
    ) -> list[geometry.PhxPolygonRectangular | geometry.PhxPolygon]:
        """Collected polygons from all child elements that have geometry assigned."""
        return [e.polygon for e in self.elements if e.polygon]

    @property
    def polygon_ids(self) -> set[int]:
        """Return a Set of all the Polygon-id numbers found in the Component's Polygon group."""
        return {polygon.id_num for polygon in self.polygons}

    @property
    def polygon_ids_sorted(self) -> tuple[int, ...]:
        """Return a Tuple of all the Polygon-id numbers found in the Component's Polygon group, sorted."""
        return tuple(sorted(self.polygon_ids))

    @property
    def psi_install_key(self) -> str:
        """A stable key for the elements' resolved psi-install values.

        Components with elements resolving to different per-edge psi-install values
        must not merge (a WUFI Component references exactly one WindowType). Normally
        all of a component's elements share one resolved tuple, so this is a single
        'psi(...)' string.
        """
        return "|".join(sorted({e.resolved_psi_install.unique_key for e in self.elements}))

    @property
    def unique_key(self) -> str:
        """Returns a unique text key,. Useful for sorting / grouping / merging components."""
        attributes = {
            "face_type": self.face_type.value,
            "face_opacity": self.face_opacity.value,
            "exposure_interior": self.exposure_interior,
            "interior_attachment_id": self.interior_attachment_id,
            "exposure_exterior": self.exposure_exterior.value,
            "window_type_id_num": self.window_type_id_num,
            "shade_type_id_num": self.shade_type_id_num,
            "variant_type_name": self.variant_type_name,
            "default_monthly_shading_correction_factor": self.default_monthly_shading_correction_factor,
            "install_depth": self.install_depth,
            "psi_install_key": self.psi_install_key,
        }
        return "-".join(f"{v}" for k, v in attributes.items())

    def add_elements(self, _elements: Collection[PhxApertureElement]) -> None:
        """Add one or more new 'Elements' (Sashes) to the Aperture"""
        for element in _elements:
            self.elements.append(element)

    def add_element(self, _element: PhxApertureElement) -> None:
        """Add a new 'Element' (Sash) to the Aperture"""
        self.elements.append(_element)

    def set_window_type(self, _window_type: constructions.PhxConstructionWindow) -> None:
        """Set the Component's Window Type."""
        self.window_type = _window_type

    def __add__(self, other: PhxComponentAperture) -> PhxComponentAperture:
        """Merge with another Component into a single new Component.

        Arguments:
        ----------
            * other (PhxComponentAperture): The other PhxComponentAperture to merge with.

        Returns:
        --------
            * (PhxComponentAperture): A new Component with attributes merged.
        """
        new_compo = self.__class__(_host=self.host)

        # -- Copy the basic attribute values over
        for attr_name, attr_val in vars(self).items():
            if attr_name.startswith("_"):
                continue  # Ignore private attributes
            setattr(new_compo, attr_name, attr_val)

        # -- Get the Properties as well
        new_compo.install_depth = self.install_depth
        new_compo._shade_type_id_num = self._shade_type_id_num
        new_compo.default_monthly_shading_correction_factor = self.default_monthly_shading_correction_factor

        if self.window_type.display_name == other.window_type.display_name:
            new_compo.display_name = self.window_type.display_name
        else:
            new_compo.display_name = "Merged_Aperture_Component"

        new_compo.elements = self.elements + other.elements
        for element in new_compo.elements:
            element.host = new_compo

        return new_compo

    def __eq__(self, other: PhxComponentAperture) -> bool:
        if (
            self.display_name != other.display_name
            or self.face_type != other.face_type
            or self.face_opacity != other.face_opacity
            or self.color_interior != other.color_interior
            or self.color_exterior != other.color_exterior
            or self.exposure_exterior != other.exposure_exterior
            or self.exposure_interior != other.exposure_interior
            or self.interior_attachment_id != other.interior_attachment_id
            or self.window_type_id_num != other.window_type_id_num
            or self.shade_type_id_num != other.shade_type_id_num
            or self.variant_type_name != other.variant_type_name
            or abs(self.install_depth - other.install_depth) > 0.001
            or abs(self.default_monthly_shading_correction_factor - other.default_monthly_shading_correction_factor)
            > 0.001
        ):
            return False

        # -- check the elements
        if len(self.elements) != len(other.elements):
            return False
        for this_el in self.elements:
            if not any(this_el.is_equivalent(other_el) for other_el in other.elements):
                return False

        # -- check the polygons
        if len(self.polygons) != len(other.polygons):
            return False
        return all(any(this_poly == other_poly for other_poly in other.polygons) for this_poly in self.polygons)

    def get_total_aperture_area(self) -> float:
        """Return the total Window Area of the Component."""
        return sum([polygon.area for polygon in self.polygons])

    def scale(self, _scale_factor: float = 1.0) -> None:
        """Scale the Component's size by the given factor."""
        for element in self.elements:
            element.scale(_scale_factor)

    def __str__(self):
        return f"{self.__class__.__name__}(id_num={self.id_num}, display_name={self.display_name})"


class PhxComponentThermalBridge(PhxComponentBase):
    """A linear thermal bridge element in the building envelope.

    Represents a single thermal bridge with its psi-value (W/mK), length, and
    temperature factor (fRsi). Thermal bridges are grouped by type (ambient,
    perimeter, floor slab, etc.) for PHPP/WUFI reporting. Merging two bridges
    via ``+`` produces a length-weighted average psi-value.

    Attributes:
        identifier (str | None): Unique string identifier. Default: "".
        quantity (float | None): Number of identical bridges (multiplier). Default: 1.0.
        group_type (ThermalBridgeType | None): Classification category for PH reporting.
            Default: ThermalBridgeType.AMBIENT.
        display_name (str | None): User-facing name. Default: "".
        psi_value (float | None): Linear thermal transmittance in W/mK. Default: 0.1.
        fRsi_value (float | None): Temperature factor at the interior surface (0-1).
            Default: 0.75.
        length (float | None): Length of the thermal bridge in meters. Default: 0.0.
        is_interior_pipe (bool): Marks a PHPP "Areas row 145" thermal bridge (interior
            drain/vent pipes vented through the roof). Included in envelope heat loss but
            excluded from the TB radiative/convective conductance corrections and TB solar
            gain. Default: False.
    """

    def __init__(self):
        super().__init__()

        self._identifier: str | None = ""
        self._quantity: float | None = 1.0
        self._group_type: ThermalBridgeType | None = ThermalBridgeType.AMBIENT
        self._display_name: str | None = ""
        self._psi_value: float | None = 0.1
        self._fRsi_value: float | None = 0.75
        self._length: float | None = 0.0
        self.is_interior_pipe: bool = False

    @property
    def identifier(self) -> str | None:
        return self._identifier

    @identifier.setter
    def identifier(self, value: str | None) -> None:
        if value is not None:
            self._identifier = value

    @property
    def quantity(self) -> float | None:
        return self._quantity

    @quantity.setter
    def quantity(self, value: float | None) -> None:
        if value is not None:
            self._quantity = value

    @property
    def group_type(self) -> ThermalBridgeType | None:
        return self._group_type

    @group_type.setter
    def group_type(self, value: ThermalBridgeType | None) -> None:
        if value is not None:
            self._group_type = value

    @property
    def group_number(self) -> int:
        """Integer group number from the thermal bridge type, or 15 (default) if unset."""
        if self.group_type:
            return self.group_type.value
        else:
            return 15

    @property
    def display_name(self) -> str | None:
        return self._display_name

    @display_name.setter
    def display_name(self, value: str | None) -> None:
        if value is not None:
            self._display_name = value

    @property
    def psi_value(self) -> float | None:
        return self._psi_value

    @psi_value.setter
    def psi_value(self, value: float | None) -> None:
        if value is not None:
            self._psi_value = value

    @property
    def fRsi_value(self) -> float | None:
        return self._fRsi_value

    @fRsi_value.setter
    def fRsi_value(self, value: float | None) -> None:
        if value is not None:
            self._fRsi_value = value

    @property
    def length(self) -> float | None:
        return self._length

    @length.setter
    def length(self, value: float | None) -> None:
        if value is not None:
            self._length = value

    @property
    def total_length(self) -> float:
        """The length of all the identical bridges together, for targets with no quantity field."""
        return (self.length or 0.0) * (self.quantity or 0.0)

    @property
    def unique_key(self) -> str:
        """Returns a unique text key,. Useful for sorting / grouping / merging components.

        Runs that differ in fRsi never merge: the merged row keeps only one temperature factor.
        """
        f_rsi = "None" if self.fRsi_value is None else f"{self.fRsi_value:.4f}"
        return f"{self.group_number}-{self.psi_value :.4f}-{f_rsi}-{self.display_name}-{self.is_interior_pipe}"

    def __add__(self, other: PhxComponentThermalBridge) -> PhxComponentThermalBridge:
        """Merge with another Component into a single new Component.

        Arguments:
        ----------
            * other (PhxComponentThermalBridge): The other PhxComponentThermalBridge to merge with.

        Returns:
        --------
            * (PhxComponentThermalBridge): A new Component with attributes merged.
        """
        new_compo = self.__class__()

        # -- Copy the basic attribute values over
        new_compo.identifier = self.identifier
        new_compo.display_name = self.display_name
        new_compo.group_type = self.group_type
        new_compo.fRsi_value = self.fRsi_value
        new_compo.is_interior_pipe = self.is_interior_pipe
        new_compo.quantity = 1

        # -- Calculate the new length
        new_compo.length = self.total_length + other.total_length

        # -- Calculate the new psi value
        _self_weighted_psi_value = self.total_length * (self.psi_value or 0.0)
        _other_weighted_psi_value = other.total_length * (other.psi_value or 0.0)
        _total_weighted_psi_value = _self_weighted_psi_value + _other_weighted_psi_value
        try:
            new_compo.psi_value = _total_weighted_psi_value / new_compo.length
        except ZeroDivisionError:
            new_compo.psi_value = 0.0

        return new_compo

    def __eq__(self, other: PhxComponentThermalBridge) -> bool:
        TOLERANCE = 0.001
        return not (
            self.group_type != other.group_type
            or self.display_name != other.display_name
            or self.is_interior_pipe != other.is_interior_pipe
            or abs((self.psi_value or 0) - (other.psi_value or 0)) > TOLERANCE
            or abs((self.fRsi_value or 0) - (other.fRsi_value or 0)) > TOLERANCE
            or abs((self.length or 0) - (other.length or 0)) > TOLERANCE
        )
