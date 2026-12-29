"""Regression tests for HB-style occupancy and lighting schedule fallbacks."""

from statistics import mean

import pytest
from honeybee.room import Room
from honeybee_energy.lib.scheduletypelimits import schedule_type_limit_by_identifier
from honeybee_energy.load.lighting import Lighting
from honeybee_energy.load.people import People
from honeybee_energy.load.ventilation import Ventilation
from honeybee_energy.schedule.day import ScheduleDay
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.properties.ruleset import DailyOperationPeriod
from ladybug.dt import Time

from PHX.from_HBJSON import create_schedules
from PHX.from_HBJSON._type_utils import get_lighting_schedule, get_people_schedule
from PHX.model.schedules.occupancy import PhxScheduleOccupancy
from tests.test_from_HBJSON.test_create_rooms._occupancy_fixtures import (
    GENERIC_OFFICE_OCCUPANCY_MEAN,
    NON_RES_FIXTURE,
    OCCUPANCY_SCENARIO_DIR,
    load_hb_model,
)


def _non_res_room() -> Room:
    """Return a Room whose stock HB schedules have no PH operating periods."""
    return load_hb_model(NON_RES_FIXTURE).rooms[0]


def _ph_style_hallway_room() -> Room:
    """Return the corpus Room carrying explicit PH occupancy and lighting periods."""
    model = load_hb_model(OCCUPANCY_SCENARIO_DIR / "06_res_with_hallway.hbjson")
    return next(room for room in model.rooms if room.display_name == "hallway")


@pytest.mark.parametrize(
    ("builder", "schedule_getter", "expected_factor"),
    (
        (create_schedules.build_occupancy_schedule_from_hb_room, get_people_schedule, GENERIC_OFFICE_OCCUPANCY_MEAN),
        (create_schedules.build_lighting_schedule_from_hb_room, get_lighting_schedule, 0.2917113364931507),
    ),
)
def test_no_ph_periods_uses_annual_mean(builder, schedule_getter, expected_factor):
    """A stock HB schedule becomes 0/24/365 with its annual mean as the factor."""
    hb_room = _non_res_room()
    hb_schedule = schedule_getter(hb_room)

    phx_schedule = builder(hb_room)

    assert phx_schedule is not None
    assert (phx_schedule.start_hour, phx_schedule.end_hour) == (0, 24)
    assert phx_schedule.annual_utilization_days == 365
    assert phx_schedule.relative_utilization_factor == pytest.approx(mean(hb_schedule.values()))
    assert phx_schedule.relative_utilization_factor == pytest.approx(expected_factor)


@pytest.mark.parametrize(
    ("builder", "schedule_getter", "expected"),
    (
        (
            create_schedules.build_occupancy_schedule_from_hb_room,
            get_people_schedule,
            (7, 18, 250.00020547945203, 0.09166666666666667),
        ),
        (
            create_schedules.build_lighting_schedule_from_hb_room,
            get_lighting_schedule,
            (6.5, 17.5, 250.00020547945203, 0.4583333333333333),
        ),
    ),
)
def test_ph_style_schedule_output_is_unchanged(builder, schedule_getter, expected):
    """A schedule with PH operating periods retains the pre-fallback output."""
    hb_room = _ph_style_hallway_room()
    hb_schedule = schedule_getter(hb_room)

    phx_schedule = builder(hb_room)

    assert phx_schedule is not None
    assert phx_schedule.identifier == hb_schedule.identifier
    assert phx_schedule.display_name == hb_schedule.display_name
    assert (
        phx_schedule.start_hour,
        phx_schedule.end_hour,
        phx_schedule.annual_utilization_days,
        phx_schedule.relative_utilization_factor,
    ) == pytest.approx(expected)


def test_annual_utilization_factor_is_preserved_across_shapes():
    """Equivalent explicit-window and 0/24/365 patterns have the same annual factor."""
    ph_style = PhxScheduleOccupancy(
        start_hour=7,
        end_hour=18,
        annual_utilization_days=250,
        relative_utilization_factor=1.0,
    )
    expected_factor = (11 * 250) / 8760

    hb_room = _non_res_room()
    people = hb_room.properties.energy.people
    people.unlock()
    people.occupancy_schedule = ScheduleRuleset.from_constant_value(
        "Office Workspace Open Equivalent",
        expected_factor,
        schedule_type_limit_by_identifier("Fractional"),
    )
    people.lock()

    hb_style = create_schedules.build_occupancy_schedule_from_hb_room(hb_room)

    assert hb_style is not None
    assert ph_style.annual_utilization_factor == pytest.approx(expected_factor)
    assert hb_style.annual_utilization_factor == pytest.approx(expected_factor)


@pytest.mark.parametrize(
    ("builder", "schedule_getter"),
    (
        (create_schedules.build_occupancy_schedule_from_hb_room, get_people_schedule),
        (create_schedules.build_lighting_schedule_from_hb_room, get_lighting_schedule),
    ),
)
def test_schedules_keep_the_source_names_and_leave_the_source_id_numbers(builder, schedule_getter):
    """HB- and PH-style schedules take the names of the source, and get id numbers of their own."""
    results = []
    for hb_room in (_non_res_room(), _ph_style_hallway_room()):
        hb_schedule = schedule_getter(hb_room)
        hb_schedule.properties.ph.id_num = 501
        phx_schedule = builder(hb_room)

        assert phx_schedule is not None
        assert phx_schedule.identifier == hb_schedule.identifier
        assert phx_schedule.display_name == hb_schedule.display_name
        assert hb_schedule.properties.ph.id_num == 501
        results.append(phx_schedule)

    assert results[0].id_num != results[1].id_num


@pytest.mark.parametrize("periods", ([], ["standard"]), ids=["HB-style", "PH-style"])
def test_a_ventilation_schedule_leaves_the_source_id_number(periods):
    hb_schedule = ScheduleRuleset.from_constant_value("Vent", 0.5)
    hb_schedule.properties.ph.id_num = 501
    for name in periods:
        period = DailyOperationPeriod.from_operating_hours(24, 0.5, name)
        hb_schedule.properties.ph.daily_operating_periods.add_period_to_collection(period)
    hb_room = Room.from_box("Ventilated", 1, 1, 1)
    hb_room.properties.energy.ventilation = Ventilation("Vent", flow_per_zone=0.1, schedule=hb_schedule)

    phx_schedule = create_schedules.build_ventilation_schedule_from_hb_room(hb_room)

    assert create_schedules._room_has_ph_style_ventilation(hb_room) is bool(periods)
    assert phx_schedule is not None and phx_schedule.identifier == "Vent"
    assert hb_schedule.properties.ph.id_num == 501


def test_a_change_between_full_hours_counts_from_its_own_minute():
    """08:30 to 16:00 is 7.5 hours, not the 7 that a sample on each full hour finds."""
    day = ScheduleDay("Half_Hour_Day", [0, 1, 0], [Time(0, 0), Time(8, 30), Time(16, 0)])
    schedule = ScheduleRuleset("Half_Hour", day)
    hb_room = Room.from_box("Room", 5, 5, 3)
    energy = hb_room.properties.energy
    energy.people = People("People", 0.1, schedule)
    energy.lighting = Lighting("Lighting", 5, schedule)
    energy.ventilation = Ventilation("Ventilation", flow_per_person=0.01, flow_per_zone=0.1, schedule=schedule)

    occupancy = create_schedules.build_occupancy_schedule_from_hb_room(hb_room)
    lighting = create_schedules.build_lighting_schedule_from_hb_room(hb_room)
    ventilation = create_schedules.build_ventilation_schedule_from_hb_room(hb_room)

    assert occupancy is not None and lighting is not None and ventilation is not None
    assert occupancy.annual_utilization_factor * 24 == pytest.approx(7.5)
    assert lighting.annual_utilization_factor * 24 == pytest.approx(7.5)
    assert ventilation.operating_periods.high.period_operating_hours == pytest.approx(7.5)
    assert ventilation.operating_periods.minimum.period_operating_hours == pytest.approx(16.5)


def test_an_interpolated_schedule_does_not_depend_on_a_day_that_the_year_does_not_use():
    """The value rises from 0 at 08:00 to 1 at the end of the day: a mean of 8 hours. The design day is not used."""
    design_day = ScheduleDay("Design_Day", [0, 1], [Time(0, 0), Time(8, 30)])
    results = []
    for summer_design_day in (None, design_day):
        ramp = ScheduleDay("Ramp", [0, 1], [Time(0, 0), Time(8, 0)], interpolate=True)
        schedule = ScheduleRuleset("Ramp", ramp, summer_designday_schedule=summer_design_day)
        hb_room = Room.from_box("Room", 5, 5, 3)
        hb_room.properties.energy.people = People("People", 0.1, schedule)
        hb_room.properties.energy.ventilation = Ventilation("Ventilation", flow_per_zone=0.1, schedule=schedule)
        occupancy = create_schedules.build_occupancy_schedule_from_hb_room(hb_room)
        ventilation = create_schedules.build_ventilation_schedule_from_hb_room(hb_room)
        assert occupancy is not None and ventilation is not None
        results.append((occupancy.annual_utilization_factor * 24, ventilation.operating_periods))

    assert results[0] == results[1]
    assert results[0][0] == pytest.approx(8, abs=0.01)


def test_ph_style_predicates_return_false_when_loads_are_missing():
    """Missing People and Lighting loads are not classified as PH-style schedules."""
    hb_room = Room.from_box("No_Loads", 1, 1, 1)

    assert create_schedules._room_has_ph_style_occupancy(hb_room) is False
    assert create_schedules._room_has_ph_style_lighting(hb_room) is False
