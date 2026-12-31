# -*- Python Version: 3.10 -*-

"""Tests for PHX.from_HBJSON.cleanup.merge_process_loads device counting (PHX#153).

A device shared across merged HB-Rooms (same equipment identifier) becomes one device whose
quantity is the sum of the per-Room quantities. A stored 0, the legacy honeybee-ph default,
counts as one unit, so N Rooms give N devices for legacy and new files alike.

The Rooms of one dwelling share a Process load that is on several of them, so it counts once for each unit.
"""

import copy

import pytest
from honeybee.room import Room
from honeybee_energy.lib.schedules import schedule_by_identifier
from honeybee_energy.load.people import People
from honeybee_energy.load.process import Process
from honeybee_energy_ph.load.ph_equipment import (
    PhCustomAnnualElectric,
    PhCustomAnnualLighting,
    PhCustomAnnualMEL,
    PhDishwasher,
    PhElevatorGearedTraction,
    PhElevatorGearlessTraction,
    PhElevatorHydraulic,
    PhEquipment,
)
from honeybee_energy_ph.properties.load.people import PhDwellings

from PHX.from_HBJSON.cleanup import QUANTITY_PER_UNIT, merge_process_loads
from PHX.from_HBJSON.create_elec_equip import build_phx_elec_device


def _rooms_sharing_one_device(_room_count: int, _quantity: int) -> list[Room]:
    """N HB-Rooms, each with its own Process load carrying the same equipment identifier."""
    rooms = []
    for i in range(_room_count):
        equipment = PhCustomAnnualMEL()
        equipment.identifier = "shared_mel"
        equipment.energy_demand = 400.0
        equipment.quantity = _quantity
        process = Process(f"process_{i}", 100, schedule_by_identifier("Always On"), fuel_type="Electricity")
        process.properties.ph.ph_equipment = equipment
        room = Room.from_box(f"rm_{i}", 5, 5, 3)
        room.properties.energy.add_process_load(process)
        rooms.append(room)
    return rooms


@pytest.mark.parametrize("quantity, expected", [(0, 3), (1, 3), (2, 6)])
def test_a_device_shared_across_three_rooms_sums_its_quantity(quantity, expected):
    merged = merge_process_loads(_rooms_sharing_one_device(3, quantity))

    assert len(merged) == 1
    assert merged[0].properties.ph.ph_equipment.quantity == expected


def test_merging_leaves_the_source_rooms_unchanged():
    rooms = _rooms_sharing_one_device(3, 0)
    merge_process_loads(rooms)

    assert [rm.properties.energy.process_loads[0].properties.ph.ph_equipment.quantity for rm in rooms] == [0, 0, 0]


def test_a_device_built_from_a_merged_load_carries_no_honeybee_host():
    """The merged copy's equipment has its honeybee host set; the PHX device must not inherit it (PHX#155)."""
    merged = merge_process_loads(_rooms_sharing_one_device(2, 1))
    device = build_phx_elec_device(merged[0].properties.ph.ph_equipment)

    assert getattr(device, "host", None) is None
    assert copy.deepcopy(device).quantity == 2


# -- One dwelling with several Rooms ------------------------------------------


def _rooms(*_rooms: tuple[PhDwellings | None, list[Process]]) -> list[Room]:
    """HB-Rooms with the dwelling and the Process loads of each."""
    rooms = []
    for i, (dwelling, process_loads) in enumerate(_rooms):
        room = Room.from_box(f"rm_{i}", 5, 5, 3)
        if dwelling:
            people = People(f"people_{i}", 0.01, schedule_by_identifier("Always On"))
            people.properties.ph.dwellings = dwelling
            room.properties.energy.people = people
        for process_load in process_loads:
            room.properties.energy.add_process_load(process_load)
        rooms.append(room)
    return rooms


def _process(_identifier: str, _quantity: int = 1, _type: type[PhEquipment] = PhDishwasher) -> Process:
    """A Process load. Its PH-Equipment has one identifier for each type, like the defaults of honeybee-ph."""
    process = Process(_identifier, 100, schedule_by_identifier("Always On"), fuel_type="Electricity")
    process.properties.ph.ph_equipment = _type()
    process.properties.ph.ph_equipment.identifier = _type.__name__
    process.properties.ph.ph_equipment.quantity = _quantity
    return process


def _quantity(_rooms: list[Room]) -> int:
    (merged_load,) = merge_process_loads(_rooms)
    return merged_load.properties.ph.ph_equipment.quantity


@pytest.mark.parametrize(
    "num_units, num_rooms, quantity, expected",
    [
        pytest.param(1, 3, 1, 1, id="one unit"),
        pytest.param(1, 3, 0, 1, id="legacy quantity of 0"),
        pytest.param(1, 3, 2, 2, id="two appliances"),
        pytest.param(4, 1, 1, 1, id="four units in one Room"),
        pytest.param(4, 4, 1, 4, id="a Room for each unit"),
        pytest.param(4, 6, 1, 4, id="more Rooms than units"),
        pytest.param(2, 2, 2, 4, id="two appliances in each unit"),
        pytest.param(4, 1, 4, 4, id="the quantity of all units on one Room"),
    ],
)
def test_the_rooms_of_a_dwelling_share_one_process_load(num_units, num_rooms, quantity, expected):
    dwelling, process = PhDwellings(num_units), _process("one_component", quantity)

    assert _quantity(_rooms(*[(dwelling, [process])] * num_rooms)) == expected


def _multi_family_process(_identifier: str, _per_unit: int, _quantity: int, _type=PhDishwasher) -> Process:
    """The Process load of the multi-family component, which stores the quantity for one dwelling unit."""
    process = _process(_identifier, _quantity, _type)
    process.properties.ph.ph_equipment.user_data = {QUANTITY_PER_UNIT: _per_unit}
    return process


@pytest.mark.parametrize("equipment_type", [PhDishwasher, PhCustomAnnualElectric])
@pytest.mark.parametrize("num_rooms", [1, 3])
@pytest.mark.parametrize("stored", [8, 2], ids=["dwelling set before", "dwelling set after"])
def test_a_quantity_for_one_unit_counts_for_each_unit_of_the_dwelling(stored, num_rooms, equipment_type):
    process = _multi_family_process("one_component", 2, stored, equipment_type)

    assert _quantity(_rooms(*[(PhDwellings(4), [process])] * num_rooms)) == 8


def test_each_dwelling_uses_its_own_rule_for_the_same_appliance():
    """One dwelling from the multi-family component and one from Add Process Equipment, in both Room orders."""
    first, second = PhDwellings(3), PhDwellings(3)
    rooms = _rooms(
        *[(first, [_multi_family_process("multi_family", 1, 3)])] * 3, *[(second, [_process("add_process")])] * 3
    )

    assert _quantity(rooms) == _quantity(rooms[::-1]) == 6


@pytest.mark.parametrize("stored, expected", [("2", 2), ("2.0", 2), ("0", 1), (" ", 1), ("None", 1), (None, 1)])
def test_a_legacy_quantity_stored_as_text_is_a_number(stored, expected):
    assert _quantity(_rooms((None, [_process("one_component", stored)]))) == expected


@pytest.mark.parametrize("dwelling", [None, PhDwellings(1)], ids=["no dwelling", "a dwelling"])
def test_one_process_load_twice_on_a_room_is_two_appliances(dwelling):
    process = _process("one_component")

    assert _quantity(_rooms((dwelling, [process, process]))) == 2


def test_different_process_loads_in_one_dwelling_are_different_appliances():
    """Two kitchens in one home, each with a dishwasher from its own component."""
    dwelling = PhDwellings(1)

    assert _quantity(_rooms((dwelling, [_process("kitchen_1")]), (dwelling, [_process("kitchen_2")]))) == 2


def test_each_dwelling_and_each_room_without_a_dwelling_has_its_own_appliance():
    first, second, process = PhDwellings(1), PhDwellings(1), _process("one_component")
    dwellings = [first, second, first, None, second, None]

    assert _quantity(_rooms(*[(dwelling, [process]) for dwelling in dwellings])) == 4


def test_the_quantity_does_not_depend_on_the_order_of_the_rooms():
    """Also when two copies of one dwelling have a different number of units."""
    one_unit, two_units, process = PhDwellings(1), PhDwellings(2), _process("one_component")
    two_units.identifier = one_unit.identifier
    rooms = _rooms((one_unit, [process]), (two_units, [process]))

    assert _quantity(rooms) == _quantity(rooms[::-1]) == 2


@pytest.mark.parametrize(
    "equipment_type",
    [
        PhCustomAnnualElectric,
        PhCustomAnnualLighting,
        PhCustomAnnualMEL,
        PhElevatorHydraulic,
        PhElevatorGearedTraction,
        PhElevatorGearlessTraction,
    ],
)
def test_a_user_defined_load_adds_up_over_the_rooms_of_a_dwelling(equipment_type):
    """The Phius multi-family components give each Room an equal share of the building total."""
    dwelling, share = PhDwellings(1), _process("one_component", _type=equipment_type)

    assert _quantity(_rooms(*[(dwelling, [share])] * 3)) == 3
