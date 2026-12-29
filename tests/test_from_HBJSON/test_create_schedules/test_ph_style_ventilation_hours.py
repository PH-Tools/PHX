"""The standard, basic and minimum periods of a PH-style ventilation schedule cannot be more than 24 h/day (#503)."""

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.load.ventilation import Ventilation
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.properties.ruleset import DailyOperationPeriod
from honeybee_ph.bldg_segment import BldgSegment
from ladybug_geometry.geometry3d.pointvector import Point3D

from PHX.from_HBJSON import create_project
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject


def _model(**_hours: float) -> Model:
    """Return a Model, read from HBJSON, of one Room with these hours of ventilation in each period."""
    schedule = ScheduleRuleset.from_constant_value("Fan_Schedule", 0.5)
    for name, hours in _hours.items():
        period = DailyOperationPeriod.from_operating_hours(hours, 0.5, name)
        schedule.properties.ph.daily_operating_periods.add_period_to_collection(period)
    room = Room.from_box("Fan_Room", 5, 5, 3)
    room.properties.energy.ventilation = Ventilation("Ventilation", flow_per_zone=0.1, schedule=schedule)
    return Model.from_dict(json.loads(json.dumps(Model("Test", rooms=[room]).to_dict())))


@pytest.mark.parametrize(
    ("hours", "total"),
    [
        ({"standard": 20, "minimum": 10}, "30 h/day"),
        ({"high": 4, "standard": 24, "basic": 24, "minimum": 24}, "72 h/day"),
        ({"standard": 12, "basic": 12.01}, "24.01 h/day"),
    ],
)
def test_lower_periods_of_more_than_24_hours_are_refused(monkeypatch, hours, total):
    def refuse_to_build(*args, **kwargs):
        raise AssertionError("A PHX Project was built before the model was refused.")

    monkeypatch.setattr(create_project, "PhxProject", refuse_to_build)
    model = _model(**hours)
    before = model.to_dict()

    with pytest.raises(ValueError, match="ventilation schedule 'Fan_Schedule'") as error:
        convert_hb_model_to_PhxProject(model)

    assert "HB Room 'Fan_Room'" in str(error.value)
    assert total in str(error.value)
    assert model.to_dict() == before


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        ({"standard": 16, "minimum": 8}, [0, 16, 0, 8]),
        ({"standard": 8.005, "basic": 8.005, "minimum": 7.99}, None),
        ({"standard": 8.1, "basic": 7.9, "minimum": 8.0}, [0, 8.1, 7.9, 8]),  # -- 24.000000000000004
        ({"high": 24, "standard": 10}, [14, 10, 0, 0]),  # -- High speed gets the rest
    ],
)
def test_lower_periods_of_up_to_24_hours_convert(hours, expected):
    project = convert_hb_model_to_PhxProject(_model(**hours))

    (schedule,) = project.utilization_patterns_ventilation.patterns.values()
    periods = schedule.operating_periods
    result = [p.period_operating_hours for p in (periods.high, periods.standard, periods.basic, periods.minimum)]
    assert min(result) >= 0
    assert sum(result) == pytest.approx(24)
    if expected:
        assert result == pytest.approx(expected)


def test_a_room_that_is_not_certified_does_not_stop_the_conversion():
    """Its schedule is not exported."""
    model = _model(standard=20, minimum=10)
    segment = BldgSegment()
    segment.is_certified = False
    model.rooms[0].properties.ph.ph_bldg_segment = segment
    model.add_room(Room.from_box("Certified", 5, 5, 3, origin=Point3D(20, 0, 0)))

    assert convert_hb_model_to_PhxProject(model).variants
