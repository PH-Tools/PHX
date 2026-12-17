"""A Phius non-residential Building Segment derives Occupant Quantity from its Rooms' occupancy programs.

Per Phius 2024 Certification Guidebook 1.4.4.9, whole-building Occupant Quantity is the
24-hour average number of occupants (driving DHW and ventilation per person), while each
Space retains its peak design occupancy for internal heat gains.
"""

from xml.etree import ElementTree

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.load.people import People
from honeybee_energy.schedule.day import ScheduleDay
from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
from honeybee_energy.schedule.rule import ScheduleRule
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.properties.ruleset import DailyOperationPeriod
from honeybee_ph.bldg_segment import BldgSegment
from ladybug.dt import Date, Time
from ladybug_geometry.geometry3d import Point3D

from PHX.from_HBJSON import read_HBJSON_file
from PHX.from_HBJSON.create_building import calc_non_res_average_occupants
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.building import PhxZone
from PHX.to_METr_JSON import metr_builder
from PHX.to_WUFI_XML import xml_builder
from tests.test_from_HBJSON.test_create_rooms._occupancy_fixtures import RoomSpec, build_rooms

RESIDENTIAL = 1
NON_RESIDENTIAL = 2


def _school_day_schedule(_identifier: str = "School_Day") -> ScheduleRuleset:
    """8 h/day on 5 days/week for 44 weeks (220 days -> 1760 / 8760 annual mean)."""
    # Use Jan 1..Nov 4 (44 weeks = 308 days) on Mon-Fri -> 220 weekdays -> 220 * 8 = 1760 h
    operating = ScheduleDay.from_values_at_timestep(
        f"{_identifier}_op", [1.0 if 8 <= h < 16 else 0.0 for h in range(24)]
    )
    off = ScheduleDay.from_values_at_timestep(f"{_identifier}_off", [0.0] * 24)
    rule = ScheduleRule(operating, start_date=Date(1, 1), end_date=Date(11, 4))
    for day in ("monday", "tuesday", "wednesday", "thursday", "friday"):
        setattr(rule, f"apply_{day}", True)
    return ScheduleRuleset(_identifier, off, [rule])


def _set_room_people(
    _hb_room: Room, _people_per_area: float, _schedule: ScheduleRuleset | ScheduleFixedInterval
) -> None:
    people = People(f"{_hb_room.identifier}_people", _people_per_area, _schedule)
    _hb_room.properties.energy.people = people


def _school_model(*, category: int = NON_RESIDENTIAL) -> Model:
    """Classroom (30 m2, 0.25 ppl/m2, School_Day) + Lab (20 m2, 0.1 ppl/m2, constant 1.0)."""
    rooms = build_rooms(
        [RoomSpec("Classroom", 30.0, 0.0, None), RoomSpec("Lab", 20.0, 0.0, None)],
        avg_occ_rate=1.0,
        people_per_area=0.1,
        apply_set_occupancy=False,
    )
    classroom, lab = rooms
    _set_room_people(classroom, 0.25, _school_day_schedule())
    _set_room_people(lab, 0.1, ScheduleRuleset.from_constant_value("Constant_Lab", 1.0))

    segment = BldgSegment()
    segment.display_name = "School"
    segment.phius_certification.building_category_type = category
    for rm in rooms:
        rm.properties.ph.ph_bldg_segment = segment

    model = Model("school", rooms=rooms)
    return read_HBJSON_file.convert_hbjson_dict_to_hb_model(model.to_dict())


def _outputs(_model: Model) -> tuple[float | None, object, list[float], str | None, list[float]]:
    phx_project = convert_hb_model_to_PhxProject(_model)
    zone = phx_project.variants[0].building.zones[0]
    loads = metr_builder.generate_metr_json_dict(phx_project)["lVariant"][0]["building"]["lZone"][0]["loadsZ"]
    wufi_zone = ElementTree.fromstring(xml_builder.generate_WUFI_XML_from_object(phx_project)).find(".//Zones/Zone")
    assert wufi_zone is not None
    wufi_people = sorted(float(n.text or "0") for n in wufi_zone.iter("NumberOccupants"))
    return (
        zone.non_res_occupant_quantity,
        loads["nOcc"],
        sorted(p["nOcc"] for p in loads["lPersZ"]),
        wufi_zone.findtext("OccupantQuantityUserDef"),
        wufi_people,
    )


def test_non_res_occupant_quantity_is_derived_from_people_programs_while_keeping_peak_people():
    hb_model = _school_model(category=NON_RESIDENTIAL)
    classroom, lab = hb_model.rooms
    classroom_mean = sum(classroom.properties.energy.people.occupancy_schedule.values()) / 8760.0
    expected_avg = (0.25 * 30.0 * classroom_mean) + (0.1 * 20.0 * 1.0)  # ~3.507 -> 4

    derived, n_occ, room_people, wufi_n_occ, wufi_people = _outputs(hb_model)

    assert derived == pytest.approx(expected_avg)
    assert n_occ == 4
    assert wufi_n_occ == "4"
    # -- Each Space keeps its peak design occupancy for internal gains
    assert room_people == pytest.approx([2.0, 7.5])
    assert wufi_people == pytest.approx([2.0, 7.5])


def test_residential_segment_does_not_derive_non_res_occupant_quantity():
    derived, n_occ, room_people, wufi_n_occ, _ = _outputs(_school_model(category=RESIDENTIAL))

    assert derived is None
    assert n_occ == 0
    assert wufi_n_occ == "0"
    assert room_people == pytest.approx([2.0, 7.5])


def test_non_res_room_without_people_load_is_skipped_cleanly():
    hb_model = _school_model(category=NON_RESIDENTIAL)
    stair = Room.from_box("Stair", 4.0, 4.0, 3.0, origin=Point3D(60, 0, 0))
    stair.properties.energy.people = None
    stair.properties.ph.ph_bldg_segment = hb_model.rooms[0].properties.ph.ph_bldg_segment
    hb_model.add_room(stair)

    derived, n_occ, _, wufi_n_occ, _ = _outputs(hb_model)

    assert derived is not None
    assert n_occ == 4
    assert wufi_n_occ == "4"


def test_non_res_room_without_ph_spaces_still_contributes_occupants():
    hb_model = _school_model(category=NON_RESIDENTIAL)
    classroom, lab = hb_model.rooms
    lab.properties.ph._spaces = []
    classroom_mean = sum(classroom.properties.energy.people.occupancy_schedule.values()) / 8760.0
    expected_avg = (0.25 * 30.0 * classroom_mean) + (0.1 * 20.0 * 1.0)

    derived, n_occ, room_people, wufi_n_occ, _ = _outputs(hb_model)

    assert derived == pytest.approx(expected_avg)
    assert n_occ == 4
    assert wufi_n_occ == "4"
    assert room_people == pytest.approx([7.5])


def test_non_res_supports_ph_period_occupancy_schedule_in_full_conversion():
    rooms = build_rooms(
        [RoomSpec("PhPeriodRoom", 100.0, 0.0, None)],
        avg_occ_rate=1.0,
        people_per_area=0.1,  # 10 peak people
        apply_set_occupancy=False,
    )
    ph_sched = ScheduleRuleset.from_constant_value("PH_Period_Sched", 1.0)
    ph_props = ph_sched.properties.ph
    ph_props.operating_days_wk = 5.0
    ph_props.operating_weeks_year = 50.0  # 250 days/yr
    ph_props.daily_operating_periods.add_period_to_collection(
        DailyOperationPeriod.from_start_end_hours(8.0, 20.0, 0.5, "occ")
    )
    # 12h/24h * 0.5 = 0.25 per operating day; 250/365 * 0.25 = 0.171233 -> 10 * 0.171233 = 1.712329 avg -> 2
    _set_room_people(rooms[0], 0.1, ph_sched)

    segment = BldgSegment()
    segment.phius_certification.building_category_type = NON_RESIDENTIAL
    rooms[0].properties.ph.ph_bldg_segment = segment

    model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(Model("ph_period", rooms=rooms).to_dict())
    derived, n_occ, _, wufi_n_occ, _ = _outputs(model)

    expected = 10.0 * (250.0 / 365.0) * 0.25
    assert derived == pytest.approx(expected)
    assert n_occ == 2
    assert wufi_n_occ == "2"


def test_calc_non_res_average_occupants_supports_fixed_interval_schedule():
    rooms = build_rooms(
        [RoomSpec("FixedRoom", 100.0, 0.0, None)],
        avg_occ_rate=1.0,
        people_per_area=0.1,  # 10 peak people
        apply_set_occupancy=False,
    )
    fixed_sched = ScheduleFixedInterval("Quarter_Hourly", [0, 1, 1, 1] * 8760, timestep=4)
    _set_room_people(rooms[0], 0.1, fixed_sched)  # 10 * 0.75 = 7.5 avg

    assert calc_non_res_average_occupants(rooms) == pytest.approx(7.5)


def test_occupant_quantity_rounding_and_residential_precedence():
    assert PhxZone(non_res_occupant_quantity=6.5).occupant_quantity == 7
    assert PhxZone(non_res_occupant_quantity=6.49).occupant_quantity == 6
    assert PhxZone(non_res_occupant_quantity=0.0).occupant_quantity == 0
    assert PhxZone(res_occupant_quantity=3.0, non_res_occupant_quantity=10.0).occupant_quantity == 3
    assert PhxZone(res_occupant_quantity=2.6).occupant_quantity == 2


def test_sub_hourly_ruleset_occupant_transitions_round_half_up_accurately():
    # 08:30-16:00 every day is 7.5 h/day; with 24 peak occupants -> 7.5 avg -> rounds to 8
    rooms = build_rooms(
        [RoomSpec("Studio", 100.0, 0.0, None)],
        avg_occ_rate=1.0,
        people_per_area=0.24,
        apply_set_occupancy=False,
    )
    day = ScheduleDay("Half_Hour_Day", [0.0, 1.0, 0.0], [Time(0, 0), Time(8, 30), Time(16, 0)])
    _set_room_people(rooms[0], 0.24, ScheduleRuleset("Half_Hour_Ruleset", day))
    segment = BldgSegment()
    segment.phius_certification.building_category_type = NON_RESIDENTIAL
    rooms[0].properties.ph.ph_bldg_segment = segment

    model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(Model("subhourly", rooms=rooms).to_dict())
    derived, n_occ, _, wufi_n_occ, _ = _outputs(model)

    assert derived == pytest.approx(7.5)
    assert n_occ == 8
    assert wufi_n_occ == "8"


def test_constant_07_schedule_with_5_peak_occupants_rounds_to_4():
    # sum([0.7] * 8760) / 8760 * 5 in Py3.10 is 3.499999999999448 without fsum; must export 4
    rooms = build_rooms(
        [RoomSpec("Office", 100.0, 0.0, None)],
        avg_occ_rate=1.0,
        people_per_area=0.05,
        apply_set_occupancy=False,
    )
    _set_room_people(rooms[0], 0.05, ScheduleRuleset.from_constant_value("Seventy_Pct", 0.7))
    segment = BldgSegment()
    segment.phius_certification.building_category_type = NON_RESIDENTIAL
    rooms[0].properties.ph.ph_bldg_segment = segment

    model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(Model("seventy_pct", rooms=rooms).to_dict())
    derived, n_occ, _, wufi_n_occ, _ = _outputs(model)

    assert derived == pytest.approx(3.5)
    assert n_occ == 4
    assert wufi_n_occ == "4"
