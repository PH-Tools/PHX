# -*- Python Version: 3.10 -*-

"""The three custom area groups of the PHPP 'Areas' worksheet (12 to 14), given out by what a model needs."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from PHX.model.building import AttachedZoneFactors, PhxZone
from PHX.model.components import PhxComponentAperture, PhxComponentOpaque
from PHX.model.enums.building import ZoneType
from PHX.model.refusal import ModelRefusedError
from PHX.PHPP.phpp_model.areas_surface import phpp_group_number

# -- The temperature zone that an attached Zone gets in each group. PHPP finds the reduction factors by this letter,
# -- but 'Verification' multiplies each group with the factors in its own row. So a group takes the letter of its row.
ATTACHED_ZONE_LETTERS = {12: "X", 13: "Y", 14: "Z"}

# -- "A" is outdoor air, and "B" is the ground.
OUTDOOR_AIR_GROUP, GROUND_ROOF_GROUP = 12, 14
DEFAULT_GROUPS = {
    12: ("A", "Exposed / attached zone (ambient)"),
    13: ("A", "Floor over uncond. zone"),
    14: ("B", "Underground roof / ceiling"),
}

_MAX_NAMES_IN_MESSAGE = 3


class CustomAreaGroup(NamedTuple):
    """One custom area group, as this export uses it. Only the group of an attached Zone has reduction factors."""

    number: int
    temp_zone: str
    description: str
    factors: AttachedZoneFactors | None = None


def _describe_zone(_zone: PhxZone) -> str:
    return f"the attached Zone '{_zone.display_name}'" if _zone.display_name else "an attached Zone without a name"


def attached_zones_by_component(
    _components: Iterable[PhxComponentOpaque | PhxComponentAperture], _zones: Iterable[PhxZone]
) -> dict[int, PhxZone]:
    """Return the attached Zone on the outer side of each Component that has one, by Component 'id()'.

    The exposure of a Component can also name a heated Zone, or no Zone at all.
    """
    attached = {zone.id_num: zone for zone in _zones if zone.zone_type == ZoneType.ATTACHED}
    return {
        id(component): zone for component in _components if (zone := attached.get(component.exposure_exterior.value))
    }


def assign_custom_groups(
    _components: Sequence[PhxComponentOpaque], _zones: Sequence[PhxZone]
) -> dict[int, CustomAreaGroup]:
    """Return the custom group of each Component that needs one, by Component 'id()'.

    Without a surface towards an attached Zone, these are the 'DEFAULT_GROUPS'. With one, floors over outdoor air
    take group 12, roofs in the ground take group 14, and each attached Zone takes one of the groups that are left.
    Raises ModelRefusedError if that needs more than three groups, or if a reduction factor is not a number.

    Arguments:
    ----------
        * _components (Sequence[PhxComponentOpaque]): The opaque Components of one Variant.
        * _zones (Sequence[PhxZone]): The Zones of the same Variant. Leave out the attached ones for a PHPP that
            has no reduction factors for them.
    """
    components = [c for c in _components if c.polygons and not c.is_inner_partition]
    zone_of = attached_zones_by_component(components, _zones)
    default_number = {id(component): phpp_group_number(component) for component in components}
    in_default_group = {
        key: number for key, number in default_number.items() if number in DEFAULT_GROUPS and key not in zone_of
    }
    if not zone_of:
        return {key: CustomAreaGroup(number, *DEFAULT_GROUPS[number]) for key, number in in_default_group.items()}

    ground_roof = CustomAreaGroup(GROUND_ROOF_GROUP, *DEFAULT_GROUPS[GROUND_ROOF_GROUP])
    outdoor_air = CustomAreaGroup(OUTDOOR_AIR_GROUP, "A", "Exposed to outdoor air")
    groups = {
        key: ground_roof if number == GROUND_ROOF_GROUP else outdoor_air for key, number in in_default_group.items()
    }

    facing = {id(zone) for zone in zone_of.values()}
    zones = [zone for zone in _zones if id(zone) in facing]
    taken = {group.number for group in groups.values()}
    free = [number for number in ATTACHED_ZONE_LETTERS if number not in taken]
    if len(zones) > len(free):
        needs = [_describe_zone(zone) for zone in zones]
        for group, need in (
            (outdoor_air, "floors or similar surfaces to outdoor air"),
            (ground_roof, "roofs in the ground"),
        ):
            if group.number in taken:
                names = [
                    f"'{polygon.display_name}'"
                    for component in components
                    if groups.get(id(component)) == group
                    for polygon in component.polygons
                ]
                more = ", ..." if len(names) > _MAX_NAMES_IN_MESSAGE else ""
                needs.append(f"{need} ({', '.join(names[:_MAX_NAMES_IN_MESSAGE])}{more})")
        raise ModelRefusedError(
            f"PHPP has {len(ATTACHED_ZONE_LETTERS)} area groups for surfaces with a temperature zone of their own, but "
            f"this model needs {len(needs)}: {'; '.join(needs)}. Nothing was written to the workbook. If some attached "
            "Zones have the same conditions, please make them one Zone in the model, then export again."
        )

    for zone in zones:
        for kind, factor in zone.attached_zone_factors._asdict().items():
            if not isinstance(factor, (int, float)) or not math.isfinite(factor):
                raise ModelRefusedError(
                    f"The {kind.replace('_', ' ')} reduction factor of {_describe_zone(zone)} is not a number: "
                    f"{factor!r}. Nothing was written to the workbook. Please correct it in the model."
                )

    group_of_zone = {
        id(zone): CustomAreaGroup(
            number,
            ATTACHED_ZONE_LETTERS[number],
            f"'{zone.display_name or f'Attached zone {ATTACHED_ZONE_LETTERS[number]}'}",
            zone.attached_zone_factors,
        )
        for zone, number in zip(zones, free, strict=False)
    }
    return groups | {key: group_of_zone[id(zone)] for key, zone in zone_of.items()}
