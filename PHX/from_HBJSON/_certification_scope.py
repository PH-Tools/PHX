# -*- Python Version: 3.10 -*-

"""Single source of truth for Building Segment certification scope and envelope-face predicates."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from honeybee.boundarycondition import Surface
from honeybee.face import Face
from honeybee.room import Room
from honeybee_ph.bldg_segment import group_hb_rooms_by_bldg_segment

from PHX.from_HBJSON._honeybee_ph_refusals import honeybee_ph_refusals
from PHX.model.refusal import ModelRefusedError


def normalize_is_certified(_value: bool | None) -> bool:
    """Normalize a Building Segment ``is_certified`` flag, treating missing or ``None`` as ``True``."""
    return True if _value is None else bool(_value)


def room_segment_is_certified(_hb_room: Room) -> bool:
    """Return a Room's Building Segment certification scope flag, defaulting missing or ``None`` to ``True``."""
    room_ph = getattr(_hb_room.properties, "ph", None)
    if room_ph is None:
        return True
    bldg_seg = getattr(room_ph, "ph_bldg_segment", None)
    if bldg_seg is None:
        return True
    return normalize_is_certified(getattr(bldg_seg, "is_certified", True))


def resolve_room_is_certified(
    _hb_room: Room,
    _room_certification_map: Mapping[str, bool | None] | None = None,
) -> bool:
    """Resolve whether a Room is certified, preferring the pre-validated map when present."""
    if _room_certification_map and _hb_room.identifier in _room_certification_map:
        return normalize_is_certified(_room_certification_map[_hb_room.identifier])
    return room_segment_is_certified(_hb_room)


def resolve_room_certification_map(_hb_rooms: Sequence[Room]) -> dict[str, bool]:
    """Resolve Building Segment certification scope once per Segment identifier.

    Missing or ``None`` flags normalize to ``True`` (certified). Raises ``ValueError`` if
    Rooms sharing the same Building Segment identifier disagree after normalization.
    """
    flags_by_segment: dict[str, set[bool]] = defaultdict(set)
    segment_by_room: dict[str, str | None] = {}
    for rm in _hb_rooms:
        room_ph = getattr(rm.properties, "ph", None)
        bldg_seg = getattr(room_ph, "ph_bldg_segment", None) if room_ph is not None else None
        seg_id = getattr(bldg_seg, "identifier", None) if bldg_seg is not None else None
        segment_by_room[rm.identifier] = seg_id
        if seg_id is not None:
            flags_by_segment[seg_id].add(room_segment_is_certified(rm))

    resolved: dict[str, bool] = {}
    for seg_id, flags in flags_by_segment.items():
        if len(flags) > 1:
            raise ModelRefusedError(
                f"Conflicting is_certified flags {sorted(flags, key=str)} on Building Segment '{seg_id}'"
            )
        resolved[seg_id] = next(iter(flags))

    return {
        rm.identifier: (
            resolved[seg_id]
            if (seg_id := segment_by_room[rm.identifier]) is not None
            else room_segment_is_certified(rm)
        )
        for rm in _hb_rooms
    }


def sort_hb_rooms_by_bldg_segment(_hb_rooms: Sequence[Room]) -> list[list[Room]]:
    """Return groups of Honeybee Rooms partitioned by ``properties.ph.ph_bldg_segment.identifier``.

    Groups follow the order the Rooms first use each segment. Raises ``ValueError`` if two
    different Building Segments share an identifier, before either one is chosen.

    Arguments:
    ----------
        * _hb_rooms (Sequence[Room]): The Honeybee Rooms to sort into Building Segment groups.

    Returns:
    --------
        * (list[list[Room]]): Groups of Honeybee Rooms, one list per Building Segment.
    """
    return [rooms for _, rooms in group_hb_rooms_by_bldg_segment(_hb_rooms)]


def check_unique_room_identifiers(_hb_rooms: Sequence[Room]) -> None:
    """Raise ``ValueError`` if two Honeybee Rooms share an identifier.

    Certification scope, Surface boundaries and Thermal Bridge ownership are all keyed by the
    HB Room identifier, so a repeated one would let one Room silently stand in for the other.
    """
    repeated = sorted(room_id for room_id, count in Counter(rm.identifier for rm in _hb_rooms).items() if count > 1)
    if repeated:
        raise ModelRefusedError(
            "HB Room identifiers must be unique, but these are used more than once: {}. Copies of an HB Room "
            "need their own identifier: give each copy a prefix (HB Move or Room.add_prefix), or feed each HB "
            "Room to Bldg Segment only once.".format(", ".join(f"'{rid}'" for rid in repeated))
        )


def _surface_neighbor_room_id(_hb_face: Face) -> str | None:
    """Return the adjacent Room identifier for a ``Surface`` Face, or ``None``."""
    bc = _hb_face.boundary_condition
    if not isinstance(bc, Surface):
        return None
    bc_objects = getattr(bc, "boundary_condition_objects", None)
    if not bc_objects:
        return None
    return bc_objects[-1]


def is_intra_segment_surface(_hb_face: Face, _segment_room_ids: Collection[str]) -> bool:
    """Return True when a ``Surface`` Face borders another Room in the same Building Segment."""
    neighbor_id = _surface_neighbor_room_id(_hb_face)
    return neighbor_id is not None and neighbor_id in _segment_room_ids


def face_is_certified_boundary(
    _hb_face: Face,
    _own_certified: bool | None,
    _room_certification_map: Mapping[str, bool | None] | None,
) -> bool:
    """Return True when a ``Surface`` Face borders another certified Building Segment."""
    if not normalize_is_certified(_own_certified) or not _room_certification_map:
        return False
    neighbor_id = _surface_neighbor_room_id(_hb_face)
    if neighbor_id is None or neighbor_id not in _room_certification_map:
        return False
    return normalize_is_certified(_room_certification_map[neighbor_id])


def is_envelope_face(
    _hb_face: Face,
    _segment_room_ids: Collection[str],
    _own_certified: bool | None,
    _room_certification_map: Mapping[str, bool | None] | None,
) -> bool:
    """Return True when a Room's Face belongs to the Variant's gross envelope area (``A_env``).

    Matches ``PhxBuilding.get_total_gross_envelope_area()``: includes ``Outdoors``, ``Ground``,
    ``Adiabatic``, ``PhAdditionalZone``, and cross-Segment ``Surface`` faces bordering
    non-certified Segments (``idEC = -3``); excludes intra-Segment ``Surface`` faces and
    cross-Segment certified ``Surface`` inner partitions (``idEC == idIC``).
    """
    if is_intra_segment_surface(_hb_face, _segment_room_ids):
        return False
    return not face_is_certified_boundary(_hb_face, _own_certified, _room_certification_map)


@dataclass(frozen=True)
class CertificationScope:
    """Validated Building Segment certification partition for one HB-Model conversion.

    Attributes:
        room_certification_map (dict[str, bool]): Resolved ``{room_id: is_certified}`` across all Rooms.
        all_room_groups (list[list[Room]]): Every Building Segment's Room group (used for inter-Segment shading).
        certified_room_groups (list[tuple[int, list[Room]]]): Indexed certified Segment groups (used for Variants).
        certified_rooms (tuple[Room, ...]): Flat certified Rooms in original Model order (used for Project libraries).
    """

    room_certification_map: dict[str, bool]
    all_room_groups: list[list[Room]]
    certified_room_groups: list[tuple[int, list[Room]]]
    certified_rooms: tuple[Room, ...]

    @classmethod
    def from_hb_rooms(cls, _hb_rooms: Sequence[Room]) -> CertificationScope:
        """Validate the Rooms and their Building Segments, then partition certified vs. non-certified Segments.

        Refuses repeated HB Room identifiers and two different Building Segments under one
        identifier before building the map, so no Room or segment copy silently wins.
        """
        check_unique_room_identifiers(_hb_rooms)
        with honeybee_ph_refusals():
            segment_groups = group_hb_rooms_by_bldg_segment(_hb_rooms)
        all_room_groups = [rooms for _, rooms in segment_groups]
        room_certification_map = {
            rm.identifier: normalize_is_certified(segment.is_certified)
            for segment, rooms in segment_groups
            for rm in rooms
        }
        certified_room_groups = [
            (group_idx, room_group)
            for group_idx, room_group in enumerate(all_room_groups)
            if room_certification_map[room_group[0].identifier]
        ]
        if _hb_rooms and not certified_room_groups:
            raise ModelRefusedError(
                "HBJSON model has no certified Building Segments; at least one Segment with "
                "is_certified=True is required to create a Variant."
            )
        certified_rooms = tuple(rm for rm in _hb_rooms if room_certification_map[rm.identifier])
        return cls(
            room_certification_map=room_certification_map,
            all_room_groups=all_room_groups,
            certified_room_groups=certified_room_groups,
            certified_rooms=certified_rooms,
        )
