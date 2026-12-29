import itertools

import pytest

from PHX.model.schedules import ventilation


def test_vent_schedule_empty(reset_class_counters):
    obj_1 = ventilation.PhxScheduleVentilation()
    assert obj_1.id_num == 1
    obj_2 = ventilation.PhxScheduleVentilation()
    assert obj_2.id_num == 2
    assert obj_1 != obj_2


def test_vent_schedule_empty_force_24(reset_class_counters):
    obj = ventilation.PhxScheduleVentilation()
    obj.force_max_utilization_hours()
    assert obj.operating_periods.high.period_operating_hours == 24


def test_vent_schedule_custom(reset_class_counters):
    obj = ventilation.PhxScheduleVentilation(
        operating_periods=ventilation.Vent_UtilPeriods(
            high=ventilation.Vent_OperatingPeriod(10, 0.98),
            standard=ventilation.Vent_OperatingPeriod(10, 0.77),
            basic=ventilation.Vent_OperatingPeriod(2, 0.50),
            minimum=ventilation.Vent_OperatingPeriod(2, 0.24),
        )
    )
    obj.force_max_utilization_hours()
    assert obj
    assert obj.operating_periods.high.period_operating_hours == 10


def test_vent_schedule_over_24_force_24(reset_class_counters):
    obj = ventilation.PhxScheduleVentilation(
        operating_periods=ventilation.Vent_UtilPeriods(
            high=ventilation.Vent_OperatingPeriod(25, 0.98),  # <-- over 24
            standard=ventilation.Vent_OperatingPeriod(0, 0.0),
            basic=ventilation.Vent_OperatingPeriod(0, 0.0),
            minimum=ventilation.Vent_OperatingPeriod(0, 0.0),
        )
    )
    obj.force_max_utilization_hours()
    assert obj
    assert obj.operating_periods.high.period_operating_hours == 24


def _hours_after_force_24(_high: float, _standard: float, _basic: float, _minimum: float) -> list[float]:
    """Return the hours of the four periods, from high to minimum, after they are forced to 24 hours."""
    hours = (_high, _standard, _basic, _minimum)
    periods = ventilation.Vent_UtilPeriods(*(ventilation.Vent_OperatingPeriod(h, 0.5) for h in hours))
    ventilation.PhxScheduleVentilation(operating_periods=periods).force_max_utilization_hours()
    return [p.period_operating_hours for p in (periods.high, periods.standard, periods.basic, periods.minimum)]


@pytest.mark.parametrize(
    ("hours_per_year", "expected"),
    [
        # -- Rounded, the three lower periods are 24.01 hours: the longest one gives up the 0.01.
        ((1, 2, 2, 8755), [0, 0.01, 0.01, 23.98]),
        ((1, 2, 8755, 2), [0, 0.01, 23.98, 0.01]),
        ((1, 8755, 2, 2), [0, 23.98, 0.01, 0.01]),
        # -- They are 23.99 hours: high speed gets the 0.01.
        ((2, 8758, 0, 0), [0.01, 23.99, 0, 0]),
    ],
)
def test_vent_schedule_force_24_rounds_the_periods_to_24_hours(reset_class_counters, hours_per_year, expected):
    assert _hours_after_force_24(*(hours * 24 / 8760 for hours in hours_per_year)) == pytest.approx(expected)


def test_vent_schedule_force_24_never_gives_negative_hours(reset_class_counters):
    for lower in itertools.product(range(0, 12), repeat=3):
        for rest in range(4):  # -- The period with the rest of the 8760 hours
            hours_per_year = [*lower[:rest], 8760 - sum(lower), *lower[rest:]]
            result = _hours_after_force_24(*(hours * 24 / 8760 for hours in hours_per_year))

            assert not any(str(hours).startswith("-") for hours in result), hours_per_year
            assert sum(result) == pytest.approx(24, abs=1e-9), hours_per_year


def test_vent_schedules_different_hash(reset_class_counters):
    obj_1 = ventilation.PhxScheduleVentilation()
    obj_2 = ventilation.PhxScheduleVentilation()

    assert hash(obj_1) != hash(obj_2)

    # -- try adding to a set
    s_1 = set()
    s_1.add(obj_1)
    s_1.add(obj_2)
    assert len(s_1) == 2
