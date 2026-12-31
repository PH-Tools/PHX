# -*- Python Version: 3.10 -*-

"""Tests for PHX.from_HBJSON.cleanup.merge_process_loads device counting (PHX#153).

A device shared across merged HB-Rooms (same equipment identifier) becomes one device whose
quantity is the sum of the per-Room quantities. A stored 0, the legacy honeybee-ph default,
counts as one unit, so N Rooms give N devices for legacy and new files alike.

The Rooms of one dwelling share its appliances, so there an appliance counts once for each unit.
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

from PHX.from_HBJSON.cleanup import merge_process_loads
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


def _rooms_of_dwellings(_dwellings: list[PhDwellings | None], _equipment: list[list[PhEquipment]]) -> list[Room]:
    """One HB-Room for each dwelling in the list (repeat one to give it several Rooms), with its equipment."""
    rooms = []
    for i, (dwelling, room_equipment) in enumerate(zip(_dwellings, _equipment, strict=True)):
        room = Room.from_box(f"rm_{i}", 5, 5, 3)
        if dwelling:
            people = People(f"people_{i}", 0.01, schedule_by_identifier("Always On"))
            people.properties.ph.dwellings = dwelling
            room.properties.energy.people = people
        for n, equipment in enumerate(room_equipment):
            process = Process(f"process_{i}_{n}", 100, schedule_by_identifier("Always On"), fuel_type="Electricity")
            process.properties.ph.ph_equipment = equipment
            room.properties.energy.add_process_load(process)
        rooms.append(room)
    return rooms


def _merged_quantities(_rooms: list[Room]) -> list[int]:
    return [load.properties.ph.ph_equipment.quantity for load in merge_process_loads(_rooms)]


def _dishwashers(*_quantities: int) -> list[PhEquipment]:
    dishwashers = [PhDishwasher.phius_default() for _ in _quantities]
    for dishwasher, quantity in zip(dishwashers, _quantities, strict=True):
        dishwasher.quantity = quantity
    return dishwashers


@pytest.mark.parametrize(
    "num_units, room_quantities, expected",
    [
        pytest.param(1, [[1], [1], [1]], 1, id="every Room has the appliance"),
        pytest.param(1, [[], [1], []], 1, id="one Room has the appliance"),
        pytest.param(1, [[0], [0], [0]], 1, id="legacy quantity of 0"),
        pytest.param(1, [[2], [2], [2]], 2, id="two appliances in the dwelling"),
        pytest.param(1, [[1, 1], [1, 1]], 2, id="the appliance twice in each Room"),
        pytest.param(4, [[4]], 4, id="four units in one Room"),
        pytest.param(4, [[2], [2]], 4, id="four units in two Rooms"),
        pytest.param(4, [[1]] * 4, 4, id="four units in four Rooms"),
        pytest.param(4, [[1]] * 6, 4, id="four units in six Rooms"),
    ],
)
def test_an_appliance_is_counted_once_for_each_unit_of_a_dwelling(num_units, room_quantities, expected):
    dwelling = PhDwellings(num_units)
    rooms = _rooms_of_dwellings([dwelling] * len(room_quantities), [_dishwashers(*q) for q in room_quantities])

    assert _merged_quantities(rooms) == [expected]


def test_each_dwelling_and_each_room_without_a_dwelling_has_its_own_appliance():
    first, second = PhDwellings(1), PhDwellings(1)
    dwellings = [first, second, first, None, second, None]

    assert _merged_quantities(_rooms_of_dwellings(dwellings, [_dishwashers(1) for _ in dwellings])) == [4]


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
    share = equipment_type()
    share.quantity = 1
    dwelling = PhDwellings(1)

    assert _merged_quantities(_rooms_of_dwellings([dwelling] * 3, [[share]] * 3)) == [3]
