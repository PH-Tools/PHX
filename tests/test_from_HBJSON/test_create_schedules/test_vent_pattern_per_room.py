# -*- Python Version: 3.10 -*-

"""A ventilation Utilization Pattern without PH periods depends on the Room, not only on its ventilation schedule.

https://github.com/PH-Tools/PHX/issues/500
"""

import uuid
import xml.etree.ElementTree as ET
from collections import Counter
from itertools import permutations

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.load.people import People
from honeybee_energy.load.ventilation import Ventilation
from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.properties.ruleset import DailyOperationPeriod
from honeybee_ph_utils.histogram import generate_histogram

from PHX.from_HBJSON import create_schedules
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.project import PhxProject
from PHX.model.schedules.ventilation import Vent_OperatingPeriod, Vent_UtilPeriods
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_HBJSON.test_ventilation_sharing import _from_file, _room, _segment

FAN = ScheduleRuleset.from_constant_value("Fan", 1.0)
ALWAYS = ScheduleRuleset.from_constant_value("Always", 1.0)
NEVER = ScheduleRuleset.from_constant_value("Never", 0.0)
DAY = ScheduleRuleset.from_daily_values("Day", [0] * 8 + [1] * 16)
EVENING = ScheduleRuleset.from_daily_values("Evening", [0] * 16 + [1] * 8)


def _add_loads(_room: Room, _people_schedule: ScheduleRuleset, _people_share: float = 0.5, _fan=FAN) -> Room:
    """Give the Room 0.1 m3/s, of which a share is for the people."""
    energy = _room.properties.energy
    energy.people = People(f"People_{_room.identifier}", 1 / _room.floor_area, _people_schedule)
    energy.ventilation = Ventilation(
        f"Vent_{_room.identifier}",
        flow_per_person=0.1 * _people_share,
        flow_per_zone=0.1 * (1 - _people_share),
        schedule=_fan,
    )
    return _room


def _wufi_speeds(_project: PhxProject) -> dict[str, float]:
    """Return the high speed of the pattern of each Ventilation Room in the WUFI XML."""
    root = ET.fromstring(generate_WUFI_XML_from_object(_project))
    speeds = {p.findtext("IdentNr"): p.findtext("Maximum_PDF") for p in root.iter("UtilizationPatternVent")}
    rooms = [e for e in root.iter() if e.find("IdentNrUtilizationPatternVent") is not None]
    return {
        str(r.findtext("Name")).strip("-"): float(speeds[r.findtext("IdentNrUtilizationPatternVent")] or 0)
        for r in rooms
    }


def _metr_speeds(_project: PhxProject) -> dict[str, float]:
    """Return the high speed of the pattern of each Ventilation Room in the METr JSON."""
    found: list[dict] = []
    speeds: dict[int, float] = {}

    def visit(_item) -> None:
        if isinstance(_item, dict):
            if "idUPatV" in _item:
                found.append(_item)
            speeds.update({p["id"]: p["MSBMdf"][0][1] for p in _item.get("lUtilVentPH", ())})
        for child in _item.values() if isinstance(_item, dict) else _item if isinstance(_item, list) else ():
            visit(child)

    visit(generate_metr_json_dict(_project))
    return {room["n"].strip("-"): speeds[room["idUPatV"]] for room in found}


def _registered(_rooms: list[Room]) -> tuple[PhxProject, dict[str, str | uuid.UUID]]:
    project = PhxProject()
    ids = create_schedules.add_all_HB_Model_ventilation_schedules_to_PHX_Project(project, Model("model", _rooms))
    return project, ids


@pytest.mark.parametrize("from_file", [False, True])
@pytest.mark.parametrize("order", permutations(("Occupied", "Empty", "Occupied_2")), ids="-".join)
def test_each_space_gets_the_pattern_of_its_own_room_in_any_order(order, from_file):
    segment = _segment("Building")
    rooms = [
        _add_loads(_room(name, 6 * i, segment), NEVER if name == "Empty" else ALWAYS) for i, name in enumerate(order)
    ]
    model = Model("model", rooms)

    project = convert_hb_model_to_PhxProject(_from_file(model) if from_file else model)

    expected = {"Occupied": 1.0, "Occupied_2": 1.0, "Empty": 0.5}
    assert _wufi_speeds(project) == expected
    assert _metr_speeds(project) == expected
    patterns = [
        (p.id_num, p.name, p.operating_periods.high.period_operation_speed)
        for p in project.utilization_patterns_ventilation
    ]
    assert patterns == [(1, "Fan", 0.5), (2, "Fan", 1.0)]


def test_equal_rooms_of_different_sizes_share_one_pattern():
    """Half speed is halfway between two periods, where a float error of one Room can select the other period."""
    rooms = []
    for i in range(40):
        room = Room.from_box(f"Room_{i}", 3 + i * 0.37, 4.1, 2.7)
        room.properties.energy.people = People(f"People_{i}", 0.03, EVENING)
        room.properties.energy.ventilation = Ventilation(
            f"Vent_{i}", flow_per_person=0.007, flow_per_area=0.00021, schedule=DAY
        )
        rooms.append(room)

    project, ids = _registered(rooms)

    assert len(project.utilization_patterns_ventilation) == 1
    assert set(ids.values()) == {"Day"}


def test_rooms_that_export_the_same_values_share_the_lowest_ones_in_any_order():
    """Speeds of 0.501, 0.502 and 0.503 are 0.5 in WUFI and METr. PHPP writes them unrounded."""
    for shares in permutations((0.499, 0.498, 0.497)):
        rooms = [_add_loads(Room.from_box(f"Room_{s}", 4, 4, 3), NEVER, s) for s in shares]

        project, _ = _registered(rooms)

        (pattern,) = project.utilization_patterns_ventilation
        assert pattern.operating_periods.high.period_operation_speed == pytest.approx(0.501, abs=1e-6)


def test_rooms_on_different_schedules_keep_their_own_patterns():
    other_fan = ScheduleRuleset.from_constant_value("Other_Fan", 1.0)
    rooms = [
        _add_loads(Room.from_box("A", 4, 4, 3), ALWAYS),
        _add_loads(Room.from_box("B", 4, 4, 3), ALWAYS, _fan=other_fan),
    ]

    project, ids = _registered(rooms)

    assert [p.name for p in project.utilization_patterns_ventilation] == ["Fan", "Other_Fan"]
    assert ids == {"A": "Fan", "B": "Other_Fan"}


def test_rooms_added_later_use_the_patterns_that_are_there():
    occupied, empty = (_add_loads(Room.from_box(s.identifier, 4, 4, 3), s) for s in (ALWAYS, NEVER))
    project, first_ids = _registered([occupied])

    model = Model("model", [empty, occupied])
    for _ in range(2):
        ids = create_schedules.add_all_HB_Model_ventilation_schedules_to_PHX_Project(project, model)

    patterns = project.utilization_patterns_ventilation
    assert len(patterns) == 2
    assert ids["Always"] == first_ids["Always"]
    assert patterns[ids["Always"]].operating_periods.high.period_operation_speed == 1.0
    assert patterns[ids["Never"]].operating_periods.high.period_operation_speed == 0.5


def test_the_periods_are_those_of_the_honeybee_ph_histogram():
    fractions = [0.1] * 3 + [0.25] * 2 + [0.4] * 7 + [0.55] * 5 + [0.85] * 4 + [1.0] * 3

    periods = create_schedules._four_part_sched(Counter(fractions))

    expected = generate_histogram(fractions, 4)
    for i, period in enumerate((periods.high, periods.standard, periods.basic, periods.minimum)):
        assert period.period_speed == pytest.approx(expected[i]["average_value"])
        assert period.period_operating_hours == pytest.approx(expected[i]["frequency"] * 24)


def test_a_schedule_named_like_the_key_of_another_pattern_keeps_its_own_pattern():
    rooms = [_add_loads(Room.from_box(s.identifier, 4, 4, 3), s) for s in (ALWAYS, NEVER)]
    _, ids = _registered(rooms)
    ph_style = ScheduleRuleset.from_constant_value(str(ids["Always"]), 1.0)
    period = DailyOperationPeriod.from_operating_hours(24, 0.75, "standard")
    ph_style.properties.ph.daily_operating_periods.add_period_to_collection(period)
    rooms.append(_add_loads(Room.from_box("PH_Style", 4, 4, 3), ALWAYS, _fan=ph_style))

    project, ids = _registered(rooms)

    pattern = project.utilization_patterns_ventilation[ids["PH_Style"]]
    assert pattern.operating_periods.standard.period_operation_speed == 0.75


def test_rooms_with_the_same_exported_hours_share_one_pattern_in_any_order():
    """1 hour a year at full speed is rounded away. For one of the Rooms the longest period then gives up 0.01 h."""
    for counts in permutations(((1, 2, 2, 8755), (1, 2, 3, 8754))):
        rooms = []
        for i, hours in enumerate(counts):
            values = [v for v, n in zip((1, 2 / 3, 1 / 3, 0), hours, strict=True) for _ in range(n)]
            room = Room.from_box(f"Room_{i}", 4, 4, 3)
            schedule = ScheduleFixedInterval("Few_Hours", values)
            room.properties.energy.ventilation = Ventilation(f"Vent_{i}", flow_per_zone=0.1, schedule=schedule)
            rooms.append(room)

        project, _ = _registered(rooms)

        assert len(project.utilization_patterns_ventilation) == 1


def test_an_empty_period_and_one_rounded_to_zero_hours_have_the_same_key():
    """The UUID of a pattern is made from the text of its values, and an empty period has the integer 0."""
    empty, rounded = (Vent_UtilPeriods(minimum=Vent_OperatingPeriod(zero, zero)) for zero in (0, 0.0))

    assert str(create_schedules._exported_values(empty)) == str(create_schedules._exported_values(rounded))
