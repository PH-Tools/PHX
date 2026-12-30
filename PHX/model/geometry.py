# -*- Python Version: 3.10 -*-

"""PHX Geometry Classes"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping
from copy import copy
from dataclasses import dataclass, field
from enum import IntEnum
from types import MappingProxyType
from typing import ClassVar

from ladybug_geometry.geometry2d import Point2D, Polygon2D
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.model.identity import IdentityContext, IdentityNamespaces, allocate_identity


class PolygonEdgeError(Exception):
    """Raised when a PhxPolygonRectangular edge cannot be constructed due to missing vertices."""

    def __init__(self, _polygon: PhxPolygonRectangular, _segment_name: str):
        self.msg = (
            f"Error: Cannot create PhxPolygonRectangle {_polygon}"
            f"segment {_segment_name}. Missing 1 or more vertices?"
        )
        super().__init__(self.msg)


@dataclass
class PhxVertix2D:
    """A 2D vertex point used for planar geometry operations.

    Uses the active project's vertex namespace, with the legacy 3D-vertex class
    counter retained for standalone construction.

    Attributes:
        x (float): The X coordinate.
        y (float): The Y coordinate.
    """

    _count: ClassVar[int] = 0

    id_num: int = field(init=False, default=0)
    x: float
    y: float

    def __eq__(self, other: PhxVertix2D) -> bool:
        TOLERANCE = 0.0001
        return abs(self.x - other.x) < TOLERANCE and abs(self.y - other.y) < TOLERANCE and self.id_num == other.id_num

    def is_equivalent(self, other: PhxVertix) -> bool:
        """Check coordinate equivalence with another vertex, ignoring ID.

        Arguments:
        ----------
            * other (PhxVertix): The vertex to compare against.

        Returns:
        --------
            * bool: True if X and Y coordinates are within tolerance (0.001).
        """
        TOLERANCE = 0.001
        return abs(self.x - other.x) < TOLERANCE and abs(self.y - other.y) < TOLERANCE

    def __post_init__(self):
        self.id_num = allocate_identity(IdentityNamespaces.VERTICES, PhxVertix)

    @property
    def unique_key(self) -> str:
        """Return a unique key (str) for the Vertex. Used for dicts, welding, etc"""
        return f"{self.x :0.10f}_{self.y :0.10f}"

    def __hash__(self) -> int:
        return hash(self.unique_key)


@dataclass
class PhxVertix:
    """A 3D vertex point used as the fundamental geometric primitive in PHX.

    Uses the active project's vertex namespace, with a class-counter fallback
    for standalone construction.

    Attributes:
        x (float): The X coordinate. Default: 0.0.
        y (float): The Y coordinate. Default: 0.0.
        z (float): The Z coordinate. Default: 0.0.
    """

    _count: ClassVar[int] = 0

    id_num: int = field(init=False, default=0)
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def __eq__(self, other: PhxVertix) -> bool:
        TOLERANCE = 0.0001
        return (
            abs(self.x - other.x) < TOLERANCE
            and abs(self.y - other.y) < TOLERANCE
            and abs(self.z - other.z) < TOLERANCE
            and self.id_num == other.id_num
        )

    def is_equivalent(self, other: PhxVertix) -> bool:
        """Check coordinate equivalence with another vertex, ignoring ID.

        Arguments:
        ----------
            * other (PhxVertix): The vertex to compare against.

        Returns:
        --------
            * bool: True if X, Y, and Z coordinates are all within tolerance (0.001).
        """
        TOLERANCE = 0.001
        return (
            abs(self.x - other.x) < TOLERANCE
            and abs(self.y - other.y) < TOLERANCE
            and abs(self.z - other.z) < TOLERANCE
        )

    def __post_init__(self):
        self.id_num = allocate_identity(IdentityNamespaces.VERTICES, PhxVertix)

    @property
    def unique_key(self) -> str:
        """Return a unique key (str) for the Vertex. Used for dicts, welding, etc"""
        return f"{self.x :0.10f}_{self.y :0.10f}_{self.z :0.10f}"

    def __hash__(self) -> int:
        return hash(self.unique_key)

    def distance_to(self, other: PhxVertix) -> float:
        """Return the distance between this vertex and another."""
        return math.sqrt((self.x - other.x) ** 2 + (self.y - other.y) ** 2 + (self.z - other.z) ** 2)


@dataclass
class PhxVector:
    """A 3D vector used for normals, directions, and geometric operations.

    Attributes:
        x (float): The X component.
        y (float): The Y component.
        z (float): The Z component.
    """

    x: float
    y: float
    z: float

    @classmethod
    def from_2_points(cls, _start_pt: PhxVertix, _end_pt: PhxVertix) -> PhxVector:
        """Return a new PhxVector based on a start and end point."""
        return cls(_end_pt.x - _start_pt.x, _end_pt.y - _start_pt.y, _end_pt.z - _start_pt.z)

    def scale(self, _factor: float) -> None:
        """Scale this vector in-place by a scalar factor.

        Arguments:
        ----------
            * _factor (float): The scalar multiplier.
        """
        self.x = self.x * _factor
        self.y = self.y * _factor
        self.z = self.z * _factor

    def dot(self, other: PhxVector) -> float:
        """Get the dot product of this vector with another."""
        return self.x * other.x + self.y * other.y + self.z * other.z

    def rotate_around(self, _axis: PhxVector, _angle_deg: float) -> PhxVector:
        """Rotate this vector around an axis by an angle in degrees using Rodrigues' rotation formula.

        Arguments:
        ----------
            * _axis (PhxVector): The unit axis of rotation.
            * _angle_deg (float): The rotation angle in degrees.

        Returns:
        --------
            * PhxVector: A new rotated vector.
        """
        _cos = math.cos(math.radians(_angle_deg))
        _sin = math.sin(math.radians(_angle_deg))
        _x = (
            (_cos + _axis.x**2 * (1 - _cos)) * self.x
            + (_axis.x * _axis.y * (1 - _cos) - _axis.z * _sin) * self.y
            + (_axis.x * _axis.z * (1 - _cos) + _axis.y * _sin) * self.z
        )
        _y = (
            (_axis.y * _axis.x * (1 - _cos) + _axis.z * _sin) * self.x
            + (_cos + _axis.y**2 * (1 - _cos)) * self.y
            + (_axis.y * _axis.z * (1 - _cos) - _axis.x * _sin) * self.z
        )
        _z = (
            (_axis.z * _axis.x * (1 - _cos) - _axis.y * _sin) * self.x
            + (_axis.z * _axis.y * (1 - _cos) + _axis.x * _sin) * self.y
            + (_cos + _axis.z**2 * (1 - _cos)) * self.z
        )
        return PhxVector(_x, _y, _z)

    def unitize(self) -> None:
        """Convert this vector to a unit vector."""
        magnitude = math.sqrt(self.x**2 + self.y**2 + self.z**2)
        if magnitude > 0:
            self.x /= magnitude
            self.y /= magnitude
            self.z /= magnitude

    def __eq__(self, other: PhxVector) -> bool:
        TOLERANCE = 0.001
        return (
            abs(self.x - other.x) < TOLERANCE
            and abs(self.y - other.y) < TOLERANCE
            and abs(self.z - other.z) < TOLERANCE
        )


@dataclass
class PhxPlane:
    """A 3D plane defined by an origin point, a normal vector, and local X/Y axes.

    Used for coordinate system transformations between 3D world space and 2D plane space.

    Attributes:
        normal_vector (PhxVector): The plane's surface normal.
        origin (PhxVertix): The plane's origin point in 3D space.
        x (PhxVector): The plane's local X-axis direction.
        y (PhxVector): The plane's local Y-axis direction.
    """

    normal_vector: PhxVector
    origin: PhxVertix
    x: PhxVector
    y: PhxVector

    @property
    def normal(self) -> PhxVector:
        """The plane's surface normal vector."""
        return self.normal_vector

    def __eq__(self, other: PhxPlane) -> bool:
        return (
            self.normal_vector == other.normal_vector
            and self.origin == other.origin
            and self.x == other.x
            and self.y == other.y
        )

    def xyz_to_xy(self, point: PhxVertix) -> PhxVertix2D:
        """Get a Point2D in the coordinate system of this plane from a Point3D.

        Copied from Ladybug-Geometry
        https://github.com/ladybug-tools/ladybug-geometry/blob/master/ladybug_geometry/geometry3d/plane.py
        """
        _diff = PhxVector(point.x - self.origin.x, point.y - self.origin.y, point.z - self.origin.z)
        return PhxVertix2D(self.x.dot(_diff), self.y.dot(_diff))

    def xy_to_xyz(self, point):
        """Get a Point3D from a Point2D in the coordinate system of this plane.

        Cpied from Ladybug-Geometry
        https://github.com/ladybug-tools/ladybug-geometry/blob/master/ladybug_geometry/geometry3d/plane.py
        """
        _u = (self.x.x * point.x, self.x.y * point.x, self.x.z * point.x)
        _v = (self.y.x * point.y, self.y.y * point.y, self.y.z * point.y)
        return PhxVertix(
            self.origin.x + _u[0] + _v[0],
            self.origin.y + _u[1] + _v[1],
            self.origin.z + _u[2] + _v[2],
        )


@dataclass
class PhxLineSegment:
    """A 3D line segment defined by two endpoint vertices.

    Attributes:
        vertix_1 (PhxVertix): The first endpoint.
        vertix_2 (PhxVertix): The second endpoint.
    """

    vertix_1: PhxVertix
    vertix_2: PhxVertix

    @property
    def length(self) -> float:
        """The Euclidean length of the segment."""
        return abs(
            math.sqrt(
                (self.vertix_2.x - self.vertix_1.x) ** 2
                + (self.vertix_2.y - self.vertix_1.y) ** 2
                + (self.vertix_2.z - self.vertix_1.z) ** 2
            )
        )

    @classmethod
    def from_length(cls, _length: float) -> PhxLineSegment:
        """Create a PhxLineSegment from a length value along the X-axis."""
        return cls(PhxVertix(0, 0, 0), PhxVertix(_length, 0, 0))

    def __eq__(self, other: PhxLineSegment) -> bool:
        if self.vertix_1 == other.vertix_1 and self.vertix_2 == other.vertix_2:
            return True
        return bool(self.vertix_1 == other.vertix_2 and self.vertix_2 == other.vertix_1)


# -- How far an opening may be out of the plane or off the edge of a surface, in m, and how far it may be turned
# -- from it, as a cosine (about 1 degree)
_OPENING_DISTANCE = 0.01
_OPENING_DIRECTION_COSINE = 0.9998

# -- Two positions closer than this, in m, are the same but for rounding in a file
_COORDINATE_PRECISION = 1e-6


class OpeningFit(IntEnum):
    """Where an opening is in the plane of a surface, the best place for it first."""

    INSIDE = 0  # -- the outline holds it
    IN_GAP = 1  # -- it shares an edge with the outline, which goes around it
    BESIDE = 2  # -- it shares an edge with the outline
    SURROUNDED = 3  # -- the outline goes around it and they share no edge, as for a window that was scaled down
    APART = 4


@dataclass
class PhxPolygon:
    """A 3D polygon surface defined by 3 or more coplanar vertices.

    Uses the active project's polygon namespace, with a class-counter fallback
    for standalone construction.
    Area and center are lazily computed from vertex geometry when first accessed.

    Attributes:
        normal_vector (PhxVector): The polygon's outward-facing surface normal.
        plane (PhxPlane): The plane on which the polygon lies, used for area calculations.
        child_polygon_ids (list[int]): IDs of child polygons (e.g., window openings in a wall).
        opaque_children_area (float): The area of the child polygons which are opaque Components
            of their own (e.g., a door in a wall). Default: 0.0.
        gap_openings (dict[int, PhxPolygon]): Each window which fills a gap in the outline, by polygon ID, with the
            corners that it had when it was added. The polygon's own area leaves these out. Scaling the window does
            not change them. Default: {}.
    """

    _count: ClassVar[int] = 0

    _display_name: str
    _area: float | None
    _center: PhxVertix | None
    normal_vector: PhxVector
    plane: PhxPlane

    _vertices: list[PhxVertix] = field(init=False, default_factory=list)
    child_polygon_ids: list[int] = field(init=False, default_factory=list)
    opaque_children_area: float = field(init=False, default=0.0)
    gap_openings: dict[int, PhxPolygon] = field(init=False, default_factory=dict, repr=False)

    id_num: int = field(init=False, default=0)
    _identity_context: IdentityContext = field(init=False, repr=False, compare=False)

    def __eq__(self, other: PhxPolygon) -> bool:
        # -- Check the PolyIds
        if not len(self.child_polygon_ids) == len(other.child_polygon_ids):
            return False
        for _ in self.child_polygon_ids:
            if _ not in other.child_polygon_ids:
                return False

        # # -- Check the actual vertices
        if not len(self.vertices) == len(other.vertices):
            return False
        # -- For each Vertix, make sure this is an equivalent vertix in the other
        return all(any(_.is_equivalent(v) for _ in other.vertices) for v in self.vertices)

    @property
    def area(self) -> float:
        """The polygon area, lazily computed from vertices using the shoelace formula."""
        if not self._area:
            self._area = self.calculate_area()
        return self._area

    @area.setter
    def area(self, _in: float | None):
        if _in:
            self._area = _in

    @property
    def gap_opening_areas(self) -> Mapping[int, float]:
        """The area of each window which fills a gap in the outline, by polygon ID, as it was when it was added.

        Read-only. Use 'add_gap_opening' to add a window.
        """
        return MappingProxyType({id_num: opening.area for id_num, opening in self.gap_openings.items()})

    @property
    def component_area(self) -> float:
        """The area this polygon gives its Component: its own, less any opaque children's, windows included.

        Aperture children are not taken out. The Component does that for its net area.
        """
        return self.area - self.opaque_children_area + sum(self.gap_opening_areas.values())

    @property
    def center(self) -> PhxVertix:
        """The polygon centroid, lazily computed as the average of all vertex positions."""
        if not self._center:
            self._center = self.calculate_center()
        return self._center

    @center.setter
    def center(self, _in: PhxVertix | None):
        if _in:
            self._center = _in

    def __post_init__(self):
        self.id_num = allocate_identity(IdentityNamespaces.POLYGONS, PhxPolygon)
        self._identity_context = IdentityContext.current()

    @property
    def display_name(self) -> str:
        """The polygon's display name, falling back to its numeric ID if unset."""
        if not self._display_name:
            return str(self.id_num)
        else:
            return self._display_name

    @display_name.setter
    def display_name(self, _in: str):
        self._display_name = str(_in)

    @property
    def vertices(self) -> list[PhxVertix]:
        """The ordered list of vertices defining this polygon's boundary."""
        return self._vertices

    @property
    def vertices_id_numbers(self) -> list[int]:
        """The ID numbers of all vertices in order."""
        return [v.id_num for v in self.vertices]

    @property
    def angle_from_horizontal(self) -> float:
        """Return the surface normal's angle (degrees) off horizontal.

        ie: pointing 'up'=0, vertical surface=90, pointing 'down'=180

        https://www.omnicalculator.com/math/angle-between-two-vectors

        Returns:
        -------
            * (float): Degrees. The surface normal angle off horizontal.
        """

        # Get the input Vector's X and Y parts
        a = self.normal_vector
        b = PhxVector(0, 0, 1.0)

        try:
            angle = math.acos(
                (a.x * b.x + a.y * b.y + a.z * b.z)
                / (math.sqrt(a.x**2 + a.y**2 + a.z**2) * math.sqrt(b.x**2 + b.y**2 + b.z**2))
            )
        except ZeroDivisionError:
            angle = 0.0

        return math.degrees(angle)

    @property
    def is_horizontal(self, tolerance: float = 0.0001) -> bool:
        """True if the polygon faces up or down (normal within tolerance of vertical)."""
        a = self.angle_from_horizontal
        return bool(abs(a) < tolerance or abs(180 - abs(a)) < tolerance)

    @property
    def is_vertical(self, tolerance: float = 0.0001) -> bool:
        """True if the polygon's normal is perpendicular to the vertical axis."""
        a = self.angle_from_horizontal
        return abs(90 - abs(a)) < tolerance

    @property
    def cardinal_orientation_angle(self, _reference_vector: PhxVector | None = None) -> float:
        """Calculate polygon normal's horizontal angle off a reference. By default, the
        reference vector will be (x=0,y=1,z=0) assuming north is y-direction.

        http://frasergreenroyd.com/obtaining-the-angle-between-two-vectors-for-360-degrees/
        Results 0=north, 90=east, 180=south, 270=west

        Arguments:
        ----------
            * _reference_vector: (PhxVector) The reference vector representing
                'North'. By default, will use (x=0, y=1, z=0) as the north vector.

        Returns:
        --------
            (float) Degrees. The clockwise angle off reference of the surface normal.
        """
        if self.is_horizontal:
            return 0.0

        if not _reference_vector:
            _reference_vector = PhxVector(0, 1.0, 0)

        a_x = self.normal_vector.x
        a_y = self.normal_vector.y

        b_x = _reference_vector.x
        b_y = _reference_vector.y

        angle = math.atan2(b_y, b_x) - math.atan2(a_y, a_x)
        angle = math.degrees(angle)

        if angle < 0:
            angle = angle + 360

        return angle

    def add_vertix(self, _phx_vertix: PhxVertix) -> None:
        """Append a vertex to this polygon's boundary.

        Arguments:
        ----------
            * _phx_vertix (PhxVertix): The vertex to add.
        """
        self.vertices.append(_phx_vertix)

    def add_child_poly_id(self, _child_ids: Collection[int] | int) -> None:
        """Register one or more child polygon IDs (e.g., window openings within a wall polygon).

        Arguments:
        ----------
            * _child_ids (Collection[int] | int): A single ID or collection of child polygon IDs.
        """
        if not isinstance(_child_ids, Collection):
            _child_ids = (_child_ids,)

        for child_id in _child_ids:
            self.child_polygon_ids.append(child_id)

    def add_opaque_child(self, _child: "PhxPolygon") -> None:
        """Register the polygon of an opaque Component (e.g., a door) which sits inside this one.

        Arguments:
        ----------
            * _child (PhxPolygon): The child polygon. Its area is no longer part of this one's Component.
        """
        self.add_child_poly_id(_child.id_num)
        self.opaque_children_area += _child.area

    def add_gap_opening(self, _opening: PhxPolygon) -> None:
        """Record a window which fills a gap in the outline, with the corners that it has now."""
        opening = copy(_opening)
        opening._vertices = list(_opening.vertices)
        self.gap_openings[_opening.id_num] = opening

    def fill_gaps(self) -> list[int]:
        """Join the outline with the windows which fill gaps in it, and return the IDs of these windows.

        A joined window is no longer in 'gap_openings', and the caller lists it as a child polygon. The area of the
        Component stays the same, except that a strip between a window and the edge of its gap (up to 10 mm wide)
        becomes wall. A window which does not connect to the outline stays a gap opening. If the outline cannot be
        joined to a single polygon, nothing changes and no ID is returned.
        """
        outline = self._corners_in_plane_of_self(self)
        apart = {id_num: self._corners_in_plane_of_self(opening) for id_num, opening in self.gap_openings.items()}
        joined = [outline]
        joined_ids: list[int] = []
        # -- A window can touch the outline only through other windows. The list grows while it is read.
        for corners in joined:
            for id_num in [i for i, other in apart.items() if _shared_edge_length(corners, other)]:
                joined.append(apart.pop(id_num))
                joined_ids.append(id_num)
        if not joined_ids:
            return []

        polygons = [Polygon2D(corners) for corners in joined]
        union = Polygon2D.boolean_union_all(polygons, _OPENING_DISTANCE)
        if len(union) != 1:
            return []

        # -- The union has only corners which the outline or a window had. Those of the outline come first.
        openings = [self.gap_openings[id_num] for id_num in joined_ids]
        vertices = [vertex for polygon in (self, *openings) for vertex in polygon.vertices]
        points = [point for corners in joined for point in corners]
        indices = [min(range(len(points)), key=lambda i: points[i].distance_to_point(p)) for p in union[0].vertices]
        filled = Polygon2D([points[i] for i in indices])

        # -- A window can be a little smaller than its gap, and the strip around it becomes wall
        expected_area = sum(polygon.area for polygon in polygons)
        strip_area = _OPENING_DISTANCE * sum(polygon.perimeter for polygon in polygons[1:])
        if abs(filled.area - expected_area) > strip_area:
            return []

        # -- Keep the direction and, if it is still a corner, the first corner of the outline
        if filled.is_clockwise != polygons[0].is_clockwise:
            indices.reverse()
        start = indices.index(min(indices))
        # -- The plane of an imported polygon comes from its first edge, so a corner out of the plane changes the area
        self._vertices = [
            vertices[i] if i < len(outline) else self._in_plane_of_self(vertices[i])
            for i in indices[start:] + indices[:start]
        ]
        self._area = None
        self._center = None
        for id_num in joined_ids:
            del self.gap_openings[id_num]
        return joined_ids

    def fit_of_opening(self, _opening: PhxPolygon) -> tuple[OpeningFit, float] | None:
        """Return how well an opening fits this surface, or None if it is not in its plane or faces another way.

        The lowest result is the best surface for the opening. The number tells apart two surfaces with the same
        OpeningFit: the longest shared edge is the lowest, or the shortest distance if no edge is shared.
        """
        if len(self.vertices) < 3 or len(_opening.vertices) < 3:
            return None

        # -- A file can round the normals, so they are not quite of length 1
        normal, opening_normal = (PhxVector(n.x, n.y, n.z) for n in (self.normal_vector, _opening.normal_vector))
        if not normal.dot(normal) or not opening_normal.dot(opening_normal):
            return None
        normal.unitize()
        opening_normal.unitize()
        if normal.dot(opening_normal) < _OPENING_DIRECTION_COSINE:
            return None

        origin = self.plane.origin
        for v in _opening.vertices:
            if abs(normal.dot(PhxVector(v.x - origin.x, v.y - origin.y, v.z - origin.z))) > _OPENING_DISTANCE:
                return None

        outline = self._corners_in_plane_of_self(self)
        corners = self._corners_in_plane_of_self(_opening)
        # -- The average of the corners is inside a convex shape, but it can be outside an L shape
        opening = Polygon2D(corners)
        center = Point2D(sum(c.x for c in corners) / len(corners), sum(c.y for c in corners) / len(corners))
        if not opening.is_convex:
            center = opening.pole_of_inaccessibility(_OPENING_DISTANCE)
        distance = Polygon2D(outline).distance_to_point(center)
        if distance == 0:
            return OpeningFit.INSIDE, 0.0

        # -- The outline goes around the center if no half of the plane is free of corners, as seen from there
        angles = sorted(math.atan2(corner.y - center.y, corner.x - center.x) for corner in outline)
        widest = max(b - a for a, b in zip(angles, [*angles[1:], angles[0] + math.tau], strict=True))
        is_surrounded = widest < math.pi

        shared_length = _shared_edge_length(corners, outline)
        if shared_length:
            return (OpeningFit.IN_GAP if is_surrounded else OpeningFit.BESIDE), -shared_length
        return (OpeningFit.SURROUNDED if is_surrounded else OpeningFit.APART), distance

    def _in_plane_of_self(self, _vertex: PhxVertix) -> PhxVertix:
        """Return a vertex, or a new one at the nearest point if it is out of this polygon's plane."""
        with self._identity_context.entered():
            in_plane = self.plane.xy_to_xyz(self.plane.xyz_to_xy(_vertex))
        return _vertex if _vertex.distance_to(in_plane) < _COORDINATE_PRECISION else in_plane

    def _corners_in_plane_of_self(self, _polygon: PhxPolygon) -> list[Point2D]:
        """Return the corners of a polygon in the 2D coordinates of this polygon's plane."""
        corners = [self.plane.xyz_to_xy(vertex) for vertex in _polygon.vertices]
        return [Point2D(corner.x, corner.y) for corner in corners]

    def set_vertex(self, _phx_vertix: PhxVertix, index: int):
        """Set a vertex at a specific index, and forget the kept area and center."""
        self.vertices[index] = _phx_vertix
        self._area = None
        self._center = None

    def calculate_area(self) -> float:
        """Calculate the area of the polygon."""
        x_coords = [self.plane.xyz_to_xy(v).x for v in self.vertices]
        y_coords = [self.plane.xyz_to_xy(v).y for v in self.vertices]
        x_coords.append(x_coords[0])
        y_coords.append(y_coords[0])
        return (
            abs(sum([x_coords[i] * y_coords[i + 1] - x_coords[i + 1] * y_coords[i] for i in range(len(x_coords) - 1)]))
            / 2
        )

    def calculate_center(self) -> PhxVertix:
        """Find the center of the polygon."""
        num_vertices = len(self.vertices)
        center = PhxVertix(0, 0, 0)  # Initialize the center point at (0, 0, 0)

        # Sum up the coordinates of all vertices
        for vertex in self.vertices:
            center.x += vertex.x
            center.y += vertex.y
            center.z += vertex.z

        # Divide the sum by the number of vertices to get the average position
        center.x /= num_vertices
        center.y /= num_vertices
        center.z /= num_vertices

        return center

    def scale(self, _scale_factor: float = 1.0) -> None:
        """Scale the polygon in-place about its centroid by the given factor.

        The polygon gets new corner vertices, and the old ones stay where they
        are: a corner may be shared with a neighbouring polygon or with the host
        wall. The new corners are numbered by the project the polygon was made in,
        so the caller does not have to open ``PhxProject.identity_scope()``.

        Arguments:
        ----------
            * _scale_factor (float): The scale multiplier. Default: 1.0.
        """
        with self._identity_context.entered():
            center = self.center
            for index, vertex in enumerate(list(self.vertices)):
                self.set_vertex(
                    PhxVertix(
                        center.x + (vertex.x - center.x) * _scale_factor,
                        center.y + (vertex.y - center.y) * _scale_factor,
                        center.z + (vertex.z - center.z) * _scale_factor,
                    ),
                    index,
                )

    def calculate_width_and_height(self) -> tuple[float, float]:
        """Return the width and height of the polygon, as seen from straight in front of it.

        A rectangle gives the lengths of its edges. Ladybug decides which corner is the upper left one, as it does
        for a window from an HBJSON file. Any other shape gives its full horizontal width, and the height of a
        rectangle with that width and the same area.
        """
        TOLERANCE = 0.001  # -- m, and also the part of the area
        if len(self.vertices) < 3 or self.area < TOLERANCE**2:
            return 0.0, 0.0

        face = Face3D([Point3D(v.x, v.y, v.z) for v in self.vertices]).remove_colinear_vertices(TOLERANCE)
        if len(face.vertices) == 4:
            upper_left, lower_left, lower_right, upper_right = face.upper_left_counter_clockwise_vertices
            width = upper_left.distance_to_point(upper_right)
            height = upper_left.distance_to_point(lower_left)
            # -- The diagonals of a rectangle are equal and cross in the middle. The area shows if corners were
            # -- taken out of a flat arch.
            diagonal_1, diagonal_2 = lower_right - upper_left, upper_right - lower_left
            middle_offset = ((upper_left + lower_right) - (lower_left + upper_right)).magnitude / 2
            if (
                abs(diagonal_1.magnitude - diagonal_2.magnitude) <= TOLERANCE
                and middle_offset <= TOLERANCE
                and abs(width * height - self.area) <= TOLERANCE * self.area
            ):
                return width, height

        # -- The horizontal direction in the plane. Ladybug takes a rise of up to 10 mm as flat, with Y as up.
        across = PhxVector(1.0, 0.0, 0.0)
        if not face.is_horizontal(0.01):
            across = PhxVector(-face.plane.n.y, face.plane.n.x, 0.0)
            across.unitize()
        positions = [across.x * v.x + across.y * v.y for v in self.vertices]
        width = max(positions) - min(positions)
        return width, self.area / width

    def perimeter_length(self) -> float:
        """Calculate the total perimeter length of the polygon."""
        perimeter = 0.0
        for i in range(len(self.vertices)):
            perimeter += self.vertices[i].distance_to(self.vertices[i - 1])
        return perimeter


def _shared_edge_length(_corners: list[Point2D], _other_corners: list[Point2D]) -> float:
    """Return the length over which the edges of two outlines lie on each other. A shared corner has none."""
    shared_length = 0.0
    for start, end in zip(_corners, [*_corners[1:], _corners[0]], strict=True):
        edge = end - start
        if edge.magnitude <= _OPENING_DISTANCE:
            continue
        along = edge.normalize()
        for other_ends in zip(_other_corners, [*_other_corners[1:], _other_corners[0]], strict=True):
            offsets = [point - start for point in other_ends]
            if any(abs(along.determinant(offset)) > _OPENING_DISTANCE for offset in offsets):
                continue
            first, last = sorted(along.dot(offset) for offset in offsets)
            overlap = min(edge.magnitude, last) - max(0.0, first)
            if overlap > _OPENING_DISTANCE:
                shared_length += overlap
    return shared_length


@dataclass
class PhxPolygonRectangular(PhxPolygon):
    """A rectangular polygon with named corner vertices and edge accessors.

    Extends PhxPolygon with explicit upper-left, lower-left, lower-right, and upper-right
    corner vertices. Corners are ordered counter-clockwise starting from upper-left when
    viewed from outside the surface. Provides width/height properties and edge line segments.

    Attributes:
        vertix_upper_left (PhxVertix | None): The upper-left corner vertex. Default: None.
        vertix_lower_left (PhxVertix | None): The lower-left corner vertex. Default: None.
        vertix_lower_right (PhxVertix | None): The lower-right corner vertex. Default: None.
        vertix_upper_right (PhxVertix | None): The upper-right corner vertex. Default: None.
    """

    vertix_upper_left: PhxVertix | None = field(init=False, default=None)
    vertix_lower_left: PhxVertix | None = field(init=False, default=None)
    vertix_lower_right: PhxVertix | None = field(init=False, default=None)
    vertix_upper_right: PhxVertix | None = field(init=False, default=None)

    VERTEX_ORDER = [
        "vertix_upper_left",
        "vertix_lower_left",
        "vertix_lower_right",
        "vertix_upper_right",
    ]

    def __post_init__(self):
        super().__post_init__()

    @property
    def edge_top(self) -> PhxLineSegment:
        """Returns the PhxLineSegment representing the 'Top' side of the Polygon (viewed from outside)."""
        if not self.vertix_upper_right or not self.vertix_upper_left:
            raise PolygonEdgeError(self, "top")
        return PhxLineSegment(self.vertix_upper_right, self.vertix_upper_left)

    @property
    def edge_left(self) -> PhxLineSegment:
        """Returns the PhxLineSegment representing the 'Left' side of the Polygon (viewed from outside)."""
        if not self.vertix_upper_left or not self.vertix_lower_left:
            raise PolygonEdgeError(self, "left")
        return PhxLineSegment(self.vertix_upper_left, self.vertix_lower_left)

    @property
    def edge_bottom(self) -> PhxLineSegment:
        """Returns the PhxLineSegment representing the 'Bottom' side of the Polygon (viewed from outside)."""
        if not self.vertix_lower_left or not self.vertix_lower_right:
            raise PolygonEdgeError(self, "bottom")
        return PhxLineSegment(self.vertix_lower_left, self.vertix_lower_right)

    @property
    def edge_right(self) -> PhxLineSegment:
        """Returns the PhxLineSegment representing the 'Right' side of the Polygon (viewed from outside)."""
        if not self.vertix_lower_right or not self.vertix_upper_right:
            raise PolygonEdgeError(self, "right")
        return PhxLineSegment(self.vertix_lower_right, self.vertix_upper_right)

    @property
    def width(self) -> float:
        """The width of the rectangular polygon (top edge length)."""
        return self.edge_top.length

    @property
    def height(self) -> float:
        """The height of the rectangular polygon (left edge length)."""
        return self.edge_left.length

    def add_vertix(self, _phx_vertix: PhxVertix) -> None:
        pass

    @property
    def vertices(self) -> list[PhxVertix]:
        """Return a List of the PhxPolygonRectangle Vertices (counter-clockwise from upper-left)."""
        corner_vertices = [getattr(self, v) for v in self.VERTEX_ORDER]
        # filter out any 'None' vertices
        return [v for v in corner_vertices if v]

    def set_vertex(self, _phx_vertix: PhxVertix, index: int):
        """Set a vertex at a specific index, and forget the kept center."""
        vert_name = self.VERTEX_ORDER[index]
        setattr(self, vert_name, _phx_vertix)
        self._center = None

    @property
    def area(self) -> float:
        """Returns the area of the rectangular surface."""
        return self.width * self.height

    def perimeter_length(self) -> float:
        """Calculate the total perimeter length of the polygon."""
        return (2 * self.width) + (2 * self.height)


@dataclass
class PhxGraphics3D:
    """A collection of 3D polygons representing the geometry of a building component.

    Provides methods for adding, querying, and accessing the polygons and their vertices.

    Attributes:
        polygons (list[PhxPolygon]): The polygons in this collection. Default: [].
    """

    polygons: list[PhxPolygon] = field(default_factory=list)

    @property
    def vertices(self) -> list[PhxVertix]:
        """Returns a sorted list with all of the unique vertix objects of all the polygons in the collection."""
        return sorted(
            {vertix for polygon in self.polygons for vertix in polygon.vertices},
            key=lambda _: _.id_num,
        )

    def add_polygons(self, _polygons: Collection[PhxPolygon] | PhxPolygon) -> None:
        """Adds a new Polygon object to the collection"""

        if not isinstance(_polygons, Collection):
            _polygons = [_polygons]

        for polygon in _polygons:
            self.polygons.append(polygon)

    def get_polygons_by_id(self, _ids: Collection[int]) -> list[PhxPolygon]:
        """Returns a sorted list of polygons in the collection matching the IDs supplied.

        Arguments:
        ----------
            * _ids: (Collection[int]): A collection of one or more id_nums to look for.

        Returns:
        --------
            * List[PhxPolygon]: A sorted (by display_name) list of all the
                polygons with matching id_nums.
        """

        if not isinstance(_ids, Collection):
            _ids = {_ids}

        return sorted([p for p in self.polygons if p.id_num in _ids], key=lambda _: _.display_name)

    def __bool__(self) -> bool:
        return bool(self.polygons)
