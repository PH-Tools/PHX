# -*- Python Version: 3.10 -*-

"""Spaces merged by ventilator get the airflow-weighted average of their ventilation Utilization Patterns.

https://github.com/PH-Tools/PHX/issues/508
https://github.com/PH-Tools/PHX/issues/511
"""

import json
import logging
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.properties.ruleset import DailyOperationPeriod

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.identity_validation import IdentityValidationError
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_export.test_erv_room_merge_golden import _metr_room_lists
from tests.test_from_HBJSON.test_create_schedules.test_vent_pattern_per_room import _add_loads, _metr_speeds
from tests.test_from_HBJSON.test_ventilation_sharing import _room, _segment, _system

ALWAYS = ScheduleRuleset.from_constant_value("Always", 1.0)
CONTINUOUS = {"high": (24, 1.0)}
HALF = {"high": (24, 0.5)}


def _fan(_name: str, _periods: dict[str, tuple[float, float]], _days: float = 7) -> ScheduleRuleset:
    fan = ScheduleRuleset.from_constant_value(_name, 1.0)
    fan.properties.ph.operating_days_wk = _days
    for name, (hours, speed) in _periods.items():
        period = DailyOperationPeriod.from_operating_hours(hours, speed, name)
        fan.properties.ph.daily_operating_periods.add_period_to_collection(period)
    return fan


def _project(
    *_spaces: tuple[str, ScheduleRuleset, float, float], _merge: bool = True, _quantities: tuple[int, ...] = ()
) -> PhxProject:
    """Return a project with Spaces of (name, fan schedule, supply, extract in m3/h) on one ventilator."""
    segment, system = _segment("Building"), _system("ERV-1")
    rooms = []
    for i, (name, fan, supply, extract) in enumerate(_spaces):
        room = _add_loads(_room(name, 6 * i, segment), ALWAYS, _fan=fan)
        room.properties.ph_hvac.set_ventilation_system(system)
        space_flows = room.properties.ph.spaces[0].properties.ph
        space_flows._v_sup, space_flows._v_eta = supply / 3600, extract / 3600
        room.properties.ph.spaces[0].quantity = _quantities[i] if _quantities else 1
        rooms.append(room)
    return convert_hb_model_to_PhxProject(Model("model", rooms), _merge_spaces_by_erv=_merge)


def _wufi_rows(_project: PhxProject) -> list[tuple[float, float, dict[str, str]]]:
    """Return the design supply, design extract and pattern of each Ventilation Room in the WUFI XML."""
    root = ET.fromstring(generate_WUFI_XML_from_object(_project))
    patterns = {p.findtext("IdentNr"): {e.tag: e.text or "" for e in p} for p in root.iter("UtilizationPatternVent")}
    return [
        (
            float(room.findtext("DesignVolumeFlowRateSupply") or 0),
            float(room.findtext("DesignVolumeFlowRateExhaust") or 0),
            patterns[room.findtext("IdentNrUtilizationPatternVent")],
        )
        for room in root.iter("Room")
    ]


def _daily_airflow(_project: PhxProject) -> tuple[float, float]:
    """Return the average supply and extract airflow of the one merged row over the whole year."""
    ((supply, extract, p),) = _wufi_rows(_project)
    tiers = ("Maximum", "Standard", "Basic", "Minimum")
    fraction = sum(float(p[f"{t}_DOS"]) * float(p[f"{t}_PDF"]) for t in tiers) / 24
    fraction *= float(p["OperatingDays"]) * float(p["OperatingWeeks"]) / 365
    return supply * fraction, extract * fraction


def _metr_daily_airflow(_project: PhxProject) -> tuple[float, float]:
    """Return the same as '_daily_airflow', from the METr JSON."""
    metr = generate_metr_json_dict(_project)
    ((room,),) = _metr_room_lists(json.dumps(metr))
    (p,) = [p for p in metr["lUtilVentPH"] if p["id"] == room["idUPatV"]]
    fraction = sum(hours * speed for hours, speed in p["MSBMdf"]) / 24 * p["OperDw"] * p["OperWy"] / 365
    return room["dVFrSup"] * fraction, room["dVFrEx"] * fraction


@pytest.mark.parametrize("names", [("A", "B"), ("B", "A")])
def test_the_merged_row_keeps_the_airflow_whatever_the_names_of_the_spaces(names, caplog):
    project = _project((names[0], _fan("Day", CONTINUOUS), 90, 90), (names[1], _fan("Night", HALF), 90, 90))

    assert _daily_airflow(project) == pytest.approx((135, 135))
    assert _metr_daily_airflow(project) == pytest.approx((135, 135))
    assert "pattern" not in caplog.text


@pytest.mark.parametrize("quantities", [(3, 1), (1, 3)])
def test_the_merged_row_has_the_airflow_of_every_room_a_space_stands_for(quantities):
    fan = _fan("Day", CONTINUOUS)
    project = _project(("A", fan, 90, 90), ("B", fan, 90, 90), _quantities=quantities)

    ((supply, extract, _),) = _wufi_rows(project)
    ((metr_row,),) = _metr_room_lists(json.dumps(generate_metr_json_dict(project)))

    assert (supply, extract) == (360, 360)
    assert (metr_row["quantity"], metr_row["dVFrSup"], metr_row["dVFrEx"]) == (1, 360, 360)


def test_the_average_pattern_counts_every_room_a_space_stands_for(caplog):
    spaces = ("A", _fan("Day", CONTINUOUS), 90, 90), ("B", _fan("Night", HALF), 90, 90)

    project = _project(*spaces, _quantities=(3, 1))

    # -- 3 * 90 at full speed and 90 at half speed
    assert _daily_airflow(project) == pytest.approx((315, 315), abs=2)
    assert _metr_daily_airflow(project) == pytest.approx(_daily_airflow(project))
    assert "pattern" not in caplog.text


def test_a_space_with_quantity_0_has_no_part_in_the_average_pattern():
    spaces = [(name, _fan(name, periods), 90, 90) for name, periods in (("Day", CONTINUOUS), ("Night", HALF))]
    unused = ("Unused", _fan("Unused", {"high": (24, 0.1)}), 90, 90)

    project = _project(*spaces, unused, _quantities=(1, 1, 0))

    assert _daily_airflow(project) == _metr_daily_airflow(project) == pytest.approx((135, 135))
    assert "Average of Day, Night" in [pattern.name for pattern in project.utilization_patterns_ventilation]


def test_the_warning_counts_every_room_a_space_stands_for(caplog):
    project = _project(("A", _fan("Day", CONTINUOUS), 90, 30), ("B", _fan("Night", HALF), 90, 90), _quantities=(3, 1))

    generate_WUFI_XML_from_object(project)

    # -- Supply: (3 * 90 + 90 * 0.5) / 360. Extract: (3 * 30 + 90 * 0.5) / 180
    assert "supply airflow of 88%" in caplog.text
    assert "extract airflow of 75%" in caplog.text


def test_the_four_periods_are_averaged_by_airflow_and_hours():
    day = {"high": (10, 1.0), "minimum": (14, 0.5)}
    long_day = {"high": (16, 1.0), "minimum": (8, 0.2)}

    project = _project(("A", _fan("Day", day), 50, 50), ("B", _fan("Long", long_day), 100, 100))
    ((_, _, p),) = _wufi_rows(project)

    # -- Hours: (10 + 2 * 16) / 3 and (14 + 2 * 8) / 3. Low speed: (14 * 0.5 + 2 * 8 * 0.2) / 30
    assert (p["Maximum_DOS"], p["Maximum_PDF"]) == ("14.0", "1.0")
    assert (p["Minimum_DOS"], p["Minimum_PDF"]) == ("10.0", "0.34")
    assert p["Name"] == "Average of Day, Long"
    assert _metr_daily_airflow(project) == pytest.approx(_daily_airflow(project))


def test_different_operating_days_become_a_pattern_with_the_most_days():
    project = _project(("A", _fan("Week", CONTINUOUS), 90, 90), ("B", _fan("Weekend", CONTINUOUS, _days=3.5), 90, 90))

    ((_, _, p),) = _wufi_rows(project)

    assert (float(p["OperatingDays"]), float(p["Maximum_PDF"])) == (7, 0.75)
    assert _daily_airflow(project) == pytest.approx((135, 135))
    assert _metr_daily_airflow(project) == pytest.approx((135, 135))


@pytest.mark.parametrize("export", [generate_WUFI_XML_from_object, generate_metr_json_dict])
def test_supply_and_extract_with_different_averages_keep_the_total_and_warn(export, caplog):
    project = _project(("A", _fan("Day", CONTINUOUS), 90, 0), ("B", _fan("Night", HALF), 0, 90))
    assert "ERV-1" not in caplog.text

    with caplog.at_level(logging.WARNING):
        export(project)

    (warning,) = [r.message for r in caplog.records if "ERV-1" in r.message]
    assert "supply airflow of 100%" in warning
    assert "extract airflow of 50%" in warning
    assert sum(_daily_airflow(project)) == pytest.approx(90 + 45)


def test_spaces_with_one_pattern_add_none():
    fan, equal = _fan("Day", CONTINUOUS), _fan("Same_Values", CONTINUOUS)
    project = _project(("B", fan, 90, 90), ("A", equal, 90, 90), ("C", fan, 90, 90))

    assert [p.name for p in project.utilization_patterns_ventilation] == ["Day", "Same_Values"]
    ((_, _, p),) = _wufi_rows(project)
    assert p["Name"] == "Day"


def test_without_the_merge_no_pattern_is_added():
    spaces = (("A", _fan("Day", CONTINUOUS), 90, 90), ("B", _fan("Night", HALF), 90, 90))

    project = _project(*spaces, _merge=False)

    assert len(project.utilization_patterns_ventilation) == 2
    assert _metr_speeds(project) == {"A": 1.0, "B": 0.5}


def test_airflow_changed_after_the_conversion_is_not_exported_with_the_old_average(caplog):
    project = _project(("A", _fan("Day", CONTINUOUS), 90, 90), ("B", _fan("Night", HALF), 90, 90))
    for space in project.variants[0].zones[0].spaces:
        if "B" in space.display_name:
            space.ventilation.load.flow_supply = space.ventilation.load.flow_extract = 270

    ((_, _, p),) = _wufi_rows(project)

    assert p["Name"] == "Day"
    assert "on 'ERV-1'" in caplog.text
    assert "the model has no average of them" in caplog.text


def test_an_average_that_is_not_in_the_project_stops_the_export():
    project = _project(("A", _fan("Day", CONTINUOUS), 90, 90), ("B", _fan("Night", HALF), 90, 90))
    (average,) = project.variants[0].zones[0].merged_ventilation_patterns
    del project.utilization_patterns_ventilation.patterns[average.identifier]

    with pytest.raises(IdentityValidationError, match="merged_ventilation_patterns"):
        generate_WUFI_XML_from_object(project)
