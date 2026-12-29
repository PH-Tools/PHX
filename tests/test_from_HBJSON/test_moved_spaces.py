# -*- Python Version: 3.10 -*-

"""A PH-Space moved to another HB Room, of its own or another Building Segment, with its old HB Room still its host.

`Space.move()` and `add_new_space()` keep the old host on a live model. An HBJSON file gives the Space the
HB Room that contains it, so the live model must read HVAC and program from that HB Room too.
https://github.com/PH-Tools/PHX/issues/291
"""

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.lib.programtypes import program_type_by_identifier
from honeybee_ph.space import Space
from ladybug_geometry.geometry3d import Vector3D

from PHX.conversion import from_honeybee
from PHX.from_HBJSON import cleanup, create_variant
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.project import PhxProject
from PHX.model.spaces import PhxSpace
from tests.test_from_HBJSON.test_renewable_sharing import _array
from tests.test_from_HBJSON.test_supportive_sharing import _device, _kwh
from tests.test_from_HBJSON.test_ventilation_sharing import _from_file, _room, _segment, _system

READ = {"live": lambda m: m, "file": _from_file}


def _move_space(from_room: Room, to_room: Room) -> Space:
    """Move the HB Room's one PH-Space into another HB Room. Its host stays the first HB Room."""
    (space,) = from_room.properties.ph.spaces
    moved = space.move(Vector3D(to_room.center.x - from_room.center.x, 0, 0))
    from_room.properties.ph._spaces.remove(space)
    to_room.properties.ph.add_new_space(moved)
    assert moved.host is from_room
    return moved


def _moved_space_model(a_is_certified: bool = True) -> Model:
    """A's Space is in B, in another segment. A has a 20 kWh/yr device and a PV array, and each has its own ERV."""
    a, b = _room("A", 0, _segment("North", a_is_certified)), _room("B", 10, _segment("South"))
    a.properties.ph_hvac.add_supportive_device(_device())
    a.properties.ph_hvac.add_renewable_device(_array(1000))
    a.properties.ph_hvac.set_ventilation_system(_system("ERV-A", n_ducts=1))
    b.properties.ph_hvac.set_ventilation_system(_system("ERV-B", n_ducts=1))
    _move_space(a, b)
    return Model("moved", [a, b])


def _spaces(project: PhxProject, variant: int) -> dict[str, PhxSpace]:
    zones = project.variants[variant].building.zones
    return {space.display_name.strip("-"): space for zone in zones for space in zone.spaces}


def _warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "PHX.from_HBJSON._items_in_several_variants"]


@pytest.mark.parametrize("read", READ)
def test_the_old_hosts_devices_and_arrays_stay_in_its_own_variant(read):
    project = convert_hb_model_to_PhxProject(READ[read](_moved_space_model()))

    assert [_kwh(variant) for variant in project.variants] == [20.0, 0]
    assert [len(v.default_mech_collection.renewable_devices.devices) for v in project.variants] == [1, 0]


@pytest.mark.parametrize("read", READ)
def test_a_moved_space_gets_the_ventilator_of_the_hb_room_that_contains_it(read):
    project = convert_hb_model_to_PhxProject(READ[read](_moved_space_model()))

    north, south = (variant.default_mech_collection for variant in project.variants)
    assert [[d.display_name for d in c.devices] for c in (north, south)] == [["ERV-A"], ["ERV-B"]]
    assert len(south.vent_ducting) == 2
    assert {n: s.vent_unit_id_num for n, s in _spaces(project, 1).items()} == dict.fromkeys(
        "AB", south.devices[0].id_num
    )


@pytest.mark.parametrize("read", READ)
@pytest.mark.parametrize("a_in_model", [True, False], ids=["uncertified host", "host not in the model"])
def test_a_host_which_is_in_no_certified_segment_adds_nothing(read, a_in_model):
    model = _moved_space_model(a_is_certified=False)
    project = convert_hb_model_to_PhxProject(READ[read](model if a_in_model else Model("m", model.rooms[1:])))

    (south,) = project.variants
    assert _kwh(south) == 0 and south.default_mech_collection.renewable_devices.devices == []
    assert [d.display_name for d in south.default_mech_collection.devices] == ["ERV-B"]


def test_a_moved_space_gets_its_airflow_and_occupancy_as_after_a_round_trip():
    model = _moved_space_model()
    for room, program in zip(model.rooms, ("Plenum", "Generic Office Program")):
        room.properties.energy.program_type = program_type_by_identifier(program)
    for space in model.rooms[1].properties.ph.spaces:
        space.properties.ph._v_sup = None  # -- The host's program sets the airflow

    live, file = (_spaces(convert_hb_model_to_PhxProject(m), 1)["A"] for m in (model, _from_file(model)))

    assert live.ventilation.load.flow_supply == pytest.approx(file.ventilation.load.flow_supply) != 0
    assert live.peak_occupancy == pytest.approx(file.peak_occupancy) != 0
    assert live.occupancy.schedule.display_name == file.occupancy.schedule.display_name


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_copies_of_one_space_in_two_hb_rooms_each_get_their_own_hb_rooms_ventilator(order):
    """`Space.move()` keeps the Space's identifier, so both copies in 'South' have the same one."""
    a = _room("A", 0, _segment("North"))
    south = _segment("South")
    targets = [_room(name, 10 * (i + 1), south, with_space=False) for i, name in enumerate("BC")]
    for room in targets:
        copy = a.properties.ph.spaces[0].move(Vector3D(room.center.x - a.center.x, 0, 0))
        copy.name = f"Copy in {room.display_name}"
        room.properties.ph.add_new_space(copy)
        room.properties.ph_hvac.set_ventilation_system(_system(f"ERV-{room.display_name}"))

    project = convert_hb_model_to_PhxProject(Model("m", [a, *(targets[i] for i in order)]))

    assert {name: space.vent_unit_display_name for name, space in _spaces(project, 1).items()} == {
        "Copy in B": "ERV-B",
        "Copy in C": "ERV-C",
    }


def _own_program_model(n_segments: int = 1) -> Model:
    """A's Space is in B, in the same or another segment. Each HB Room has its own ERV, program and device."""
    a_segment = _segment("Building")
    rooms = [_room("A", 0, a_segment), _room("B", 10, a_segment if n_segments == 1 else _segment("South"))]
    for i, (room, program) in enumerate(zip(rooms, ("Plenum", "Generic Office Program"))):
        room.properties.ph_hvac.set_ventilation_system(_system(f"ERV-{room.display_name}"))
        room.properties.ph_hvac.add_supportive_device(_device(quantity=2 + 2 * i))
        room.properties.energy.program_type = program_type_by_identifier(program)
        room.properties.ph.spaces[0].properties.ph._v_sup = None  # -- The program sets the airflow
    _move_space(*rooms)
    return Model("m", rooms)


@pytest.mark.parametrize("read", READ)
def test_a_space_moved_within_one_segment_uses_the_hb_room_that_contains_it(caplog, read):
    project = convert_hb_model_to_PhxProject(READ[read](_own_program_model()))

    a, b = (_spaces(project, 0)[name] for name in "AB")
    assert a.vent_unit_display_name == b.vent_unit_display_name == "ERV-B"
    assert a.ventilation.load.flow_supply == pytest.approx(b.ventilation.load.flow_supply) != 0
    assert a.peak_occupancy == pytest.approx(b.peak_occupancy) != 0
    assert _kwh(project) == 60.0  # -- HB Room A is still in the segment, with its device
    assert _warnings(caplog) == []


@pytest.mark.parametrize("read", READ)
def test_a_space_without_a_host_uses_the_hb_room_that_contains_it(read):
    model = _moved_space_model()
    model.rooms[1].properties.ph.spaces[1].host = None

    project = convert_hb_model_to_PhxProject(READ[read](model))

    assert _spaces(project, 1)["A"].vent_unit_display_name == "ERV-B"


@pytest.mark.parametrize("read", [*READ, "feet"])
def test_a_host_which_is_an_outdated_copy_of_the_containing_hb_room_is_not_read(read):
    """B's Space has a host copied before B got its present systems and program. https://github.com/PH-Tools/PHX/issues/519"""
    b = _room("B", 0, _segment("South"))
    b.properties.ph_hvac.set_ventilation_system(_system("ERV-OLD"))
    b.properties.ph_hvac.add_supportive_device(old_device := _device("Old", quantity=8))
    b.properties.energy.program_type = program_type_by_identifier("Plenum")
    (space,) = b.properties.ph.spaces
    space.properties.ph._v_sup = None  # -- The program sets the airflow
    outdated = space.host = b.duplicate()
    b.properties.ph_hvac.set_ventilation_system(_system("ERV-B"))
    b.properties.ph_hvac.remove_supportive_device(old_device)
    b.properties.ph_hvac.add_supportive_device(_device("New"))
    b.properties.energy.program_type = program_type_by_identifier("Generic Office Program")
    model = Model("m", [b])
    saved = _spaces(from_honeybee(_from_file(model)), 0)["B"]

    project = from_honeybee(_use_units(model, "Feet") if read == "feet" else READ[read](model))

    phx_space = _spaces(project, 0)["B"]
    assert phx_space.vent_unit_display_name == "ERV-B"
    # -- Both are 0 in a Plenum
    assert phx_space.ventilation.load.flow_supply == pytest.approx(saved.ventilation.load.flow_supply) != 0
    assert phx_space.peak_occupancy == pytest.approx(saved.peak_occupancy) != 0
    assert _kwh(project) == 20.0
    assert space.host is outdated  # -- The user's own Space


def test_one_warning_names_the_space_its_old_host_and_both_segments(caplog):
    convert_hb_model_to_PhxProject(_moved_space_model())

    # -- And only one: the segments share no device, so the warning about shared items is not logged
    assert _warnings(caplog) == [
        "Some PH-Spaces have a host HB Room in another Building Segment. They use the HVAC and program of the HB Room "
        "that now contains them, and no longer follow their old host's ventilation system: "
        "'-A' (host HB Room 'A' of segment 'North', now in HB Room 'B' of segment 'South'). If a Space should "
        "keep its old host's system, check that the HB Room that contains the Space has it too."
    ]


@pytest.mark.parametrize("a_is_certified", [True, False], ids=["certified", "uncertified"])
def test_the_warning_names_the_old_hosts_current_segment(caplog, a_is_certified):
    """A host copied while HB Room A was still in 'South'."""
    model = _moved_space_model(a_is_certified)
    a, b = model.rooms
    outdated = a.duplicate()
    outdated.properties.ph.ph_bldg_segment = b.properties.ph.ph_bldg_segment
    b.properties.ph.spaces[1].host = outdated

    convert_hb_model_to_PhxProject(model)

    (warning,) = _warnings(caplog)
    assert "(host HB Room 'A' of segment 'North', now in HB Room 'B' of segment 'South')" in warning


def _use_units(model: Model, units: str) -> Model:
    """Convert the live Model in place, which keeps the hosts of its Spaces."""
    hosts = [space.host for room in model.rooms for space in room.properties.ph.spaces]
    model.convert_to_units(units)
    assert [space.host for room in model.rooms for space in room.properties.ph.spaces] == hosts
    return model


@pytest.mark.parametrize("a_in_model", [True, False], ids=["host in the model", "host not in the model"])
def test_the_warning_is_the_same_in_feet(caplog, a_in_model):
    """Conversion to metres works on a duplicate, whose Spaces no longer have their old hosts."""
    warnings = []
    for units in ("Meters", "Feet"):
        model = _moved_space_model()
        a, b = model.rooms
        caplog.clear()
        from_honeybee(_use_units(model if a_in_model else Model("m", [b]), units))
        warnings.append(_warnings(caplog))
        assert [space.host for space in b.properties.ph.spaces] == [b, a]  # -- The user's own Spaces

    in_metres, in_feet = warnings
    assert in_feet == in_metres
    assert len(in_feet) == 1 and "'-A' (host HB Room 'A' of segment 'North'" in in_feet[0]


@pytest.mark.parametrize("n_segments", [1, 2])
def test_a_moved_space_exports_the_same_in_feet(n_segments):
    results = []
    for units in ("Meters", "Feet"):
        model = _use_units(_own_program_model(n_segments), units)
        space = _spaces(from_honeybee(model), n_segments - 1)["A"]
        results.append((space.vent_unit_display_name, space.ventilation.load.flow_supply, space.peak_occupancy))

    in_metres, in_feet = results
    assert in_metres[0] == in_feet[0] == "ERV-B"
    assert in_feet[1:] == pytest.approx(in_metres[1:])
    assert 0 not in in_feet  # -- HB Room A's program gives 0 for both


def test_the_warning_stays_short_and_a_file_gives_none(caplog):
    north, south = _segment("North"), _segment("South")
    b = _room("B", 100, south)
    rooms = [_room(f"A{i}", 10 * i, north) for i in range(5)]
    for room in rooms:
        _move_space(room, b)
    model = Model("m", [*rooms, b])

    convert_hb_model_to_PhxProject(_from_file(model))
    assert _warnings(caplog) == []

    convert_hb_model_to_PhxProject(model)
    (warning,) = _warnings(caplog)
    assert "'-A0' (host" in warning and "'-A2' (host" in warning and "'-A3'" not in warning
    assert "segment 'South') and 2 more. If" in warning


def test_the_source_spaces_keep_their_host_and_a_second_conversion_gives_the_same_result():
    model = _moved_space_model()
    # -- Not the whole Model: conversion writes ID Numbers onto the source constructions
    ph_data = lambda: json.dumps([(r.properties.ph.to_dict(), r.properties.ph_hvac.to_dict()) for r in model.rooms])
    before = ph_data()

    results = []
    for _ in range(2):
        project = convert_hb_model_to_PhxProject(model)
        units = {name: space.vent_unit_display_name for name, space in _spaces(project, 1).items()}
        results.append(([_kwh(variant) for variant in project.variants], units))

    assert results == [([20.0, 0], {"A": "ERV-B", "B": "ERV-B"})] * 2
    a, b = model.rooms
    assert [space.host for space in b.properties.ph.spaces] == [b, a]
    assert ph_data() == before


def test_spaces_change_host_on_the_merged_hb_room_only():
    model = _moved_space_model()
    a, b = model.rooms
    merged = cleanup.merge_rooms([b], model.tolerance, model.angle_tolerance)

    create_variant._host_spaces_in_containing_rooms(b, [b])  # -- The user's own HB Room, unmerged
    assert [space.host for space in b.properties.ph.spaces] == [b, a]

    create_variant._host_spaces_in_containing_rooms(merged, [a])  # -- HB Rooms which contain none of the Spaces
    assert [space.host for space in merged.properties.ph.spaces] == [b, a]

    create_variant._host_spaces_in_containing_rooms(merged, [b])
    assert [space.host for space in merged.properties.ph.spaces] == [b, b]
