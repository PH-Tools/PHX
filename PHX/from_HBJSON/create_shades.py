# -*- Python Version: 3.10 -*-

"""Functions to create new Shade PhxComponents from HB-Model Orphaned-Shade Objects."""

import logging
import operator
from collections import defaultdict
from collections.abc import Sequence
from functools import reduce

try:
    from honeybee import model
    from honeybee.boundarycondition import Outdoors
    from honeybee.face import Face
    from honeybee.room import Room
    from honeybee.shade import Shade
except ImportError as e:
    raise ImportError(f"\nFailed to import Honeybee:\n\t{e}")

try:
    from PHX.from_HBJSON import create_geometry
    from PHX.from_HBJSON.cleanup_merge_faces import merge_hb_shades
    from PHX.model import project
    from PHX.model.components import PhxComponentOpaque
    from PHX.model.enums.building import ComponentColor, ComponentExposureExterior, ComponentFaceOpacity
except ImportError as e:
    raise ImportError(f"\nFailed to import PHX:\n\t{e}")

try:
    from honeybee_ph_utils import face_tools
except ImportError as e:
    raise ImportError(f"\nFailed to import honeybee_ph_utils:\n\t{e}")

logger = logging.getLogger()


def create_new_component_from_orphaned_shade(
    _shade: Shade,
) -> PhxComponentOpaque:
    """Returns a new PHX-Component for based on the Honeybee-Shade.

    Arguments:
    ----------
        * _shade (shade.Shade): The Honeybee-Shade to base the new component on.

    Returns:
    --------
        * (components.PhxComponentOpaque): A new PHX-Component for the HB-Shade.
    """

    new_compo = PhxComponentOpaque()

    new_compo.display_name = _shade.display_name
    new_compo.face_opacity = ComponentFaceOpacity.OPAQUE
    new_compo.exposure_exterior = ComponentExposureExterior.EXTERIOR
    new_compo.exposure_interior = -1
    new_compo.color_interior = ComponentColor.EXT_WALL_INNER
    new_compo.color_exterior = ComponentColor.EXT_WALL_INNER

    # -- Polygons
    phx_polygon = create_geometry.create_PhxPolygon_from_hb_Face(_shade)
    new_compo.add_polygons(phx_polygon)

    return new_compo


def add_hb_model_shades_to_variant(
    _var: project.PhxVariant,
    _hb_model: model.Model,
    _merge_faces: bool,
    _tolerance: float,
    _angle_tolerance_degrees: float,
) -> None:
    """ "Create shading PhxComponents from an HB-model's orphaned shades and shade meshes, and add to the PhxVariant.

    This will group shade-faces by display-name and create a single component for each named-group.

    Arguments:
    ----------
        * _var (project.Variant): The PhxVariant to add the Shading Objects to.
        * _hb_model (model.Model): The Honeybee-Model to get the orphaned shades and shade meshes from.

    Returns:
    --------
        * None
    """
    logger.debug(f"Adding HB-Model Shades to PhxVariant: {_var.name}")

    # -- Group HB-Shades by their Display Name
    hb_shade_groups: defaultdict[str, list[Shade]] = defaultdict(list)
    for hb_shade in create_geometry.hb_context_shades(_hb_model):
        hb_shade_groups[hb_shade.display_name].append(hb_shade)

    # -- Create new component(s) from the groups
    grouped_shade_components: list[PhxComponentOpaque] = []
    for hb_shade_group in hb_shade_groups.values():
        # -- Merge HB-Shade-Faces
        if _merge_faces:
            face_groups = face_tools.group_hb_faces(hb_shade_group, _tolerance, _angle_tolerance_degrees)
            hb_shade_group: list[Shade] = []
            for face_group in face_groups:
                hb_shade_group += merge_hb_shades(face_group, _tolerance, _angle_tolerance_degrees)

        phx_compos = (create_new_component_from_orphaned_shade(s) for s in hb_shade_group)
        merged_phx_component: PhxComponentOpaque = reduce(operator.add, phx_compos)
        merged_phx_component.display_name = hb_shade_group[0].display_name

        grouped_shade_components.append(merged_phx_component)

    # -- Add the new component(s) to the Variant
    for shade_component in grouped_shade_components:
        _var.building.add_components(shade_component)

    return None


def is_segment_shading_face(_hb_face: Face) -> bool:
    """Return True if a Honeybee Face is an exterior non-air-boundary face for inter-Segment shading."""
    return isinstance(_hb_face.boundary_condition, Outdoors) and str(_hb_face.type) != "AirBoundary"


def segment_shade_display_name(_hb_room: Room) -> str:
    """Return the shading component display name for a Room's Building Segment."""
    bldg_seg = _hb_room.properties.ph.ph_bldg_segment
    name = (bldg_seg.display_name or "").strip() or str(bldg_seg.identifier)
    return f"{name} Shading"


def add_other_segment_shades_to_variant(
    _var: project.PhxVariant,
    _other_room_groups: Sequence[Sequence[Room]],
    _merge_faces: bool,
    _tolerance: float,
    _angle_tolerance_degrees: float,
) -> None:
    """Create one opaque shading PhxComponentOpaque per other Building Segment's exterior Faces.

    Includes only Outdoors non-AirBoundary Faces (using unpunched geometry, preserving true
    geometric holes) and skips Segments with zero qualifying Faces. Kept separate from
    Model orphaned shades so user-tagged shades never merge into inter-Segment shading.
    """
    logger.debug(f"Adding other-Segment shading to PhxVariant: {_var.name}")
    for other_group in _other_room_groups:
        if not other_group:
            continue
        exterior_faces = [hb_face for rm in other_group for hb_face in rm.faces if is_segment_shading_face(hb_face)]
        if not exterior_faces:
            continue
        shade_name = segment_shade_display_name(other_group[0])
        if _merge_faces:
            hb_shades = [
                Shade(identifier=hb_face.identifier, geometry=hb_face.geometry, is_detached=True)
                for hb_face in exterior_faces
            ]
            for hb_shade in hb_shades:
                hb_shade.display_name = shade_name
            face_groups = face_tools.group_hb_faces(hb_shades, _tolerance, _angle_tolerance_degrees)
            merged_shades: list[Shade] = []
            for face_group in face_groups:
                merged_shades += merge_hb_shades(face_group, _tolerance, _angle_tolerance_degrees)
            polygons = [create_geometry.create_PhxPolygon_from_hb_Face(s) for s in merged_shades]
        else:
            polygons = [create_geometry.create_PhxPolygon_from_hb_Face(hb_face) for hb_face in exterior_faces]

        shade_compo = PhxComponentOpaque()
        shade_compo.display_name = shade_name
        shade_compo.face_opacity = ComponentFaceOpacity.OPAQUE
        shade_compo.exposure_exterior = ComponentExposureExterior.EXTERIOR
        shade_compo.exposure_interior = -1
        shade_compo.color_interior = ComponentColor.EXT_WALL_INNER
        shade_compo.color_exterior = ComponentColor.EXT_WALL_INNER
        shade_compo.add_polygons(polygons)
        _var.building.add_components(shade_compo)
