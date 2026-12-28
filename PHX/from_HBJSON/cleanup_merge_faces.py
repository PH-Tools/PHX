# -*- Python Version: 3.10 -*-

"""Functions to allow the merging of HB-Faces which are used to simplify HB-Models."""

import logging
import math
from collections import defaultdict
from collections.abc import Sequence
from itertools import pairwise
from typing import TypeVar

try:
    from honeybee.aperture import Aperture
    from honeybee.face import Face
    from honeybee.shade import Shade
except ImportError as e:
    raise ImportError(f"\nFailed to import honeybee:\n\t{e}")

try:
    from ladybug_geometry.geometry2d.pointvector import Point2D
    from ladybug_geometry.geometry2d.polygon import Polygon2D
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.plane import Plane
except ImportError as e:
    raise ImportError(f"\nFailed to import ladybug_geometry:\n\t{e}")

try:
    from honeybee_ph_utils import polygon2d_tools
except ImportError as e:
    raise ImportError(f"\nFailed to import honeybee_ph_utils:\n\t{e}")


logger = logging.getLogger()

TFaceOrShade = TypeVar("TFaceOrShade", Face, Shade)


def _add_sub_face(_face: Face, _aperture: Aperture):
    """Add an HB-sub-face (either HB-Aperture or HB-Door) to a parent Face.

    NOTE: this method is copied from honeybee's Grasshopper component "HB Add Sub-face"
    """
    if isinstance(_aperture, Aperture):  # the sub-face is an Aperture
        _face.add_aperture(_aperture)
    else:  # the sub-face is a Door
        _face.add_door(_aperture)

    return _face


def _sub_face_fits(_face3d: Face3D, _sub_face3d: Face3D, _tolerance: float, _angle_tolerance_degrees: float) -> bool:
    """Return True if a sub-face lies in the plane of a Face3D, inside its boundary and clear of its holes.

    Unlike `Face3D.is_sub_face()`, a sub-face on the edge of the Face3D fits (a door at floor level).
    """
    plane = _face3d.plane
    if not plane.is_coplanar_tolerance(_sub_face3d.plane, _tolerance, math.radians(_angle_tolerance_degrees)):
        return False

    sub_polygon = Polygon2D(tuple(plane.xyz_to_xy(v) for v in _sub_face3d.boundary))
    if _face3d.boundary_polygon2d.polygon_relationship(sub_polygon, _tolerance) != 1:
        return False

    return all(hole.polygon_relationship(sub_polygon, _tolerance) == -1 for hole in _face3d.hole_polygon2d or ())


def _create_new_HB_Face(_face3d: Face3D, _ref_face: Face) -> Face:
    """Create a new HB-Face using a Face3D and a reference HB-Face."""
    new_face = Face(
        identifier=_ref_face.identifier,
        geometry=_face3d,
        type=_ref_face.type,
        boundary_condition=_ref_face.boundary_condition,
    )
    new_face.display_name = _ref_face.display_name
    new_face._user_data = None if _ref_face.user_data is None else _ref_face.user_data.copy()
    new_face._properties._duplicate_extension_attr(_ref_face._properties)

    return new_face


def _create_new_HB_Shade(_face3d: Face3D, _ref_face: Shade) -> Shade:
    """Create a new HB-Shade using a Face3D and a reference HB-Shade."""
    new_face = Shade(
        identifier=_ref_face.identifier,
        geometry=_face3d,
        is_detached=True,
    )
    new_face.display_name = _ref_face.display_name
    new_face._user_data = None if _ref_face.user_data is None else _ref_face.user_data.copy()
    new_face._properties._duplicate_extension_attr(_ref_face._properties)

    return new_face


def _create_new_Face3D(_poly2d: Polygon2D, _base_plane: Plane, _ref_face: TFaceOrShade) -> Face3D:
    """Return a new Face3D based on a Polygon2D and a reference HB-Face."""
    return Face3D(
        boundary=tuple(_base_plane.xy_to_xyz(v) for v in _poly2d.vertices),
        plane=_ref_face.geometry.plane,
    )


def find_parent_and_child_polygons(
    _polygons: list[Polygon2D],
) -> tuple[list[Polygon2D], list[Polygon2D]]:
    """Separate polygons into parents (containers) and children (contained).

    Used to detect surfaces with holes — a large parent polygon containing
    one or more smaller child polygons.

    Arguments:
    ----------
        * _polygons (list[Polygon2D]): The 2D polygons to classify.

    Returns:
    --------
        * (tuple[list[Polygon2D], list[Polygon2D]]): A tuple of (parent, child) polygon lists.
    """

    # Initialize empty lists for parent and child surfaces
    parent_polygon = []
    child_polygons = []

    # Compare each surface with all other surfaces
    for i, _polygon in enumerate(_polygons):
        contains_any = False

        for j, other_polygon in enumerate(_polygons):
            if i == j:
                continue

            if _polygon.is_polygon_inside(other_polygon):
                contains_any = True
                break

        # `a.is_polygon_inside(b)` is True when b is inside a. So a surface which contains
        # any other surface is a parent, and the rest are possible children.
        if contains_any:
            parent_polygon.append(_polygon)
        else:
            child_polygons.append(_polygon)

    return parent_polygon, child_polygons


def face3Ds(_faces: Sequence[TFaceOrShade]) -> list[Face3D]:
    """Return a list of LBT-Face3Ds from a list of HB-Faces or HB-Shades."""
    return [f.geometry for f in _faces]


def _crossings(_vertices: Sequence[Point2D], _y: float) -> list[float]:
    """Return the x of each place where an outline crosses a horizontal line, from left to right."""
    crossings = []
    for v1, v2 in zip(_vertices, [*_vertices[1:], _vertices[0]], strict=True):
        # -- Each vertex is either above the line or not, so an edge is never counted twice at its vertex
        if (v1.y > _y) != (v2.y > _y):
            crossings.append(v1.x + (v2.x - v1.x) * (_y - v1.y) / (v2.y - v1.y))
    return sorted(crossings)


def _is_inside(_point: Point2D, _outline: Polygon2D) -> bool:
    """Return True if a point is inside an outline.

    Ladybug's `is_point_inside()` can be wrong if the ray it follows from the point goes exactly through a vertex.
    """
    return sum(x > _point.x for x in _crossings(_outline.vertices, _point.y)) % 2 == 1


def _point_inside(_vertices: Sequence[Point2D]) -> Point2D:
    """Return a point inside an outline and away from its edges.

    Ladybug's `pole_of_inaccessibility()` needs more than a second for a long wall, and its `_point_on_face()` is
    so near a corner that the point can lie outside of the merged outline.
    """
    # -- Look halfway up each of the tallest steps between two vertices, and take the middle of the part with the
    # -- most room around it. Ten are enough to pass by narrow projections, and quick for a detailed outline.
    point, most_room = _vertices[0], 0.0
    steps = sorted(pairwise(sorted(v.y for v in _vertices)), key=lambda step: step[0] - step[1])
    for low, high in steps[:10]:
        y = (low + high) / 2
        crossings = _crossings(_vertices, y)
        for left, right in zip(crossings[::2], crossings[1::2], strict=True):
            room = min(high - low, right - left)
            if room > most_room:
                point, most_room = Point2D((left + right) / 2, y), room
    return point


def _split_by_outline(_faces: Sequence[TFaceOrShade], _outlines: Sequence[Polygon2D]) -> list[list[TFaceOrShade]]:
    """Return the faces in one list for each merged outline they lie in.

    Arguments:
    ----------
        * _faces (Sequence[Face | Shade]): The co-planar faces which were merged into the outlines.
        * _outlines (Sequence[Polygon2D]): The merged outlines, in the plane of the first face.

    Returns:
    --------
        * (list[list[Face | Shade]]): The faces of each outline, in the order given.
    """
    plane = _faces[0].geometry.plane
    parts: defaultdict[int | None, list[TFaceOrShade]] = defaultdict(list)
    for f in _faces:
        point = _point_inside([plane.xyz_to_xy(v) for v in f.geometry.vertices])
        around = [i for i, outline in enumerate(_outlines) if _is_inside(point, outline)]
        # -- The smallest one, since a face can also lie in the hole of another outline
        parts[min(around, key=lambda i: abs(_outlines[i].area), default=None)].append(f)
    return list(parts.values())


def _is_narrow(_face: Face | Shade, _tolerance: float) -> bool:
    """Return True if a face is so narrow that a union can drop it without an error.

    The union compares x and y one by one, so it can drop a slanted strip up to 1.4 x the tolerance wide. The limit
    here is 2 x: for a long strip, area / perimeter is half of its width.
    """
    return _face.area < _tolerance * _face.perimeter


def _uncovered(_narrow_faces: Sequence[TFaceOrShade], _merged_faces: Sequence[TFaceOrShade]) -> list[TFaceOrShade]:
    """Return the narrow faces which lie in none of the merged faces, nor in one another.

    Merged faces can cover a narrow one: the union closes gaps smaller than the tolerance. Only the middle of a
    narrow face is looked at, so the area can be wrong by a part of that face if a merged one covers a part of it.
    """
    if not _narrow_faces:
        return []

    plane = _narrow_faces[0].geometry.plane
    outlines = [Polygon2D([plane.xyz_to_xy(v) for v in f.geometry.vertices]) for f in _merged_faces]
    uncovered = []
    for f in _narrow_faces:
        outline = Polygon2D([plane.xyz_to_xy(v) for v in f.geometry.vertices])
        point = _point_inside(outline.vertices)
        if not any(o.min.y <= point.y <= o.max.y and _is_inside(point, o) for o in outlines):
            uncovered.append(f)
            outlines.append(outline)
    return uncovered


def merge_hb_faces(_faces: list[Face], _tolerance: float, _angle_tolerance_degrees: float) -> list[Face]:
    """Merge a group of co-planar HB Faces into the fewest number of faces possible.

    Preserves apertures (windows/doors) by removing them before the merge and
    re-adding them to the resulting faces. Handles surfaces with holes (punched geometry).
    If any aperture does not fit the merged face, the input faces are returned unmerged.
    Parts of the group which only touch at a corner are merged separately. An aperture which
    does not fit then leaves only the faces of its own part unmerged.
    A narrow face is returned as it is, unless the merged face covers it and it has no apertures.

    Arguments:
    ----------
        * _faces (list[Face]): The HB Faces to merge (must be co-planar).
        * _tolerance (float): Distance tolerance for polygon merging.
        * _angle_tolerance_degrees (float): Angle tolerance in degrees.

    Returns:
    --------
        * (list[Face]): The merged HB Faces with every aperture restored, or the input HB Faces.
    """

    if not _faces:
        logger.debug("No faces in group. Skipping merge.")
        return []

    if len(_faces) == 1:
        logger.debug(f"Single face: {_faces[0].display_name} in group. Skipping merge.")
        return _faces

    # -------------------------------------------------------------------------
    # -- Merge the wide faces without the narrow ones, which the union can drop
    narrow = [f for f in _faces if _is_narrow(f, _tolerance)]
    if narrow:
        wide = [f for f in _faces if not _is_narrow(f, _tolerance)]
        merged = merge_hb_faces(wide, _tolerance, _angle_tolerance_degrees)
        # -- Keep a covered one too if it has Apertures or Doors
        with_sub_faces = [f for f in narrow if f.sub_faces]
        return [*merged, *with_sub_faces, *_uncovered([f for f in narrow if not f.sub_faces], merged)]

    # -------------------------------------------------------------------------
    # -- Before anything else, preserve the Apertures and Doors for adding back in later
    apertures = []
    for f in _faces:
        apertures.extend([sub_face.duplicate() for sub_face in f.sub_faces])

    # -------------------------------------------------------------------------
    # -- Merge the HB-Faces' Polygons together
    merged_polygon2ds = polygon2d_tools.merge_lbt_face_polygons(face3Ds(_faces), _tolerance)
    if not merged_polygon2ds:
        # -- The union can come back empty when a face is narrower than the tolerance.
        return list(_faces)

    # -------------------------------------------------------------------------
    # -- Create new LBT-Face3D, and HB-Faces from the Polygon2Ds
    ref_face = _faces[0]
    ref_plane = ref_face.geometry.plane
    faces = []
    if len(merged_polygon2ds) == 1:
        # -- Create new faces for the merged Polygon2Ds
        face3ds = (_create_new_Face3D(p, ref_plane, ref_face) for p in merged_polygon2ds)
        faces = [_create_new_HB_Face(f3d, ref_face) for f3d in face3ds]
    elif len(merged_polygon2ds) > 1:
        # -- It may mean that there are 'holes' in a surface? So try and find
        # -- the parent and any child surfaces.

        parent_polygon, child_polygons = find_parent_and_child_polygons(merged_polygon2ds)

        # -- Check the results
        if len(parent_polygon) != 1 or not all(parent_polygon[0].is_polygon_inside(child) for child in child_polygons):
            # -- The faces do not make one face, with or without holes: some only touch at a corner. Merge each part.
            parts = _split_by_outline(_faces, merged_polygon2ds)
            if len(parts) == 1:
                return list(_faces)
            return [f for part in parts for f in merge_hb_faces(part, _tolerance, _angle_tolerance_degrees)]

        # -- If only 1 parent, lets make some Face3Ds and Faces
        parent_face_3d = [_create_new_Face3D(p, ref_plane, ref_face) for p in parent_polygon]
        child_face_3ds = [_create_new_Face3D(p, ref_plane, ref_face) for p in child_polygons]
        face_3ds = [Face3D.from_punched_geometry(parent_face_3d[0], child_face_3ds)]
        faces = [_create_new_HB_Face(f3d, ref_face) for f3d in face_3ds]

    # -------------------------------------------------------------------------
    # -- Add the apertures back in, or give up the merge: a dropped aperture would count as wall.
    (merged_face,) = faces
    misfits = [
        a.display_name
        for a in apertures
        if not _sub_face_fits(merged_face.geometry, a.geometry, _tolerance, _angle_tolerance_degrees)
    ]
    if misfits:
        logger.warning(
            f"{len(_faces)} touching Faces, starting with '{ref_face.display_name}', are not merged: these Apertures "
            f"or Doors do not fit the merged Face within the tolerance of {_tolerance}: {', '.join(misfits)}."
        )
        return list(_faces)

    for aperture in apertures:
        _add_sub_face(merged_face, aperture)

    return [merged_face]


def merge_hb_shades(_faces: list[Shade], _tolerance: float, _angle_tolerance_degrees: float) -> list[Shade]:
    """Merge a group of co-planar HB Shades into the fewest number of shades possible.

    Parts of the group which only touch at a corner are merged separately.
    A narrow shade is returned as it is, unless the merged shade covers it.

    Arguments:
    ----------
        * _faces (list[Shade]): The HB Shades to merge (must be co-planar).
        * _tolerance (float): Distance tolerance for polygon merging.
        * _angle_tolerance_degrees (float): Angle tolerance in degrees.

    Returns:
    --------
        * (list[Shade]): The merged HB Shades.
    """
    if not _faces:
        return []

    if len(_faces) == 1:
        return list(_faces)

    # -------------------------------------------------------------------------
    # -- Merge the wide shades without the narrow ones, which the union can drop
    narrow = [f for f in _faces if _is_narrow(f, _tolerance)]
    if narrow:
        wide = [f for f in _faces if not _is_narrow(f, _tolerance)]
        merged = merge_hb_shades(wide, _tolerance, _angle_tolerance_degrees)
        return [*merged, *_uncovered(narrow, merged)]

    # -------------------------------------------------------------------------
    # -- Merge the HB-Face's Polygons together
    merged_polygon2ds = polygon2d_tools.merge_lbt_face_polygons(face3Ds(_faces), _tolerance)
    if not merged_polygon2ds:
        # -- The union can come back empty when a shade is narrower than the tolerance.
        return list(_faces)

    # -------------------------------------------------------------------------
    # -- Create new LBT-Face3D, and HB-Faces from the Polygon2Ds
    ref_face = _faces[0]
    ref_plane = ref_face.geometry.plane
    hb_shades_ = []
    if len(merged_polygon2ds) == 1:
        # -- Create new faces for the merged Polygon2Ds
        face3ds = (_create_new_Face3D(p, ref_plane, ref_face) for p in merged_polygon2ds)
        hb_shades_ = [_create_new_HB_Shade(f3d, ref_face) for f3d in face3ds]
    elif len(merged_polygon2ds) > 1:
        # -- It may mean that there are 'holes' in a surface? So try and find
        # -- the parent and any child surfaces.

        parent_polygon, child_polygons = find_parent_and_child_polygons(merged_polygon2ds)

        # -- Check the results
        if len(parent_polygon) != 1 or not all(parent_polygon[0].is_polygon_inside(child) for child in child_polygons):
            # -- The shades do not make one shade, with or without holes: some only touch at a corner. Merge each part.
            parts = _split_by_outline(_faces, merged_polygon2ds)
            if len(parts) == 1:
                return list(_faces)
            return [f for part in parts for f in merge_hb_shades(part, _tolerance, _angle_tolerance_degrees)]

        # -- If only 1 parent, lets make some Face3Ds and Faces
        parent_face_3d = [_create_new_Face3D(p, ref_plane, ref_face) for p in parent_polygon]
        child_face_3ds = [_create_new_Face3D(p, ref_plane, ref_face) for p in child_polygons]
        face_3d = Face3D.from_punched_geometry(parent_face_3d[0], child_face_3ds)
        hb_shades_ = [_create_new_HB_Shade(face_3d, ref_face)]

    return hb_shades_
