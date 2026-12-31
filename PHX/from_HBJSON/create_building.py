# -*- Python Version: 3.10 -*-

"""Functions to create a new PhxBuilding from Honeybee-Rooms"""

import logging
import math
import uuid
from collections.abc import Iterable, Mapping, Sequence
from copy import copy
from functools import partial
from typing import Any

from honeybee import aperture, door, face, room
from honeybee_energy.construction import window
from honeybee_energy.properties.aperture import ApertureEnergyProperties
from honeybee_energy.properties.face import FaceEnergyProperties
from honeybee_energy_ph.boundarycondition import PhAdditionalZone
from honeybee_energy_ph.properties.load.people import PeoplePhProperties
from honeybee_ph.properties.aperture import AperturePhProperties
from honeybee_ph.properties.room import RoomPhProperties
from honeybee_ph_utils import aperture_psi_install

from PHX.from_HBJSON import create_geometry
from PHX.from_HBJSON._certification_scope import face_is_certified_boundary, room_segment_is_certified
from PHX.from_HBJSON._dwelling_occupancy import DwellingOccupancyIndex
from PHX.from_HBJSON._type_utils import MissingEnergyPropertiesError, get_opaque_doors, get_room_people
from PHX.from_HBJSON.create_process_loads import (
    annual_full_load_hours,
    build_process_loads_from_hb_rooms,
    is_phius_non_residential,
)
from PHX.from_HBJSON.create_rooms import create_room_from_space
from PHX.model import building, components, constructions, shades
from PHX.model.enums.building import (
    AttachedZoneType,
    ComponentColor,
    ComponentExposureExterior,
    ComponentFaceOpacity,
    ComponentFaceType,
    SpecificHeatCapacityType,
    SpecificHeatCapacityValueWhM2K,
    ThermalBridgeType,
    ZoneType,
)
from PHX.model.refusal import ModelRefusedError
from PHX.model.utilization_patterns import (
    UtilizationPatternCollection_Lighting,
    UtilizationPatternCollection_Occupancy,
    UtilizationPatternCollection_Ventilation,
)

logger = logging.getLogger(__name__)

# -- The factor honeybee-ph gives an Aperture for both seasons when none is authored.
HBPH_DEFAULT_SHADING_FACTOR = 0.75


def _hb_face_opacity_to_phx_enum(_hb_face: face.Face) -> ComponentFaceOpacity:
    """Return the PHX ComponentFaceOpacity enum for a Honeybee Face type."""
    mapping = {
        "Wall": ComponentFaceOpacity.OPAQUE,
        "RoofCeiling": ComponentFaceOpacity.OPAQUE,
        "Floor": ComponentFaceOpacity.OPAQUE,
        "AirBoundary": ComponentFaceOpacity.AIRBOUNDARY,
    }
    return mapping[str(_hb_face.type)]


def _hb_face_type_to_phx_enum(_hb_face: face.Face) -> ComponentFaceType:
    """Return the PHX ComponentFaceType enum for a Honeybee Face type."""
    mapping = {
        "Wall": ComponentFaceType.WALL,
        "Floor": ComponentFaceType.FLOOR,
        "RoofCeiling": ComponentFaceType.ROOF_CEILING,
        "AirBoundary": ComponentFaceType.AIR_BOUNDARY,
    }
    return mapping[str(_hb_face.type)]


def _hb_ext_exposure_to_phx_enum(
    _hb_face: face.Face | aperture.Aperture,
    _hb_room: room.Room | None = None,
    _room_certification_map: Mapping[str, bool | None] | None = None,
) -> ComponentExposureExterior:
    """Return the PHX exterior exposure enum for a Honeybee Face boundary condition."""
    mapping = {
        "Outdoors": ComponentExposureExterior.EXTERIOR,
        "Ground": ComponentExposureExterior.GROUND,
        "Surface": ComponentExposureExterior.SURFACE,
        "Adiabatic": ComponentExposureExterior.SURFACE,
        "PhAdditionalZone": ComponentExposureExterior.SURFACE,
    }

    # -- Handle the case where its an attached zone BC
    if isinstance(_hb_face.boundary_condition, PhAdditionalZone):
        zone_id_num = getattr(_hb_face.boundary_condition, "zone_id_num", None)
        if zone_id_num is None:
            return ComponentExposureExterior.SURFACE
        try:
            return ComponentExposureExterior(int(zone_id_num))
        except (TypeError, ValueError):
            return ComponentExposureExterior.SURFACE

    # -- Cross-Segment Surface between two certified Building Segments attaches to own Zone (idEC == idIC).
    if _hb_room is not None and face_is_certified_boundary(
        _hb_face,
        room_segment_is_certified(_hb_room),
        _room_certification_map,
    ):
        room_ph = getattr(_hb_room.properties, "ph", None)
        if room_ph is not None:
            return ComponentExposureExterior(int(room_ph.id_num))

    return mapping[str(_hb_face.boundary_condition)]


def _hb_int_color_to_phx_enum(_hb_face: face.Face) -> ComponentColor:
    """Return the PHX interior color enum based on the face type and boundary condition."""
    mapping = {
        "Wall": {
            "Outdoors": ComponentColor.EXT_WALL_OUTER,
            "Surface": ComponentColor.INNER_WALL,
            "Ground": ComponentColor.SURFACE_GROUND_CONTACT,
            "Adiabatic": ComponentColor.INNER_WALL,
            "PhAdditionalZone": ComponentColor.INNER_WALL,
        },
        "RoofCeiling": {
            "Outdoors": ComponentColor.SLOPED_ROOF_OUTER,
            "Surface": ComponentColor.CEILING,
            "Ground": ComponentColor.SURFACE_GROUND_CONTACT,
            "Adiabatic": ComponentColor.CEILING,
            "PhAdditionalZone": ComponentColor.INNER_WALL,
        },
        "Floor": {
            "Outdoors": ComponentColor.FLOOR,
            "Surface": ComponentColor.FLOOR,
            "Ground": ComponentColor.SURFACE_GROUND_CONTACT,
            "Adiabatic": ComponentColor.FLOOR,
            "PhAdditionalZone": ComponentColor.INNER_WALL,
        },
        "AirBoundary": {
            "Outdoors": ComponentColor.WINDOW,
            "Surface": ComponentColor.WINDOW,
            "Ground": ComponentColor.WINDOW,
            "Adiabatic": ComponentColor.WINDOW,
            "PhAdditionalZone": ComponentColor.INNER_WALL,
        },
    }
    return mapping[str(_hb_face.type)][str(_hb_face.boundary_condition)]


def _hb_ext_color_to_phx_enum(_hb_face: face.Face) -> ComponentColor:
    """Return the PHX exterior color enum based on the face type and boundary condition."""
    mapping = {
        "Wall": {
            "Outdoors": ComponentColor.EXT_WALL_OUTER,
            "Surface": ComponentColor.INNER_WALL,
            "Ground": ComponentColor.EXT_WALL_OUTER,
            "Adiabatic": ComponentColor.INNER_WALL,
            "PhAdditionalZone": ComponentColor.INNER_WALL,
        },
        "RoofCeiling": {
            "Outdoors": ComponentColor.SLOPED_ROOF_INNER,
            "Surface": ComponentColor.CEILING,
            "Ground": ComponentColor.SURFACE_GROUND_CONTACT,
            "Adiabatic": ComponentColor.CEILING,
            "PhAdditionalZone": ComponentColor.INNER_WALL,
        },
        "Floor": {
            "Outdoors": ComponentColor.FLOOR,
            "Surface": ComponentColor.FLOOR,
            "Ground": ComponentColor.SURFACE_GROUND_CONTACT,
            "Adiabatic": ComponentColor.FLOOR,
            "PhAdditionalZone": ComponentColor.INNER_WALL,
        },
        "AirBoundary": {
            "Outdoors": ComponentColor.WINDOW,
            "Surface": ComponentColor.WINDOW,
            "Ground": ComponentColor.WINDOW,
            "Adiabatic": ComponentColor.WINDOW,
            "PhAdditionalZone": ComponentColor.INNER_WALL,
        },
    }
    return mapping[str(_hb_face.type)][str(_hb_face.boundary_condition)]


def _get_hb_aperture_construction(_hb_aperture) -> window.WindowConstruction:
    """Return the Construction of the Aperture."""
    if hasattr(_hb_aperture.construction, "window_construction"):
        # -- its a WindowConstructionShade, so pull out the normal construction
        return _hb_aperture.construction.window_construction
    else:
        return _hb_aperture.construction


def create_component_from_hb_aperture(
    _host_compo: components.PhxComponentOpaque,
    _hb_aperture: aperture.Aperture,
    _hb_room: room.Room,
    _window_type_dict: dict[str, constructions.PhxConstructionWindow],
    _tolerance: float = 0.001,
    _shade_type_dict: Mapping[str, shades.PhxWindowShade] | None = None,
) -> building.PhxComponentAperture:
    """Create a new Transparent (window) Component based on a Honeybee Aperture.

    Arguments:
    ----------
        * _host (components.PhxComponentOpaque): The Aperture's parent opaque component.
        * _hb_aperture (aperture.Aperture): The Honeybee-Aperture to use as the source.
        * _hb_room (room.Room): The Honeybee-Room to use as the source.
        * _window_type_dict (Dict[str, constructions.PhxConstructionWindow]): The Window Type dict.
        * _shade_type_dict (Mapping[str, shades.PhxWindowShade] | None): The Shade Type dict. Without it,
            an Aperture gets the shade of its Window Type.

    Returns:
    --------
        * (building.PhxComponentAperture): A new Transparent (window) Component.
    """

    # -- Type Aliases
    hb_ap_prop_energy: ApertureEnergyProperties = _hb_aperture.properties.energy
    hb_ap_prop_ph: AperturePhProperties = _hb_aperture.properties.ph
    hb_room_prop_ph: RoomPhProperties = _hb_room.properties.ph
    hb_ap_const = _get_hb_aperture_construction(hb_ap_prop_energy)

    # -- Create new Aperture
    phx_ap = components.PhxComponentAperture(_host=_host_compo)
    phx_ap.display_name = _hb_aperture.display_name
    phx_ap.exposure_interior = hb_room_prop_ph.id_num
    phx_ap.exposure_exterior = _host_compo.exposure_exterior
    phx_ap.window_type = _window_type_dict[hb_ap_const.identifier]
    if _shade_type_dict is not None and hasattr(hb_ap_prop_energy.construction, "window_construction"):
        # -- its a WindowConstructionShade. Other Apertures can share the window type, so set the shade here.
        phx_ap.shade_type_id_num = _shade_type_dict[hb_ap_prop_energy.construction.shade_material.identifier].id_num
    phx_ap.variant_type_name = hb_ap_prop_ph.variant_type
    phx_ap._install_depth = hb_ap_prop_ph.install_depth
    monthly_fac = getattr(hb_ap_prop_ph, "default_monthly_shading_correction_factor", 1.0)
    phx_ap.default_monthly_shading_correction_factor = monthly_fac

    # -- Create new Aperture Element (Sash)
    new_phx_ap_element = components.PhxApertureElement(_host=phx_ap)
    new_phx_ap_element.display_name = _hb_aperture.display_name
    new_phx_ap_element.polygon = create_geometry.create_PhxPolygonRectangular_from_hb_Face(_hb_aperture, _tolerance)

    # -- Set the shading object dimensions, if there are any
    if hb_ap_prop_ph.shading_dimensions:
        shading_dims = hb_ap_prop_ph.shading_dimensions
        new_phx_ap_element.shading_dimensions.h_hori = shading_dims.h_hori
        new_phx_ap_element.shading_dimensions.d_hori = shading_dims.d_hori
        new_phx_ap_element.shading_dimensions.o_reveal = shading_dims.o_reveal
        new_phx_ap_element.shading_dimensions.d_reveal = shading_dims.d_reveal
        new_phx_ap_element.shading_dimensions.o_over = shading_dims.o_over
        new_phx_ap_element.shading_dimensions.d_over = shading_dims.d_over
    # -- honeybee-ph gives an Aperture with no authored factors 0.75 for both seasons. PHPP would take
    # -- that as an additional reduction that the user typed in, so read the pair as 'not set'.
    factors = (hb_ap_prop_ph.winter_shading_factor, hb_ap_prop_ph.summer_shading_factor)
    if factors != (HBPH_DEFAULT_SHADING_FACTOR, HBPH_DEFAULT_SHADING_FACTOR):
        new_phx_ap_element.winter_shading_factor, new_phx_ap_element.summer_shading_factor = factors

    # -- Set the element's resolved per-edge psi-install values (aperture-level
    # -- Install Types over construction frame defaults, resolved upstream).
    try:
        psi_values = aperture_psi_install.resolve_psi_install_values(_hb_aperture)
    except ValueError:
        # -- No PH frame and not fully assigned: fall back to the window-type's values.
        psi_values = None
    if psi_values is not None:
        new_phx_ap_element.install_psi = components.PhxApertureElementPsiInstall(
            top=psi_values["top"],
            right=psi_values["right"],
            bottom=psi_values["bottom"],
            left=psi_values["left"],
        )

    phx_ap.add_elements((new_phx_ap_element,))

    return phx_ap


def get_opaque_shading_factor(_hb_face: face.Face) -> float:
    """Return the opaque shading factor of a Honeybee Face. One without a factor has no reduction, which is 1.0."""
    factor = getattr(_hb_face.properties.ph, "opaque_shading_factor", None)
    return 1.0 if factor is None else factor + 0.0  # -- Turns -0.0 into 0.0


def create_components_from_hb_face(
    _hb_face: face.Face,
    _hb_room: room.Room,
    _assembly_dict: dict[str, constructions.PhxConstructionOpaque],
    _window_type_dict: dict[str, constructions.PhxConstructionWindow],
    _tolerance: float = 0.001,
    _room_certification_map: Mapping[str, bool | None] | None = None,
    _shade_type_dict: Mapping[str, shades.PhxWindowShade] | None = None,
) -> components.PhxComponentOpaque:
    """Returns a new Opaque Component (and any child components) based on a Honeybee Face,

    Arguments:
    ----------
        * _hb_face (face.Face): The Honeybee-Face to use as the source.
        * _hb_room (room.Room)L The Honeybee-Room to use as the source.
        * _assembly_dict (Dict[str, constructions.PhxConstructionOpaque]): The Assembly Type dict.
        * _window_type_dict (Dict[str, constructions.PhxConstructionWindow]): The Window Type dict.
        * _shade_type_dict (Mapping[str, shades.PhxWindowShade] | None): The Shade Type dict. Without it,
            an Aperture gets the shade of its Window Type.

    Returns:
    --------
        * (components.PhxComponentOpaque): The new Opaque Component.
    """

    # Type Aliases
    hb_face_prop_energy: FaceEnergyProperties = _hb_face.properties.energy
    hb_face_const = hb_face_prop_energy.construction
    if not hasattr(hb_face_const, "properties"):
        msg = f"Error: Face Construction: '{hb_face_const.display_name}' of type: '{type(hb_face_const)}' is missing a .properties attribute?"
        raise ModelRefusedError(msg)
    hb_room_prop_ph: RoomPhProperties = _hb_room.properties.ph

    # -- Build the new PHX Opaque Component
    opaque_compo = components.PhxComponentOpaque()
    opaque_compo.display_name = _hb_face.display_name

    opaque_compo.assembly = _assembly_dict[hb_face_prop_energy.construction.identifier]
    opaque_compo.assembly_type_id_num = opaque_compo.assembly.id_num

    opaque_compo.face_type = _hb_face_type_to_phx_enum(_hb_face)
    opaque_compo.face_opacity = _hb_face_opacity_to_phx_enum(_hb_face)
    opaque_compo.exposure_exterior = _hb_ext_exposure_to_phx_enum(
        _hb_face, _hb_room=_hb_room, _room_certification_map=_room_certification_map
    )
    opaque_compo.exposure_interior = hb_room_prop_ph.id_num
    opaque_compo.color_interior = _hb_int_color_to_phx_enum(_hb_face)
    opaque_compo.color_exterior = _hb_ext_color_to_phx_enum(_hb_face)
    opaque_compo.opaque_shading_factor = get_opaque_shading_factor(_hb_face)

    # -- Create Polygon
    phx_polygon = create_geometry.create_PhxPolygon_from_hb_Face(_hb_face)
    opaque_compo.add_polygons(phx_polygon)

    # -- Create Child Apertures, register the Aperture with the Parent Compo
    for hb_aperture in _hb_face.apertures:
        phx_compo_aperture = create_component_from_hb_aperture(
            opaque_compo, hb_aperture, _hb_room, _window_type_dict, _tolerance, _shade_type_dict
        )
        phx_polygon.add_child_poly_id(phx_compo_aperture.polygon_ids)
        opaque_compo.add_aperture(phx_compo_aperture)

    return opaque_compo


def create_component_from_hb_door(
    _host_compo: components.PhxComponentOpaque,
    _hb_door: door.Door,
    _assembly_dict: dict[str, constructions.PhxConstructionOpaque],
) -> components.PhxComponentOpaque:
    """Create a new Opaque Component from an opaque Honeybee Door, and take its area out of its host.

    Arguments:
    ----------
        * _host_compo (components.PhxComponentOpaque): The Component of the Door's parent Face. The
            Door takes its face type, exposures and colors, but not its opaque shading factor.
        * _hb_door (door.Door): The Honeybee-Door to use as the source.
        * _assembly_dict (Dict[str, constructions.PhxConstructionOpaque]): The Assembly Type dict.

    Returns:
    --------
        * (components.PhxComponentOpaque): The new Opaque Component.
    """
    phx_door = components.PhxComponentOpaque()
    phx_door.display_name = _hb_door.display_name
    phx_door.is_exterior_door = _hb_door.properties.ph.is_exterior_door
    phx_door.set_assembly_type(_assembly_dict[_hb_door.properties.energy.construction.identifier])
    phx_door.face_type = _host_compo.face_type
    phx_door.face_opacity = _host_compo.face_opacity
    phx_door.exposure_exterior = _host_compo.exposure_exterior
    phx_door.exposure_interior = _host_compo.exposure_interior
    phx_door.color_interior = _host_compo.color_interior
    phx_door.color_exterior = _host_compo.color_exterior

    phx_polygon = create_geometry.create_PhxPolygon_from_hb_Face(_hb_door)
    phx_door.add_polygons(phx_polygon)
    _host_compo.polygons[0].add_opaque_child(phx_polygon)
    return phx_door


def create_components_from_hb_room(
    _hb_room: room.Room,
    _assembly_dict: dict[str, constructions.PhxConstructionOpaque],
    _window_type_dict: dict[str, constructions.PhxConstructionWindow],
    _tolerance: float = 0.001,
    _room_certification_map: Mapping[str, bool | None] | None = None,
    _shade_type_dict: Mapping[str, shades.PhxWindowShade] | None = None,
) -> list[components.PhxComponentOpaque]:
    """Create new Opaque and Transparent PHX-Components based on Honeybee-Room Faces.

    Arguments:
    ----------
        * _hb_room (room.Room): The honeybee-Room to use as the source.
        * _assembly_dict (Dict[str, constructions.PhxConstructionOpaque]): The Assembly Type dict.
        * _window_type_dict (Dict[str, constructions.PhxConstructionWindow]): The Window Type dict.
        * _shade_type_dict (Mapping[str, shades.PhxWindowShade] | None): The Shade Type dict. Without it,
            an Aperture gets the shade of its Window Type.

    Returns:
    --------
        * (List[components.PhxComponentOpaque]): A list of the new opaque PhxComponents.
    """
    room_components: list[components.PhxComponentOpaque] = []
    for hb_face in _hb_room:
        host = create_components_from_hb_face(
            hb_face,
            _hb_room,
            _assembly_dict,
            _window_type_dict,
            _tolerance,
            _room_certification_map=_room_certification_map,
            _shade_type_dict=_shade_type_dict,
        )
        room_components.append(host)
        for hb_door in get_opaque_doors(hb_face):
            room_components.append(create_component_from_hb_door(host, hb_door, _assembly_dict))
    return room_components


def set_zone_occupancy(_hb_room: room.Room, zone: building.PhxZone) -> building.PhxZone:
    """Set the Zone's residential occupancy values from the HB Room's people properties."""
    # -- Type Aliases
    try:
        hb_people = get_room_people(_hb_room)
        hbph_people_prop: PeoplePhProperties = hb_people.properties.ph

        zone.res_occupant_quantity = hbph_people_prop.number_people
        zone.res_number_bedrooms = hbph_people_prop.number_bedrooms
        zone.res_number_dwellings = hbph_people_prop.number_dwelling_units
    except MissingEnergyPropertiesError:
        # No people defined, skip setting occupancy values
        pass

    return zone


def get_specific_heat_capacity(_room_prop_ph: RoomPhProperties) -> tuple[SpecificHeatCapacityType, float | None]:
    """Return the specific heat capacity type and value (Wh/m2K). The value is None if a user-defined one is missing."""
    spec_heat_type = SpecificHeatCapacityType(_room_prop_ph.specific_heat_capacity.number)
    try:
        return spec_heat_type, SpecificHeatCapacityValueWhM2K[spec_heat_type.name].value
    except KeyError:
        return spec_heat_type, getattr(_room_prop_ph, "specific_heat_capacity_wh_m2k", None)


def create_specific_heat_capacity(_room_prop_ph: RoomPhProperties) -> tuple[SpecificHeatCapacityType, float]:
    """Return the specific heat capacity type and value (Wh/m2K) of a Zone from its merged Room's PH properties."""
    spec_heat_type, value = get_specific_heat_capacity(_room_prop_ph)
    if value is None:
        value = building.PhxZone.specific_heat_capacity_wh_m2k
        logger.warning(
            "Zone '%s': the specific heat capacity is user-defined, but it has no value. %s Wh/m2K is used.",
            getattr(getattr(_room_prop_ph, "host", None), "display_name", None),
            value,
        )
    return spec_heat_type, value


def check_attached_zone_identifiers(_hb_rooms: Iterable[room.Room]) -> None:
    """Refuse two different attached Zones (PhAdditionalZone boundary conditions) under one identifier.

    PHX builds one Zone per identifier, so all but the first definition would be silently lost.
    `zone_id_num` may differ: PHX sets its own, and older HBJSON files can hold any number there.

    Arguments:
    ----------
        * _hb_rooms (Iterable[room.Room]): The HB Rooms to check, before they are merged.
    """
    first_use: dict[str, tuple[dict[str, Any], str]] = {}
    for hb_room in _hb_rooms:
        for hb_face in hb_room.faces:
            zone_bc = hb_face.boundary_condition
            if not isinstance(zone_bc, PhAdditionalZone):
                continue
            fields = {k: v for k, v in zone_bc.to_dict().items() if k != "zone_id_num"}
            source = f"Face '{hb_face.display_name}' ({hb_face.identifier}) of HB Room '{hb_room.display_name}'"
            first_fields, first_source = first_use.setdefault(zone_bc.identifier, (fields, source))
            if first_fields != fields:
                differences = ", ".join(sorted(k for k in fields if first_fields[k] != fields[k]))
                raise ModelRefusedError(
                    f"Two different attached Zones share the identifier '{zone_bc.identifier}': "
                    f"'{first_fields['zone_name']}' on {first_source} and '{zone_bc.zone_name}' on {source} "
                    f"(they differ in: {differences}). PHX builds one Zone per identifier: give each attached "
                    "Zone its own identifier, or use the same values on every Face of one Zone."
                )


def _warn_attached_zone_without_factors(_zone_bc: PhAdditionalZone, _zone: building.PhxZone) -> None:
    """Warn if an attached Zone has a temperature, but only the factor of outdoor air."""
    if _zone_bc.adjacent_zone_temperature_c is None or any(f != 1.0 for f in _zone.attached_zone_factors):
        return
    logger.warning(
        "Attached Zone '%s' has a temperature (%s C), but its temperature reduction factors are all 1.0, so it counts as "
        "outdoor air. PHX does not calculate the factors from the temperature. Please enter them if they are not 1.0.",
        _zone.display_name,
        _zone_bc.adjacent_zone_temperature_c,
    )


def create_attached_zones_from_hb_room(_hb_room: room.Room) -> list[building.PhxZone]:
    """Create PHX zones for any PhAdditionalZone boundary conditions on the HB Room's faces.

    Arguments:
    ----------
        * _hb_room (room.Room): The Honeybee Room to scan for attached-zone BCs.

    Returns:
    --------
        * (list[building.PhxZone]): New PHX zones, one per unique attached-zone BC.
    """
    # -- Find any attached zone BCs
    all_hb_faces: list[face.Face] = list(_hb_room.faces)
    faces_by_additional_zone_bc = {}  # {Identifier_1234: {"bc": PhAdditionalZone, "faces": [face.Face, ...]}, ...}
    for f in all_hb_faces:
        if isinstance(f.boundary_condition, PhAdditionalZone):
            if f.boundary_condition.identifier not in faces_by_additional_zone_bc:
                faces_by_additional_zone_bc[f.boundary_condition.identifier] = {"bc": f.boundary_condition, "faces": []}
            faces_by_additional_zone_bc[f.boundary_condition.identifier]["faces"].append(f)

    # -- Make sure the PHX-Zones are created in alphabetical order by name
    zone_identifiers_sorted_by_name = sorted(
        faces_by_additional_zone_bc.keys(),
        key=lambda ident: faces_by_additional_zone_bc[ident]["bc"].zone_name,
    )

    # -- Create new PHX-Zones for each attached-zone BC in the HB-Room's Faces
    attached_zones = []
    for k in zone_identifiers_sorted_by_name:
        attached_zone_bc = faces_by_additional_zone_bc[k]["bc"]

        # -- Build the new Zone
        new_zone = building.PhxZone()
        new_zone.display_name = attached_zone_bc.zone_name
        new_zone.zone_type = ZoneType.ATTACHED
        new_zone.attached_zone_type = AttachedZoneType.UNHEATED_SPACE
        new_zone.attached_zone_reduction_factor = attached_zone_bc.heating_demand_factor
        new_zone.attached_zone_heating_load_factor = attached_zone_bc.heating_load_factor
        new_zone.attached_zone_cooling_demand_factor = attached_zone_bc.cooling_demand_factor
        new_zone.attached_zone_cooling_load_factor = attached_zone_bc.cooling_load_factor
        new_zone.attached_zone_passive_cooling_factor = attached_zone_bc.passive_cooling_factor
        _warn_attached_zone_without_factors(attached_zone_bc, new_zone)
        attached_zones.append(new_zone)

        # -- Set the face BC's Id-Num. to match the new Zone-Id. On a copy: a duplicated Honeybee Face
        # -- keeps the boundary condition object of its source, so the source Model would change too.
        hb_faces: list[face.Face] = faces_by_additional_zone_bc[k]["faces"]
        for f in hb_faces:
            zone_bc = copy(f.boundary_condition)
            zone_bc.zone_id_num = new_zone.id_num
            f.boundary_condition = zone_bc

    return attached_zones


def calc_non_res_average_occupants(_hb_rooms: Iterable[room.Room]) -> float:
    """Return the 24-hour annual average occupant count derived from source Rooms' People loads.

    Each Room contributes ``people_per_area * floor_area * annual_utilization_factor`` where
    the utilization factor is the occupancy schedule's 8760-hour annual mean.
    """
    room_averages: list[float] = []
    for hb_room in _hb_rooms:
        try:
            hb_people = get_room_people(hb_room)
        except MissingEnergyPropertiesError:
            continue

        if hb_people.people_per_area <= 0.0 or hb_room.floor_area <= 0.0:
            continue

        peak_occupants = hb_people.people_per_area * hb_room.floor_area
        sched = hb_people.occupancy_schedule
        sched_ph = getattr(sched.properties, "ph", None)
        if sched_ph and getattr(sched_ph, "daily_operating_periods", None):
            annual_util_factor = (sched_ph.operating_days_year / 365.0) * sched_ph.annual_average_operating_fraction
        else:
            annual_util_factor = annual_full_load_hours(sched) / 8760.0

        room_averages.append(peak_occupants * annual_util_factor)

    return math.fsum(room_averages)


def create_zone_from_hb_room(
    _hb_room: room.Room,
    _vent_sched_collection: UtilizationPatternCollection_Ventilation,
    _occ_sched_collection: UtilizationPatternCollection_Occupancy,
    _lighting_sched_collection: UtilizationPatternCollection_Lighting,
    _merge_spaces_by_erv: bool = False,
    _dwelling_occupancy: DwellingOccupancyIndex | None = None,
    _source_hb_rooms: Sequence[room.Room] = (),
    _vent_unit_id_nums: Mapping[str, int] | None = None,
    _vent_pattern_ids: Mapping[str, str | uuid.UUID] | None = None,
) -> building.PhxZone:
    """Create a new PHX-Zone based on a honeybee-Room.

    Arguments:
    ----------
        * _hb_room (room.Room): The honeybee-Room to use as the source.
        * _vent_sched_collection (UtilizationPatternCollection_Ventilation): The Ventilation Schedule Collection.
        * _occ_sched_collection (UtilizationPatternCollection_Occupancy): The Occupancy Schedule Collection.
        * _dwelling_occupancy (DwellingOccupancyIndex | None): Explicit PH occupancy totals for
            the pre-merge Honeybee Rooms, grouped by dwelling. If omitted, the index is derived
            from the Rooms hosting this zone's Spaces for backwards compatibility.
        * _vent_pattern_ids (Mapping[str, str | uuid.UUID] | None): The key of each HB Room's ventilation pattern in the
            collection, by the Room's identifier. A host that is not in it gets the pattern of its schedule.

    Returns:
    --------
        * (building.PhxZone): The new PHX-Zone object.
    """
    new_zone = building.PhxZone()

    new_zone.display_name = _hb_room.display_name

    room_prop_ph: RoomPhProperties | None = getattr(_hb_room.properties, "ph", None)
    if room_prop_ph is None:
        return new_zone

    # -- Sort the HB-Room's Spaces by their full_name
    sorted_spaces = sorted(room_prop_ph.spaces, key=lambda sp: sp.full_name)
    if _dwelling_occupancy is None:
        hosts = {sp.host.identifier: sp.host for sp in sorted_spaces if sp.host}
        _dwelling_occupancy = DwellingOccupancyIndex.from_hb_rooms(hosts.values())

    # -- Create a new WUFI-Space (Room) for each HBPH-Space
    _create_space = partial(
        create_room_from_space,
        _vent_sched_collection=_vent_sched_collection,
        _occ_sched_collection=_occ_sched_collection,
        _lighting_sched_collection=_lighting_sched_collection,
        _dwelling_occupancy=_dwelling_occupancy,
        _vent_unit_id_nums=_vent_unit_id_nums,
        _vent_pattern_ids=_vent_pattern_ids,
    )
    new_zone.spaces = [_create_space(sp) for sp in sorted_spaces]

    # -- Set Zone properties
    new_zone.volume_gross = _hb_room.volume
    new_zone.weighted_net_floor_area = sum(rm.quantity * rm.weighted_floor_area for rm in new_zone.spaces)
    new_zone.volume_net = sum(rm.quantity * rm.net_volume for rm in new_zone.spaces)
    new_zone.merge_spaces_by_erv = _merge_spaces_by_erv

    # -- Set the Zone's Specific Heat Capacity
    spec_heat_type, spec_heat_wh_m2k = create_specific_heat_capacity(room_prop_ph)
    new_zone.specific_heat_capacity = spec_heat_type
    new_zone.specific_heat_capacity_wh_m2k = spec_heat_wh_m2k

    # -- Set the Zone's Occupancy based on the merged HB room
    new_zone = set_zone_occupancy(_hb_room, new_zone)

    # -- Set the Zone's thermal bridges
    for phx_thermal_bridge in create_thermal_bridges_from_hb_room(_hb_room):
        new_zone.add_thermal_bridges(phx_thermal_bridge)

    # -- Phius non-residential: equipment and annual-average occupants come from the Honeybee-Energy
    # -- loads and schedules per source Room.
    if is_phius_non_residential(_hb_room):
        hosts = {sp.host.identifier: sp.host for sp in sorted_spaces if sp.host}
        sources = {rm.identifier: rm for rm in _source_hb_rooms} or hosts or {"": _hb_room}
        # -- The Rooms hosting Spaces come first, in Space order, then the Rooms with no Spaces. A host
        # -- outside the source Rooms is the old host of a moved Space, so its loads are not this zone's.
        load_rooms = [sources[key] for key in hosts if key in sources]
        load_rooms += [rm for key, rm in sources.items() if key not in hosts]
        new_zone.process_loads = build_process_loads_from_hb_rooms(load_rooms)
        if new_zone.res_occupant_quantity == 0:
            new_zone.non_res_occupant_quantity = calc_non_res_average_occupants(load_rooms)

    # --  Set the ICFA / TFA Override Values
    new_zone.icfa_override = room_prop_ph.ph_bldg_segment.phius_certification.icfa_override
    new_zone.tfa_override = room_prop_ph.ph_bldg_segment.phi_certification.attributes.tfa_override

    return new_zone


def create_thermal_bridges_from_hb_room(
    _hb_room: room.Room,
) -> list[components.PhxComponentThermalBridge]:
    """Create a list of new PHX-ThermalBridges based on those found on a honeybee-Room.

    Arguments:
    ----------
        * _hb_room (room.Room): The honeybee-Room to use as the source.

    Returns:
    --------
        * (List[components.PhxComponentThermalBridge]): A list of the new Thermal Bridge objects.
    """

    # -- Type Aliases
    hb_room_prop_ph: RoomPhProperties = _hb_room.properties.ph

    # -- Create all the new Thermal Bridges
    phx_thermal_bridges = []
    for thermal_bridge in sorted(
        hb_room_prop_ph.thermal_bridges.values(),
        key=lambda tb: tb.display_name,
    ):
        phx_tb = components.PhxComponentThermalBridge()
        phx_tb.display_name = thermal_bridge.display_name
        phx_tb.quantity = thermal_bridge.quantity
        phx_tb.group_type = ThermalBridgeType(thermal_bridge.group_type.number)
        phx_tb.identifier = str(thermal_bridge.identifier)
        phx_tb.psi_value = thermal_bridge.psi_value
        phx_tb.fRsi_value = thermal_bridge.fRsi_value
        phx_tb.length = thermal_bridge.length
        phx_tb.is_interior_pipe = thermal_bridge.is_interior_pipe
        phx_thermal_bridges.append(phx_tb)

    return phx_thermal_bridges
