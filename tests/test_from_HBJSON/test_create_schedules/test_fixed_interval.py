"""A ScheduleFixedInterval has no PH properties, and its 'values' is a property, not a method."""

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.load.lighting import Lighting
from honeybee_energy.load.people import People
from honeybee_energy.load.ventilation import Ventilation
from honeybee_energy.schedule.day import ScheduleDay
from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
from honeybee_energy.schedule.rule import ScheduleRule
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_ph_utils.schedule_values import annual_schedule_values
from ladybug.dt import Date, Time

from PHX.from_HBJSON import create_schedules
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.project import PhxProject
from PHX.model.schedules.ventilation import PhxScheduleVentilation
from PHX.model.spaces import PhxSpace
from PHX.PHPP.phpp_model.vent_space import VentSpaceRow
from PHX.to_METr_JSON import metr_builder, metr_schemas
from PHX.to_WUFI_XML import xml_builder, xml_schemas
from tests.test_from_HBJSON.test_create_rooms._occupancy_fixtures import (
    NON_RES_FIXTURE,
    OCCUPANCY_SCENARIO_DIR,
    load_hb_model,
)

LOADS = {"people": "occupancy_schedule", "lighting": "schedule", "ventilation": "schedule"}


def _office_model() -> Model:
    """Return the office Model with a ventilation schedule: the file has none, and some Honeybee versions add it."""
    model = load_hb_model(NON_RES_FIXTURE)
    schedule = ScheduleRuleset.from_daily_values("Office_Ventilation", [0.2] * 8 + [1] * 10 + [0.5] * 6)
    for room in model.rooms:
        ventilation = room.properties.energy.ventilation
        ventilation.unlock()
        ventilation.schedule = schedule
        ventilation.lock()
    return model


def _model_with_fixed_interval(_load_names: tuple[str, ...]) -> Model:
    """Return the office Model, read from HBJSON, with each named load on a fixed-interval copy of its schedule."""
    model = _office_model()
    for room in model.rooms:
        for name in _load_names:
            load = getattr(room.properties.energy, name)
            source = getattr(load, LOADS[name])
            if isinstance(source, ScheduleFixedInterval):
                continue  # -- The Rooms share their loads
            load.unlock()
            setattr(load, LOADS[name], ScheduleFixedInterval(source.identifier, source.values()))
            load.lock()
    model = convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))
    for name in _load_names:
        load = getattr(model.rooms[0].properties.energy, name)
        assert isinstance(getattr(load, LOADS[name]), ScheduleFixedInterval)
    return model


def _patterns(_project: PhxProject) -> list[list[float]]:
    """Return the values of all the Utilization Patterns."""
    result = [
        [p.start_hour, p.end_hour, p.annual_utilization_days, p.relative_utilization_factor]
        for collection in (_project.utilization_patterns_occupancy, _project.utilization_patterns_lighting)
        for p in collection.patterns.values()
    ]
    return result + [_periods(p) for p in _project.utilization_patterns_ventilation.patterns.values()]


def _periods(_schedule: PhxScheduleVentilation | None) -> list[float]:
    """Return the hours per day and the speed of each period, from high to minimum."""
    assert _schedule is not None
    periods = _schedule.operating_periods
    return [
        value
        for period in (periods.high, periods.standard, periods.basic, periods.minimum)
        for value in (period.period_operating_hours, period.period_operation_speed)
    ]


@pytest.mark.parametrize("load_names", [("people",), ("lighting",), ("ventilation",), tuple(LOADS)], ids="+".join)
def test_a_fixed_interval_schedule_converts_like_the_same_ruleset(load_names):
    expected = convert_hb_model_to_PhxProject(_office_model())
    model = _model_with_fixed_interval(load_names)
    before = json.dumps(model.to_dict(), sort_keys=True)

    project = convert_hb_model_to_PhxProject(model)

    assert _patterns(expected)
    for pattern, expected_pattern in zip(_patterns(project), _patterns(expected), strict=True):
        assert pattern == pytest.approx(expected_pattern)
    assert json.dumps(model.to_dict(), sort_keys=True) == before
    assert xml_builder.generate_WUFI_XML_from_object(project)
    assert metr_builder.generate_metr_json_dict(project)


def test_people_on_a_fixed_interval_schedule_with_ph_style_ventilation():
    """The ventilation pattern then does not read the occupancy, so the occupancy pattern reads it first."""
    model = load_hb_model(OCCUPANCY_SCENARIO_DIR / "06_res_with_hallway.hbjson")
    room = next(room for room in model.rooms if room.display_name == "hallway")
    people = room.properties.energy.people
    people.unlock()
    people.occupancy_schedule = ScheduleFixedInterval("Fixed", [0, 0, 0, 1] * 2190)

    phx_schedule = create_schedules.build_occupancy_schedule_from_hb_room(room)

    assert phx_schedule is not None
    assert phx_schedule.annual_utilization_factor == pytest.approx(0.25)


@pytest.mark.parametrize(
    ("schedule", "hours_on"),
    [
        (ScheduleFixedInterval("Quarter_Hourly", [0, 1, 1, 1] * 8760, timestep=4), 18.0),
        (ScheduleFixedInterval("Leap_Year", [0, 1] * 4392, start_date=Date(1, 1, leap_year=True)), 12.0),
        (ScheduleFixedInterval("Leap_July", [0, 1] * 4392, start_date=Date(7, 1, leap_year=True)), 12.0),
        # -- 73 of the 365 days. The placeholder value applies to the other days.
        (ScheduleFixedInterval("Part_Year", [1] * 73 * 24, start_date=Date(3, 1)), 4.8),
        (ScheduleFixedInterval("Part_Year_On", [0] * 73 * 24, placeholder_value=1), 19.2),
    ],
    ids=["quarter-hourly", "leap year", "leap year from July", "part of the year off", "part of the year on"],
)
def test_every_value_of_a_fixed_interval_schedule_counts(schedule, hours_on):
    room = Room.from_box("Room", 5, 5, 3)
    energy = room.properties.energy
    energy.people = People("People", 0.1, schedule)
    energy.lighting = Lighting("Lighting", 5, schedule)
    energy.ventilation = Ventilation("Ventilation", flow_per_zone=0.1, schedule=schedule)

    occupancy = create_schedules.build_occupancy_schedule_from_hb_room(room)
    lighting = create_schedules.build_lighting_schedule_from_hb_room(room)
    ventilation = create_schedules.build_ventilation_schedule_from_hb_room(room)

    assert occupancy is not None and lighting is not None
    assert occupancy.annual_utilization_factor * 24 == pytest.approx(hours_on)
    assert lighting.annual_utilization_factor * 24 == pytest.approx(hours_on)
    assert _periods(ventilation) == pytest.approx([hours_on, 1, 0, 0, 0, 0, 24 - hours_on, 0])


def test_ventilation_and_people_schedules_of_different_timesteps_are_aligned():
    """The people are present in the second half of each hour, and the fan of the Zone runs every second hour."""
    room = Room.from_box("Room", 10, 10, 3)
    energy = room.properties.energy
    energy.people = People("People", 0.1, ScheduleFixedInterval("Half_Hourly", [0, 1] * 8760, timestep=2))
    energy.ventilation = Ventilation(
        "Ventilation", flow_per_person=0.01, flow_per_zone=0.2, schedule=ScheduleFixedInterval("Hourly", [0, 1] * 4380)
    )

    ventilation = create_schedules.build_ventilation_schedule_from_hb_room(room)

    # -- 10 people x 0.01 = 0.1 m3/s, and 0.2 m3/s for the Zone.
    assert _periods(ventilation) == pytest.approx([6, 1, 6, 2 / 3, 6, 1 / 3, 6, 0])


@pytest.mark.parametrize(
    ("people_schedule", "days_on"),
    [
        # -- The first of the 74 days is 29 February, which is left out.
        (ScheduleFixedInterval("Leap", [1] * 74 * 24, start_date=Date(2, 29, leap_year=True)), range(59, 132)),
        (ScheduleFixedInterval("New_Year", [1] * 73 * 24, start_date=Date(12, 17)), [*range(350, 365), *range(58)]),
    ],
    ids=["from 29 February", "over the new year"],
)
def test_the_values_start_on_the_start_date(people_schedule, days_on):
    """The people are present on the same days as the fan of the Zone runs, so there is no partial airflow."""
    year = [float(day in days_on) for day in range(365) for _ in range(24)]
    room = Room.from_box("Room", 10, 10, 3)
    energy = room.properties.energy
    energy.people = People("People", 0.1, people_schedule)
    energy.ventilation = Ventilation(
        "Ventilation", flow_per_person=0.01, flow_per_zone=0.2, schedule=ScheduleFixedInterval("Year", year)
    )

    ventilation = create_schedules.build_ventilation_schedule_from_hb_room(room)

    assert _periods(ventilation) == pytest.approx([4.8, 1, 0, 0, 0, 0, 19.2, 0])


def _interpolated_pair(_day: list[float]) -> tuple[ScheduleRuleset, ScheduleFixedInterval]:
    """Return a ruleset and a fixed-interval schedule which interpolate between the same 24 values each day."""
    # -- A ScheduleDay reaches each value at the end of its hour, and a ScheduleFixedInterval at the start.
    times = [Time(hour, 0) for hour in range(24)]
    ruleset = ScheduleRuleset("Ruleset", ScheduleDay("Day", _day[1:] + _day[:1], times, interpolate=True))
    return ruleset, ScheduleFixedInterval("Fixed", _day * 365, interpolate=True)


def _interpolated_periods(
    _vent: ScheduleRuleset | ScheduleFixedInterval, _people: ScheduleRuleset | ScheduleFixedInterval | None = None
) -> list[float]:
    """Return the periods of a Room with 0.1 m3/s for the Zone, and 0.1 m3/s for its people if it has them."""
    room = Room.from_box("Room", 10, 10, 3)
    energy = room.properties.energy
    if _people is not None:
        energy.people = People("People", 0.1, _people)
    energy.ventilation = Ventilation("Ventilation", flow_per_person=0.01, flow_per_zone=0.1, schedule=_vent)
    return _periods(create_schedules.build_ventilation_schedule_from_hb_room(room))


@pytest.mark.parametrize(
    "day",
    [
        [0.0] * 6 + [0.1, 0.35, 0.8, 1.0, 1.0, 0.9, 0.7, 0.3] + [0.0] * 10,
        # -- A value on the limit of two periods: float noise must not put it into a different one for each type.
        [0.0, 0.0, 0.1] * 8,
    ],
    ids=["ramp up and down", "on the limit of two periods"],
)
def test_an_interpolated_fixed_interval_schedule_gives_the_same_periods_as_the_same_ruleset(day):
    ruleset, fixed = _interpolated_pair(day)

    assert _interpolated_periods(fixed) == _interpolated_periods(ruleset)


def test_interpolated_schedules_of_each_type_are_aligned():
    """The airflow of the Zone goes down as the people arrive, so the total is always half of the peak."""
    day = [0.0] * 6 + [0.25, 0.5, 0.75] + [1.0] * 6 + [0.75, 0.5, 0.25] + [0.0] * 6
    for people in _interpolated_pair(day):
        for vent in _interpolated_pair([1 - value for value in day]):
            assert _interpolated_periods(vent, people) == pytest.approx([24, 0.5, 0, 0, 0, 0, 0, 0])


def test_each_interpolated_day_starts_with_its_own_value():
    """People on weekdays only, and the fan of the Zone on weekends only, so the total is always half of the peak."""
    on, off = (ScheduleDay(name, [value], interpolate=True) for name, value in (("On", 1), ("Off", 0)))
    weekday = ScheduleRule(on)
    weekday.apply_weekday = True
    # -- Honeybee starts the year on a Sunday.
    weekend = [float(day % 7 in (0, 6)) for day in range(365) for _ in range(24)]

    periods = _interpolated_periods(
        ScheduleFixedInterval("Weekend", weekend), ScheduleRuleset("Weekdays", off, [weekday])
    )

    assert periods == pytest.approx([24, 0.5, 0, 0, 0, 0, 0, 0])


def test_an_interpolated_schedule_is_interpolated_at_a_finer_timestep():
    """The value goes from 0 to 0.6, 1, 0.6 and back to 0 in 4 hours, in steps of one hour or of half an hour."""
    people = ScheduleFixedInterval("Half_Hourly", [1] * 17520, timestep=2)
    hourly = ScheduleFixedInterval("Hourly", [0, 0.6, 1, 0.6] * 2190, interpolate=True)
    half_hourly = ScheduleFixedInterval(
        "Half_Hourly_Ramp", [0, 0.3, 0.6, 0.8, 1, 0.8, 0.6, 0.3] * 2190, timestep=2, interpolate=True
    )

    periods = _interpolated_periods(hourly, people)

    assert _interpolated_periods(half_hourly, people) == pytest.approx(periods)
    # -- The value is above 5/6 for 5 hours a day, above 1/2 for 9 more, above 1/6 for 6 2/3 more.
    assert periods[::2] == pytest.approx([5, 9, 20 / 3, 10 / 3], abs=0.2)
    # -- The mean values there are 11/12, 0.6796, 1/3 and 1/12. Half of the peak airflow is for the people.
    assert periods[1::2] == pytest.approx([0.9583, 0.8398, 0.6667, 0.5417], abs=0.005)


@pytest.mark.parametrize("on_saturday", [False, True], ids=["unused rule", "Saturday rule"])
def test_a_day_without_interpolation_does_not_move_the_interpolated_days(on_saturday):
    """The people and the fan of the Zone add up to half of the peak on each day. Only the people have a stepped day."""
    ramp = [0.0] * 6 + [0.25, 0.5, 0.75] + [1.0] * 6 + [0.75, 0.5, 0.25] + [0.0] * 6
    schedules = []
    for name, values, saturday in (
        ("People", ramp, ScheduleDay("Stepped", [1], interpolate=False)),
        ("Fan", [1 - value for value in ramp], ScheduleDay("Interpolated", [0], interpolate=True)),
    ):
        day = ScheduleDay(name, values, [Time(hour, 0) for hour in range(24)], interpolate=True)
        rule = ScheduleRule(saturday)
        rule.apply_saturday = on_saturday
        schedules.append(ScheduleRuleset(name, day, [rule]))
    people, fan = schedules

    assert _interpolated_periods(fan, people) == pytest.approx([24, 0.5, 0, 0, 0, 0, 0, 0])


def test_a_stepped_day_changes_at_its_own_minute_in_a_ruleset_with_interpolated_days():
    rule = ScheduleRule(ScheduleDay("Stepped", [1, 0], [Time(0, 0), Time(12, 30)]))
    rule.apply_saturday = True
    ramp = ScheduleDay("Ramp", [0, 1], [Time(0, 0), Time(8, 0)], interpolate=True)

    schedule = ScheduleRuleset("Mixed", ramp, [rule])

    values = annual_schedule_values(schedule, 60)

    # -- Honeybee starts the year on a Sunday, so the seventh day is a Saturday.
    assert values[6 * 1440 : 7 * 1440] == [1] * 750 + [0] * 690
    # -- PHX pairs these minutes with a schedule that is on until 12:30 on Saturdays only.
    saturday = [1.0] * 25 + [0.0] * 23
    half_hours = [value for day in range(365) for value in (saturday if day % 7 == 6 else [0.0] * 48)]
    pairs = create_schedules._count_value_pairs(schedule, ScheduleFixedInterval("Saturday", half_hours, timestep=2))
    assert {value for value, is_on in pairs if is_on} == {1}
    assert pairs[1, 1] == 52 * 750


def test_the_placeholder_does_not_change_the_values_at_the_ends_of_an_interpolated_schedule():
    """On 1 March, half a day at 1 and half a day at 0.5. The placeholder (0) applies on the other days."""
    schedule = ScheduleFixedInterval(
        "One_Day", [1] * 12 + [0.5] * 12, start_date=Date(3, 1), placeholder_value=0, interpolate=True
    )

    values = annual_schedule_values(schedule, 60)

    assert len(values) == 8760 * 60
    start, end = 59 * 24 * 60, 60 * 24 * 60
    assert values[start - 60 : start + 60] == [0] * 60 + [1] * 60
    # -- As in Honeybee, the last hour goes back to the schedule's own first value.
    assert values[end - 60 : end] == pytest.approx([0.5 + 0.5 * minute / 60 for minute in range(60)])
    assert values[end : end + 60] == [0] * 60
    # -- PHX pairs these minutes with a schedule that is on for this day only.
    pairs = create_schedules._count_value_pairs(
        schedule, ScheduleFixedInterval("On", [1] * 24, start_date=Date(3, 1), placeholder_value=0)
    )
    assert min(value for value, is_on in pairs if is_on) == 0.5
    assert pairs[0, 0] == 364 * 24 * 60


@pytest.mark.parametrize("flow", [0.0, 0.1])
def test_a_room_without_people_or_without_airflow(flow):
    room = Room.from_box("Room", 5, 5, 3)
    schedule = ScheduleFixedInterval("Fixed", [0, 1] * 4380)
    room.properties.energy.ventilation = Ventilation("Ventilation", flow_per_zone=flow, schedule=schedule)

    fixed_interval = create_schedules.build_ventilation_schedule_from_hb_room(room)
    room.properties.energy.ventilation = Ventilation(
        "Ventilation", flow_per_zone=flow, schedule=ScheduleRuleset.from_daily_values("Ruleset", [0, 1] * 12)
    )
    ruleset = create_schedules.build_ventilation_schedule_from_hb_room(room)

    assert _periods(fixed_interval) == pytest.approx(_periods(ruleset))


def test_a_few_hours_a_year_do_not_export_negative_hours():
    """1 hour a year at full speed, 2 at 2/3, 2 at 1/3 and otherwise off: 0.003, 0.005, 0.005 and 23.986 h/day."""
    room = Room.from_box("Room", 5, 5, 3)
    schedule = ScheduleFixedInterval("Few_Hours", [1, 2 / 3, 2 / 3, 1 / 3, 1 / 3] + [0] * 8755)
    room.properties.energy.ventilation = Ventilation("Ventilation", flow_per_zone=0.1, schedule=schedule)

    ventilation = create_schedules.build_ventilation_schedule_from_hb_room(room)

    assert ventilation is not None
    metr_hours = [hours for hours, _ in metr_schemas._UtilizationPatternVent(ventilation)["MSBMdf"]]
    wufi_hours = [n.node_value for n in xml_schemas._UtilizationPatternVent(ventilation) if n.node_name[-4:] == "_DOS"]
    phpp_shares = VentSpaceRow(None, PhxSpace(), 1, ventilation)._get_time_periods()  # type: ignore[arg-type]
    assert metr_hours == wufi_hours == [0, 0.01, 0.01, 23.98]
    assert phpp_shares == pytest.approx((0, 0.01 / 24, 23.99 / 24))
