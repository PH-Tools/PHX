# -*- Python Version: 3.10 -*-

"""PHX Building Classes"""

from __future__ import annotations

import math
import operator
from collections import defaultdict
from dataclasses import dataclass, field
from functools import reduce
from typing import Any, ClassVar, NamedTuple, Optional, Sequence, Union, ValuesView

from PHX.model import elec_equip, geometry, spaces
from PHX.model.components import PhxApertureElement, PhxComponentAperture, PhxComponentOpaque, PhxComponentThermalBridge
from PHX.model.enums.building import (
    AttachedZoneType,
    SpecificHeatCapacityType,
    WufiVolumeGrossMode,
    WufiVolumeNetMode,
    WufiWeightedFloorAreaMode,
    ZoneType,
)
from PHX.model.hvac import collection
from PHX.model.identity import IdentityNamespaces, allocate_identity
from PHX.model.loads.process import PhxProcessLoad
from PHX.model.programs import occupancy
from PHX.model.schedules import ventilation


class AttachedZoneFactors(NamedTuple):
    """The temperature reduction factors of an attached Zone, one for each heat balance of PHPP 10.

    1.0 is outdoor air, and 0.0 is no heat loss. A factor can be below 0.0 or above 1.0.
    """

    heating_demand: float
    heating_load: float
    cooling_demand: float
    cooling_load: float
    passive_cooling: float


@dataclass
class PhxZone:
    """A single thermal zone within a PHX building model.

    Represents a conditioned or unconditioned zone with its own volume, floor area,
    occupancy, and collection of spaces. Zones contain thermal bridges, electrical
    equipment, and exhaust ventilators. In WUFI, zones may be simulated or attached
    (unconditioned) with a reduction factor.

    Attributes:
        display_name (str): The zone display name. Default: "".
        volume_gross_mode (WufiVolumeGrossMode): Method for determining gross volume.
            Default: FROM_VISUALIZED_COMPONENTS.
        volume_gross (float): Gross zone volume in m3. Default: 0.0.
        volume_net_mode (WufiVolumeNetMode): Method for determining net volume.
            Default: USER_DEFINED.
        volume_net (float): Net zone volume in m3. Default: 0.0.
        weighted_floor_area_mode (WufiWeightedFloorAreaMode): Method for determining weighted floor area.
            Default: USER_DEFINED.
        weighted_net_floor_area (float): Weighted net floor area (TFA/iCFA) in m2. Default: 0.0.
        clearance_height (float): Interior clear height in meters. Default: 2.5.
        res_occupant_quantity (float): Number of residential occupants. Default: 0.0.
        non_res_occupant_quantity (Optional[float]): Non-residential 24-hour annual average
            occupancy derived from the Rooms' Honeybee-Energy People loads and schedules
            (Phius 2024 Certification Guidebook 1.4.4.9). Used for OccupantQuantityUserDef
            and loadsZ.nOcc when res_occupant_quantity is 0. Default: None.
        res_number_bedrooms (int): Number of bedrooms (residential). Default: 0.
        res_number_dwellings (int): Number of dwelling units (residential). Default: 0.
        specific_heat_capacity (SpecificHeatCapacityType): Thermal mass classification.
            Default: LIGHTWEIGHT.
        specific_heat_capacity_wh_m2k (float): Specific heat capacity in Wh/m2K. Default: 60.
        zone_type (ZoneType): Whether the zone is simulated or non-simulated. Default: SIMULATED.
        attached_zone_reduction_factor (float): Temperature reduction factor for attached zones. For PHPP it is the
            heating demand factor. WUFI and METr have no other. Default: 1.0.
        spaces (list[PhxSpace]): The collection of spaces within the zone.
        occupancy (Optional[PhxProgramOccupancy]): Occupancy program data, if any.
        lighting (Any): Lighting data, if any.
        elec_equipment_collection (PhxElectricDeviceCollection): Collection of electrical devices.
        exhaust_ventilator_collection (PhxExhaustVentilatorCollection): Collection of exhaust ventilators.
        process_loads (list[PhxProcessLoad]): Non-residential process-load line items.
        tfa_override (Optional[float]): User override for TFA (Treated Floor Area) in m2.
        icfa_override (Optional[float]): User override for iCFA (interior Conditioned Floor Area) in m2.
        merge_spaces_by_erv (bool): If True, spaces are merged by ERV assignment during XML export. Default: False.
        merged_ventilation_patterns (list[PhxScheduleVentilation]): The average patterns of ventilators whose
            merged Spaces have different patterns. Registered on the Project. Default: none.
        attached_zone_heating_load_factor (Optional[float]): PHPP heating load factor of an attached zone. For this
            and the three below, None is the same as the heating demand factor. Default: None.
        attached_zone_cooling_demand_factor (Optional[float]): PHPP cooling demand factor. Default: None.
        attached_zone_cooling_load_factor (Optional[float]): PHPP cooling load factor. Default: None.
        attached_zone_passive_cooling_factor (Optional[float]): PHPP passive cooling factor. Default: None.
    """

    _count: ClassVar[int] = 0
    display_name: str = ""
    volume_gross_mode: WufiVolumeGrossMode = WufiVolumeGrossMode.FROM_VISUALIZED_COMPONENTS
    volume_gross: float = 0.0
    volume_net_mode: WufiVolumeNetMode = WufiVolumeNetMode.USER_DEFINED
    volume_net: float = 0.0
    weighted_floor_area_mode: WufiWeightedFloorAreaMode = WufiWeightedFloorAreaMode.USER_DEFINED
    weighted_net_floor_area: float = 0.0
    clearance_height: float = 2.5
    res_occupant_quantity: float = 0.0
    res_number_bedrooms: int = 0
    res_number_dwellings: int = 0
    specific_heat_capacity: SpecificHeatCapacityType = SpecificHeatCapacityType.LIGHTWEIGHT
    specific_heat_capacity_wh_m2k: float = 60

    # -- Neeed for WUFI's Attached Zones
    zone_type: ZoneType = ZoneType.SIMULATED
    attached_zone_type = AttachedZoneType.NONE
    attached_zone_reduction_factor: float = 1.0
    id_num: int = field(init=False, default=0)

    spaces: list[spaces.PhxSpace] = field(default_factory=list)
    _thermal_bridges: dict[str, PhxComponentThermalBridge] = field(default_factory=dict)

    # TODO: see if this can be safely removed?
    # ---------------------------------------------------------
    occupancy: Optional[occupancy.PhxProgramOccupancy] = None
    # ---------------------------------------------------------

    lighting: Any = None
    elec_equipment_collection: elec_equip.PhxElectricDeviceCollection = field(
        default_factory=elec_equip.PhxElectricDeviceCollection
    )
    exhaust_ventilator_collection: collection.PhxExhaustVentilatorCollection = field(
        default_factory=collection.PhxExhaustVentilatorCollection
    )
    process_loads: list[PhxProcessLoad] = field(default_factory=list)

    # ---------------------------------------------------------
    # -- Allow user-overrides of the weighted floor area
    tfa_override: Optional[float] = None
    icfa_override: Optional[float] = None

    # -- This flag gets stored here since we don't really have any other way to
    # -- pass these kinds of 'settings' down to the XML writer.
    merge_spaces_by_erv: bool = False

    # -- Last, so the positional constructor arguments before it keep their order
    non_res_occupant_quantity: Optional[float] = None
    merged_ventilation_patterns: list[ventilation.PhxScheduleVentilation] = field(default_factory=list)
    attached_zone_heating_load_factor: Optional[float] = None
    attached_zone_cooling_demand_factor: Optional[float] = None
    attached_zone_cooling_load_factor: Optional[float] = None
    attached_zone_passive_cooling_factor: Optional[float] = None

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.ZONES, self.__class__)

    @property
    def attached_zone_factors(self) -> AttachedZoneFactors:
        """The five temperature reduction factors of an attached zone, with none left out."""
        heating_demand = self.attached_zone_reduction_factor
        others = (
            self.attached_zone_heating_load_factor,
            self.attached_zone_cooling_demand_factor,
            self.attached_zone_cooling_load_factor,
            self.attached_zone_passive_cooling_factor,
        )
        return AttachedZoneFactors(heating_demand, *(heating_demand if f is None else f for f in others))

    @property
    def occupant_quantity(self) -> int:
        """The whole number of occupants WUFI-Passive and METr take for the zone.

        Explicit residential occupancy (or a value loaded from WUFI-Passive XML) takes
        precedence and is truncated as before. Otherwise, when a non-residential annual
        average has been derived from the Rooms' occupancy programs, it is rounded half
        up (WUFI-Passive holds an integer).
        """
        if self.res_occupant_quantity > 0:
            return int(self.res_occupant_quantity)
        if self.non_res_occupant_quantity is not None:
            return int(math.floor(round(self.non_res_occupant_quantity, 9) + 0.5))
        return int(self.res_occupant_quantity)

    def add_thermal_bridge(self, _thermal_bridge: PhxComponentThermalBridge) -> None:
        """Add a new PhxComponentThermalBridge to the PhxZone."""
        self._thermal_bridges[str(_thermal_bridge.identifier)] = _thermal_bridge

    def add_thermal_bridges(
        self,
        _thermal_bridges: Union[PhxComponentThermalBridge, Sequence[PhxComponentThermalBridge]],
    ) -> None:
        """Add a new PhxComponentThermalBridge (or list of Bridges) to the PhxZone."""
        if not isinstance(_thermal_bridges, Sequence):
            _thermal_bridges = (_thermal_bridges,)

        for tb in _thermal_bridges:
            self._thermal_bridges[str(tb.identifier)] = tb

        return None

    def clear_thermal_bridges(self) -> None:
        """Clear all of the PhxComponentThermalBridge objects from the PhxZone."""
        self._thermal_bridges = dict()

    @property
    def thermal_bridges(self) -> ValuesView[PhxComponentThermalBridge]:
        """Return all of the PhxComponentThermalBridge objects in the PhxZone."""
        return self._thermal_bridges.values()

    def space_floor_area_fraction(self, _space: spaces.PhxSpace) -> float:
        """Return a Space's share (0-1) of the total weighted floor area (iCFA/TFA) of the Zone's Spaces.

        WUFI-Passive and METr apply each lighting row's installed power to this fraction of
        the Zone's floor area. Each Space counts as often as its quantity (see
        'PhxSpace.load_row_quantity'). Returns 1.0 when none of the Spaces has a weighted floor area.
        """
        zone_area = sum(sp.load_row_quantity * (sp.weighted_floor_area or 0.0) for sp in self.spaces)
        if not zone_area:
            return 1.0
        return _space.load_row_quantity * (_space.weighted_floor_area or 0.0) / zone_area

    @property
    def ventilated_spaces(self) -> list[spaces.PhxSpace]:
        """Return a list of all the spaces in the PhxZone which have some amount of ventilation airflow."""
        return [s for s in self.spaces if s.has_ventilation_airflow]

    @property
    def ventilated_spaces_grouped_by_erv(self) -> list[list[spaces.PhxSpace]]:
        """Return the ventilated spaces as one list per ERV ID, without those of quantity 0 (they stand for no room)."""
        # -- Get all the spaces, sorted by ERV-id-number
        grouped_spaces = defaultdict(list)
        for s in self.ventilated_spaces:
            if s.quantity:
                grouped_spaces[s.vent_unit_id_num].append(s)

        # -- Return the spaces as a list of lists, sorted by the ERV-id-number
        spaces_ = []
        for k in sorted(grouped_spaces.keys(), key=lambda id_num: (id_num is not None, id_num or 0)):
            spaces_.append(grouped_spaces[k])
        return spaces_

    def merge_thermal_bridges(self) -> None:
        """Merge together all the Thermal Bridges in the Zone if they have the same 'unique_key' attribute."""
        # -- Group the thermal bridges by their unique key
        unique_tbs: defaultdict[str, list[PhxComponentThermalBridge]] = defaultdict(list)
        for tb in self.thermal_bridges:
            unique_tbs[tb.unique_key].append(tb)

        # -- Create a new merged TB from each of the groups
        merged_tb_components: list[PhxComponentThermalBridge] = []
        for tb_group in unique_tbs.values():
            merged_tb_components.append(reduce(operator.add, tb_group))

        # -- Reset the Zone's Thermal Bridges
        self.clear_thermal_bridges()
        for tb in merged_tb_components:
            self.add_thermal_bridge(tb)


@dataclass
class PhxBuilding:
    """The building-level container within a PHX project variant.

    Holds all envelope components (opaque, aperture, shading) and thermal zones. Opaque
    components store their apertures internally, so only opaque and shade components are
    stored directly. Provides methods for merging components by assembly, querying areas,
    and accessing all geometry.

    Attributes:
        zones (list[PhxZone]): The thermal zones in the building.
    """

    # -- Only opaque components (and shades) are stored in the _components list
    # -- as the apertures are stored in the opaque components themselves
    _components: list[PhxComponentOpaque] = field(default_factory=list)
    zones: list[PhxZone] = field(default_factory=list)

    @property
    def weighted_net_floor_area(self) -> float:
        """Returns the total weighted net floor area of all zones in the PhxBuilding."""
        return sum(z.weighted_net_floor_area for z in self.zones)

    @property
    def tfa_override(self) -> Optional[float]:
        """Return the total floor area override of the PhxBuilding."""
        if all(z.tfa_override is None for z in self.zones):
            return None
        return sum(z.tfa_override for z in self.zones if z.tfa_override is not None)

    @property
    def net_volume(self) -> float:
        """Returns the total net-volume of all the zones in the PhxBuilding."""
        return sum(z.volume_net for z in self.zones)

    def add_components(self, _components: Union[PhxComponentOpaque, Sequence[PhxComponentOpaque]]) -> None:
        """Add new PHX Components to the PhxBuilding."""
        if not isinstance(_components, Sequence):
            _components = (_components,)

        for compo in _components:
            self._components.append(compo)

    def add_component(self, _component: PhxComponentOpaque) -> None:
        """Add a new PHX Components to the PhxBuilding."""
        self._components.append(_component)

    def add_zones(self, _zones: Union[PhxZone, Sequence[PhxZone]]) -> None:
        """Add a new PhxZone to the PhxBuilding."""
        if not isinstance(_zones, Sequence):
            _zones = (_zones,)

        for zone in _zones:
            self.zones.append(zone)

    def add_zone(self, _zone: PhxZone) -> None:
        """Add a new PhxZone to the PhxBuilding."""
        self.zones.append(_zone)

    def merge_opaque_components_by_assembly(self) -> None:
        """Merge together all the Opaque-Components in the Building if they gave the same Attributes."""
        # -- Group the opaque components by their unique key / type
        new_component_groups = defaultdict(list)
        for c in self.opaque_components:
            new_component_groups[c.unique_key].append(c)

        # -- Create new components from the group
        grouped_opaque_components: list[PhxComponentOpaque] = []
        for component_group in new_component_groups.values():
            grouped_opaque_components.append(reduce(operator.add, component_group))

        # -- Re-Set the names of all the new components
        # -- This is already done for components that __add__, but single surfaces that skipped
        # -- the __add__ method also need to have their names reset.
        for component in grouped_opaque_components:
            component.display_name = f"{component.face_type.name} [{component.assembly.display_name}]"

        # -- Reset the Building's Components
        self._components = grouped_opaque_components

    def merge_aperture_components_by_assembly(self) -> None:
        """Merge together all the Aperture-Components in the Building if they have the same Attributes."""
        # -- Group the aperture components by their unique key / type
        new_components: list[PhxComponentOpaque] = []
        for c in self.opaque_components:
            new_component_groups = defaultdict(list)
            for a in c.apertures:
                new_component_groups[a.unique_key].append(a)

            # -- Create new components from the groups
            grouped_aperture_components: list[PhxComponentAperture] = []
            for component_group in new_component_groups.values():
                grouped_aperture_components.append(reduce(operator.add, component_group))

            # -- Reset the Components's Apertures
            c.apertures = grouped_aperture_components
            new_components.append(c)

        # -- Reset the Building's Components
        self._components = new_components

    def merge_thermal_bridges(self) -> None:
        """Merge together all the Thermal Bridges in each of the Building's Zones if they have the same Attributes."""
        for z in self.zones:
            z.merge_thermal_bridges()

    @property
    def all_components(self) -> list[Union[PhxComponentOpaque, PhxComponentAperture]]:
        """Return a list of all the Opaque and Aperture Components in the Building.

        Returns:
        --------
            * (List[Union[PhxComponentOpaque, PhxComponentAperture]]) A list of all
                the opaque and aperture components.
        """
        all_components: list[Union[PhxComponentOpaque, PhxComponentAperture]] = []
        all_components = [c for c in self._components]
        all_components += self.aperture_components
        return sorted(all_components, key=lambda c: c.id_num)

    @property
    def aperture_components(self) -> list[PhxComponentAperture]:
        """Returns a sorted list (by display name) of all the aperture components in the building.

        Returns:
        --------
            * (List[PhxComponentAperture]) A sorted list of all the aperture components.
        """

        # -- An aperture might be 'in' multiple components, so collect each unique one
        unique_apertures: dict[int, PhxComponentAperture] = {}
        for c in self.opaque_components:
            for ap in c.apertures:
                unique_apertures[id(ap)] = ap

        return sorted((ap for ap in unique_apertures.values()), key=lambda ap: ap.display_name)

    @property
    def aperture_elements(self) -> list[PhxApertureElement]:
        """Returns a sorted list (by display name) of all the aperture elements in the building.

        Returns:
        --------
            * (List[PhxApertureElement]) A sorted list of all the aperture components.
        """
        return sorted(
            [el for ap in self.aperture_components for el in ap.elements],
            key=lambda el: el.display_name,
        )

    @property
    def aperture_elements_by_orientation(self):
        """Return all of the Aperture Elements, grouped by their cardinal orientation."""

        class Output(NamedTuple):
            north: list[PhxApertureElement]
            east: list[PhxApertureElement]
            south: list[PhxApertureElement]
            west: list[PhxApertureElement]
            horizontal: list[PhxApertureElement]

        aperture_elements_by_orientation = Output([], [], [], [], [])

        for el in self.aperture_elements:
            if not el.polygon:
                continue

            if el.polygon.angle_from_horizontal <= 45 or el.polygon.angle_from_horizontal >= 135:
                aperture_elements_by_orientation.horizontal.append(el)
            elif el.polygon.cardinal_orientation_angle < 45:
                aperture_elements_by_orientation.north.append(el)
            elif el.polygon.cardinal_orientation_angle < 135:
                aperture_elements_by_orientation.east.append(el)
            elif el.polygon.cardinal_orientation_angle < 225:
                aperture_elements_by_orientation.south.append(el)
            elif el.polygon.cardinal_orientation_angle < 315:
                aperture_elements_by_orientation.west.append(el)
            else:
                aperture_elements_by_orientation.north.append(el)

        return aperture_elements_by_orientation

    @property
    def aperture_components_horizontal(self) -> list[PhxComponentAperture]:
        """Return all aperture components in the building (currently unfiltered)."""
        return [ap for ap in self.aperture_components]

    @staticmethod
    def _aperture_elements_in(_hosts: Sequence[PhxComponentOpaque]) -> list[PhxApertureElement]:
        """Return the Aperture Elements which are in the given Components, each one once."""
        unique_elements = {id(element): element for host in _hosts for element in host.hosted_aperture_elements}
        return list(unique_elements.values())

    @property
    def wall_aperture_components(self) -> list[PhxComponentAperture]:
        """Returns a sorted list (by display name) of all the wall aperture (window) components in the building.

        A component which also has skylights is in 'roof_aperture_components' as well.

        Returns:
        --------
            * (List[PhxComponentAperture]) A sorted list of all the wall aperture components.
        """
        # -- An aperture might be 'in' multiple components, so collect each unique one
        unique_apertures: dict[int, PhxComponentAperture] = {}
        for c in self.above_grade_wall_components:
            for ap in c.apertures:
                unique_apertures[id(ap)] = ap

        return sorted((ap for ap in unique_apertures.values()), key=lambda ap: ap.display_name)

    @property
    def roof_aperture_components(self) -> list[PhxComponentAperture]:
        """Returns a sorted list (by display name) of all the roof aperture (skylight) components in the building.

        A component which also has wall windows is in 'wall_aperture_components' as well.

        Returns:
        --------
            * (List[PhxComponentAperture]) A sorted list of all the roof aperture components.
        """
        # -- An aperture might be 'in' multiple components, so collect each unique one
        unique_apertures: dict[int, PhxComponentAperture] = {}
        for c in self.roof_components:
            for ap in c.apertures:
                unique_apertures[id(ap)] = ap

        return sorted((ap for ap in unique_apertures.values()), key=lambda ap: ap.display_name)

    @property
    def opaque_components(self) -> list[PhxComponentOpaque]:
        """Returns a sorted list (by display name) of all the opaque non-shade components in the building.

        Returns:
        --------
            * (List[PhxComponentOpaque]) A sorted list of all the opaque components.
        """
        return sorted([c for c in self._components if not c.is_shade], key=lambda _: _.display_name)

    @property
    def roof_components(self) -> list[PhxComponentOpaque]:
        """Returns a sorted list (by display name) of all the roof components in the building.

        Returns:
        --------
            * (List[PhxComponentOpaque]) A sorted list of all the roof components.
        """
        return sorted([c for c in self._components if c.is_roof], key=lambda _: _.display_name)

    @property
    def above_grade_wall_components(self) -> list[PhxComponentOpaque]:
        """Returns a sorted list (by display name) of all the above grade wall components in the building.

        Returns:
        --------
            * (List[PhxComponentOpaque]) A sorted list of all the above grade wall components.
        """
        return sorted(
            [c for c in self._components if c.is_above_grade_wall],
            key=lambda _: _.display_name,
        )

    @property
    def shading_components(self) -> list[PhxComponentOpaque]:
        """Returns a list of all the opaque shade components in the building.

        Returns:
        --------
            * (List[PhxComponentOpaque]) A sorted list of all the shading components.
        """
        return sorted([c for c in self._components if c.is_shade], key=lambda _: _.display_name)

    @property
    def polygon_ids(self) -> set[int]:
        """Return a Set of all the Polygon IDs of all Polygons from all the Components in the building."""
        p_ids = set()
        for compo in self.all_components:
            p_ids.update(compo.polygon_ids)
        return p_ids

    @property
    def polygons(self) -> list[geometry.PhxPolygon]:
        """Returns a list of all the Polygons of all the Components in the building."""
        return [poly for component in self.all_components for poly in component.polygons]

    @property
    def all_spaces(self) -> list[spaces.PhxSpace]:
        """Return a list of all the Spaces in the Building."""
        return [s for z in self.zones for s in z.spaces]

    def __bool__(self) -> bool:
        return bool(self.opaque_components) or bool(self.zones)

    def get_total_gross_wall_area(self) -> float:
        """Returns the total wall area of all the opaque components in the building."""
        return sum(c.get_total_gross_component_area() for c in self.above_grade_wall_components)

    def get_total_net_wall_area(self) -> float:
        """Returns the total net wall area of all the opaque components in the building."""
        return sum(c.get_total_net_component_area() for c in self.above_grade_wall_components)

    def get_total_gross_roof_area(self) -> float:
        """Returns the total roof area of all the opaque components in the building."""
        return sum(c.get_total_gross_component_area() for c in self.roof_components)

    def get_total_net_roof_area(self) -> float:
        """Returns the total net roof area of all the opaque components in the building."""
        return sum(c.get_total_net_component_area() for c in self.roof_components)

    def get_total_wall_aperture_area(self) -> float:
        """Returns the total area of the windows in the building's above grade walls."""
        return sum(element.area for element in self._aperture_elements_in(self.above_grade_wall_components))

    def get_total_roof_aperture_area(self) -> float:
        """Returns the total area of the skylights in the building's roofs."""
        return sum(element.area for element in self._aperture_elements_in(self.roof_components))

    def get_total_gross_envelope_area(self) -> float:
        """Returns the total gross envelope area of envelope opaque components (excluding inner partitions)."""
        return sum(c.get_total_gross_component_area() for c in self.opaque_components if not c.is_inner_partition)

    def scale_all_wall_aperture_components(self, _scale_factor: float = 1.0) -> None:
        """Scale the windows in the above grade walls by a given factor, and no skylight.

        Args:
        -----
            * scale_factor (float): The factor to scale the width and height of each opening by.
        """
        for element in self._aperture_elements_in(self.above_grade_wall_components):
            element.scale(_scale_factor)

    def scale_all_roof_aperture_components(self, _scale_factor: float = 1.0) -> None:
        """Scale the skylights in the roofs by a given factor, and no wall window.

        Args:
        -----
            * scale_factor (float): The factor to scale the width and height of each opening by.
        """
        for element in self._aperture_elements_in(self.roof_components):
            element.scale(_scale_factor)
