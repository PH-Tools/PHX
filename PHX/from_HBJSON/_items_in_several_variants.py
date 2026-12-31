# -*- Python Version: 3.10 -*-

"""Warnings, one each per conversion, for items on several certified Variants, moved Spaces and repeated Spaces."""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Iterator, Sequence
from typing import Any

from honeybee import room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.foundations import foundations_for_rooms
from honeybee_ph.properties.room import get_ph_prop_from_room
from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection

from PHX.from_HBJSON.create_hvac import installed_exhaust_vent_devices
from PHX.model.refusal import ModelRefusedError

logger = logging.getLogger(__name__)

_NAMES_SHOWN = 3


def _items_counted_in_full(_hb_rooms: Sequence[room.Room]) -> Iterator[tuple[str, Any, str]]:
    """Yield (kind, item, identifier) for each amount one Variant counts in full.

    A system is named once for each of its ducts, or its tanks and pipes, by their identifiers: an edited copy
    of a system still shares those. Heaters and Heat Pump Systems are left out, since they cover a fraction of
    each Variant's own load, and so is a Ventilation System without ducts, which serves each Variant's own Spaces.
    """
    for thermal_bridge in ThermalBridgeCollection.for_rooms(_hb_rooms).values():
        yield "Thermal Bridges", thermal_bridge, thermal_bridge.identifier
    for foundation in foundations_for_rooms(_hb_rooms):
        yield "Foundations", foundation, foundation.identifier
    for hb_room in _hb_rooms:
        ph_hvac = getattr(hb_room.properties, "ph_hvac", None)
        if ph_hvac is None:
            continue
        if system := ph_hvac.ventilation_system:
            for duct in [*system.supply_ducting, *system.exhaust_ducting]:
                yield "Ventilation Systems (ducts)", system, duct.identifier
        if system := ph_hvac.hot_water_system:
            tanks = [tank for tank in system.tanks if tank]
            for part in [*tanks, *system.distribution_piping, *system.recirc_piping]:
                yield "Hot Water Systems", system, part.identifier
            # -- Tap points and a pipe length may also be typed in, with nothing drawn
            if system.number_tap_points or getattr(system.piping_method, "length_m", None) is not None:
                yield "Hot Water Systems", system, system.identifier
        for kind, devices in (
            ("Renewable Energy Devices", sorted(ph_hvac.renewable_devices)),
            ("Supportive Devices", sorted(ph_hvac.supportive_devices)),
            ("Exhaust Ventilators", installed_exhaust_vent_devices(ph_hvac)),
        ):
            for device in devices:
                yield kind, device, device.identifier


def _first_few(_names: Sequence[str], _separator: str = ", ") -> str:
    more = f" and {len(_names) - _NAMES_SHOWN} more" if len(_names) > _NAMES_SHOWN else ""
    return _separator.join(_names[:_NAMES_SHOWN]) + more


def _warn_of_spaces_moved_between_segments(
    _certified_room_groups: Sequence[Sequence[room.Room]], _hb_rooms: Sequence[room.Room]
) -> None:
    """Log one warning naming the PH-Spaces whose host HB Room is in another Building Segment.

    `Space.move()` and `add_new_space()` leave a moved Space's host as it was, until an HBJSON round trip. PHX
    reads the HB Room that contains the Space (see `create_variant.from_hb_room`), so its old host's systems
    stay behind.
    """
    # -- A host may be an outdated duplicate, so its segment is read from the Model's HB Room where there is one
    model_rooms = {hb_room.identifier: hb_room for hb_room in _hb_rooms}

    def segment(_hb_room: room.Room) -> BldgSegment:
        return get_ph_prop_from_room(_hb_room).ph_bldg_segment

    def place(_hb_room: room.Room) -> str:
        return f"HB Room '{_hb_room.display_name}' of segment '{segment(_hb_room).display_name}'"

    moved: list[str] = []
    for hb_room in (hb_room for room_group in _certified_room_groups for hb_room in room_group):
        for space in get_ph_prop_from_room(hb_room).spaces:
            host: room.Room | None = space.host
            if host is None:
                continue
            host = model_rooms.get(host.identifier) or host
            if segment(host).identifier != segment(hb_room).identifier:
                moved.append(f"'{space.full_name}' (host {place(host)}, now in {place(hb_room)})")
    if moved:
        logger.warning(
            "Some PH-Spaces have a host HB Room in another Building Segment. They use the HVAC and program of the HB "
            "Room that now contains them, and no longer follow their old host's ventilation system: "
            f"{_first_few(moved, '; ')}. If a Space should keep its old host's system, check that the HB Room that "
            "contains the Space has it too."
        )


def warn_of_repeated_spaces(_certified_room_groups: Sequence[Sequence[room.Room]]) -> None:
    """Log one warning naming every PH-Space with a quantity over 1, since each needs a check by hand.

    Such a Space stands for more rooms than are drawn. The values made from the Spaces count them all, but those of
    the HB Rooms do not. PHX cannot multiply these: an HB Room can hold Spaces with different quantities, and
    nothing says which exterior surfaces the other rooms would have.

    Arguments:
    ----------
        * _certified_room_groups (Sequence[Sequence[room.Room]]): The HB Rooms of each
            certified Building Segment.
    """
    repeated = []
    for room_group in _certified_room_groups:
        for hb_room in room_group:
            for space in get_ph_prop_from_room(hb_room).spaces:
                if not isinstance(space.quantity, (int, float)):
                    raise ModelRefusedError(f"Space '{space.full_name}' needs a number for its quantity.")
                if space.quantity > 1:
                    repeated.append(f"'{space.full_name}' ({space.quantity})")
    if repeated:
        logger.warning(
            "Some PH-Spaces have a quantity over 1, which means more rooms than the model has drawn: "
            f"{', '.join(repeated)}. The calculated floor area (iCFA / TFA), net volume and ventilation count all of "
            "these rooms. The gross volume, Zone occupants, equipment and envelope are those of the HB Rooms as drawn. "
            "Check that they are right for all of the rooms, or draw each room and set the quantity to 1."
        )


def warn_of_items_in_several_variants(
    _certified_room_groups: Sequence[Sequence[room.Room]], _hb_rooms: Sequence[room.Room]
) -> None:
    """Log one warning naming the items which more than one certified Variant counts in full.

    A second warning names the PH-Spaces moved here from another Building Segment.

    Certified Building Segments may be alternative versions of one building, where each version should
    count the item, or parts of one building, where that counts it twice. PHX cannot tell which.

    Arguments:
    ----------
        * _certified_room_groups (Sequence[Sequence[room.Room]]): The HB Rooms of each
            certified Building Segment.
        * _hb_rooms (Sequence[room.Room]): All HB Rooms of the Model, certified or not.
    """
    _warn_of_spaces_moved_between_segments(_certified_room_groups, _hb_rooms)

    first_use: dict[tuple[str, str], tuple[int, Any]] = {}
    shared: dict[str, dict[str, str]] = defaultdict(dict)
    segment_names: dict[int, str] = {}
    sharing: set[int] = set()
    for i, room_group in enumerate(_certified_room_groups):
        segment_names[i] = room_group[0].properties.ph.ph_bldg_segment.display_name
        for kind, item, identifier in _items_counted_in_full(room_group):
            first, first_item = first_use.setdefault((kind, identifier), (i, item))
            if first != i:
                shared[kind].update({x.identifier: x.display_name for x in (first_item, item)})
                sharing |= {first, i}
    if not shared:
        return

    quoted = {kind: [f"'{name}'" for name in names.values()] for kind, names in shared.items()}
    logger.warning(
        f"Building Segments {', '.join(repr(segment_names[i]) for i in sorted(sharing))} share items, which count "
        "in full in the case of each segment that has them: "
        + "; ".join(f"{kind} {_first_few(names)}" for kind, names in quoted.items())
        + ". This is right for alternative versions of one building. If the segments are parts of one building, "
        "assign each item to the HB Rooms of one segment only."
    )
