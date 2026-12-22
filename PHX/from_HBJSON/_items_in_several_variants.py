# -*- Python Version: 3.10 -*-

"""One warning per conversion for items which more than one certified Variant counts in full."""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from typing import Any

from honeybee import room
from honeybee_ph.foundations import foundations_for_rooms
from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection

from PHX.from_HBJSON.create_hvac import installed_exhaust_vent_devices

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


def warn_of_items_in_several_variants(_certified_room_groups: Iterable[Sequence[room.Room]]) -> None:
    """Log one warning naming the items which more than one certified Variant counts in full.

    Certified Building Segments may be alternative versions of one building, where each version should
    count the item, or parts of one building, where that counts it twice. PHX cannot tell which.

    Arguments:
    ----------
        * _certified_room_groups (Iterable[Sequence[room.Room]]): The HB Rooms of each
            certified Building Segment.
    """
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

    def listed(_names: list[str]) -> str:
        more = f" and {len(_names) - _NAMES_SHOWN} more" if len(_names) > _NAMES_SHOWN else ""
        return ", ".join(f"'{name}'" for name in _names[:_NAMES_SHOWN]) + more

    logger.warning(
        f"Building Segments {', '.join(repr(segment_names[i]) for i in sorted(sharing))} share items, which count "
        "in full in the case of each segment that has them: "
        + "; ".join(f"{kind} {listed(list(names.values()))}" for kind, names in shared.items())
        + ". This is right for alternative versions of one building. If the segments are parts of one building, "
        "assign each item to the HB Rooms of one segment only."
    )
