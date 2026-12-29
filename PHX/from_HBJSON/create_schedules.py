# -*- Python Version: 3.10 -*-

"""Functions used to create Project elements from the Honeybee-Model"""

import math
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from typing import TypeAlias

from honeybee import model, room
from honeybee_energy.lib.scheduletypelimits import schedule_type_limit_by_identifier
from honeybee_energy.schedule import ruleset as hbe_ruleset
from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
from honeybee_energy_ph.properties import ruleset as phx_ruleset
from honeybee_ph_utils.schedules import FourPartSched, SchedItem
from honeybee_ph_utils.ventilation import (
    hb_room_peak_ventilation_airflow_by_occupancy,
    hb_room_peak_ventilation_airflow_by_zone,
)

from PHX.from_HBJSON._type_utils import (
    MissingEnergyPropertiesError,
    get_lighting_schedule,
    get_people_schedule,
    get_room_energy_properties,
    get_ventilation_schedule,
)
from PHX.from_HBJSON.create_process_loads import annual_full_load_hours, fixed_interval_year, schedule_timestep
from PHX.model import project
from PHX.model.schedules import lighting, occupancy, ventilation
from PHX.model.ventilation_rooms import average_ventilation_operation

# -- Utilization Pattern used by Rooms whose Program has no HB Ventilation load.
DEFAULT_VENT_PATTERN_IDENTIFIER = "__phx_default_constant_ventilation__"

# -- Hours over 24 that are not an error, as in honeybee-ph's 'validate_operating_period_hours'.
PERIOD_HOURS_TOLERANCE = 0.001

# -- Decimal places that remove float errors, so that Rooms with equal inputs get equal results.
FLOAT_NOISE_DECIMALS = 10

VentPeriodValues: TypeAlias = tuple[float, ...]
ValuePairCounts: TypeAlias = Counter[tuple[float, float]]
ValuePairCache: TypeAlias = dict[tuple[int, int], ValuePairCounts]


def _build_default_vent_pattern() -> ventilation.PhxScheduleVentilation:
    """Return a constant full-speed (24 h at 100%) ventilation Utilization Pattern."""
    new_phx_vent_schedule = ventilation.PhxScheduleVentilation()
    new_phx_vent_schedule.identifier = DEFAULT_VENT_PATTERN_IDENTIFIER
    new_phx_vent_schedule.name = "default_constant_ventilation"
    new_phx_vent_schedule.operating_periods.high.period_operating_hours = 24.0
    new_phx_vent_schedule.operating_periods.high.period_operation_speed = 1.0
    return new_phx_vent_schedule


# -- Utilization Pattern used by Rooms with no HB People load (their Spaces carry zero occupancy).
DEFAULT_OCC_PATTERN_IDENTIFIER = "__phx_default_constant_occupancy__"


def _build_default_occupancy_pattern() -> occupancy.PhxScheduleOccupancy:
    """Return a constant (24 h, 365 days, 100%) occupancy Utilization Pattern."""
    new_phx_occ_schedule = occupancy.PhxScheduleOccupancy()
    new_phx_occ_schedule.identifier = DEFAULT_OCC_PATTERN_IDENTIFIER
    new_phx_occ_schedule.display_name = "default_constant_occupancy"
    new_phx_occ_schedule.annual_utilization_factor = 1.0
    return new_phx_occ_schedule


def _has_ph_operating_periods(_schedule: hbe_ruleset.ScheduleRuleset | ScheduleFixedInterval) -> bool:
    """Return True when the schedule has PH operating periods. A ScheduleFixedInterval has no PH properties."""
    schedule_prop_ph: phx_ruleset.ScheduleRulesetPhProperties | None = getattr(_schedule.properties, "ph", None)
    return schedule_prop_ph is not None and bool(schedule_prop_ph.daily_operating_periods)


def _room_has_ph_style_ventilation(_hb_room: room.Room) -> bool:
    """Returns True if the HB Room has detailed PH-Style ventilation schedule
        information, False if not.

    Arguments:
    ----------
        * _hb_room (room.Room): The Honeybee Room to look at.

    Returns:
    --------
        * (bool):
    """

    # -------------------------------------------------------------------------
    # -- Honeybee-Energy data might not be there...
    try:
        hbe_vent_sched = get_ventilation_schedule(_hb_room)
    except MissingEnergyPropertiesError:
        # No Honeybee-Energy Room Properties or Ventilation Schedule
        return False

    return _has_ph_operating_periods(hbe_vent_sched)


def check_ph_style_ventilation_hours(_hb_rooms: Iterable[room.Room]) -> None:
    """Refuse a PH-style ventilation schedule whose standard, basic and minimum periods are more than 24 h/day.

    High speed gets the rest of the 24 h, which would be a negative number of hours.

    Arguments:
    ----------
        * _hb_rooms (Iterable[room.Room]): The HB Rooms to check.
    """
    for hb_room in _hb_rooms:
        if not _room_has_ph_style_ventilation(hb_room):
            continue
        schedule = get_ventilation_schedule(hb_room)
        periods = schedule.properties.ph.daily_operating_periods  # type: ignore
        hours = {period.name: period.operation_hours for period in periods}
        lower_periods = {name: hours[name] for name in ("standard", "basic", "minimum") if name in hours}
        total = sum(lower_periods.values())
        if total > 24.0 + PERIOD_HOURS_TOLERANCE:
            parts = ", ".join(f"{name} {value:g} h" for name, value in lower_periods.items())
            raise ValueError(
                f"The periods of the ventilation schedule '{schedule.display_name}' ({schedule.identifier}) on "
                f"HB Room '{hb_room.display_name}' add up to {total:g} h/day, without high speed: {parts}. "
                "A day has 24 h, and high speed gets the hours that are left: reduce the hours of these periods."
            )


def _room_has_ph_style_occupancy(_hb_room: room.Room) -> bool:
    """Return True when the Room's occupancy schedule has PH operating periods."""
    try:
        hbe_schedule = get_people_schedule(_hb_room)
    except MissingEnergyPropertiesError:
        return False

    return _has_ph_operating_periods(hbe_schedule)


def _room_has_ph_style_lighting(_hb_room: room.Room) -> bool:
    """Return True when the Room's lighting schedule has PH operating periods."""
    try:
        hbe_schedule = get_lighting_schedule(_hb_room)
    except MissingEnergyPropertiesError:
        return False

    return _has_ph_operating_periods(hbe_schedule)


def _annual_values(_schedule: hbe_ruleset.ScheduleRuleset | ScheduleFixedInterval, _timestep: int) -> list[float]:
    """Return the values of a 365-day year at a timestep that is a multiple of the schedule's own."""
    if not isinstance(_schedule, ScheduleFixedInterval):
        values = list(_schedule.values(timestep=_timestep))
        if all(_day.interpolate for _day in _schedule.typical_day_schedules):
            # -- Honeybee reads an interpolated ScheduleDay one value early. Line up
            # -- each day with a ScheduleFixedInterval.
            _per_day = 24 * _timestep
            _days = [values[_i : _i + _per_day] for _i in range(0, len(values), _per_day)]
            values = [_value for _day in _days for _value in _day[-1:] + _day[:-1]]
        return values

    year = fixed_interval_year(_schedule)
    steps = _timestep // _schedule.timestep
    if _schedule.interpolate:
        next_values = year[1:] + year[:1]
        values = [a + (b - a) * i / steps for a, b in zip(year, next_values, strict=True) for i in range(steps)]
    else:
        values = [value for value in year for _ in range(steps)]
    if _schedule.is_leap_year:
        del values[59 * 24 * _timestep : 60 * 24 * _timestep]  # -- 29 February
    return values


def _count_value_pairs(
    _vent_schedule: hbe_ruleset.ScheduleRuleset | ScheduleFixedInterval,
    _occ_schedule: hbe_ruleset.ScheduleRuleset | ScheduleFixedInterval | None,
) -> ValuePairCounts:
    """Return how often each pair of a ventilation value and an occupancy value occurs in a year."""
    if _occ_schedule is None:
        return Counter((v, 0.0) for v in _annual_values(_vent_schedule, schedule_timestep(_vent_schedule)))
    timestep = math.lcm(schedule_timestep(_vent_schedule), schedule_timestep(_occ_schedule))
    return Counter(zip(_annual_values(_vent_schedule, timestep), _annual_values(_occ_schedule, timestep), strict=True))


def _calc_four_part_vent_sched(_hb_room: room.Room, _cache: ValuePairCache | None = None) -> FourPartSched:
    """Return the Room's airflow over the year, as a part of its peak airflow, in four operating periods.

    honeybee_ph_utils has the same calculation, but it reads a schedule only on each full hour, and it stops
    on a ScheduleFixedInterval (https://github.com/PH-Tools/honeybee_ph/issues/279).

    Arguments:
    ----------
        * _hb_room (room.Room): The Honeybee Room.
        * _cache (ValuePairCache | None): The values of the schedules that are read already. Rooms often share them.

    Returns:
    --------
        * (FourPartSched): The four operating periods.
    """
    vent_airflow = hb_room_peak_ventilation_airflow_by_zone(_hb_room)
    occ_airflow = hb_room_peak_ventilation_airflow_by_occupancy(_hb_room)
    peak_airflow = vent_airflow + occ_airflow
    if peak_airflow == 0:
        return _four_part_sched({1.0: 1})

    vent_schedule = get_ventilation_schedule(_hb_room)
    try:
        occ_schedule = get_people_schedule(_hb_room)
    except MissingEnergyPropertiesError:
        occ_schedule = None  # -- The airflow for people is then 0

    cache = {} if _cache is None else _cache
    cache_key = (id(vent_schedule), id(occ_schedule))
    if cache_key not in cache:
        cache[cache_key] = _count_value_pairs(vent_schedule, occ_schedule)

    fractions: Counter[float] = Counter()
    for (vent, occ), count in cache[cache_key].items():
        fractions[round((vent_airflow * vent + occ_airflow * occ) / peak_airflow, FLOAT_NOISE_DECIMALS)] += count
    return _four_part_sched(fractions)


def _four_part_sched(_fractions: Mapping[float, int]) -> FourPartSched:
    """Return the airflow fractions of a year, and how often each occurs, in four operating periods.

    The fractions are sorted into the periods as in honeybee_ph_utils.histogram.generate_histogram.
    """
    highest, lowest = max(_fractions), min(_fractions)
    periods: list[list[tuple[float, int]]] = [[], [], [], []]
    for fraction, count in _fractions.items():
        index = round((highest - fraction) / (highest - lowest) * 3) if highest > lowest else 0
        periods[index].append((fraction, count))

    total = sum(_fractions.values())
    items = []
    for period in periods:
        if not period:
            items.append(SchedItem(0, 0))
            continue
        period_count = sum(count for _, count in period)
        speed = math.fsum(fraction * count for fraction, count in period) / period_count
        items.append(SchedItem(speed, period_count / total * 24))
    return FourPartSched(*items)


def _create_vent_periods_from_hb_style(
    _hb_room: room.Room, _cache: ValuePairCache | None = None
) -> ventilation.Vent_UtilPeriods:
    """Return the Room's four operating periods with the hours that the exports write, which add up to 24."""
    sched = _calc_four_part_vent_sched(_hb_room, _cache)
    periods = ventilation.Vent_UtilPeriods(
        *(
            ventilation.Vent_OperatingPeriod(item.period_operating_hours, item.period_speed)
            for item in (sched.high, sched.standard, sched.basic, sched.minimum)
        )
    )
    periods.force_max_hours()
    return periods


def _create_vent_schedule_from_hb_style(
    _hb_room: room.Room,
) -> ventilation.PhxScheduleVentilation:
    """Returns a new PHX Ventilation Schedule based on the HB-Room's E+
    HB-Style info found on the energy.ventilation

    This is used when no detailed PH-Style info is set by the user and you want to
    convert over an existing E+/HB style ventilation object to PH-Style.

    Arguments:
    ----------
        * _hb_room (room.Room): The Honeybee Room to build the new PHX UtilizationPatternVent from.

    Returns:
    --------
        * (ventilation.PhxScheduleVentilation): A new PHX Ventilation Schedule.
    """
    hbe_vent_sched = get_ventilation_schedule(_hb_room)
    return ventilation.PhxScheduleVentilation(
        name=hbe_vent_sched.display_name,
        identifier=hbe_vent_sched.identifier,
        operating_periods=_create_vent_periods_from_hb_style(_hb_room),
    )


def _create_vent_schedule_from_ph_style(
    _hb_room: room.Room,
) -> ventilation.PhxScheduleVentilation:
    """Returns a new PHX Utilization Pattern (Vent) based on the HB-Room's detailed
    PH-Style info found on the energy.ventilation.schedule.properties.ph

    Arguments:
    ----------
        * _hb_room (room.Room): The Honeybee Room to build the new PHX UtilizationPatternVent from.

    Returns:
    --------
        * (ventilation.PhxScheduleVentilation): A new PHX Ventilation Schedule
    """

    # -- Type Aliases
    hbe_vent_sched = get_ventilation_schedule(_hb_room)
    hbe_vent_sched_prop = hbe_vent_sched.properties
    hbe_vent_sched_prop_ph: phx_ruleset.ScheduleRulesetPhProperties = hbe_vent_sched_prop.ph  # type: ignore

    # -- Create the new Schedule object
    new_phx_vent_schedule = ventilation.PhxScheduleVentilation()
    new_phx_vent_schedule.name = hbe_vent_sched.display_name

    # -- Set all the ventilation schedule data from the room's properties
    new_phx_vent_schedule.operating_hours = 24.0
    new_phx_vent_schedule.operating_days = hbe_vent_sched_prop_ph.operating_days_wk
    new_phx_vent_schedule.operating_weeks = hbe_vent_sched_prop_ph.operating_weeks_year

    for op_period in hbe_vent_sched_prop_ph.daily_operating_periods:
        phx_vent_util_period = getattr(new_phx_vent_schedule.operating_periods, op_period.name)
        phx_vent_util_period.period_operating_hours = op_period.operation_hours
        phx_vent_util_period.period_operation_speed = op_period.operation_fraction
        setattr(new_phx_vent_schedule.operating_periods, op_period.name, phx_vent_util_period)

    new_phx_vent_schedule.identifier = hbe_vent_sched.identifier

    return new_phx_vent_schedule


def build_ventilation_schedule_from_hb_room(
    _hb_room: room.Room,
) -> ventilation.PhxScheduleVentilation | None:
    """Build a new Ventilation Schedule based on a Honeybee-Room's energy.ventilation values.

    Arguments:
    ----------
        *_hb_room (room.Room): The Honeybee-Room to get the ventilation pattern data from.

    Returns:
    --------
        * (Optional[ventilation.PhxScheduleVentilation]): The new Ventilation Schedule or None
            if no energy.ventilation or energy.ventilation.schedule is found on the room.
    """

    # -- Make sure that the room has vent schedule
    try:
        get_ventilation_schedule(_hb_room)
    except MissingEnergyPropertiesError:
        # No ventilation or ventilation.schedule found
        return None

    if _room_has_ph_style_ventilation(_hb_room):
        # -- The room's ventilation DOES have detailed user-inputs for operation
        # -- periods, so just use those. This is the case when a Honeybee-PH
        # -- component is used to build the PH_ScheduleRuleset
        new_vent_schedule = _create_vent_schedule_from_ph_style(_hb_room)
    else:
        # -- There IS a ventilation.schedule, BUT there are no detailed
        # -- Passive House style user-input operation periods set on it. This
        # -- is the case when a normal HB-Ventilation ScheduleRuleset is
        # -- converted over to a PH_ScheduleRuleset
        new_vent_schedule = _create_vent_schedule_from_hb_style(_hb_room)

    # -- Ensure that the operating hours add up to exactly 24
    new_vent_schedule.force_max_utilization_hours()

    return new_vent_schedule


def _create_occupancy_schedule_from_hb_style(
    _hb_room: room.Room,
) -> occupancy.PhxScheduleOccupancy:
    """Derive a PH-style occupancy pattern from a raw HB/E+ hourly schedule.

    Per the Phius utilization-pattern protocol, represent the schedule as 0-24 hours,
    365 days, with the annual mean of its values as the utilization factor.
    """
    hbe_schedule = get_people_schedule(_hb_room)

    new_phx_occ_schedule = occupancy.PhxScheduleOccupancy()
    new_phx_occ_schedule.identifier = hbe_schedule.identifier
    new_phx_occ_schedule.display_name = hbe_schedule.display_name
    new_phx_occ_schedule.annual_utilization_factor = annual_full_load_hours(hbe_schedule) / 8760
    return new_phx_occ_schedule


def _create_occupancy_schedule_from_ph_style(
    _hb_room: room.Room,
) -> occupancy.PhxScheduleOccupancy:
    """Build an occupancy pattern from detailed PH schedule properties."""
    hbe_schedule = get_people_schedule(_hb_room)
    hbe_schedule_prop_ph: phx_ruleset.ScheduleRulesetPhProperties = hbe_schedule.properties.ph  # type: ignore
    daily_period = hbe_schedule_prop_ph.first_operating_period

    new_phx_occ_schedule = occupancy.PhxScheduleOccupancy()
    new_phx_occ_schedule.identifier = hbe_schedule.identifier
    new_phx_occ_schedule.display_name = hbe_schedule.display_name
    new_phx_occ_schedule.annual_utilization_days = hbe_schedule_prop_ph.operating_days_year
    new_phx_occ_schedule.relative_utilization_factor = hbe_schedule_prop_ph.annual_average_operating_fraction

    if daily_period:
        new_phx_occ_schedule.start_hour = daily_period.start_hour
        new_phx_occ_schedule.end_hour = daily_period.end_hour
    else:
        new_phx_occ_schedule.start_hour = 0
        new_phx_occ_schedule.end_hour = 24

    return new_phx_occ_schedule


def build_occupancy_schedule_from_hb_room(
    _hb_room: room.Room,
) -> occupancy.PhxScheduleOccupancy | None:
    """Build a new PHX Occupancy Schedule based on a Honeybee-Room's energy.people values.

    Arguments:
    ----------
        * _hb_room (room.Room): The Honeybee Room to build the schedules from.

    Returns:
    --------
        * (Optional[occupancy.PhxScheduleOccupancy]): The new PHX Occupancy Schedule or None.
    """

    # -- Make sure that the room has an occupancy schedule
    try:
        get_people_schedule(_hb_room)
    except MissingEnergyPropertiesError:
        # No people or occupancy_schedule found
        return None

    if _room_has_ph_style_occupancy(_hb_room):
        return _create_occupancy_schedule_from_ph_style(_hb_room)
    return _create_occupancy_schedule_from_hb_style(_hb_room)


def _create_lighting_schedule_from_hb_style(
    _hb_room: room.Room,
) -> lighting.PhxScheduleLighting:
    """Derive a PH-style lighting pattern from a raw HB/E+ hourly schedule.

    Per the Phius utilization-pattern protocol, represent the schedule as 0-24 hours,
    365 days, with the annual mean of its values as the utilization factor.
    """
    hbe_schedule = get_lighting_schedule(_hb_room)

    new_phx_lighting_schedule = lighting.PhxScheduleLighting()
    new_phx_lighting_schedule.identifier = hbe_schedule.identifier
    new_phx_lighting_schedule.display_name = hbe_schedule.display_name
    new_phx_lighting_schedule.annual_utilization_factor = annual_full_load_hours(hbe_schedule) / 8760
    return new_phx_lighting_schedule


def _create_lighting_schedule_from_ph_style(
    _hb_room: room.Room,
) -> lighting.PhxScheduleLighting:
    """Build a lighting pattern from detailed PH schedule properties."""
    hbe_schedule = get_lighting_schedule(_hb_room)
    hbe_schedule_prop_ph: phx_ruleset.ScheduleRulesetPhProperties = hbe_schedule.properties.ph  # type: ignore
    daily_period = hbe_schedule_prop_ph.first_operating_period

    new_phx_lighting_schedule = lighting.PhxScheduleLighting()
    new_phx_lighting_schedule.identifier = hbe_schedule.identifier
    new_phx_lighting_schedule.display_name = hbe_schedule.display_name
    new_phx_lighting_schedule.annual_utilization_days = hbe_schedule_prop_ph.operating_days_year
    new_phx_lighting_schedule.relative_utilization_factor = hbe_schedule_prop_ph.annual_average_operating_fraction

    if daily_period:
        new_phx_lighting_schedule.start_hour = daily_period.start_hour
        new_phx_lighting_schedule.end_hour = daily_period.end_hour
    else:
        new_phx_lighting_schedule.start_hour = 0
        new_phx_lighting_schedule.end_hour = 24

    return new_phx_lighting_schedule


def build_lighting_schedule_from_hb_room(
    _hb_room: room.Room,
) -> lighting.PhxScheduleLighting | None:
    """Build a new PHX Lighting Schedule based on a Honeybee-Room's energy.lighting.schedule values.

    Arguments:
    ----------
        * _hb_room (room.Room): The Honeybee Room to build the schedules from.

    Returns:
    --------
        * (Optional[lighting.PhxScheduleLighting]): The new PHX Lighting Schedule or None.
    """

    # -- Make sure that the room has a lighting schedule
    try:
        get_lighting_schedule(_hb_room)
    except MissingEnergyPropertiesError:
        # No lighting or lighting.schedule found
        return None

    if _room_has_ph_style_lighting(_hb_room):
        return _create_lighting_schedule_from_ph_style(_hb_room)
    return _create_lighting_schedule_from_hb_style(_hb_room)


def _resolve_rooms(_hb_model: model.Model, _hb_rooms: Iterable[room.Room] | None) -> tuple[room.Room, ...]:
    """Return the Rooms to scan for schedules, defaulting to all Model Rooms."""
    return tuple(_hb_rooms) if _hb_rooms is not None else _hb_model.rooms


def _add_default_vent_schedule_to_Rooms(
    _hb_model: model.Model,
    _hb_rooms: Iterable[room.Room] | None = None,
) -> model.Model:
    """Add a default ventilation.schedule to the target Rooms if they have None.

    Some HB Programs do not have a ventilation.schedule. I *think* this means
    constant operation. So add the constant value (1) default ventilation schedule to the room.

    Arguments:
    ----------
        * _hb_model (model.Model): The Honeybee Model to add the new constant value
            ventilation schedules to.
        * _hb_rooms (Iterable[room.Room] | None): Optional subset of Rooms to process;
            defaults to all Rooms on ``_hb_model``.

    Returns:
    --------
        * (model.Model): The Honeybee Model with new ventilation schedules added to
            any Rooms which were missing them.
    """
    type_limit = schedule_type_limit_by_identifier("Fractional")
    default_ventilation_schedule = hbe_ruleset.ScheduleRuleset.from_constant_value("default_schedule", 1.0, type_limit)

    for hb_room in _resolve_rooms(_hb_model, _hb_rooms):
        try:
            get_ventilation_schedule(hb_room)
        except MissingEnergyPropertiesError:
            # No ventilation schedule found - add default
            try:
                room_energy_props = get_room_energy_properties(hb_room)
                if room_energy_props.ventilation is not None:
                    room_energy_props.ventilation.unlock()  # type: ignore
                    room_energy_props.ventilation.schedule = default_ventilation_schedule
                    room_energy_props.ventilation.lock()  # type: ignore
            except MissingEnergyPropertiesError:
                # Room has no energy properties at all - skip it
                continue

    return _hb_model


def _period_values(_periods: ventilation.Vent_UtilPeriods) -> VentPeriodValues:
    """Return the speeds and then the hours of the four periods."""
    return _periods.values


def _exported_values(_periods: ventilation.Vent_UtilPeriods) -> VentPeriodValues:
    """Return the speeds and the hours as WUFI XML and METr JSON write them."""
    return _periods.exported_values


def _add_hb_style_vent_pattern(
    _project: project.PhxProject,
    _hb_schedule: hbe_ruleset.ScheduleRuleset | ScheduleFixedInterval,
    _periods: ventilation.Vent_UtilPeriods,
) -> str | uuid.UUID:
    """Add a pattern of the schedule, unless the project has one with the same exported values. Return its key.

    The first pattern has the identifier of the schedule. Each other one has a UUID, which no schedule can have.
    """
    values = _exported_values(_periods)
    pattern_id: str | uuid.UUID = _hb_schedule.identifier
    patterns = _project.utilization_patterns_ventilation
    if patterns.key_is_in_collection(pattern_id) and _exported_values(patterns[pattern_id].operating_periods) != values:
        pattern_id = uuid.uuid5(uuid.NAMESPACE_OID, f"{_hb_schedule.identifier} {values}")

    if not patterns.key_is_in_collection(pattern_id):
        _project.add_vent_sched_to_collection(
            ventilation.PhxScheduleVentilation(
                name=_hb_schedule.display_name, identifier=pattern_id, operating_periods=_periods
            )
        )
    return pattern_id


def _add_hb_style_vent_patterns(
    _project: project.PhxProject, _hb_rooms: Iterable[room.Room], _cache: ValuePairCache
) -> dict[str, str | uuid.UUID]:
    """Add the patterns of Rooms on one schedule without PH periods. Return each Room's key, by Room identifier.

    Neither the values of the patterns nor their order depend on the order of the Rooms.
    """
    rooms_by_values: defaultdict[VentPeriodValues, list[tuple[room.Room, ventilation.Vent_UtilPeriods]]]
    rooms_by_values = defaultdict(list)
    for hb_room in _hb_rooms:
        periods = _create_vent_periods_from_hb_style(hb_room, _cache)
        rooms_by_values[_exported_values(periods)].append((hb_room, periods))

    pattern_ids: dict[str, str | uuid.UUID] = {}
    for _, group in sorted(rooms_by_values.items(), key=lambda item: item[0]):
        # -- PHPP writes the speeds unrounded, so the Rooms share the lowest ones
        hb_room, periods = min(group, key=lambda item: _period_values(item[1]))
        pattern_id = _add_hb_style_vent_pattern(_project, get_ventilation_schedule(hb_room), periods)
        pattern_ids.update({rm.identifier: pattern_id for rm, _ in group})
    return pattern_ids


def add_all_HB_Model_ventilation_schedules_to_PHX_Project(
    _project: project.PhxProject,
    _hb_model: model.Model,
    *,
    _hb_rooms: Iterable[room.Room] | None = None,
) -> dict[str, str | uuid.UUID]:
    """Add the ventilation Utilization Pattern of each Room to the project's Collection.

    A pattern without PH operating periods is calculated from the Room's airflows and occupancy schedule, so
    Rooms on one ventilation schedule can have different patterns. Those with the same exported values share one.

    Arguments:
    ----------
        * _project (project.Project): The PHX-Project to add the new
            Ventilation Schedules to.
        * _hb_model (model.Model): Then Honeybee Model to build up the
            new Ventilation Schedules from.
        * _hb_rooms (Iterable[room.Room] | None): Optional subset of Rooms to process;
            defaults to all Rooms on ``_hb_model``.

    Returns:
    --------
        * (dict[str, str | uuid.UUID]): The key of each Room's pattern in the Collection, by the Room's identifier.
    """
    rooms = _resolve_rooms(_hb_model, _hb_rooms)

    # -- FIRST: Have to clean up the HB-ventilation schedules where they are missing.
    _add_default_vent_schedule_to_Rooms(_hb_model, rooms)

    # -- NEXT: Group the Rooms by schedule, in the order of the Rooms
    groups: defaultdict[tuple[str, bool], list[room.Room]] = defaultdict(list)
    for hb_room in rooms:
        try:
            vent_schedule_id = get_ventilation_schedule(hb_room).identifier
        except MissingEnergyPropertiesError:
            # -- No HB Ventilation load on the Room (some Programs have none). Its Spaces
            # -- reference the default constant pattern instead.
            groups[DEFAULT_VENT_PATTERN_IDENTIFIER, False].append(hb_room)
            continue
        groups[vent_schedule_id, not _room_has_ph_style_ventilation(hb_room)].append(hb_room)

    # -- LAST: Build the patterns of each schedule
    pattern_ids: dict[str, str | uuid.UUID] = {}
    cache: ValuePairCache = {}
    for (schedule_id, is_hb_style), group in groups.items():
        if is_hb_style:
            pattern_ids.update(_add_hb_style_vent_patterns(_project, group, cache))
            continue

        if not _project.vent_sched_in_project_collection(schedule_id):
            is_default = schedule_id == DEFAULT_VENT_PATTERN_IDENTIFIER
            pattern = _build_default_vent_pattern() if is_default else build_ventilation_schedule_from_hb_room(group[0])
            if pattern is not None:
                _project.add_vent_sched_to_collection(pattern)
        pattern_ids.update({hb_room.identifier: schedule_id for hb_room in group})
    return pattern_ids


def add_merged_ventilation_patterns(_project: project.PhxProject, _variant: project.PhxVariant) -> None:
    """Add a pattern for each ventilator whose Spaces are merged for WUFI and METr and have different patterns.

    The exporters write the project's patterns and do not change the model, so these patterns are added here.
    Ventilators with the same source schedules and average values share one.

    Arguments:
    ----------
        * _project (project.PhxProject): The PHX-Project to add the patterns to.
        * _variant (project.PhxVariant): The Variant with the Zones to read. Each Zone keeps its own patterns.
    """
    patterns = _project.utilization_patterns_ventilation
    for zone in _variant.zones:
        if not zone.merge_spaces_by_erv:
            continue
        for spaces in zone.ventilated_spaces_grouped_by_erv:
            average = average_ventilation_operation(spaces)
            if average is None:
                continue
            names = sorted({space.ventilation.schedule.name for space in spaces})
            name = f"Average of {', '.join(names[:3])}{f' and {len(names) - 3} more' if len(names) > 3 else ''}"
            pattern_id = uuid.uuid5(uuid.NAMESPACE_OID, f"{names} {average.exported_values}")
            if not patterns.key_is_in_collection(pattern_id):
                _project.add_vent_sched_to_collection(
                    ventilation.PhxScheduleVentilation(
                        name=name,
                        identifier=pattern_id,
                        operating_days=average.operating_days,
                        operating_weeks=average.operating_weeks,
                        operating_periods=average.operating_periods,
                    )
                )
            zone.merged_ventilation_patterns.append(patterns[pattern_id])


def add_all_HB_Model_occupancy_schedules_to_PHX_Project(
    _project: project.PhxProject,
    _hb_model: model.Model,
    *,
    _hb_rooms: Iterable[room.Room] | None = None,
) -> None:
    """Add all the Room's Occupancy Schedules to the project's Collection.

    Arguments:
    ----------
        * _project (project.Project): The PHX-Project to add the new
            Occupancy Schedules to.
        * _hb_model (model.Model): Then Honeybee Model to build up the
            new Occupancy Schedules from.
        * _hb_rooms (Iterable[room.Room] | None): Optional subset of Rooms to process;
            defaults to all Rooms on ``_hb_model``.

    Returns:
    --------
        * None
    """
    for hb_room in _resolve_rooms(_hb_model, _hb_rooms):
        try:
            occ_schedule = get_people_schedule(hb_room)
            occ_schedule_id = occ_schedule.identifier
        except MissingEnergyPropertiesError:
            # -- No HB People load on the Room. Its Spaces reference the default pattern instead.
            if not _project.occupancy_sched_in_project_collection(DEFAULT_OCC_PATTERN_IDENTIFIER):
                _project.add_occupancy_sched_to_collection(_build_default_occupancy_pattern())
            continue

        if _project.occupancy_sched_in_project_collection(occ_schedule_id):
            # -- This is just to help speed things up.
            # -- Don't re-make the util-pattern if it is already in collection.
            continue

        new_phx_occ_schedule = build_occupancy_schedule_from_hb_room(hb_room)
        _project.add_occupancy_sched_to_collection(new_phx_occ_schedule)


def add_all_HB_Model_lighting_schedules_to_PHX_Project(
    _project: project.PhxProject,
    _hb_model: model.Model,
    *,
    _hb_rooms: Iterable[room.Room] | None = None,
) -> None:
    """Add all the Room's Lighting Schedules to the project's Collection.

    Arguments:
    ----------
        * _project (project.PhxProject): The PHX-Project to add the new
            Lighting Schedules to.
        * _hb_model (model.Model): The Honeybee Model to build the
            new Lighting Schedules from.

    Returns:
    --------
        * None
    """
    for hb_room in _resolve_rooms(_hb_model, _hb_rooms):
        try:
            lighting_schedule = get_lighting_schedule(hb_room)
            lighting_schedule_id = lighting_schedule.identifier
        except MissingEnergyPropertiesError:
            # No lighting or lighting.schedule found, skip this room
            continue

        if _project.lighting_sched_in_project_collection(lighting_schedule_id):
            # -- This is just to help speed things up.
            # -- Don't re-make the util-pattern if it is already in collection.
            continue

        new_phx_lighting_schedule = build_lighting_schedule_from_hb_room(hb_room)
        _project.add_lighting_sched_to_collection(new_phx_lighting_schedule)


def add_all_HB_schedules_to_PHX_Project(
    _project: project.PhxProject,
    _hb_model: model.Model,
    *,
    _hb_rooms: Iterable[room.Room] | None = None,
) -> dict[str, str | uuid.UUID]:
    """Add all the schedules (Ventilation, Occupancy, Lighting) to the PHX Project's Collections.

    Arguments:
    ----------
        * _project (project.Project): The PHX-Project to add the new
            Schedules to.
        * _hb_model (model.Model): Then Honeybee Model to build up the
            new Schedules from.
        * _hb_rooms (Iterable[room.Room] | None): Optional subset of Rooms to process;
            defaults to all Rooms on ``_hb_model``.

    Returns:
    --------
        * (dict[str, str | uuid.UUID]): The key of each Room's ventilation pattern, by the Room's identifier.
    """
    rooms = _resolve_rooms(_hb_model, _hb_rooms)
    vent_pattern_ids = add_all_HB_Model_ventilation_schedules_to_PHX_Project(_project, _hb_model, _hb_rooms=rooms)
    add_all_HB_Model_occupancy_schedules_to_PHX_Project(_project, _hb_model, _hb_rooms=rooms)
    add_all_HB_Model_lighting_schedules_to_PHX_Project(_project, _hb_model, _hb_rooms=rooms)
    return vent_pattern_ids
