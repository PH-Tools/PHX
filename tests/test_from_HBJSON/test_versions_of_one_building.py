# -*- Python Version: 3.10 -*-

"""Certified Building Segments which share items: alternative versions of one building, side by side.

PHX cannot tell versions of one building from parts of one building, so every case counts everything on its
own HB Rooms once, and one warning names what several cases count.
https://github.com/PH-Tools/honeybee_ph/issues/199
"""

import copy
import json
import logging
import re
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy_ph.properties.load.people import PhDwellings
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection
from honeybee_phhvac.hot_water_piping_method import PhHwPipingMethodIndividualPipes
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from honeybee_phhvac.properties.room import RoomPhHvacProperties
from ladybug_geometry.geometry3d import Point3D, Vector3D

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_HBJSON._every_category import _thermal_bridge, every_category_model
from tests.test_from_HBJSON.test_every_category import EXPECTED, _from_file, metr_case, wufi_case

VERSIONS = ("Base", "Better", "Best")
READ = {"live": lambda m: m, "file": _from_file, "file twice": lambda m: _from_file(_from_file(m))}


def _version(source: Model, name: str, index: int) -> list[Room]:
    """The building again, as its own HB Rooms in its own Building Segment, holding the same shared items."""
    segment = BldgSegment()
    segment.identifier = segment.display_name = name
    segment.num_floor_levels = 2
    rooms = []
    for original in source.rooms:
        room = original.duplicate()
        room.identifier = f"{name}_{original.identifier}"
        for face in room.faces:
            face.identifier = f"{name}_{face.identifier}"
        room.move(Vector3D(0, 100.0 * index, 0))
        # -- HB Move also moves the items which hold geometry. These versions use the ones already drawn.
        room.properties.ph.thermal_bridges = original.properties.ph.thermal_bridges
        room.properties.ph_hvac.set_ventilation_system(original.properties.ph_hvac.ventilation_system)
        room.properties.ph_hvac.set_hot_water_system(original.properties.ph_hvac.hot_water_system)
        room.properties.ph.ph_bldg_segment = segment
        rooms.append(room)
    return rooms


def _three_versions() -> Model:
    """Three versions of one building. 'Best' has a better Ventilator on ERV-1, with the same ducts."""
    source = every_category_model()
    versions = [_version(source, name, i) for i, name in enumerate(VERSIONS)]
    better = versions[2][0].properties.ph_hvac.ventilation_system.duplicate()
    better.identifier, better.display_name = "id-ERV-1-best", "ERV-1 Best"
    unit = better.ventilation_unit.duplicate()
    unit.identifier, unit.display_name, unit.sensible_heat_recovery = "id-HRV-best", "HRV Best", 0.93
    better.ventilation_unit = unit
    for room in versions[2][:2]:
        room.properties.ph_hvac.set_ventilation_system(better)
    return Model("versions", [room for rooms in versions for room in rooms])


def _expected(name: str) -> dict:
    expected = copy.deepcopy(EXPECTED)
    if name == "Best":
        expected["devices"].remove(("HRV", (0.0, 0.0, 0.0)))
        expected["devices"] = sorted([*expected["devices"], ("HRV Best", (0.0, 0.0, 0.0))])
    return expected


def _metr_cases(project: PhxProject) -> dict[str, dict]:
    return {variant["n"]: variant for variant in generate_metr_json_dict(project)["lVariant"]}


def _wufi_cases(project: PhxProject) -> dict[str, ET.Element]:
    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    return {str(variant.findtext("Name")): variant for variant in root.iter("Variant")}


@pytest.mark.parametrize("group_components", [True, False], ids=["grouped", "ungrouped"])
@pytest.mark.parametrize("read", READ)
def test_every_version_is_a_complete_case_with_each_item_once(read, group_components):
    project = convert_hb_model_to_PhxProject(READ[read](_three_versions()), _group_components=group_components)

    for name, case in _metr_cases(project).items():
        assert metr_case(case) == _expected(name), name
    for name, case in _wufi_cases(project).items():
        assert wufi_case(case) == _expected(name), name
    assert tuple(_metr_cases(project)) == tuple(_wufi_cases(project)) == VERSIONS


def _written_cases(project: PhxProject) -> dict[str, tuple[str, str]]:
    """Each case's own METr JSON and WUFI XML text, without generated identifiers, its number and the shading.

    The other Building Segments shade each case, so a case on its own has fewer components and vertices.
    """

    def without_ids(text: str) -> str:
        return re.sub(r"[0-9a-f]{8}(-?[0-9a-f]{4}){3}-?[0-9a-f]{12}", "<id>", text)

    metr, wufi = _metr_cases(project), _wufi_cases(project)
    written = {}
    for name in metr:
        zones, hvac = metr[name]["building"]["lZone"], metr[name]["HVAC"]
        elements = [wufi[name].find(tag) for tag in ("Building/Zones", "HVAC", "PassivehouseData")]
        assert all(element is not None for element in elements)
        written[name] = (
            without_ids(json.dumps([zones, hvac, metr[name]["PHIUS"]])),
            without_ids("".join(ET.tostring(element, encoding="unicode") for element in elements)),
        )
    return written


def test_a_case_is_the_same_with_and_without_the_other_versions():
    """ID-Numbers, merged devices and occupancy start afresh in every case."""
    together = _written_cases(convert_hb_model_to_PhxProject(_from_file(_three_versions())))

    for name in VERSIONS:
        model = _from_file(_three_versions())
        alone = Model(name, [r for r in model.rooms if r.properties.ph.ph_bldg_segment.display_name == name])
        assert _written_cases(convert_hb_model_to_PhxProject(alone)) == {name: together[name]}


@pytest.mark.parametrize("read", ["live", "file"])
def test_converting_again_gives_the_same_cases_and_leaves_the_source_unchanged(read):
    model = READ[read](_three_versions())
    before = json.dumps(model.to_dict(), sort_keys=True)

    first, second = (_written_cases(convert_hb_model_to_PhxProject(model)) for _ in range(2))

    assert first == second
    assert json.dumps(model.to_dict(), sort_keys=True) == before


def test_occupants_stated_in_one_version_do_not_empty_the_others():
    """The versions share one dwelling, and only 'Best' states its number of people."""
    model = _three_versions()
    people = model.rooms[0].properties.energy.people.duplicate()
    people.properties.ph.dwellings = PhDwellings(1)
    for room in model.rooms:
        room.properties.energy.people = people.duplicate()
        room.properties.energy.people.properties.ph.dwellings = people.properties.ph.dwellings
        if room.properties.ph.ph_bldg_segment.display_name == "Best":
            room.properties.energy.people.properties.ph.number_people = 2.0

    cases = _metr_cases(convert_hb_model_to_PhxProject(model))

    occupants = {name: metr_case(case)["occupants"] for name, case in cases.items()}
    assert occupants["Base"] == occupants["Better"] == EXPECTED["occupants"]
    assert set(occupants["Best"].values()) == {0.0}  # -- Stated once, on the Zone
    assert cases["Best"]["building"]["lZone"][0]["loadsZ"]["nOcc"] == 12.0


def test_versions_copied_with_a_prefix_are_complete_too(caplog):
    """As HB Duplicate, Move and Add Prefix: every item but the Foundation is a new one."""
    base = every_category_model()
    better = base.duplicate()
    segment = better.rooms[0].properties.ph.ph_bldg_segment.duplicate()
    segment.identifier = segment.display_name = "Better"
    for room in better.rooms:
        room.move(Vector3D(0, 100, 0))
        room.add_prefix("Better")
        room.properties.ph.ph_bldg_segment = segment

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", base.rooms + better.rooms)))

    first, second = (metr_case(case) for case in _metr_cases(project).values())
    assert first == EXPECTED
    for kind in ("devices", "pv", "supportive", "exhaust", "pipes", "recirculation", "foundations", "thermal_bridges"):
        assert _values(second[kind]) == _values(EXPECTED[kind]), kind
    (warning,) = _sharing_warnings(caplog)
    assert "segment that has them: Foundations 'Slab'. This" in warning


def _values(records) -> list | float:
    """The records without their names, which a prefix changes."""
    return sorted(record[1:] for record in records) if isinstance(records, list) else records


# -----------------------------------------------------------------------------
# -- The one warning


def _sharing_warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "PHX.from_HBJSON._items_in_several_variants"]


def test_one_warning_names_what_several_cases_count(caplog):
    convert_hb_model_to_PhxProject(_from_file(_three_versions()))

    (record,) = [r for r in caplog.records if r.name == "PHX.from_HBJSON._items_in_several_variants"]
    assert record.levelno == logging.WARNING
    assert record.getMessage() == (
        "Building Segments 'Base', 'Better', 'Best' share items, which count in full in the case of each segment "
        "that has them: Thermal Bridges 'R1', 'R2'; Foundations 'Slab'; "
        "Ventilation Systems (ducts) 'ERV-1', 'ERV-2', 'ERV-1 Best'; "
        "Renewable Energy Devices 'P1', 'P2'; Supportive Devices 'Controls', 'Pump'; Exhaust Ventilators 'Dryer'; "
        "Hot Water Systems 'DHW'. This is right for alternative versions of one building. If the segments are parts "
        "of one building, assign each item to the HB Rooms of one segment only."
    )


def test_the_warning_stays_short_and_names_only_the_segments_that_share(caplog):
    model = every_category_model()
    versions = [_version(model, name, i) for i, name in enumerate(VERSIONS)]
    for room in [room for rooms in versions for room in rooms]:
        room.properties.ph.ph_foundations = []
        room.properties.ph.thermal_bridges = ThermalBridgeCollection()
        room.properties._ph_hvac = RoomPhHvacProperties(room)
    runs = ThermalBridgeCollection([_thermal_bridge(f"T{i}", i, 1, 0.7) for i in range(50)])
    for rooms in versions[1:]:
        rooms[0].properties.ph.thermal_bridges = runs

    convert_hb_model_to_PhxProject(Model("m", [room for rooms in versions for room in rooms]))

    (warning,) = _sharing_warnings(caplog)
    assert warning.startswith("Building Segments 'Better', 'Best' share items")
    assert "Thermal Bridges 'T0', 'T1', 'T10' and 47 more. This is" in warning


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_an_edited_copy_of_a_system_is_named_with_the_system_it_came_from(caplog, order):
    """Two Hot Water Systems with one tank and separate piping."""
    source = every_category_model()
    versions = [_version(source, name, i) for i, name in enumerate(VERSIONS[:2])]
    hot_water = source.rooms[2].properties.ph_hvac.hot_water_system
    edited = hot_water.duplicate()
    edited.identifier, edited.display_name = "id-DHW-edited", "DHW edited"
    edited.clear_distribution_piping()
    edited.clear_recirc_piping()
    versions[1][2].properties.ph_hvac.set_hot_water_system(edited)

    convert_hb_model_to_PhxProject(Model("m", [room for i in order for room in versions[i]]))

    (warning,) = _sharing_warnings(caplog)
    names = [("'DHW'", "'DHW edited'")[i] for i in order]
    assert f"Hot Water Systems {', '.join(names)}. This is" in warning


@pytest.mark.parametrize("typed", [{"number_tap_points": 4}, {"piping_method": PhHwPipingMethodIndividualPipes(12.0)}])
def test_typed_taps_and_pipe_lengths_are_named_and_an_empty_system_is_not(caplog, typed):
    rooms = [Room.from_box(name, 4, 4, 3, origin=Point3D(10 * i, 0, 0)) for i, name in enumerate("AB")]
    system = PhHotWaterSystem()
    for room in rooms:
        room.properties.ph_hvac.set_hot_water_system(system.as_read_only())
    convert_hb_model_to_PhxProject(Model("empty", rooms))
    assert _sharing_warnings(caplog) == []

    system = system.duplicate()
    for name, value in typed.items():
        setattr(system, name, value)
    for room in rooms:
        room.properties.ph_hvac.set_hot_water_system(system.as_read_only())
    convert_hb_model_to_PhxProject(Model("typed", rooms))
    assert len(_sharing_warnings(caplog)) == 1


def test_no_warning_for_one_case_or_for_a_share_of_the_load(caplog):
    """Six HB Rooms of one segment share everything; two segments share only heating and cooling."""
    convert_hb_model_to_PhxProject(every_category_model())

    source = every_category_model()
    versions = [_version(source, name, i) for i, name in enumerate(VERSIONS[:2])]
    for room in versions[1]:
        hvac = room.properties.ph_hvac
        room.properties.ph.ph_foundations = []
        room.properties.ph.thermal_bridges = ThermalBridgeCollection()
        room.properties._ph_hvac = RoomPhHvacProperties(room)
        for heater in hvac.heating_systems:
            room.properties.ph_hvac.add_heating_system(heater)
        for heat_pump in hvac.heat_pump_systems:
            room.properties.ph_hvac.add_heat_pump_system(heat_pump)
    convert_hb_model_to_PhxProject(Model("m", versions[0] + versions[1]))

    assert _sharing_warnings(caplog) == []
