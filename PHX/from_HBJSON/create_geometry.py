# -*- Python Version: 3.10 -*-

"""Functions for building PHX-Geometry from Ladybug / Honeybee Geometry."""

import logging

from honeybee import aperture, face, model, shade
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from PHX.model import geometry

logger = logging.getLogger(__name__)


class InvalidRectangularFaceError(Exception):
    """Raised when a face cannot be converted to a PhxPolygonRectangular.

    Occurs when the face has fewer than 4 vertices after removing colinear points.

    Attributes:
        msg (str): Description of the error including the face name and vertex count.
    """

    def __init__(self, _hb_face: aperture.Aperture | face.Face | shade.Shade):
        self.msg = (
            f"Error: Cannot create a PhxPolygonRectangular for the"
            f"Honeybee Face: {_hb_face.display_name}. Must have at least 4 vertices?"
            f"Only {len(_hb_face.vertices)} vertices found?"
        )
        super().__init__(self.msg)


# -----------------------------------------------------------------------------


def create_PhxVertix_from_lbt_Point3D(_lbt_Point3D: Point3D) -> geometry.PhxVertix:
    """Return a new PhxVertix with x, y, z coordinates from an LBT-Point3D."""
    return geometry.PhxVertix(_lbt_Point3D.x, _lbt_Point3D.y, _lbt_Point3D.z)


def create_PhxVector_from_lbt_Vector3D(_lbt_vector3d: Vector3D) -> geometry.PhxVector:
    """Return a new PhxVector with attributes based on an LBT-Vector3D."""
    return geometry.PhxVector(
        _lbt_vector3d.x,
        _lbt_vector3d.y,
        _lbt_vector3d.z,
    )


def create_PhxPlane_from_lbt_Plane(_lbt_plane: Plane) -> geometry.PhxPlane:
    """Return a new PhxPlane with attributes based on an LBT-Plane"""
    return geometry.PhxPlane(
        create_PhxVector_from_lbt_Vector3D(_lbt_plane.n),
        create_PhxVertix_from_lbt_Point3D(_lbt_plane.o),
        create_PhxVector_from_lbt_Vector3D(_lbt_plane.x),
        create_PhxVector_from_lbt_Vector3D(_lbt_plane.y),
    )


def create_PhxPolygon_from_hb_Face(_hb_face: aperture.Aperture | face.Face | shade.Shade) -> geometry.PhxPolygon:
    """Return a new PhxPolygon based on an input honeybee-Face.

    Arguments:
    ----------
        * _hb_face (Union[aperture.Aperture, face.Face, shade.Shade]): The Honeybee-Face
            to base the PhxPolygon on.

    Returns:
    --------
        * (geometry.PhxPolygon): The new PhxPolygon object.
    """
    phx_polygon = geometry.PhxPolygon(
        _hb_face.display_name,
        _hb_face.geometry.area,
        create_PhxVertix_from_lbt_Point3D(_hb_face.geometry.center),
        create_PhxVector_from_lbt_Vector3D(_hb_face.normal),
        create_PhxPlane_from_lbt_Plane(_hb_face.geometry.plane),
    )

    for v in _hb_face.vertices:
        phx_polygon.add_vertix(create_PhxVertix_from_lbt_Point3D(v))

    return phx_polygon


def create_PhxPolygonRectangular_from_hb_Face(
    _hb_face: aperture.Aperture | face.Face | shade.Shade, _tolerance: float = 0.001
) -> geometry.PhxPolygonRectangular:
    """Return a new PhxPolygonRectangular based on an input honeybee-Face.

    Arguments:
    ----------
        * _hb_face (Union[aperture.Aperture, face.Face, shade.Shade]): The Honeybee-Face
            to base the PhxPolygon on.

    Returns:
    --------
        * (geometry.PhxPolygonRectangular): The new PhxPolygonRectangular object.
    """

    # -- Try and clean up the polygon geometry
    face_polygon = _hb_face.geometry
    face_polygon = face_polygon.remove_colinear_vertices(_tolerance)
    if len(face_polygon.vertices) != 4:
        raise InvalidRectangularFaceError(_hb_face)

    # -- Create a new PhxPolygonRectangular
    phx_polygon = geometry.PhxPolygonRectangular(
        _hb_face.display_name,
        _hb_face.geometry.area,
        _center=create_PhxVertix_from_lbt_Point3D(_hb_face.geometry.center),
        normal_vector=create_PhxVector_from_lbt_Vector3D(_hb_face.normal),
        plane=create_PhxPlane_from_lbt_Plane(_hb_face.geometry.plane),
    )

    # -- Set the vertices using the upper_left_counter_clockwise_vertices method.
    # -- Note: cannot use the 'lower_right_corner' property as it is not always
    # -- the lower right corner of the face. It shows the vertix of the bounding box
    # -- which is not aligned when the face has been rotated.
    vertices = face_polygon.upper_left_counter_clockwise_vertices
    phx_polygon.vertix_upper_left = create_PhxVertix_from_lbt_Point3D(vertices[0])
    phx_polygon.vertix_lower_left = create_PhxVertix_from_lbt_Point3D(vertices[1])
    phx_polygon.vertix_lower_right = create_PhxVertix_from_lbt_Point3D(vertices[2])
    phx_polygon.vertix_upper_right = create_PhxVertix_from_lbt_Point3D(vertices[3])

    return phx_polygon


def hb_context_shades(_hb_model: model.Model) -> list[shade.Shade]:
    """Return the HB-Model's context shading as HB-Shades: its orphaned Shades, then the faces of its ShadeMeshes.

    Each mesh face becomes one Shade named like its ShadeMesh, so a mesh is grouped by display-name
    just as Shades are, and a Shade and a mesh with one name end up in one shading Component.

    A PhxPolygon is planar, so a mesh face with four vertices that are not in one plane becomes two
    triangles, and a face with no area is left out. The meshes of the HB-Model are not changed.

    Arguments:
    ----------
        * _hb_model (model.Model): The Honeybee-Model to read the shading from.

    Returns:
    --------
        * (list[shade.Shade]): The orphaned Shades, followed by one Shade per ShadeMesh face.
    """
    hb_shades = list(_hb_model.orphaned_shades)
    for mesh_index, hb_shade_mesh in enumerate(_hb_model.shade_meshes):
        planar_mesh = hb_shade_mesh.duplicate()
        try:
            planar_mesh.triangulate_and_remove_degenerate_faces(_hb_model.tolerance)
        except AssertionError:
            # -- Ladybug cannot make a mesh with no faces.
            logger.warning(f"ShadeMesh '{hb_shade_mesh.display_name}' has no face with an area, and is left out.")
            continue

        for face_index, face_vertices in enumerate(planar_mesh.geometry.face_vertices):
            # -- Not `ShadeMesh.to_shades()`: it adds the face number to the mesh's identifier, which
            # -- Honeybee refuses when the result is longer than 100 characters.
            hb_shade = shade.Shade(
                f"ShadeMesh_{mesh_index}_{face_index}", Face3D(face_vertices), hb_shade_mesh.is_detached
            )
            hb_shade.display_name = hb_shade_mesh.display_name
            hb_shades.append(hb_shade)
    return hb_shades
