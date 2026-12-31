# -*- Python Version: 3.10 -*-

"""Functions used to cleanup / optimize Honeybee-Rooms before outputting to WUFI"""

import hashlib
import logging
import math
from collections.abc import Collection, Mapping
from typing import Any

try:  # import the core honeybee dependencies
    from honeybee import face, room
    from honeybee.boundarycondition import Surface
    from honeybee.properties import FaceProperties
    from honeybee.typing import clean_ep_string, clean_string
    from honeybee_energy import shw
except ImportError as e:
    raise ImportError(f"\nFailed to import honeybee:\n\t{e}")

try:
    from honeybee_energy.load.equipment import ElectricEquipment
    from honeybee_energy.load.infiltration import Infiltration
    from honeybee_energy.load.lighting import Lighting
    from honeybee_energy.load.people import People
    from honeybee_energy.load.process import Process
    from honeybee_energy.properties.face import FaceEnergyProperties
    from honeybee_energy.properties.room import RoomEnergyProperties
    from honeybee_energy.schedule.ruleset import ScheduleRuleset
except ImportError as e:
    raise ImportError(f"\nFailed to import honeybee_energy:\n\t{e}")

try:
    from honeybee_ph.foundations import foundations_for_rooms
    from honeybee_ph.properties.room import PhSpecificHeatCapacity, RoomPhProperties
    from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection
except ImportError as e:
    raise ImportError(f"\nFailed to import honeybee_ph:\n\t{e}")

try:
    from honeybee_energy_ph.boundarycondition import PhAdditionalZone
    from honeybee_energy_ph.dwellings import dwelling_key, total_dwelling_count
    from honeybee_energy_ph.load.ph_equipment import (
        PhCustomAnnualElectric,
        PhCustomAnnualLighting,
        PhCustomAnnualMEL,
        PhElevatorGearedTraction,
        PhElevatorGearlessTraction,
        PhElevatorHydraulic,
        PhEquipment,
    )
    from honeybee_energy_ph.properties.load.lighting import LightingPhProperties
    from honeybee_energy_ph.properties.load.people import PeoplePhProperties, PhDwellings
    from honeybee_energy_ph.properties.load.process import ProcessPhProperties
except ImportError as e:
    raise ImportError(f"\nFailed to import honeybee_energy_ph:\n\t{e}")

try:
    from PHX.from_HBJSON._certification_scope import (
        face_is_certified_boundary,
        is_envelope_face,
        is_intra_segment_surface,
        resolve_room_is_certified,
        room_segment_is_certified,
    )
    from PHX.from_HBJSON._type_utils import (
        MissingEnergyPropertiesError,
        get_face_energy_properties,
        get_room_electric_equipment,
        get_room_energy_properties,
        get_room_infiltration,
        get_room_people,
    )
    from PHX.from_HBJSON.cleanup_merge_faces import merge_hb_faces
    from PHX.from_HBJSON.create_building import get_opaque_shading_factor, get_specific_heat_capacity
    from PHX.model import building, project
except ImportError as e:
    raise ImportError(f"\nFailed to import PHX:\n\t{e}")

try:
    from honeybee_ph_utils import face_tools
except ImportError as e:
    raise ImportError(f"\nFailed to import honeybee_ph_utils:\n\t{e}")

logger = logging.getLogger()


def _get_hb_room_energy_properties(_hb_room: room.Room) -> RoomEnergyProperties | None:
    """Get the Honeybee-Room's Energy Properties.

    Arguments:
    ----------
        *_hb_room: (room.Room) The Honeybee Room to get the Energy Properties from.

    Returns:
    --------
        * (RoomEnergyProperties): The Honeybee-Room's Energy Properties.
    """
    return getattr(_hb_room.properties, "energy", None)


def _get_hb_room_energy_electric_equipment(_hb_room: room.Room) -> ElectricEquipment | None:
    """Get the Honeybee-Room's Energy Electric Equipment Properties.

    Arguments:
    ----------
        *_hb_room: (room.Room) The Honeybee Room to get the Energy Electric Equipment Properties from.

    Returns:
    --------
        * (equipment.ElectricEquipment): The Honeybee-Room's Energy Electric Equipment Properties.
    """
    energy_properties = _get_hb_room_energy_properties(_hb_room)
    if energy_properties is None:
        return None
    return energy_properties.electric_equipment


def _dup_face(_hb_face: face.Face) -> face.Face:
    """Duplicate a Honeybee Face and all it's properties.

    Arguments:
    ----------
        *_hb_face: (face.Face) The face to copy

    Returns:
    --------
        * (face.Face): The duplicate face.
    """

    new_face: face.Face = _hb_face.__copy__()
    new_face._properties._duplicate_extension_attr(_hb_face._properties)

    # -- Note, this is required if the user has set custom .energy constructions
    # -- or other custom face-specific attributes
    # -- Duplicate any extensions like .ph, .energy or .radiance
    face_prop: FaceProperties | None = _hb_face._properties
    if not face_prop:
        return new_face

    for extension_name in face_prop._extension_attributes:
        # -- Use try...except... to avoid the bug introduced in HB v1.5
        # TODO: fix Honeybee and then remove this try...except...
        try:
            original_extension = getattr(_hb_face._properties, f"_{extension_name}", None)
            if not original_extension:
                continue
            if not hasattr(original_extension, "__copy__"):
                continue

            new_extension = original_extension.__copy__()
            logger.debug(
                f"Copying extension '{extension_name}' from '{_hb_face._properties}' to '{new_face._properties}'"
            )
            setattr(new_face._properties, f"_{extension_name}", new_extension)
        except Exception as e:
            logger.debug(f"Failed to copy extension '{extension_name}': {e}")
            pass

    return new_face


def _get_thermal_envelope_faces(_hb_room: room.Room, _all_room_ids: Collection[str]) -> list[face.Face]:
    """Return a list of all the thermal-envelope faces for a Honeybee Room.

    This will include all the 'Outdoor', 'Ground' and 'Adiabatic' faces.
    If an 'Surface' faces are found, they will only be included IF they do NOT
    have exposure to another HB-Room in the set. This will omit any 'interior'
    surfaces, but will retain any surfaces which are exposed to an HB-Room which
    is part of another set (building segment). ie: the floor of a residential
    tower which is exposed to the ceiling of a commercial podium.

    Arguments:
    ----------
        *_hb_room: (room.Room) The room to get the faces from.
        * _all_room_ids: Collection[str] The room-group (building segment) IDs

    Returns:
    --------
        * (List[face.Face]) A List of all the thermal boundary faces.
    """
    exposed_faces: list[face.Face] = []
    for original_face in _hb_room.faces:
        # -- Omit intra-Segment Surface faces; keep cross-Segment Surface faces.
        if is_intra_segment_surface(original_face, _all_room_ids):
            continue

        # -- Copy the Face, and explicitly set the Face and child Aperture and Door constructions
        # -- so ConstructionSet-inherited constructions are not lost when reparented onto
        # -- the merged Segment Room.
        dup_face = _dup_face(original_face)
        original_face_prop_e: FaceEnergyProperties = original_face.properties.energy
        dup_face_prop_e: FaceEnergyProperties = dup_face.properties.energy
        dup_face_prop_e.construction = original_face_prop_e.construction
        for original_ap, dup_ap in zip(original_face.apertures, dup_face.apertures):
            original_ap_prop_e = getattr(original_ap.properties, "energy", None)
            dup_ap_prop_e = getattr(dup_ap.properties, "energy", None)
            if original_ap_prop_e is not None and dup_ap_prop_e is not None:
                dup_ap_prop_e.construction = original_ap_prop_e.construction
        for original_door, dup_door in zip(original_face.doors, dup_face.doors):
            original_door_prop_e = getattr(original_door.properties, "energy", None)
            dup_door_prop_e = getattr(dup_door.properties, "energy", None)
            if original_door_prop_e is not None and dup_door_prop_e is not None:
                dup_door_prop_e.construction = original_door_prop_e.construction
        exposed_faces.append(dup_face)

    return exposed_faces


def _get_room_exposed_face_area(
    _hb_room: room.Room,
    _segment_room_ids: Collection[str] = (),
    _room_certification_map: Mapping[str, bool | None] | None = None,
) -> float:
    """Return the gross envelope area of a Room for infiltration area weighting.

    Aligns with ``PhxBuilding.get_total_gross_envelope_area()``: includes ``Outdoors``,
    ``Ground``, ``Adiabatic``, ``PhAdditionalZone``, and cross-Segment ``Surface`` faces
    bordering non-certified Segments (``idEC = -3``); excludes intra-Segment ``Surface``
    faces and cross-Segment certified ``Surface`` inner partitions (``idEC == idIC``).

    Arguments:
    ----------
        * _hb_room (room.Room): The Honeybee Room to measure.
        * _segment_room_ids (Collection[str]): Room identifiers in the same Building Segment.
        * _room_certification_map (Mapping[str, bool | None] | None): Resolved Room certification map.

    Returns:
    --------
        * (float): The total gross envelope surface area for the Room.
    """
    own_certified = resolve_room_is_certified(_hb_room, _room_certification_map)
    return sum(
        fc.area
        for fc in _hb_room.faces
        if is_envelope_face(fc, _segment_room_ids, own_certified, _room_certification_map)
    )


def merge_occupancies(_hb_rooms: list[room.Room]) -> People:
    """Returns a new HB-People-Obj with it's values set from a list of input HB-Rooms.

    Arguments:
    ----------
        * _hb_rooms (List[room.Room]): A list of the HB-Rooms to build the merged
            HB-People object from.

    Return:
    -------
        * (people.People): A new Honeybee People object with values merged from the HB-Rooms.
    """
    logger.debug(f"Merging Occupancies from {len(_hb_rooms)} Rooms")

    # -------------------------------------------------------------------------
    # Calculate the total dwelling-unit count. Ensure always at least 1 (even Non-Res)
    # Note: 'total_dwelling_count' sums over the UNIQUE PhDwellings objects, so a single
    # dwelling spanning several HB-Rooms is counted once. Rooms with no People load (or
    # which never went through 'HBPH - Set Dwelling') contribute zero, not a phantom unit.
    total_ph_dwellings = total_dwelling_count(_hb_rooms)
    merged_ph_dwellings = PhDwellings(_num_dwellings=max(total_ph_dwellings, 1))

    # -------------------------------------------------------------------------
    # -- Merge all the Rooms
    total_ph_bedrooms = 0
    total_ph_people = 0.0
    total_hb_people = 0.0
    reference_people = None

    for hb_room in _hb_rooms:
        try:
            hb_ppl_obj = get_room_people(hb_room)
            if reference_people is None:
                reference_people = hb_ppl_obj
        except MissingEnergyPropertiesError:
            # Room has no people defined, skip it
            continue

        hbph_people_prop_ph: PeoplePhProperties = hb_ppl_obj.properties.ph
        total_ph_bedrooms += int(hbph_people_prop_ph.number_bedrooms)
        total_ph_people += float(hbph_people_prop_ph.number_people)
        total_hb_people += hb_ppl_obj.people_per_area * hb_room.floor_area

    # -------------------------------------------------------------------------
    # -- Build up the new People object's attributes
    total_floor_area = sum(rm.floor_area for rm in _hb_rooms)

    if reference_people is None:
        # No people found on any rooms - create a default
        logger.warning("No people found on any rooms. Creating default people object with 0.0 people_per_area.")

        new_hb_ppl = People(
            identifier="default_people",
            people_per_area=0.0,
            occupancy_schedule=ScheduleRuleset.from_constant_value("default_occ_schedule", 1.0),
        )
        new_hb_ppl_prop_ph: PeoplePhProperties = new_hb_ppl.properties.ph
    else:
        new_hb_ppl: People = reference_people.__copy__()
        new_hb_ppl_prop_ph: PeoplePhProperties = new_hb_ppl.properties.ph
        new_hb_ppl.people_per_area = total_hb_people / total_floor_area if total_floor_area > 0 else 0.0

    new_hb_ppl_prop_ph.number_bedrooms = total_ph_bedrooms
    new_hb_ppl_prop_ph.number_people = total_ph_people
    new_hb_ppl_prop_ph.dwellings = merged_ph_dwellings

    return new_hb_ppl


def merge_infiltrations(
    _hb_rooms: list[room.Room],
    _room_certification_map: Mapping[str, bool | None] | None = None,
) -> Infiltration:
    """Returns a new HB-Infiltration-Obj with it's values set from a list of input HB-Rooms.

    The airflow is weighted by envelope area over every Room. A Room without an
    infiltration load counts as zero airflow.

    Arguments:
    ----------
        * _hb_rooms (List[room.Room]): A list of the HB-Rooms to build the merged
            HB-Infiltration object from.
        * _room_certification_map (Mapping[str, bool | None] | None): Optional resolved
            Room certification map used to exclude certified cross-Segment inner partitions.

    Return:
    -------
        * (infiltration.Infiltration): A new Honeybee Infiltration object
            with values merged from the HB-Rooms.
    """
    logger.debug(f"Merging Infiltrations from {len(_hb_rooms)} Rooms")

    # -- Calculate the total airflow per room, total exposed area per room
    segment_room_ids = {rm.identifier for rm in _hb_rooms}
    total_m3_s = 0.0
    total_exposed_area = 0.0
    reference_infiltration = None

    for rm in _hb_rooms:
        # -- Every Room's area counts: the result is multiplied by the whole Segment's envelope area.
        room_infil_exposed_area = _get_room_exposed_face_area(
            rm,
            _segment_room_ids=segment_room_ids,
            _room_certification_map=_room_certification_map,
        )
        total_exposed_area += room_infil_exposed_area

        try:
            room_infiltration = get_room_infiltration(rm)
        except MissingEnergyPropertiesError:
            # Room has no infiltration defined, so it adds no airflow
            continue

        if reference_infiltration is None:
            reference_infiltration = room_infiltration
        total_m3_s += room_infil_exposed_area * room_infiltration.flow_per_exterior_area

    # -- If no rooms had infiltration, create a default one
    if reference_infiltration is None:
        logger.warning(
            "No infiltration found on any rooms. Creating default infiltration with 0.0 flow_per_exterior_area."
        )

        new_infil = Infiltration(
            identifier="default_infiltration",
            flow_per_exterior_area=0.0,
            schedule=ScheduleRuleset.from_constant_value("default_infil_schedule", 1.0),
        )
    else:
        # -- Set the new Infiltration Object's attr to the weighted average
        new_infil: Infiltration = reference_infiltration.duplicate()  # type: ignore
        try:
            new_infil.flow_per_exterior_area = total_m3_s / total_exposed_area
        except ZeroDivisionError:
            new_infil.flow_per_exterior_area = 0.0

    return new_infil


def merge_shw_programs(_hb_rooms: list[room.Room]) -> shw.SHWSystem:
    """Merge together several HB-Room's Honeybee-Energy SHW System objects (if they exist).

    Arguments:
    ----------
        * _hb_rooms (List[room.Room]): The list of Honeybee Rooms to get the
            SHW System System from.

    Returns:
    --------
        * (shw.SHWSystem): A single new Honeybee-Energy SHW System Object.
    """
    logger.debug(f"Merging SHW Programs from {len(_hb_rooms)} Rooms")

    # -- Find all the unique SHW Programs in the Model
    shw_programs: set[shw.SHWSystem] = set()
    for room in _hb_rooms:
        try:
            room_energy_props = get_room_energy_properties(room)
            if room_energy_props.shw:
                shw_programs.add(room_energy_props.shw)
        except MissingEnergyPropertiesError:
            # Room has no energy properties, skip it
            continue

    if len(shw_programs) > 1:
        pass

    return shw.SHWSystem(
        identifier=clean_ep_string("_default_shw_system_"),
        equipment_type="Electric_WaterHeater",
    )


def merge_elec_equip(_hb_rooms: list[room.Room]) -> ElectricEquipment:
    """Returns a new HB-ElectricEquipment-Obj with it's values set from a list of input HB-Rooms.

    Arguments:
    ----------
        * _hb_rooms (List[room.Room]): A list of the HB-Rooms to build the merged
            HB-ElectricEquipment object from.

    Return:
    -------
        * (equipment.ElectricEquipment): A new Honeybee ElectricEquipment object
            with values merged from the HB-Rooms.
    """
    logger.debug(f"Merging Electric Equipment from {len(_hb_rooms)} Rooms")

    # -- Filter out any HB-Rooms which do not have an Energy Properties object
    _hb_rooms = [rm for rm in _hb_rooms if _get_hb_room_energy_properties(rm) is not None]

    # -- Filter out any HB-Rooms which do not have ElectricEquipment
    _hb_rooms = [rm for rm in _hb_rooms if _get_hb_room_energy_electric_equipment(rm) is not None]
    if not _hb_rooms:
        return ElectricEquipment(
            identifier="default_electric_equipment",
            watts_per_area=0.0,
            schedule=ScheduleRuleset.from_constant_value(
                identifier="default_electric_equipment_schedule",
                value=0.0,
            ),
        )

    # -- Calculate the total Watts of all of the HBE-Elec-Equipment in the rooms
    total_floor_area = sum(rm.floor_area for rm in _hb_rooms) or 0.0
    total_watts = 0.0
    reference_electric_equipment = None

    for rm in _hb_rooms:
        try:
            ee = get_room_electric_equipment(rm)
            if reference_electric_equipment is None:
                reference_electric_equipment = ee
            total_watts += rm.floor_area * ee.watts_per_area
        except MissingEnergyPropertiesError:
            # Room has no electric equipment, skip it
            continue

    # -- Build a new HBE-Elec-Equip from the reference room
    if reference_electric_equipment is None:
        # No electric equipment found on any rooms - create a default
        logger.warning(
            "No electric equipment found on any rooms. Creating default electric equipment with 0.0 watts_per_area."
        )
        new_hb_equip = ElectricEquipment(
            identifier="default_electric_equipment",
            watts_per_area=0.0,
            schedule=ScheduleRuleset.from_constant_value("default_ee_schedule", 1.0),
        )
    else:
        new_hb_equip: ElectricEquipment = reference_electric_equipment.duplicate()  # type: ignore
        new_hb_equip.watts_per_area = total_watts / total_floor_area if total_floor_area > 0 else 0.0

    return new_hb_equip


def _ph_equipment_value_signature(_equip: PhEquipment) -> dict[str, Any]:
    """Return a PhEquipment's serialized engineering values, excluding per-instance metadata."""
    data = _equip.to_dict()
    for key in ("identifier", "display_name", "user_data", "comment"):
        data.pop(key, None)
    return data


def merge_lighting(_hb_rooms: list[room.Room]) -> Lighting | None:
    """Return a merged Honeybee Lighting load from a list of input HB-Rooms, or None if none carry Lighting.

    Area-weights ``watts_per_area`` across the full merged floor area (conserving total installed
    watts when some Rooms are unlit), skips Rooms without a PH lighting device, and preserves the
    PH lighting device (e.g. ``PhPhiusLightingInterior``) from the first Room that carries one.
    Logs a warning if multiple Rooms carry PH lighting devices with differing values.

    Arguments:
    ----------
        * _hb_rooms (list[room.Room]): The HB-Rooms to build the merged Lighting object from.

    Returns:
    --------
        * (Lighting | None): A new Honeybee Lighting object, or None if no Room has Lighting.
    """
    logger.debug(f"Merging Lighting from {len(_hb_rooms)} Rooms")

    rooms_with_lighting: list[tuple[room.Room, Lighting]] = []
    for rm in _hb_rooms:
        try:
            energy_props = get_room_energy_properties(rm)
        except MissingEnergyPropertiesError:
            continue
        if energy_props.lighting is not None:
            rooms_with_lighting.append((rm, energy_props.lighting))

    if not rooms_with_lighting:
        return None

    total_floor_area = sum(rm.floor_area for rm in _hb_rooms) or 0.0
    total_watts = sum(rm.floor_area * ltg.watts_per_area for rm, ltg in rooms_with_lighting)

    reference_lighting = rooms_with_lighting[0][1]
    new_lighting: Lighting = reference_lighting.duplicate()  # type: ignore
    new_lighting.watts_per_area = total_watts / total_floor_area if total_floor_area > 0 else 0.0

    # -- Collect PH lighting equipment from any Room that carries one (first wins deterministically).
    ph_lighting_entries: list[tuple[room.Room, PhEquipment]] = []
    for rm, ltg in rooms_with_lighting:
        ltg_prop_ph: LightingPhProperties = ltg.properties.ph
        if ltg_prop_ph.ph_equipment is not None:
            ph_lighting_entries.append((rm, ltg_prop_ph.ph_equipment))

    if ph_lighting_entries:
        first_room, first_equip = ph_lighting_entries[0]
        new_lighting_prop_ph: LightingPhProperties = new_lighting.properties.ph
        new_lighting_prop_ph.ph_equipment = first_equip.duplicate(new_host=new_lighting_prop_ph)

        first_sig = _ph_equipment_value_signature(first_equip)
        conflicting_rooms = [
            rm.display_name
            for rm, equip in ph_lighting_entries[1:]
            if _ph_equipment_value_signature(equip) != first_sig
        ]
        if conflicting_rooms:
            logger.warning(
                f"Merged Rooms carry conflicting PH lighting equipment values: kept '{first_room.display_name}', "
                f"ignored differing values from {conflicting_rooms}."
            )

    return new_lighting


# -- Loads whose energy the user or a calculator sets, not appliances that the Rooms of a dwelling share
USER_DEFINED_EQUIPMENT = (
    PhCustomAnnualElectric,
    PhCustomAnnualLighting,
    PhCustomAnnualMEL,
    PhElevatorGearedTraction,
    PhElevatorGearlessTraction,
    PhElevatorHydraulic,
)


# -- 'user_data' key of a PhEquipment with its quantity for one dwelling unit. Its 'quantity' is the total of the units
# -- that the dwelling had when 'HBPH - Set Phius Multi-Family Residential Room Loads' (honeybee_grasshopper_ph) set it.
QUANTITY_PER_UNIT = "quantity_per_dwelling_unit"


def _stored_quantity(_equip: PhEquipment) -> int | float:
    """Return the quantity on a PhEquipment. A 0 is the legacy honeybee-ph default and counts as one unit.

    Older Grasshopper components also stored it as text, such as "2.0" or "None".
    """
    text = str(_equip.quantity).strip().lower()
    quantity = 0.0 if text in ("", "none") else float(text)
    return (int(quantity) if quantity.is_integer() else quantity) or 1


def _dwelling_quantity(_equip: PhEquipment, _room_quantities: list[int | float], _num_units: int) -> int | float:
    """Return the quantity of one Process load that a Grasshopper component put on several Rooms of a dwelling.

    The Rooms share the appliance, so it counts once, or once for each dwelling unit if there are enough Rooms.
    User-defined loads add up: the Phius multi-family components give each Room an equal share of the building total.
    """
    if quantity_per_unit := (_equip.user_data or {}).get(QUANTITY_PER_UNIT):
        return quantity_per_unit * _num_units
    if isinstance(_equip, USER_DEFINED_EQUIPMENT):
        return sum(_room_quantities)
    return min(sum(_room_quantities), max(_room_quantities) * _num_units)


def merge_process_loads(_hb_rooms: list[room.Room]) -> list[Process]:
    """Returns one HB-Process load for each different piece of PH-Equipment on the input HB-Rooms.

    Its quantity is a total. One Process load on several Rooms of a dwelling is shared by them (see
    '_dwelling_quantity'). Different Process loads, such as the dishwashers of two kitchens, and the loads of
    different dwellings and of Rooms without a dwelling add up.

    Arguments:
    ----------
        * _hb_rooms (List[room.Room]): A list of the HB-Rooms to build the merged
            HB-Process object from.

    Returns:
    --------
        * (list[process.Process]): A list with new Honeybee Process objects with values merged from the HB-Rooms.
    """
    logger.debug(f"Merging Process Loads from {len(_hb_rooms)} Rooms")

    merged_loads: dict[str, Process] = {}
    # -- The equipment and its quantity on each Room, for each (equipment, dwelling, Process load)
    assignments: dict[tuple[str, str, str], tuple[PhEquipment, list[int | float]]] = {}
    num_units: dict[str, int] = {}
    for room in _hb_rooms:
        try:
            room_energy_props = get_room_energy_properties(room)
            process_loads: tuple[Process] = room_energy_props.process_loads
        except MissingEnergyPropertiesError:
            # Room has no energy properties, skip it
            continue

        dwelling = dwelling_key(room)
        num_units[dwelling] = max(total_dwelling_count([room]), num_units.get(dwelling, 1))

        # -- Get the Equipment from the HB-Process Load (new method > Jan 2025)
        room_quantities: dict[tuple[str, str, str], int | float] = {}
        for process_load in process_loads:
            process_prop_ph: ProcessPhProperties = process_load.properties.ph
            if equip := getattr(process_prop_ph, "ph_equipment", None):  # type: PhEquipment | None
                # -- Count on a copy so the merge never changes the source Room's equipment.
                if equip.identifier not in merged_loads:
                    merged_loads[equip.identifier] = process_load.duplicate()
                key = (equip.identifier, dwelling, process_load.identifier)
                assignments.setdefault(key, (equip, []))
                room_quantities[key] = room_quantities.get(key, 0) + _stored_quantity(equip)

        for key, quantity in room_quantities.items():
            assignments[key][1].append(quantity)

    totals = dict.fromkeys(merged_loads, 0)
    for (identifier, dwelling, _), (equip, quantities) in assignments.items():
        totals[identifier] += _dwelling_quantity(equip, quantities, num_units[dwelling])
    for identifier, merged_load in merged_loads.items():
        merged_load.properties.ph.ph_equipment.quantity = totals[identifier]

    return list(merged_loads.values())


def merge_specific_heat_capacities(_hb_rooms: list[room.Room]) -> tuple[PhSpecificHeatCapacity, float | None]:
    """Return the specific heat capacity selection and value (Wh/m2K) for the merged Room.

    Rooms that agree keep their selection. Otherwise it is user-defined, with the average of the Rooms weighted by
    iCFA/TFA, since the value is per m2 of the Zone's iCFA/TFA. A warning names the values.

    Arguments:
    ----------
        * _hb_rooms (list[room.Room]): The HB-Rooms of one Building Segment.

    Returns:
    --------
        * tuple[PhSpecificHeatCapacity, float | None]: The selection, and the value of a user-defined one.
    """
    capacities = [get_specific_heat_capacity(rm.properties.ph) for rm in _hb_rooms]
    if len(set(capacities)) == 1:
        prop_ph: RoomPhProperties = _hb_rooms[0].properties.ph
        return PhSpecificHeatCapacity(prop_ph.specific_heat_capacity.value), prop_ph.specific_heat_capacity_wh_m2k

    default_value = building.PhxZone.specific_heat_capacity_wh_m2k
    values = [default_value if value is None else value for _, value in capacities]

    # -- 'fsum' does not depend on the order of the Rooms
    weights = [math.fsum(sp.quantity * sp.weighted_floor_area for sp in rm.properties.ph.spaces) for rm in _hb_rooms]
    if not any(weights):
        weights = [rm.floor_area for rm in _hb_rooms]
    if not any(weights):
        weights = [1.0] * len(_hb_rooms)
    average = math.fsum(w * v for w, v in zip(weights, values)) / math.fsum(weights)

    names = {
        f"{type_.name} without a value ({default_value} is used)" if value is None else f"{type_.name} {value}"
        for type_, value in capacities
    }
    logger.warning(
        f"Building Segment '{_hb_rooms[0].properties.ph.ph_bldg_segment.display_name}': the Rooms have different "
        f"specific heat capacities ({', '.join(sorted(names))}). The Zone gets their average by floor area, "
        f"{average:.1f} Wh/m2K, as a user-defined value."
    )
    return PhSpecificHeatCapacity("6-USER_DEFINED"), average


def check_room_has_spaces(_hb_room: room.Room) -> None:
    """Verify that an HB Room has at least one PH Space defined (currently a no-op check)."""
    rm_prop_ph: RoomPhProperties = _hb_room.properties.ph
    if len(rm_prop_ph.spaces) == 0:
        pass


def _merged_room_identifier(_segment_identifier: str) -> str:
    """Return a valid, deterministic Honeybee Room identifier for a Building Segment.

    Already-valid identifiers pass through unchanged. When sanitization modifies or
    truncates the raw identifier (e.g. ``'main house'`` -> ``'main_house'``), a short
    SHA-256 digest of the raw identifier is appended so distinct Segments that clean
    to the same string never collide.
    """
    raw = str(_segment_identifier)
    cleaned = clean_string(raw)
    if cleaned == raw:
        return cleaned
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
    return f"{cleaned[:91]}_{digest}"


_face_is_certified_boundary = face_is_certified_boundary
_room_segment_is_certified = room_segment_is_certified


def merge_rooms(
    _hb_rooms: list[room.Room],
    _tolerance: float,
    _angle_tolerance_degrees: float,
    _merge_faces: bool = False,
    _room_certification_map: Mapping[str, bool | None] | None = None,
) -> room.Room:
    """Merge together a group of Honeybee Rooms into a new single HB Room.

    This will ignore any 'interior' Honeybee-Faces with a 'Surface' boundary
    condition and will only keep the 'exposed' Honeybee Faces with boundary_conditions
    of 'Outdoors', 'Ground' and 'Adiabatic' to build the new Honeybee Room from.

    Arguments:
    ----------
        * _hb_rooms (list[room.Room]):

    Returns:
    --------
        * room.Room: The new Honeybee Room.
    """
    logger.debug(f"Merging Rooms from {len(_hb_rooms)} Rooms")

    reference_room = _hb_rooms[0]

    # -------------------------------------------------------------------------
    # Collect all the HB-Room names for Surface adjacency checking
    all_hb_room_identifiers = {rm.identifier for rm in _hb_rooms}

    # -------------------------------------------------------------------------
    # -- Get only the 'exposed' thermal envelope faces to build a new HB-Room with
    exposed_faces = []
    for hb_room in _hb_rooms:
        exposed_faces += _get_thermal_envelope_faces(hb_room, all_hb_room_identifiers)

    # -------------------------------------------------------------------------
    # -- Try and merge the Faces to simplify the geometry.
    # -- Keep certified-boundary Surface faces separate from non-certified / other
    # -- faces, and faces to different attached Zones apart, so coplanar faces with
    # -- differing resolved outer exposures never merge. The same goes for faces with
    # -- different opaque shading factors, or different constructions: 'group_hb_faces'
    # -- compares only the display names of those.
    if _merge_faces:
        logger.debug(f"Merging Faces with tolerance: {_tolerance}")
        own_certified = resolve_room_is_certified(reference_room, _room_certification_map)
        merged_faces: list[face.Face] = []
        buckets: dict[tuple[bool, str | None, float, int], list[face.Face]] = {}
        # -- The identifiers of the constructions with each display name. The key has the position in this list, and
        # -- not the identifier, so that the order of the faces changes only if constructions share a name.
        same_name: dict[str, list[str]] = {}
        for hb_face in exposed_faces:
            bc = hb_face.boundary_condition
            if isinstance(bc, Surface) and hb_face.sub_faces:
                # -- Honeybee refuses to add the Apertures or Doors back to a merged Surface Face
                merged_faces.append(hb_face)
                continue
            attached_zone = bc.identifier if isinstance(bc, PhAdditionalZone) else None
            construction = hb_face.properties.energy.construction
            identifiers = same_name.setdefault(construction.display_name, [])
            if construction.identifier not in identifiers:
                identifiers.append(construction.identifier)
            key = (
                face_is_certified_boundary(hb_face, own_certified, _room_certification_map),
                attached_zone,
                get_opaque_shading_factor(hb_face),
                identifiers.index(construction.identifier),
            )
            buckets.setdefault(key, []).append(hb_face)
        for bucket in buckets.values():
            face_groups = face_tools.group_hb_faces(bucket, _tolerance, _angle_tolerance_degrees)
            for face_group in face_groups:
                try:
                    face_energy_props = get_face_energy_properties(face_group[0])
                    const_name = face_energy_props.construction.display_name
                except MissingEnergyPropertiesError:
                    const_name = "Unknown"
                logger.debug(f"Merging {len(face_group)} Faces with Construction: {const_name}")
                merged_faces.extend(merge_hb_faces(face_group, _tolerance, _angle_tolerance_degrees))
        exposed_faces = merged_faces

    # -------------------------------------------------------------------------
    # Build the new room from the exposed (possibly merged) faces
    room_ph_prop: RoomPhProperties = reference_room.properties.ph
    segment = room_ph_prop.ph_bldg_segment
    new_room = room.Room(
        identifier=_merged_room_identifier(segment.identifier),
        faces=exposed_faces,
    )
    new_room.display_name = segment.display_name

    # -------------------------------------------------------------------------
    # -- Set the new Merged-Room's properties.ph and
    # -- properties.energy to match the 'reference' room to start with, but leave
    # -- off the PH-Spaces so they don't get duplicated
    ref_rm_prop_ph: RoomPhProperties = reference_room.properties.ph
    dup_ph_prop = ref_rm_prop_ph.duplicate(new_room, include_spaces=False)
    # -- Every distinct Foundation on any of the Rooms, once. Raises if two differ under one identifier.
    dup_ph_prop.ph_foundations = foundations_for_rooms(_hb_rooms)
    # -- Every distinct Thermal Bridge on any of the Rooms, not just the reference Room's.
    dup_ph_prop.thermal_bridges = ThermalBridgeCollection.for_rooms(_hb_rooms)
    dup_ph_prop.specific_heat_capacity, dup_ph_prop.specific_heat_capacity_wh_m2k = merge_specific_heat_capacities(
        _hb_rooms
    )
    new_room._properties._ph = dup_ph_prop

    try:
        ref_rm_energy_props = get_room_energy_properties(reference_room)
        new_rm_energy_props = get_room_energy_properties(new_room)
        dup_energy_prop = ref_rm_energy_props.duplicate(new_rm_energy_props)
        new_room._properties._energy = dup_energy_prop
    except MissingEnergyPropertiesError:
        # Reference room has no energy properties - this is OK, just skip setting energy properties
        pass

    # -------------------------------------------------------------------------
    # -- Then, collect all the spaces from the input rooms and add to the NEW room
    # -- NOTE: this has to be done AFTER the duplicate()
    # -- call, otherwise not all the spaces will transfer over properly.
    for hb_room in _hb_rooms:
        check_room_has_spaces(hb_room)

        rm_prop_ph: RoomPhProperties = hb_room.properties.ph
        for source_space in rm_prop_ph.spaces:
            # -- A copy that keeps the source HB Room as host (PHX reads its HVAC and program there),
            # -- so the merge never changes the source Model's Spaces.
            existing_space = source_space.duplicate()
            # -- Preserve the space host HB-Room's .energy and .ph properties over
            # -- on the space itself. We need to do this cus' the host HB-Room is being
            # -- removed and we want to preserve HVAC and program info for the spaces.
            existing_space.properties._energy = hb_room.properties._energy.duplicate(  # type: ignore
                new_host=existing_space
            )
            # TODO: Verify that this can be removed without causing any issues?
            # Note: it it also wrong - RoomPhProperties are being applied over SpacePhProperties.
            # existing_space.properties._ph = hb_room.properties._ph.duplicate(
            #     new_host=existing_space)

            new_rm_prop_ph: RoomPhProperties = new_room.properties.ph
            new_rm_prop_ph.add_new_space(existing_space)

    # -------------------------------------------------------------------------
    # -- Merge the hb_rooms' load values
    try:
        new_rm_energy_props = get_room_energy_properties(new_room)
        new_rm_energy_props.infiltration = merge_infiltrations(
            _hb_rooms,
            _room_certification_map=_room_certification_map,
        )
        new_rm_energy_props.people = merge_occupancies(_hb_rooms)
        new_rm_energy_props.electric_equipment = merge_elec_equip(_hb_rooms)
        new_rm_energy_props.lighting = merge_lighting(_hb_rooms)
        new_rm_energy_props.shw = merge_shw_programs(_hb_rooms)
        new_rm_energy_props.remove_process_loads()
        new_rm_energy_props._process_loads = merge_process_loads(_hb_rooms)
    except MissingEnergyPropertiesError:
        # New room has no energy properties - this is OK, just skip merging loads
        pass

    # -------------------------------------------------------------------------
    # -- TODO: Can I merge together the surfaces as well?
    # -- For larger models, I think this will be important.... hmm....
    # -- Organize the surfaces by -> assembly / exposure / orientation (normal)

    return new_room


def weld_vertices(_variant: project.PhxVariant) -> project.PhxVariant:
    """
    Used to try and weld/unify the vertices of a variant.

    This is helpful to reduce the complexity / number of variants in a large
    model so that WUFI can actually open it.

    Arguments:
    ----------
        * _variant (project.Variant): The Variant object to weld the vertices for.

    Returns:
    --------
        * (project.Variant): The variant, with its vertix objects welded.

    """
    logger.debug(f"Welding Vertices for Variant: {_variant.name}")

    unique_vertix_dict = {}
    for component in _variant.building.all_components:
        for polygon in component.polygons:
            for i, vert in enumerate(polygon.vertices):
                try:
                    # -- See if the vertex is already in the dict,
                    # --if so, use that one.
                    vertex_from_dict = unique_vertix_dict[vert.unique_key]
                    polygon.set_vertex(vertex_from_dict, i)
                except KeyError:
                    # -- If the vertex is not in the dict, add it.
                    unique_vertix_dict[vert.unique_key] = vert

    return _variant
