# -*- Python Version: 3.10 -*-

"""Read-only Ventilation Room projections for WUFI-Passive and METr exports."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum
from typing import cast

from PHX.model.building import PhxZone
from PHX.model.schedules.ventilation import (
    VENT_PATTERN_DECIMALS,
    PhxScheduleVentilation,
    Vent_OperatingPeriod,
    Vent_UtilPeriods,
)
from PHX.model.spaces import PhxSpace, area_weighted_clear_height, spaces_are_not_addable

logger = logging.getLogger(__name__)

# -- A difference in average speed that the rounding of the exported speeds can cause.
SPEED_TOLERANCE = 0.01


@dataclass(frozen=True)
class VentilationRoom:
    """A read-only Ventilation Room row derived from one or more Spaces.

    Attributes:
        display_name (str): Name written for the Ventilation Room.
        wufi_type (int): WUFI-Passive room-type code.
        quantity (int): Number of identical Ventilation Rooms represented by the row. A merged row is always 1.
        weighted_floor_area (float): iCFA/TFA-weighted floor area of one Ventilation Room in m2.
        clear_height (float): Area-weighted clear height in m.
        flow_supply (float): Supply airflow rate of one Ventilation Room in m3/h.
        flow_extract (float): Extract airflow rate of one Ventilation Room in m3/h.
        ventilation_pattern_id_num (int): ID Number of the Ventilation Utilization Pattern.
        ventilator_id_num (int | None): ID Number of the assigned Ventilator, or None when unassigned.
    """

    display_name: str
    wufi_type: int
    quantity: int
    weighted_floor_area: float
    clear_height: float
    flow_supply: float
    flow_extract: float
    ventilation_pattern_id_num: int
    ventilator_id_num: int | None


@dataclass(frozen=True)
class _VentilationRoomMergeState:
    """Values needed to reproduce the pairwise ``PhxSpace.__add__`` fold."""

    display_name: str
    vent_unit_display_name: str
    wufi_type: int
    quantity: int
    floor_area: float
    weighted_floor_area: float
    clear_height: float
    flow_supply: float
    flow_extract: float
    vent_unit_id_num: int | None


def _merge_state_from_space(_space: PhxSpace) -> _VentilationRoomMergeState:
    return _VentilationRoomMergeState(
        display_name=_space.display_name,
        vent_unit_display_name=_space.vent_unit_display_name,
        wufi_type=_space.wufi_type,
        quantity=_space.quantity,
        floor_area=_space.floor_area,
        weighted_floor_area=_space.weighted_floor_area or 0.0,
        clear_height=_space.clear_height,
        flow_supply=_space.ventilation.load.flow_supply,
        flow_extract=_space.ventilation.load.flow_extract,
        vent_unit_id_num=_space.vent_unit_id_num,
    )


def _merge_space_into_state(_state: _VentilationRoomMergeState, _space: PhxSpace) -> _VentilationRoomMergeState:
    # -- The merge state carries the attribute names these Space helpers read, so it stands in for a PhxSpace.
    state_as_space = cast(PhxSpace, _state)
    if spaces_are_not_addable(state_as_space, _space):
        raise ValueError(f"Space {_state.display_name} cannot be added to space {_space.display_name}.")

    # -- Areas and flows are those of one room. After the first merge the state is one room with the totals.
    n, m = _state.quantity, _space.quantity
    load = _space.ventilation.load
    return _VentilationRoomMergeState(
        display_name=_state.vent_unit_display_name,
        vent_unit_display_name=_state.vent_unit_display_name,
        wufi_type=_state.wufi_type,
        quantity=1,
        floor_area=n * _state.floor_area + m * _space.floor_area,
        weighted_floor_area=n * _state.weighted_floor_area + m * (_space.weighted_floor_area or 0.0),
        clear_height=area_weighted_clear_height(state_as_space, _space),
        flow_supply=n * _state.flow_supply + m * load.flow_supply,
        flow_extract=n * _state.flow_extract + m * load.flow_extract,
        vent_unit_id_num=_state.vent_unit_id_num,
    )


def _room_from_space(_space: PhxSpace, _display_name: str) -> VentilationRoom:
    return VentilationRoom(
        display_name=_display_name,
        wufi_type=_space.wufi_type,
        quantity=_space.quantity,
        weighted_floor_area=_space.weighted_floor_area or 0.0,
        clear_height=_space.clear_height,
        flow_supply=_space.ventilation.load.flow_supply,
        flow_extract=_space.ventilation.load.flow_extract,
        ventilation_pattern_id_num=_space.ventilation.schedule.id_num,
        ventilator_id_num=_space.vent_unit_id_num,
    )


def _room_from_merge_state(_state: _VentilationRoomMergeState, _ventilation_pattern_id_num: int) -> VentilationRoom:
    return VentilationRoom(
        display_name=_state.display_name,
        wufi_type=_state.wufi_type,
        quantity=_state.quantity,
        weighted_floor_area=_state.weighted_floor_area,
        clear_height=_state.clear_height,
        flow_supply=_state.flow_supply,
        flow_extract=_state.flow_extract,
        ventilation_pattern_id_num=_ventilation_pattern_id_num,
        ventilator_id_num=_state.vent_unit_id_num,
    )


@dataclass(frozen=True)
class VentilationOperation:
    """The operating values of a ventilation Utilization Pattern, without an ID Number."""

    operating_days: float
    operating_weeks: float
    operating_periods: Vent_UtilPeriods

    @property
    def exported_values(self) -> tuple[float, ...]:
        return (float(self.operating_days), float(self.operating_weeks), *self.operating_periods.exported_values)


def _row_airflow(_space: PhxSpace) -> float:
    """Return the airflow of all the rooms the Space stands for. Transfer air is not exported."""
    return _space.quantity * (_space.ventilation.load.flow_supply + _space.ventilation.load.flow_extract)


def _weighted_mean(_values: Sequence[float], _weights: Sequence[float]) -> float:
    """Return the weighted mean, or 0.0 without any weight. The order of the values makes no difference."""
    total = fsum(_weights)
    return fsum(v * w for v, w in zip(_values, _weights, strict=True)) / total if total else 0.0


def _average_speed(_pattern: PhxScheduleVentilation) -> float:
    """Return the average speed over the whole year, as a fraction of the design airflow."""
    values = _pattern.operating_periods.values
    airflow_hours = fsum(speed * hours for speed, hours in zip(values[:4], values[4:], strict=True))
    return airflow_hours * _pattern.operating_days * _pattern.operating_weeks / (24 * 365)


def _spaces_that_set_the_pattern(_spaces: Sequence[PhxSpace]) -> Sequence[PhxSpace]:
    """Return the Spaces with supply or extract air, or all of them if none has any."""
    return [space for space in _spaces if _row_airflow(space)] or _spaces


def average_ventilation_operation(_spaces: Sequence[PhxSpace]) -> VentilationOperation | None:
    """Return the airflow-weighted average of the ventilation patterns of Spaces that share a ventilator.

    Each of the four periods gets the average hours, and the speed that keeps the airflow of that period, so the
    average airflow of the Spaces together stays the same. The average has the most operating days and weeks of any
    of the patterns, and lower speeds for the patterns with fewer. The order of the Spaces makes no difference.

    Arguments:
    ----------
        * _spaces (Sequence[PhxSpace]): The Spaces to merge into one Ventilation Room.

    Returns:
    --------
        * (VentilationOperation | None): The average, or None if the Spaces all have the same exported pattern.
    """
    spaces = _spaces_that_set_the_pattern(_spaces)
    patterns = [space.ventilation.schedule for space in spaces]
    if len({pattern.exported_values for pattern in patterns}) == 1:
        return None

    airflows = [_row_airflow(space) for space in spaces]
    days = max(pattern.operating_days for pattern in patterns)
    weeks = max(pattern.operating_weeks for pattern in patterns)
    time = days * weeks
    shares = [p.operating_days * p.operating_weeks / time if time else 0.0 for p in patterns]

    def average_period(_name: str) -> Vent_OperatingPeriod:
        periods = [getattr(pattern.operating_periods, _name) for pattern in patterns]
        hours = [period.period_operating_hours for period in periods]
        speeds = [period.period_operation_speed * share for period, share in zip(periods, shares, strict=True)]
        return Vent_OperatingPeriod(
            period_operating_hours=_weighted_mean(hours, airflows),
            period_operation_speed=_weighted_mean(speeds, [h * q for h, q in zip(hours, airflows, strict=True)]),
        )

    average = Vent_UtilPeriods(*(average_period(name) for name in ("high", "standard", "basic", "minimum")))
    average.force_max_hours(round(fsum(average.values[4:]), VENT_PATTERN_DECIMALS))
    return VentilationOperation(days, weeks, average)


def _merged_pattern_id_num(_zone: PhxZone, _spaces: Sequence[PhxSpace]) -> int:
    """Return the ID Number of the pattern for the merged Spaces. Warn if their airflow is not kept."""
    spaces = _spaces_that_set_the_pattern(_spaces)
    average = average_ventilation_operation(spaces)
    if average is None:
        return min(space.ventilation.schedule.id_num for space in spaces)

    first = spaces[0]
    ventilator = "without a ventilator" if first.vent_unit_id_num is None else f"on '{first.vent_unit_display_name}'"
    group = f"The Spaces {ventilator} in zone '{_zone.display_name}'"
    for pattern in _zone.merged_ventilation_patterns:
        if pattern.exported_values == average.exported_values:
            break
    else:
        lowest = min((space.ventilation.schedule for space in spaces), key=lambda pattern: pattern.id_num)
        logger.warning(
            f"{group} have different ventilation patterns, and the model has no average of them. Their merged row uses "
            f"the pattern '{lowest.name}' (ID {lowest.id_num}), so its average airflow is not that of the Spaces. Export "
            "without merging the Spaces, or correct the pattern in WUFI or METr."
        )
        return lowest.id_num

    speeds = [_average_speed(space.ventilation.schedule) for space in spaces]
    supplies = [space.quantity * space.ventilation.load.flow_supply for space in spaces]
    extracts = [space.quantity * space.ventilation.load.flow_extract for space in spaces]
    supply, extract = _weighted_mean(speeds, supplies), _weighted_mean(speeds, extracts)
    if any(supplies) and any(extracts) and abs(supply - extract) > SPEED_TOLERANCE:
        logger.warning(
            f"{group} have an average supply airflow of {supply:.0%} and an average extract airflow of {extract:.0%} of "
            f"their design airflows. Their merged row has one pattern for both, with an average of "
            f"{_average_speed(pattern):.0%}. The total airflow is right, but not the supply and the extract airflow. "
            "Export without merging the Spaces to keep both."
        )
    return pattern.id_num


def ventilation_rooms(_zone: PhxZone) -> list[VentilationRoom]:
    """Return read-only Ventilation Rooms derived from a Zone's ventilated Spaces.

    Arguments:
    ----------
        * _zone (PhxZone): The source Zone. When ``merge_spaces_by_erv`` is true,
            its Spaces are merged by Ventilation Assignment.

    Returns:
    --------
        * list[VentilationRoom]: One record per ventilated Space, or one per
            Ventilation Assignment when merging. A merged record has a quantity of 1 and the area and
            airflow of every room its Spaces stand for (their quantity). It has the common ventilation
            pattern of its Spaces, or their average from ``merged_ventilation_patterns``.
    """
    if not _zone.merge_spaces_by_erv:
        return [_room_from_space(space, space.display_name) for space in _zone.ventilated_spaces]

    rooms: list[VentilationRoom] = []
    for space_group in _zone.ventilated_spaces_grouped_by_erv:
        if len(space_group) == 1:
            space = space_group[0]
            rooms.append(_room_from_space(space, space.vent_unit_display_name))
            continue

        state = _merge_state_from_space(space_group[0])
        for space in space_group[1:]:
            state = _merge_space_into_state(state, space)
        rooms.append(_room_from_merge_state(state, _merged_pattern_id_num(_zone, space_group)))

    return sorted(rooms, key=lambda room: room.display_name)
