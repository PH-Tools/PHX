# -*- Python Version: 3.10 -*-

"""Functions to build PHX 'RoomVentilation' entities from Honeybee-PH Spaces"""

import logging
import uuid
from collections.abc import Mapping

from honeybee import room
from honeybee_energy.properties.room import RoomEnergyProperties
from honeybee_ph import space
from honeybee_ph.properties.room import get_ph_prop_from_room
from honeybee_ph.properties.space import get_ph_prop_from_space
from honeybee_ph_utils.occupancy import hb_room_ppl_per_area
from honeybee_ph_utils.ventilation import hb_room_vent_flowrates
from honeybee_phhvac.properties.room import get_ph_hvac_from_space

from PHX.from_HBJSON._dwelling_occupancy import DwellingOccupancyIndex
from PHX.from_HBJSON._type_utils import get_space_energy_properties
from PHX.from_HBJSON.create_schedules import DEFAULT_OCC_PATTERN_IDENTIFIER, DEFAULT_VENT_PATTERN_IDENTIFIER
from PHX.model import spaces
from PHX.model.refusal import ModelRefusedError
from PHX.model.utilization_patterns import (
    UtilizationPatternCollection_Lighting,
    UtilizationPatternCollection_Occupancy,
    UtilizationPatternCollection_Ventilation,
)

logger = logging.getLogger()


def calc_space_ventilation_flow_rate(_space: space.Space) -> float:
    """Calculate and return the Space's share of its Room's peak ventilation flow.

    This function determines the Room's peak flow by-person, by-area, by-zone, and
    by-ACH, then distributes the total by unweighted Space floor-area fraction.

    Arguments:
    ----------
        * _space (space.Space): The Honeybee-PH Space to use as the source.

    Returns:
    --------
        * (float)
    """
    # Type Aliases
    host: room.Room | None = _space.host
    if not host:
        raise ModelRefusedError(f"The Honeybee-PH Space {_space.display_name} is missing a host-HB-Room.")

    host_room_prop_ph = get_ph_prop_from_room(host)
    (
        flow_per_person,  # -- m3/s PER PERSON
        flow_per_area,  # -- m3/s PER M2 of HB-Room floor
        flow_by_ach_m3s,  # -- m3/s TOTAL for the Room (already ach * volume / 3600)
        flow_per_zone,  # -- m3/s TOTAL for the Room
    ) = hb_room_vent_flowrates(host)

    # -- Calculate each flow-type as the HB-Room total, then distribute it by the
    # -- Space's unweighted share of the Room's total Space floor area. This keeps
    # -- sum(Space flows) == Room total even when the Spaces do not tile the Room.
    hb_room_total_space_fa = host_room_prop_ph.total_space_floor_area
    if not hb_room_total_space_fa:
        return 0.0
    space_percent_of_total = _space.floor_area / hb_room_total_space_fa

    hb_room_floor_area = host.floor_area
    room_peak_occupancy = hb_room_ppl_per_area(host) * hb_room_floor_area

    m3s_by_occupancy = flow_per_person * room_peak_occupancy * space_percent_of_total
    m3s_by_area = flow_per_area * hb_room_floor_area * space_percent_of_total
    m3s_by_ach = flow_by_ach_m3s * space_percent_of_total
    m3s_by_zone = flow_per_zone * space_percent_of_total

    return (m3s_by_occupancy + m3s_by_area + m3s_by_zone + m3s_by_ach) * 3_600


def _get_energy_properties_from_space(_space: space.Space) -> RoomEnergyProperties:
    """Return the "energy" Properties of a Honeybee-PH Space's host Room.

    Raises:
    -------
        * MissingEnergyPropertiesError: If the space has no host or the host has no energy properties.
    """
    return get_space_energy_properties(_space)


def create_room_from_space(
    _space: space.Space,
    _vent_sched_collection: UtilizationPatternCollection_Ventilation,
    _occ_sched_collection: UtilizationPatternCollection_Occupancy,
    _lighting_sched_collection: UtilizationPatternCollection_Lighting,
    _dwelling_occupancy: DwellingOccupancyIndex | None = None,
    _vent_unit_id_nums: Mapping[str, int] | None = None,
    _vent_pattern_ids: Mapping[str, str | uuid.UUID] | None = None,
) -> spaces.PhxSpace:
    """Create a new RoomVentilation object with attributes based on a Honeybee-PH Space

    Arguments:
    ----------
        * _space (space.Space): The Honeybee-PH Space to use as the source.
        * _vent_sched_collection (UtilizationPatternCollection_Ventilation): A collection of
            ventilation schedules to use for the new PHX-Room.
        * _occ_sched_collection (UtilizationPatternCollection_Occupancy): A collection of
            occupancy schedules to use for the new PHX-Room.
        * _lighting_sched_collection (UtilizationPatternCollection_Lighting): A collection of
            lighting schedules to use for the new PHX-Room.
        * _dwelling_occupancy (DwellingOccupancyIndex | None): Explicit PH occupancy totals for
            the pre-merge Honeybee Rooms, grouped by dwelling. If omitted, the Space host is
            treated as a one-Room conversion context for backwards compatibility.
        * _vent_unit_id_nums (Mapping[str, int] | None): The ID-Number of each ventilation
            device in the Variant, by its source system's identifier. Required when the
            Space's host HB Room has a Ventilation System.
        * _vent_pattern_ids (Mapping[str, str | uuid.UUID] | None): The key of each HB Room's ventilation pattern in the
            collection, by the Room's identifier. A host that is not in it gets the pattern of its schedule.

    Returns:
    --------
        * (ventilation.RoomVentilation): The new PHX-Room with attributes based on the Honeybee Space.
    """
    # -- Type Aliases
    host_room_prop_energy = _get_energy_properties_from_space(_space)
    hbe_vent = host_room_prop_energy.ventilation
    hbe_occ = host_room_prop_energy.people
    hbe_lighting = host_room_prop_energy.lighting
    space_ph_hvac = get_ph_hvac_from_space(_space)
    space_prop_ph = get_ph_prop_from_space(_space)

    # -- Build the new PHX Space
    new_room = spaces.PhxSpace()

    new_room.display_name = _space.full_name
    new_room.wufi_type = _space.wufi_type
    new_room.quantity = _space.quantity
    new_room.floor_area = _space.floor_area
    new_room.weighted_floor_area = _space.weighted_floor_area
    new_room.clear_height = _space.avg_clear_height
    new_room.net_volume = _space.net_volume

    # -- Set the Room's Ventilation attributes
    if hbe_vent is None:
        # -- Some HB Programs have no Ventilation load (e.g. extract-only restrooms).
        logger.warning(
            f"Space '{_space.full_name}': host Room has no HB Ventilation load. Using zero design "
            "flow on a constant pattern; Space-level _v_sup / _v_eta / _v_tran still apply."
        )
        new_room.ventilation.schedule = _vent_sched_collection[DEFAULT_VENT_PATTERN_IDENTIFIER]
    else:
        host_id = _space.host.identifier if _space.host else ""
        vent_pattern_id = (_vent_pattern_ids or {}).get(host_id, hbe_vent.schedule.identifier)
        new_room.ventilation.schedule = _vent_sched_collection[vent_pattern_id]
    space_peak_flow_rate = calc_space_ventilation_flow_rate(_space)
    new_room.ventilation.load.flow_supply = space_peak_flow_rate
    new_room.ventilation.load.flow_extract = space_peak_flow_rate

    # -- TODO: FIX THIS TO A BETTER TECHNIQUE SOMEDAY, OVERRIDE WITH LOCAL INFO, IF ANY
    if space_prop_ph and space_prop_ph._v_sup is not None:
        new_room.ventilation.load.flow_supply = space_prop_ph._v_sup * 3_600

    if space_prop_ph and space_prop_ph._v_eta is not None:
        new_room.ventilation.load.flow_extract = space_prop_ph._v_eta * 3_600

    if space_prop_ph and space_prop_ph._v_tran is not None:
        new_room.ventilation.load.flow_transfer = space_prop_ph._v_tran * 3_600

    # -- Link the Space to the ventilation device built from its host's system, by the system's key
    if space_ph_hvac and space_ph_hvac.ventilation_system:
        vent_system = space_ph_hvac.ventilation_system
        if not _vent_unit_id_nums or vent_system.key not in _vent_unit_id_nums:
            raise ValueError(
                f"Space '{_space.full_name}' is served by Ventilation System '{vent_system.display_name}' "
                f"({vent_system.key}), but the Variant has no ventilation device for it. Build the "
                "Variant's ventilation systems before its Spaces."
            )
        new_room.vent_unit_id_num = _vent_unit_id_nums[vent_system.key]
        new_room.vent_unit_display_name = vent_system.display_name

    # -- Keep the new room's Occupancy reference aligned with the HB-Room's
    if hbe_occ:
        new_room.occupancy.schedule = _occ_sched_collection[hbe_occ.occupancy_schedule.identifier]

        # -- Explicit PH occupancy wins, evaluated per dwelling group. When any Room
        # -- in the group states number_people, that dwelling is already expressed
        # -- through PhxZone.res_occupant_quantity. The group-uniform People density
        # -- is derived from the same input, so emitting it here would double-count.
        # -- _space.host is the original pre-merge Room; the merged Room is unusable
        # -- because merge_occupancies() forces a dwelling and sums number_people.
        host = _space.host
        dwelling_occupancy = _dwelling_occupancy or DwellingOccupancyIndex.from_hb_rooms([host] if host else [])
        if host and not dwelling_occupancy.has_explicit_occupancy(host):
            # -- Preserve the Room's total peak occupancy even when its Spaces do not
            # -- tile the Room by distributing the total by Space floor-area fraction.
            room_peak_occupancy = hbe_occ.people_per_area * host.floor_area
            total_space_fa = get_ph_prop_from_room(host).total_space_floor_area
            if total_space_fa:
                new_room.peak_occupancy = room_peak_occupancy * (_space.floor_area / total_space_fa)
    else:
        # -- No HB People load on the host Room: zero occupancy on the registered default pattern.
        new_room.occupancy.schedule = _occ_sched_collection[DEFAULT_OCC_PATTERN_IDENTIFIER]

    # -- Keep the new room's Lighting reference aligned with the HB-Room's
    if hbe_lighting:
        lighting_sched_id = hbe_lighting.schedule.identifier
        new_room.lighting.schedule = _lighting_sched_collection[lighting_sched_id]
        new_room.lighting.load.installed_w_per_m2 = hbe_lighting.watts_per_area

    return new_room
