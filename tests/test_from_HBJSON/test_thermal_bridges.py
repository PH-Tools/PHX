# -*- Python Version: 3.10 -*-

"""Thermal Bridges come from each HB Room's collection, counted once per certified Variant."""

from __future__ import annotations

import pathlib

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy_ph.construction.thermal_bridge import PhThermalBridge
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection
from ladybug_geometry.geometry3d import LineSegment3D, Point3D, Vector3D

from PHX.from_HBJSON import create_project, read_HBJSON_file

HBJSON = (
    pathlib.Path(__file__).resolve().parents[1]
    / "reference_files"
    / "from_grasshopper_tests"
    / "hbjson"
    / "Multi_Room_Complete.hbjson"
)


def _run(key: str, length: float = 3.0, quantity: float = 1.0, psi: float = 0.1) -> PhThermalBridge:
    tb = PhThermalBridge(key, LineSegment3D.from_end_points(Point3D(), Point3D(length, 0, 0)))
    tb.quantity = quantity
    tb.psi_value = psi
    return tb


def _segment(name: str, is_certified: bool = True) -> BldgSegment:
    seg = BldgSegment()
    seg.identifier = name
    seg.display_name = name
    seg.is_certified = is_certified
    return seg


def _rooms(segment: BldgSegment, count: int, x0: float = 0) -> list[Room]:
    rooms = [
        Room.from_box(f"{segment.identifier}_R{i}", 4, 4, 3, origin=Point3D(x0 + 5 * i, 0, 0)) for i in range(count)
    ]
    for rm in rooms:
        rm.properties.ph.ph_bldg_segment = segment
    return rooms


def _convert(model: Model, group: bool = False):
    return create_project.convert_hb_model_to_PhxProject(model, _group_components=group)


def _variant_runs(project) -> list[list[str]]:
    return [sorted(tb.identifier for z in v.building.zones for tb in z.thermal_bridges) for v in project.variants]


def _psi_l(project) -> list[float]:
    return [
        round(sum(tb.psi_value * tb.length * tb.quantity for z in v.building.zones for tb in z.thermal_bridges), 6)
        for v in project.variants
    ]


def test_runs_on_any_room_of_a_segment_are_converted_once():
    a, b, c = _rooms(_segment("A"), 3)
    shared = ThermalBridgeCollection([_run("ab"), _run("base", quantity=2)])
    b.properties.ph.thermal_bridges = shared  # -- Not the first HB Room: v1 read only the first
    c.properties.ph.thermal_bridges = shared.with_added([_run("extra", 5)])

    project = _convert(Model("M", [a, b, c]))

    assert _variant_runs(project) == [["ab", "base", "extra"]]
    assert _psi_l(project) == _psi_l(_convert(Model("M", [a, b, c]), group=True)) == [round(0.1 * (3 + 2 * 3 + 5), 6)]


def test_each_certified_segment_counts_its_own_runs():
    rooms = _rooms(_segment("A"), 2) + _rooms(_segment("B"), 2, x0=20)
    rooms[0].properties.ph.thermal_bridges = ThermalBridgeCollection([_run("a1")])
    rooms[3].properties.ph.thermal_bridges = ThermalBridgeCollection([_run("b1"), _run("b2")])

    project = _convert(Model("M", rooms))

    assert sorted(_variant_runs(project)) == [["a1"], ["b1", "b2"]]


def test_a_run_in_two_certified_segments_is_refused():
    rooms = _rooms(_segment("A"), 1) + _rooms(_segment("B"), 1, x0=20)
    shared = ThermalBridgeCollection([_run("shared")])
    for rm in rooms:
        rm.properties.ph.thermal_bridges = shared

    with pytest.raises(ValueError, match="two certified Building Segments, 'A' and 'B'"):
        _convert(Model("M", rooms))


def test_a_run_shared_with_an_uncertified_neighbor_counts_once():
    rooms = _rooms(_segment("A"), 1) + _rooms(_segment("Neighbor", is_certified=False), 1, x0=20)
    shared = ThermalBridgeCollection([_run("shared")])
    for rm in rooms:
        rm.properties.ph.thermal_bridges = shared

    project = _convert(Model("M", rooms))

    assert _variant_runs(project) == [["shared"]]


def test_repeated_room_identifier_with_thermal_bridges_is_refused():
    (room,) = _rooms(_segment("A"), 1)
    room.properties.ph.thermal_bridges = ThermalBridgeCollection([_run("a")])
    copy = room.duplicate()  # -- Coincident copy: same runs, same HB Room identifier

    with pytest.raises(ValueError, match="used twice among certified HB Rooms"):
        _convert(Model("M", [room, copy]))


def test_prefixed_copy_doubles_the_runs_and_psi_l():
    rooms = _rooms(_segment("A"), 2)
    rooms[0].properties.ph.thermal_bridges = ThermalBridgeCollection([_run("a", quantity=2)])
    rooms[1].properties.ph.thermal_bridges = rooms[0].properties.ph.thermal_bridges.with_added([_run("b")])
    model = Model("M", rooms)
    copy = model.duplicate()
    copy.move(Vector3D(20, 0, 0))
    copy.add_prefix("B")
    model.add_model(copy)

    project = _convert(model)
    grouped = _convert(model, group=True)

    assert len(_variant_runs(project)[0]) == 4
    assert _psi_l(project) == _psi_l(grouped) == [round(2 * 0.1 * (2 * 3 + 3), 6)]


def test_v1_reference_file_keeps_its_seven_runs():
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(HBJSON))
    assert len(hb_model.properties.ph.thermal_bridges) == 7

    project = _convert(hb_model)

    assert [len(runs) for runs in _variant_runs(project)] == [7]


def test_a_conflicting_run_on_an_uncertified_neighbor_is_refused():
    rooms = _rooms(_segment("A"), 1) + _rooms(_segment("Neighbor", is_certified=False), 1, x0=20)
    rooms[0].properties.ph.thermal_bridges = ThermalBridgeCollection([_run("r")])
    rooms[1].properties.ph.thermal_bridges = rooms[0].properties.ph.thermal_bridges.transformed(
        "move", Vector3D(20, 0, 0)
    )

    with pytest.raises(ValueError, match="share the identifier 'r'"):
        _convert(Model("M", rooms))


def test_grouping_keeps_runs_with_different_f_rsi_apart():
    rooms = _rooms(_segment("A"), 1)
    low, high = _run("low"), _run("high")
    low.fRsi_value, high.fRsi_value = 0.62, 0.83
    low.display_name = high.display_name = "Balcony"
    rooms[0].properties.ph.thermal_bridges = ThermalBridgeCollection([low, high])

    grouped = _convert(Model("M", rooms), group=True)

    zone_runs = [tb for z in grouped.variants[0].building.zones for tb in z.thermal_bridges]
    assert sorted(tb.fRsi_value for tb in zone_runs) == [0.62, 0.83]
