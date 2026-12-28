# -*- Python Version: 3.10 -*-

"""PHX DHW piping distribution objects.

Hierarchical piping model: Trunk > Branch > Fixture (twig). Each level is
composed of PhxPipeElement objects, which contain one or more PhxPipeSegment
objects representing individual pipe runs with geometry, diameter, and
insulation properties.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import ClassVar, Union
from uuid import uuid4

from PHX.model.enums.hvac import (
    PhxHotWaterPipingCalcMethod,
    PhxHotWaterPipingMaterial,
    PhxHotWaterSelectionUnitsOrFloors,
    PhxHowWaterPipingInsulationQuality,
)
from PHX.model.geometry import PhxLineSegment
from PHX.model.identity import IdentityNamespaces, allocate_identity


@dataclass
class PhxRecirculationParameters:
    """Global DHW recirculation piping parameters used by the simplified PHPP method.

    Attributes:
        calc_method (PhxHotWaterPipingCalcMethod): Piping calculation method.
            Default: HOT_WATER_PIPING_FLOOR_METHOD.
        pipe_material (PhxHotWaterPipingMaterial): Pipe material type. Default: COPPER_L.
        demand_recirc (bool): True if demand-based recirculation is used. From HBJSON, True when any
            trunk has it. Default: True.
        num_bathrooms (int): Number of bathrooms served. Default: 1.
        hot_water_fixtures (int): Hot water fixture effectiveness selection: 1 Standard flow,
            2 Low flow, 3 User defined. Default: 2 (Low flow).
        all_pipes_insulated (bool): True if all piping is insulated. Default: True.
        units_or_floors (PhxHotWaterSelectionUnitsOrFloors): Selection basis.
            Default: USER_DETERMINED.
        pipe_diameter (float): Pipe diameter for simplified method (mm). Default: 25.4.
        air_temp (float): Ambient air temperature around piping (C). Default: 20.0.
        water_temp (float): Hot water temperature (C). Default: 60.0.
        daily_recirc_hours (float): Daily recirculation pump runtime (hours). Default: 0.0.
        hot_water_fixture_effectiveness (float): Fixture effectiveness number (0 to 1) used under
            selection 3 (User defined). Default: 1.0.
        individual_pipes_length_m (float | None): Simplified Individual Pipes (method 1) length (m).
            None derives the source-to-tap length from the drawn piping. Default: None.
        individual_pipes_diameter_mm (float | None): Simplified Individual Pipes (method 1) nominal
            pipe diameter (mm). None uses the length-weighted diameter of the drawn piping. Default: None.
    """

    calc_method: PhxHotWaterPipingCalcMethod = field(default=PhxHotWaterPipingCalcMethod.HOT_WATER_PIPING_FLOOR_METHOD)
    pipe_material: PhxHotWaterPipingMaterial = field(default=PhxHotWaterPipingMaterial.COPPER_L)
    demand_recirc: bool = True
    num_bathrooms: int = 1
    hot_water_fixtures: int = 2
    all_pipes_insulated: bool = True
    units_or_floors: PhxHotWaterSelectionUnitsOrFloors = field(
        default=PhxHotWaterSelectionUnitsOrFloors.USER_DETERMINED
    )
    pipe_diameter: float = 25.4  # MM - For simplified method only
    air_temp: float = 20.0  # Deg C
    water_temp: float = 60.0  # Deg C
    daily_recirc_hours: float = 0.0
    # -- New fields go after the original ones, to keep the positional signature
    hot_water_fixture_effectiveness: float = 1.0
    individual_pipes_length_m: float | None = None  # -- Method 1 only
    individual_pipes_diameter_mm: float | None = None  # -- Method 1 only, nominal size

    @property
    def fixture_effectiveness(self) -> float:
        """The fixture effectiveness number written for the selection.

        Standard flow (1) is 1.0 and Low flow (2) is 0.95, the numbers WUFI-Passive saves
        for them; User defined (3) is `hot_water_fixture_effectiveness`.
        """
        return {1: 1.0, 2: 0.95}.get(self.hot_water_fixtures, self.hot_water_fixture_effectiveness)


@dataclass
class PhxPipeSegment:
    """An individual pipe segment with geometry, material, diameter, and insulation properties.

    Heat-loss coefficients are calculated iteratively using the PHPP DHW
    worksheet algorithm, accounting for pipe diameter, insulation thickness,
    conductivity, and surface emissivity.

    Attributes:
        identifier (str): Unique segment identifier.
        display_name (str): Human-readable label.
        geometry (PhxLineSegment): 3D line geometry defining the pipe run.
        pipe_material (PhxHotWaterPipingMaterial): Pipe material type.
        diameter_m (float): Inner pipe diameter (m).
        insulation_thickness_m (float): Insulation thickness (m).
        insulation_conductivity (float): Insulation thermal conductivity (W/mK).
        insulation_reflective (bool): True if insulation has a reflective surface.
        insulation_quality (PhxHowWaterPipingInsulationQuality): Insulation quality classification.
        daily_period (float): Daily operating period (hours).
        water_temp_c (float): Hot water temperature (C). Default: 60.0.
        pipe_wall_thickness_m (float): Pipe wall thickness (m). Default: 0.00225.
    """

    identifier: str
    display_name: str
    geometry: PhxLineSegment
    pipe_material: PhxHotWaterPipingMaterial
    diameter_m: float
    insulation_thickness_m: float
    insulation_conductivity: float  # W/mk
    insulation_reflective: bool
    insulation_quality: PhxHowWaterPipingInsulationQuality
    daily_period: float
    water_temp_c: float = 60.0
    pipe_wall_thickness_m: float = 0.00225

    @property
    def diameter_mm(self) -> float:
        """Inner pipe diameter converted to millimeters."""
        return self.diameter_m * 1000

    @property
    def diameter_inner_m(self) -> float:
        """Inner pipe diameter (m), alias for diameter_m."""
        return self.diameter_m

    @property
    def diameter_outer_m(self) -> float:
        """Return the outside diameter including the pipe wall thickness."""
        return self.diameter_inner_m + self.pipe_wall_thickness_m

    @property
    def diameter_with_insulation_m(self) -> float:
        """Total outer diameter including pipe wall and insulation (m)."""
        return self.diameter_outer_m + (2 * self.insulation_thickness_m)

    @property
    def length_m(self) -> float:
        """Segment length derived from the line geometry (m)."""
        return self.geometry.length

    @property
    def pipe_heat_loss_coefficient(self) -> float:
        """Return the pipe's heat-loss-coefficient (W/mk) considering the diameter and insulation."""
        return self._solve_for_pipe_heat_loss_coeff()

    @property
    def _starting_alpha(self) -> float:
        """Return W/m2k based on insulation reflectivity."""
        if self.insulation_reflective:
            return 5.0
        else:
            return 8.0

    def _calc_pipe_heat_loss_coeff(self, _alpha: float, _conductivity: float | None = None) -> float:
        """Calculate the pipe heat-loss coefficient (W/mk) with a known Alpha (W/m2k) value."""

        # -- Allow for 'reverse' solver....
        conductivity = _conductivity or self.insulation_conductivity

        _a = self.diameter_outer_m / self.diameter_inner_m
        _b = self.diameter_with_insulation_m / self.diameter_outer_m
        _c = (
            1 / 2 / 55 * math.log(_a)
            + 1 / 2 / conductivity * math.log(_b)
            + 1 / self.diameter_with_insulation_m / _alpha
        )
        return math.pi / _c

    def _calc_pipe_surface_temp(self, dT, _k, _conductivity: float | None = None) -> float:
        """Return a surface temp (k) for the pipe with a known heat-loss-coefficient (W/mk) value."""

        # -- Allow for 'reverse' solver....
        conductivity = _conductivity or self.insulation_conductivity

        _a = self.diameter_outer_m / self.diameter_inner_m
        _b = self.diameter_with_insulation_m / self.diameter_outer_m
        _c = 1 / 2 / 55 * math.log(_a) + 1 / 2 / conductivity * math.log(_b)
        return dT - 1 / math.pi * _c * _k * dT

    def _solve_for_pipe_heat_loss_coeff(
        self,
        _alpha: float | None = None,
        _k1: float = 100.0,
        _k2: float = 1.0,
        _surface_temp: float | None = None,
        _conductivity: float | None = None,
    ) -> float:
        """Return a heat-loss coefficient (W/mk) considering the diameter and insulation.

        Approximates the recursive algorithm found in the PHPP "DHW" worksheet.
        """
        TOLERANCE = 0.001
        DELTA_T = 30  # K
        N = 0.1 if self.insulation_reflective else 0.85

        while _k1 - _k2 > TOLERANCE:
            # -- hang onto the old k to test against tolerance later
            _k1 = _k2

            # -- If W/m2k alpha is not provided (ie: at the start) use the starting-alpha constant
            if not _alpha:
                _alpha = self._starting_alpha

            # -- Calc the new K (W/mk), and new surface temp of the pipe
            _k2 = self._calc_pipe_heat_loss_coeff(_alpha, _conductivity)
            _surface_temp = self._calc_pipe_surface_temp(DELTA_T, _k2, _conductivity)

            # -- calc new alpha W/m2k value
            _alpha = N * 4.8 + 1.62 * _surface_temp**0.333

            # -- Run the solver until the k result is < the tolerance
            self._solve_for_pipe_heat_loss_coeff(_alpha, _k1, _k2, _surface_temp, _conductivity)

        return _k2

    def reverse_solve_for_insulation_conductivity(
        self,
        target_result: float,
        starting_conductivity: float = 0.04,
    ) -> float:
        """Return an insulation conductivity (W/mk) when given a known heat-loss-coeff (W/MK).

        Be sure to set the known (or assumed) pipe-diameter and insulation-thickness of the Segment before trying to solve.
        Raises ValueError if target_result cannot be reached within positive conductivity bounds.
        """
        TOLERANCE = 1e-5
        MIN_CONDUCTIVITY = 1e-9
        MAX_CONDUCTIVITY = 1e6
        MAX_ITERATIONS = 100

        if target_result <= 0.0:
            raise ValueError(
                f"Cannot solve for insulation conductivity with non-positive target heat-loss coefficient: {target_result} W/mK."
            )

        def _forward(conductivity: float) -> float:
            return self._solve_for_pipe_heat_loss_coeff(_conductivity=conductivity)

        low = min(max(starting_conductivity, MIN_CONDUCTIVITY), MAX_CONDUCTIVITY)
        high = low

        k_low = _forward(low)
        if abs(k_low - target_result) <= TOLERANCE:
            return low

        # -- Expand bracket downward if the starting conductivity is too high
        while k_low > target_result and low > MIN_CONDUCTIVITY:
            high = low
            low = max(low / 2.0, MIN_CONDUCTIVITY)
            k_low = _forward(low)

        if k_low > target_result + TOLERANCE:
            raise ValueError(
                f"Target heat-loss coefficient {target_result} W/mK is below minimum reachable value {k_low:.6f} W/mK "
                f"(at conductivity {low:g} W/mK)."
            )

        # -- Expand bracket upward if the starting conductivity is too low
        k_high = _forward(high)
        while k_high < target_result and high < MAX_CONDUCTIVITY:
            low = high
            high = min(high * 2.0, MAX_CONDUCTIVITY)
            k_high = _forward(high)

        if k_high < target_result - TOLERANCE:
            raise ValueError(
                f"Target heat-loss coefficient {target_result} W/mK exceeds maximum reachable value {k_high:.6f} W/mK "
                f"(at conductivity {high:g} W/mK)."
            )

        # -- Bisect using the exact same forward solver so round-trips do not drift
        mid = (low + high) / 2.0
        for _ in range(MAX_ITERATIONS):
            mid = (low + high) / 2.0
            k_mid = _forward(mid)
            if abs(k_mid - target_result) <= TOLERANCE or (high - low) <= 1e-12:
                return mid
            if k_mid < target_result:
                low = mid
            else:
                high = mid

        return mid

    @classmethod
    def from_length(
        cls,
        display_name: str,
        length_m: float,
        pipe_material: PhxHotWaterPipingMaterial,
        pipe_diameter_m: float,
    ) -> PhxPipeSegment:
        """Create a Pipe Segment from a length value (m)."""
        _l: int = length_m  # type: ignore # untyped LBT

        return cls(
            identifier=str(uuid4()),
            display_name=display_name,
            geometry=PhxLineSegment.from_length(_l),
            pipe_material=pipe_material,
            diameter_m=pipe_diameter_m,
            insulation_thickness_m=0.0,
            insulation_conductivity=0.0,
            insulation_reflective=False,
            insulation_quality=PhxHowWaterPipingInsulationQuality.MODERATE,
            daily_period=24,
        )


@dataclass
class PhxPipeElement:
    """A pipe element (run) composed of one or more PhxPipeSegment objects.

    Aggregate properties (length, diameter, heat-loss coefficient) are
    length-weighted across all contained segments.

    Attributes:
        id_num (int): Auto-incrementing instance number.
        identifier (str): Unique element identifier (UUID).
        display_name (str): Human-readable label. Default: "_unnamed_pipe_element_".
    """

    _count: ClassVar[int] = 0
    id_num: int = field(init=False, default=0)
    identifier: str = field(default_factory=lambda: str(uuid4()))
    display_name: str = "_unnamed_pipe_element_"
    _segments: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.PIPE_ELEMENTS, PhxPipeElement)

    @property
    def segments(self) -> list[PhxPipeSegment]:
        return list(self._segments.values())

    @property
    def length_m(self) -> float:
        """Return the total length of all the Pipe Segments."""
        return sum(_.length_m for _ in self.segments)

    @property
    def weighted_pipe_heat_loss_coefficient(self) -> float:
        """Return a length-weighted total heat loss coefficient (W/mk)"""
        weighted_total = 0.0
        for segment in self.segments:
            weighted_total += segment.pipe_heat_loss_coefficient * segment.length_m
        try:
            return weighted_total / self.length_m
        except ZeroDivisionError:
            return 0.0

    @property
    def weighted_diameter_mm(self) -> float:
        """Return a length-weighted total diameter (mm)"""
        weighted_total = 0.0
        for segment in self.segments:
            weighted_total += segment.diameter_mm * segment.length_m
        try:
            return weighted_total / self.length_m
        except ZeroDivisionError:
            return 0.0

    @property
    def material(self) -> PhxHotWaterPipingMaterial:
        """Return the single pipe material shared by all segments. Raises ValueError if mixed."""
        if not self.segments:
            return PhxHotWaterPipingMaterial.COPPER_K

        materials = list({s.pipe_material for s in self.segments})
        if len(materials) != 1:
            raise ValueError(
                f"Error: Pipe Element '{self.display_name}' has multiple materials: '{materials}'."
                f"Please rebuild the pipe with a single material. {self.segments}"
            )
        else:
            return materials[0]

    @property
    def demand_recirculation(self) -> bool:
        """Always False for standard pipe elements (overridden in trunk)."""
        return False

    def add_segment(self, _s: PhxPipeSegment) -> None:
        """Add a pipe segment to this element.

        Arguments:
        ----------
            * _s (PhxPipeSegment): The pipe segment to add.
        """
        self._segments[_s.identifier] = _s


@dataclass
class PhxPipeBranch:
    """A DHW pipe branch connecting a trunk to one or more fixture twigs.

    Attributes:
        id_num (int): Auto-incrementing instance number.
        identifier (str): Unique branch identifier (UUID).
        display_name (str): Human-readable label. Default: "_unnamed_pipe_branch_".
        pipe_element (PhxPipeElement): The branch pipe run itself.
        fixtures (list[PhxPipeElement]): Fixture/twig pipe elements off this branch.
    """

    _count: ClassVar[int] = 0
    id_num: int = field(init=False, default=0)
    identifier: str = field(default_factory=lambda: str(uuid4()))
    display_name: str = "_unnamed_pipe_branch_"
    pipe_element: PhxPipeElement = field(default_factory=PhxPipeElement)
    fixtures: list[PhxPipeElement] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.PIPE_BRANCHES, PhxPipeBranch)

    def add_fixture(self, _f: PhxPipeElement) -> None:
        """Append a fixture (twig) pipe element to this branch."""
        self.fixtures.append(_f)


@dataclass
class PhxPipeTrunk:
    """A DHW pipe trunk (riser/main) serving one or more branches.

    Attributes:
        id_num (int): Auto-incrementing instance number.
        identifier (str): Unique trunk identifier (UUID).
        display_name (str): Human-readable label. Default: "_unnamed_pipe_trunk_".
        multiplier (int): Number of identical trunks represented. Default: 1.
        demand_recirculation (bool): True if trunk uses demand-based recirculation. Default: False.
        pipe_element (PhxPipeElement): The trunk pipe run itself.
        branches (list[PhxPipeBranch]): Branch pipes off this trunk.
    """

    _count: ClassVar[int] = 0
    id_num: int = field(init=False, default=0)
    identifier: str = field(default_factory=lambda: str(uuid4()))
    display_name: str = "_unnamed_pipe_trunk_"
    multiplier: int = 1
    demand_recirculation: bool = False
    pipe_element: PhxPipeElement = field(default_factory=PhxPipeElement)
    branches: list[PhxPipeBranch] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.PIPE_TRUNKS, PhxPipeTrunk)

    def add_branch(self, _b: PhxPipeBranch) -> None:
        """Append a branch pipe to this trunk."""
        self.branches.append(_b)


# -- Type Alias
AnyPhxPiping = Union[PhxPipeElement, PhxPipeBranch, PhxPipeTrunk]
