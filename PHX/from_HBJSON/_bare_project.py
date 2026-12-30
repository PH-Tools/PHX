# -*- Python Version: 3.10 -*-

"""Build a Bare PHX Model from a Honeybee Model using Honeybee and honeybee-energy data only.

``PHX.conversion.from_honeybee`` uses this module when honeybee-ph is not importable. It
must never import a honeybee-ph package (``honeybee_ph``, ``honeybee_energy_ph``,
``honeybee_phhvac``, ``honeybee_ph_utils``, ``honeybee_ph_standards``) and never reads
the Passive House properties of any Honeybee object, even when they exist.

The Bare PHX Model holds: default project data; opaque Assemblies from the honeybee-energy
constructions; Window Types from the window constructions; one Variant; one Zone per
Honeybee Room with its volume and floor area; opaque and aperture Components with their
geometry and exposure; and the orphaned shades and shade meshes as shading Components. Everything else
(Spaces, HVAC, loads and schedules, climate, certification, foundations, thermal bridges)
stays at the PHX model defaults.
"""

import operator
from collections import defaultdict
from functools import reduce

from honeybee.aperture import Aperture
from honeybee.boundarycondition import Surface
from honeybee.door import Door
from honeybee.face import Face
from honeybee.model import Model
from honeybee.room import Room
from honeybee.shade import Shade
from honeybee_energy.construction.window import WindowConstruction
from honeybee_energy.material.opaque import EnergyMaterial, EnergyMaterialNoMass

from PHX.from_HBJSON import create_geometry
from PHX.from_HBJSON._type_utils import get_aperture_energy_properties, get_face_energy_properties, get_opaque_doors
from PHX.model import building, components, constructions, project
from PHX.model.enums.building import ComponentExposureExterior, ComponentFaceOpacity, ComponentFaceType
from PHX.model.identity import build_project_with_identities, identity_owner_scope
from PHX.model.refusal import UnsupportedMaterialError

# -- The same placeholder Layer the full converter gives an AirBoundary construction.
AIR_BOUNDARY_MATERIAL = EnergyMaterial(
    identifier="Air", thickness=0.1, conductivity=1.0, density=100, specific_heat=100
)

# -- The thickness the full converter gives a no-mass Material.
NO_MASS_THICKNESS_M = 0.1

FACE_TYPES: dict[str, ComponentFaceType] = {
    "Wall": ComponentFaceType.WALL,
    "Floor": ComponentFaceType.FLOOR,
    "RoofCeiling": ComponentFaceType.ROOF_CEILING,
    "AirBoundary": ComponentFaceType.AIR_BOUNDARY,
}

FACE_OPACITIES: dict[str, ComponentFaceOpacity] = {
    "Wall": ComponentFaceOpacity.OPAQUE,
    "Floor": ComponentFaceOpacity.OPAQUE,
    "RoofCeiling": ComponentFaceOpacity.OPAQUE,
    "AirBoundary": ComponentFaceOpacity.AIRBOUNDARY,
}

EXTERIOR_EXPOSURES: dict[str, ComponentExposureExterior] = {
    "Outdoors": ComponentExposureExterior.EXTERIOR,
    "Ground": ComponentExposureExterior.GROUND,
    "Surface": ComponentExposureExterior.SURFACE,
    "Adiabatic": ComponentExposureExterior.SURFACE,
}


def _is_envelope_face(_hb_face: Face, _model_room_ids: set[str]) -> bool:
    """Return False for a Face whose 'Surface' boundary condition points at another Room of the Model.

    Mirrors the full converter, which drops a Face between two Rooms it merges and keeps a
    'Surface' Face that faces a Room outside the group.
    """
    face_bc = _hb_face.boundary_condition
    if isinstance(face_bc, Surface):
        return face_bc.boundary_condition_objects[-1] not in _model_room_ids
    return True


def _build_layer(_hb_material: EnergyMaterial | EnergyMaterialNoMass) -> constructions.PhxLayer:
    """Return a new PhxLayer from a honeybee-energy Material.

    Arguments:
    ----------
        * _hb_material (EnergyMaterial | EnergyMaterialNoMass): The honeybee-energy Material.

    Returns:
    --------
        * (constructions.PhxLayer): The new Layer, holding one PhxMaterial.

    Raises:
    -------
        * TypeError: If the Material is neither an EnergyMaterial nor an EnergyMaterialNoMass.
    """
    new_material = constructions.PhxMaterial()
    new_material.display_name = _hb_material.display_name

    new_layer = constructions.PhxLayer()
    if isinstance(_hb_material, EnergyMaterial):
        new_layer.thickness_m = _hb_material.thickness
        new_material.conductivity = _hb_material.conductivity
        new_material.density = _hb_material.density
        new_material.heat_capacity = _hb_material.specific_heat
    elif isinstance(_hb_material, EnergyMaterialNoMass):
        new_layer.thickness_m = NO_MASS_THICKNESS_M
        new_material.conductivity = NO_MASS_THICKNESS_M / _hb_material.r_value
        new_material.density = _hb_material.mass_area_density
        new_material.heat_capacity = _hb_material.area_heat_capacity
    else:
        raise UnsupportedMaterialError(_hb_material)

    new_layer.set_material(new_material)
    return new_layer


def _add_assembly(_project: project.PhxProject, _hb_face: Face | Door) -> constructions.PhxConstructionOpaque:
    """Return the Project's Assembly for a Face's or Door's construction, building it on first use.

    As in the full converter, the outermost Material sets the exterior solar absorptance and
    thermal emissivity, where it has them.
    """
    hb_const = get_face_energy_properties(_hb_face).construction
    if hb_const.identifier not in _project.assembly_types:
        new_assembly = constructions.PhxConstructionOpaque()
        new_assembly.display_name = hb_const.display_name
        hb_materials = getattr(hb_const, "materials", [AIR_BOUNDARY_MATERIAL])
        new_assembly.layers = [_build_layer(m) for m in hb_materials]
        new_assembly.exterior_solar_absorptance = getattr(
            hb_materials[0], "solar_absorptance", new_assembly.exterior_solar_absorptance
        )
        new_assembly.exterior_thermal_emissivity = getattr(
            hb_materials[0], "thermal_absorptance", new_assembly.exterior_thermal_emissivity
        )
        _project.add_assembly_type(new_assembly, hb_const.identifier)
    return _project.assembly_types[hb_const.identifier]


def _get_window_construction(_hb_aperture: Aperture) -> WindowConstruction:
    """Return an Aperture's WindowConstruction, unwrapping a WindowConstructionShade."""
    hb_const = get_aperture_energy_properties(_hb_aperture).construction
    return getattr(hb_const, "window_construction", hb_const)


def _add_window_type(_project: project.PhxProject, _hb_aperture: Aperture) -> constructions.PhxConstructionWindow:
    """Return the Project's Window Type for an Aperture's construction, building it on first use.

    The glass and the whole window take the construction's U-factor and SHGC. The frames
    take the full converter's no-PH defaults (frame U-value equal to the U-factor, 0.1 m
    wide, no psi-values), so the written window U-value is the construction's U-factor.
    """
    hb_const = _get_window_construction(_hb_aperture)
    if hb_const.identifier not in _project.window_types:
        window_type = constructions.PhxConstructionWindow()
        window_type.display_name = hb_const.display_name
        window_type.identifier = hb_const.identifier
        window_type.u_value_glass = hb_const.u_factor
        window_type.glass_g_value = hb_const.shgc
        window_type.u_value_window = hb_const.u_factor
        window_type.u_value_frame = hb_const.u_factor
        window_type.set_all_frames_u_value(hb_const.u_factor)
        window_type.set_all_frames_width(0.1)
        window_type.set_all_frames_psi_glazing(0.0)
        window_type.set_all_frames_psi_install(0.0)
        _project.add_new_window_type(window_type, hb_const.identifier)
    return _project.window_types[hb_const.identifier]


def _create_aperture_component(
    _project: project.PhxProject,
    _host: components.PhxComponentOpaque,
    _hb_aperture: Aperture,
    _tolerance: float,
) -> components.PhxComponentAperture:
    """Return a new aperture Component, with one Aperture Element, hosted by an opaque Component."""
    phx_aperture = components.PhxComponentAperture(_host=_host)
    phx_aperture.display_name = _hb_aperture.display_name
    phx_aperture.exposure_interior = _host.exposure_interior
    phx_aperture.exposure_exterior = EXTERIOR_EXPOSURES[str(_hb_aperture.boundary_condition)]
    phx_aperture.window_type = _add_window_type(_project, _hb_aperture)

    element = components.PhxApertureElement(_host=phx_aperture)
    element.display_name = _hb_aperture.display_name
    element.polygon = create_geometry.create_PhxPolygonRectangular_from_hb_Face(_hb_aperture, _tolerance)
    phx_aperture.add_elements((element,))
    return phx_aperture


def _create_opaque_component(
    _project: project.PhxProject,
    _hb_face: Face,
    _zone: building.PhxZone,
    _tolerance: float,
) -> components.PhxComponentOpaque:
    """Return a new opaque Component, with its aperture Components, from one envelope Face."""
    opaque = components.PhxComponentOpaque()
    opaque.display_name = _hb_face.display_name
    opaque.assembly = _add_assembly(_project, _hb_face)
    opaque.assembly_type_id_num = opaque.assembly.id_num
    opaque.face_type = FACE_TYPES[str(_hb_face.type)]
    opaque.face_opacity = FACE_OPACITIES[str(_hb_face.type)]
    opaque.exposure_exterior = EXTERIOR_EXPOSURES[str(_hb_face.boundary_condition)]
    opaque.exposure_interior = _zone.id_num

    polygon = create_geometry.create_PhxPolygon_from_hb_Face(_hb_face)
    opaque.add_polygons(polygon)

    for hb_aperture in _hb_face.apertures:
        phx_aperture = _create_aperture_component(_project, opaque, hb_aperture, _tolerance)
        polygon.add_child_poly_id(phx_aperture.polygon_ids)
        opaque.add_aperture(phx_aperture)
    return opaque


def _create_door_component(
    _project: project.PhxProject, _host: components.PhxComponentOpaque, _hb_door: Door
) -> components.PhxComponentOpaque:
    """Return a new opaque Component from an opaque Door, and take its area out of its host.

    The exterior door flag is honeybee-ph data, which the Bare PHX Model ignores.
    """
    phx_door = components.PhxComponentOpaque()
    phx_door.display_name = _hb_door.display_name
    phx_door.set_assembly_type(_add_assembly(_project, _hb_door))
    phx_door.face_type = _host.face_type
    phx_door.face_opacity = _host.face_opacity
    phx_door.exposure_exterior = _host.exposure_exterior
    phx_door.exposure_interior = _host.exposure_interior

    polygon = create_geometry.create_PhxPolygon_from_hb_Face(_hb_door)
    phx_door.add_polygons(polygon)
    _host.polygons[0].add_opaque_child(polygon)
    return phx_door


def _create_zone(_hb_room: Room) -> building.PhxZone:
    """Return a new Zone with the Room's name, gross volume and floor area."""
    zone = building.PhxZone()
    zone.display_name = _hb_room.display_name
    zone.volume_gross = _hb_room.volume
    zone.weighted_net_floor_area = _hb_room.floor_area
    return zone


def _create_shade_components(_hb_shades: list[Shade]) -> list[components.PhxComponentOpaque]:
    """Return one shading Component per group of context Shades that share a display name."""
    shades_by_name: defaultdict[str, list[Shade]] = defaultdict(list)
    for hb_shade in _hb_shades:
        shades_by_name[hb_shade.display_name].append(hb_shade)

    shade_components: list[components.PhxComponentOpaque] = []
    for name, hb_shade_group in shades_by_name.items():
        group_components: list[components.PhxComponentOpaque] = []
        for hb_shade in hb_shade_group:
            shade_component = components.PhxComponentOpaque()
            shade_component.display_name = hb_shade.display_name
            shade_component.exposure_exterior = ComponentExposureExterior.EXTERIOR
            shade_component.exposure_interior = -1
            shade_component.add_polygons(create_geometry.create_PhxPolygon_from_hb_Face(hb_shade))
            group_components.append(shade_component)
        merged: components.PhxComponentOpaque = reduce(operator.add, group_components)
        merged.display_name = name
        shade_components.append(merged)
    return shade_components


def _build_bare_project(_hb_model: Model, _group_components: bool) -> project.PhxProject:
    """Build the Bare PHX Model inside the active identity scope."""
    phx_project = project.PhxProject()
    model_room_ids = {room.identifier for room in _hb_model.rooms}

    with identity_owner_scope(1):
        variant = project.PhxVariant()
        variant.name = _hb_model.display_name

        for hb_room in _hb_model.rooms:
            zone = _create_zone(hb_room)
            variant.building.add_zone(zone)
            for hb_face in hb_room.faces:
                if not _is_envelope_face(hb_face, model_room_ids):
                    continue
                host = _create_opaque_component(phx_project, hb_face, zone, _hb_model.tolerance)
                doors = [_create_door_component(phx_project, host, d) for d in get_opaque_doors(hb_face)]
                variant.building.add_components([host, *doors])

        if _group_components:
            variant.building.merge_opaque_components_by_assembly()
            variant.building.merge_aperture_components_by_assembly()

        # -- Shades go in after grouping, which rebuilds the Component list from the non-shades.
        variant.building.add_components(_create_shade_components(create_geometry.hb_context_shades(_hb_model)))

    phx_project.add_new_variant(variant)
    return phx_project


def convert_hb_model_to_bare_PhxProject(_hb_model: Model, _group_components: bool = True) -> project.PhxProject:
    """Return a Bare PHX Model built from a Honeybee Model's Honeybee and honeybee-energy data.

    Faces between two Rooms of the Model are not envelope and get no Component. Each Room
    becomes one Zone; every Component's interior exposure is its Room's Zone.

    Arguments:
    ----------
        * _hb_model (Model): The Honeybee Model. Its honeybee-ph properties, if any, are ignored.

        * _group_components (bool): Merge the opaque and aperture Components that share a
            Unique Key. Default: True.

    Returns:
    --------
        * (project.PhxProject): The Bare PHX Model, with one Variant.

    Raises:
    -------
        * MissingEnergyPropertiesError: If a Face or Aperture has no honeybee-energy properties.
        * InvalidRectangularFaceError: If an Aperture is not a rectangle.
        * TypeError: If a construction holds a Material type PHX does not support.
    """
    return build_project_with_identities(lambda: _build_bare_project(_hb_model, _group_components))
