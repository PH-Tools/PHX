"""Phius non-residential Process Loads built from the Honeybee-Energy equipment loads."""

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.load.equipment import ElectricEquipment
from honeybee_energy.load.people import People
from honeybee_energy.load.process import Process
from honeybee_energy.schedule.day import ScheduleDay
from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.load.ph_equipment import PhCustomAnnualMEL
from ladybug.dt import Date, Time

from PHX.from_HBJSON import create_project, create_schedules
from PHX.from_HBJSON.create_building import create_zone_from_hb_room
from PHX.from_HBJSON.create_process_loads import annual_full_load_hours, build_process_loads_from_hb_rooms
from PHX.model.project import PhxProject
from tests.test_from_HBJSON.test_create_rooms._occupancy_fixtures import NON_RES_FIXTURE, load_hb_model
from tests.test_from_HBJSON.test_moved_spaces import _move_space
from tests.test_from_HBJSON.test_ventilation_sharing import _room, _segment


def _constant(_identifier: str, _value: float) -> ScheduleRuleset:
    return ScheduleRuleset.from_constant_value(_identifier, _value)


def _room_with_equipment(_watts_per_m2: float, _fraction: float) -> Room:
    hb_room = Room.from_box("Lab", width=5, depth=4, height=3)  # -- 20 m2 floor
    hb_room.properties.energy.electric_equipment = ElectricEquipment(
        "Lab_Equipment", _watts_per_m2, _constant("Lab_Equipment_Schedule", _fraction)
    )
    return hb_room


def test_electric_equipment_becomes_one_annual_energy_row():
    """W/m2 x floor area x the schedule's full-load hours becomes the row's annual kWh."""
    rows = build_process_loads_from_hb_rooms([_room_with_equipment(10.0, 0.5)])

    assert [row.display_name for row in rows] == ["Lab: Electric Equipment"]
    assert rows[0].annual_energy_kwh == pytest.approx(10.0 * 20.0 * 0.5 * 8760 / 1000)
    assert rows[0].inside_thermal_envelope


def test_each_electric_process_load_is_its_own_row():
    """A special load keeps its own line; gas and zero-watt Process loads are not exported."""
    hb_room = _room_with_equipment(0.0, 1.0)
    for process in (
        Process("Kiln", 500.0, _constant("Kiln_Schedule", 1.0), "Electricity"),
        Process("Gas_Range", 800.0, _constant("Gas_Schedule", 1.0), "NaturalGas"),
        Process("PH_Placeholder", 0.0, _constant("Zero_Watt_Schedule", 1.0), "Electricity"),
    ):
        process.display_name = process.identifier
        hb_room.properties.energy.add_process_load(process)

    rows = build_process_loads_from_hb_rooms([hb_room])

    assert [(row.display_name, row.annual_energy_kwh) for row in rows] == [("Lab: Kiln", pytest.approx(4380.0))]


def _converted_zones(_non_residential: bool):
    hb_model = load_hb_model(NON_RES_FIXTURE)
    for hb_room in hb_model.rooms:
        if _non_residential:
            segment = hb_room.properties.ph.ph_bldg_segment.duplicate()  # -- Read-only on the HB Room
            segment.phius_certification.building_category_type = 2
            hb_room.properties.ph.ph_bldg_segment = segment
        # -- A real-watt Process carrying PH Equipment, as the residential components build them.
        process = Process(f"{hb_room.identifier}_MEL", 100.0, _constant("MEL_Schedule", 1.0), "Electricity")
        process.display_name = "MEL"
        process.properties.ph.ph_equipment = PhCustomAnnualMEL()
        hb_room.properties.energy.add_process_load(process)
    project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True, _merge_faces=False)
    return [zone for variant in project.variants for zone in variant.building.zones]


def test_phius_non_residential_zone_takes_equipment_from_honeybee_loads():
    """Non-res: one ElectricEquipment row and one Process row per source Room; no PH appliance devices."""
    zones = _converted_zones(_non_residential=True)

    rows = [row for zone in zones for row in zone.process_loads]
    assert len(rows) == 8
    assert sum("Electric Equipment" in row.display_name for row in rows) == 4
    assert sum(row.display_name.endswith(": MEL") for row in rows) == 4
    assert all(len(zone.elec_equipment_collection.devices) == 0 for zone in zones)


def test_phius_residential_zone_has_no_process_loads():
    """Residential models keep PH appliance equipment and get no Honeybee-derived process loads."""
    zones = _converted_zones(_non_residential=False)

    assert all(zone.process_loads == [] for zone in zones)
    assert sum(len(zone.elec_equipment_collection.devices) for zone in zones) > 0


@pytest.mark.parametrize(
    "schedule, expected_hours",
    [
        (ScheduleFixedInterval("Quarter_Hourly", [0, 1, 1, 1] * 8760, timestep=4), 6570.0),
        (ScheduleFixedInterval("Leap_Year", [0.5] * 8784, start_date=Date(1, 1, leap_year=True)), 4380.0),
        # -- 29 February counts: 24 of the 8784 hours.
        (ScheduleFixedInterval("Leap_Day", [1] * 24, start_date=Date(2, 29, leap_year=True)), 24 / 8784 * 8760),
    ],
)
def test_fixed_interval_full_load_hours_use_every_timestep_on_a_8760_hour_year(schedule, expected_hours):
    """Sub-hourly values are all counted, and a leap-year schedule scales to 8760 h like a ruleset."""
    assert annual_full_load_hours(schedule) == pytest.approx(expected_hours)


def test_full_load_hours_of_an_interpolated_ruleset_are_the_mean_of_honeybees_own_values():
    """The values are not moved by one minute, as they are to line up two schedules."""
    ramp = ScheduleDay("Ramp", [0, 1], [Time(0, 0), Time(8, 0)], interpolate=True)
    schedule = ScheduleRuleset("Ramp", ramp)

    assert annual_full_load_hours(schedule) == pytest.approx(sum(schedule.values(timestep=60)) / 60)


def test_merged_rooms_keep_one_row_and_one_schedule_per_source_room():
    """Rooms merged into one zone each keep their own equipment schedule (the merge keeps only one)."""
    hb_model = load_hb_model(NON_RES_FIXTURE)
    segment = hb_model.rooms[0].properties.ph.ph_bldg_segment.duplicate()
    segment.phius_certification.building_category_type = 2
    segment = segment.as_read_only()
    for i, hb_room in enumerate(hb_model.rooms, start=1):
        hb_room.properties.ph.ph_bldg_segment = segment
        hb_room.properties.energy.electric_equipment = ElectricEquipment(
            f"Equipment_{i}", 10.0, _constant(f"Equipment_Schedule_{i}", i / 10)
        )
    project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True, _merge_faces=False)
    zones = [zone for variant in project.variants for zone in variant.building.zones]

    assert len(zones) == 1
    assert [(row.display_name, row.annual_energy_kwh) for row in zones[0].process_loads] == [
        (f"{hb_room.display_name}: Electric Equipment", pytest.approx(10.0 * hb_room.floor_area * i / 10 * 8.76))
        for i, hb_room in enumerate(hb_model.rooms, start=1)
    ]


@pytest.mark.parametrize("spaceless, row_order", [([2], [4, 3, 1, 2]), ([1, 2, 3, 4], [1, 2, 3, 4])])
def test_rooms_without_spaces_still_contribute_their_process_loads(spaceless, row_order):
    """Source Rooms with no PH Spaces count too, after the Space hosts, which keep their Space order."""
    hb_model = load_hb_model(NON_RES_FIXTURE)
    segment = hb_model.rooms[0].properties.ph.ph_bldg_segment.duplicate()
    segment.phius_certification.building_category_type = 2
    segment = segment.as_read_only()
    for i, hb_room in enumerate(hb_model.rooms, start=1):
        hb_room.properties.ph.ph_bldg_segment = segment
        hb_room.properties.energy.electric_equipment = ElectricEquipment(
            f"Equipment_{i}", 10.0, _constant(f"Equipment_Schedule_{i}", i / 10)
        )
        process = Process(f"Kiln_{i}", 100.0 * i, _constant(f"Kiln_Schedule_{i}", 1.0), "Electricity")
        process.display_name = "Kiln"
        hb_room.properties.energy.add_process_load(process)
        for space in hb_room.properties.ph.spaces:
            space.number = str(9 - i)  # -- Spaces sort in the reverse of the Rooms' order
        if i in spaceless:
            hb_room.properties.ph.spaces.clear()

    project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True, _merge_faces=False)
    (zone,) = [zone for variant in project.variants for zone in variant.building.zones]

    expected = []
    for i in row_order:
        hb_room = hb_model.rooms[i - 1]
        equipment_kwh = 10.0 * hb_room.floor_area * i / 10 * 8.76
        expected.append((f"{hb_room.display_name}: Electric Equipment", pytest.approx(equipment_kwh)))
        expected.append((f"{hb_room.display_name}: Kiln", pytest.approx(100.0 * i * 8.76)))
    assert [(row.display_name, row.annual_energy_kwh) for row in zone.process_loads] == expected


def test_the_old_host_of_a_moved_space_adds_no_loads_or_occupants():
    """A direct caller's Space can still name the Room it was moved from, which is not a source Room."""
    segment = _segment("Lab")
    segment.phius_certification.building_category_type = 2
    room_a, room_b = _room("A", 0, segment), _room("B", 10, segment)
    _move_space(room_a, room_b)
    for hb_room in (room_a, room_b):
        hb_room.properties.energy.electric_equipment = ElectricEquipment("Equipment", 10.0, _constant("On", 1.0))
        hb_room.properties.energy.people = People("People", 0.1, _constant("Occupied", 1.0))

    project = PhxProject()
    create_schedules.add_all_HB_schedules_to_PHX_Project(project, Model("moved", [room_a, room_b]))
    zone = create_zone_from_hb_room(
        room_b,
        project.utilization_patterns_ventilation,
        project.utilization_patterns_occupancy,
        project.utilization_patterns_lighting,
        _source_hb_rooms=[room_b],
    )

    assert [row.display_name for row in zone.process_loads] == ["B: Electric Equipment"]
    assert zone.non_res_occupant_quantity == pytest.approx(0.1 * room_b.floor_area)
