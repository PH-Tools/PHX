# -*- Python Version: 3.10 -*-

"""One HB Model with all ten kinds of shared object, for the integrated shared-collections tests.

It is the six-HB-Room example of the shared collections v2 plan, with fixed identifiers and values:

* HB Rooms A to F in one certified Building Segment, with 2, 1, 1, 0, 1 and 2 PH Spaces, People and one
  building-wide MEL load divided over the HB Rooms.
* ERV-1 serves A and B, and ERV-2 (the same Ventilator, its own ducts) serves E and F.
* One heater and two heat pumps condition every HB Room.
* A carries two Supportive Devices, B a dryer, C a 4-tap Hot Water System and D a Foundation.
* One Thermal Bridge belongs to every HB Room, and a second one (quantity 3, another fRsi) to F alone.
* PV array P1 is on every HB Room and P2 on B alone.

The builder also runs on the released v1 packages, which is how the frozen v1 file was made. In v1 both Thermal
Bridges sit on the Building Segment, as v1 could not keep one on F alone. To write it again, from an environment
with honeybee-ph 1.33.105 installed:

    python tests/test_from_HBJSON/_every_category.py <path to the .hbjson>
"""

import json
import pathlib
import sys

from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.lib.schedules import schedule_by_identifier
from honeybee_energy.load.people import People
from honeybee_energy.load.process import Process
from honeybee_energy_ph.construction.thermal_bridge import PhThermalBridge
from honeybee_energy_ph.load.ph_equipment import PhCustomAnnualMEL
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.foundations import PhSlabOnGrade
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from honeybee_ph_standards.programtypes.default_elec_equip import ph_default_equip
from honeybee_phhvac.ducting import PhDuctElement, PhDuctSegment
from honeybee_phhvac.heat_pumps import PhHeatPumpAnnual, PhHeatPumpRatedMonthly
from honeybee_phhvac.heating import PhHeatingDirectElectric
from honeybee_phhvac.hot_water_devices import PhHvacHotWaterHeaterElectric, PhHvacHotWaterTank
from honeybee_phhvac.hot_water_piping import PhHvacPipeBranch, PhHvacPipeElement, PhHvacPipeSegment, PhHvacPipeTrunk
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice
from honeybee_phhvac.supportive_device import PhSupportiveDevice
from honeybee_phhvac.ventilation import ExhaustVentDryer, PhVentilationSystem, Ventilator
from ladybug_geometry.geometry3d import Face3D, LineSegment3D, Point3D, Vector3D

MEL_KWH = 12_000.0
SPACES_PER_ROOM = {"A": 2, "B": 1, "C": 1, "D": 0, "E": 1, "F": 2}
VENTILATED = "ABEF"
V1_FILE = pathlib.Path(__file__).resolve().parents[1] / "reference_files" / "shared_collections" / "v1_1_33_105.hbjson"


def identifier_of(name: str) -> str:
    """Never the name itself, so an export that copied a name into an identifier would be noticed."""
    return f"id-{name.replace(' ', '-')}"


def _named(item, name: str, **values):
    item.identifier = identifier_of(name)
    item.display_name = name
    for key, value in values.items():
        assert hasattr(item, key), f"{type(item).__name__}.{key}"
        setattr(item, key, value)
    return item


def _line(length: float) -> LineSegment3D:
    return LineSegment3D(Point3D(0, 0, 0), Vector3D(length, 0, 0))


def _add_space(room: Room, name: str, x: float, width: float) -> None:
    floor_segment = _named(SpaceFloorSegment(), f"{name}-floor-segment")
    floor_segment.geometry = Face3D(
        [Point3D(x, 0, 0), Point3D(x + width, 0, 0), Point3D(x + width, 4, 0), Point3D(x, 4, 0)]
    )
    floor = _named(SpaceFloor(), f"{name}-floor")
    floor.add_floor_segment(floor_segment)
    volume = _named(SpaceVolume(), f"{name}-volume", avg_ceiling_height=3.0)
    volume.floor = floor
    space = Space(room)
    space.identifier = space.name = name
    space.add_new_volumes(volume)
    if room.identifier in VENTILATED:
        space.properties.ph._v_sup = space.properties.ph._v_eta = 0.01
    room.properties.ph.add_new_space(space)


def _rooms() -> dict[str, Room]:
    segment = _named(BldgSegment(), "Building", is_certified=True, num_floor_levels=2)
    always_on = schedule_by_identifier("Always On")
    mel = PhCustomAnnualMEL(_defaults=ph_default_equip["PhCustomAnnualMEL"]["PHIUS"])
    mel = _named(mel, "MEL", energy_demand=MEL_KWH / len(SPACES_PER_ROOM), quantity=1)
    rooms = {}
    for i, (name, number_of_spaces) in enumerate(SPACES_PER_ROOM.items()):
        x = 6.0 * i
        room = Room.from_box(name, 4, 4, 3, origin=Point3D(x, 0, 0))
        room.display_name = name
        room.properties.ph.ph_bldg_segment = segment
        room.properties.energy.people = People("People", 0.05, always_on)
        process = Process("MEL", 100, always_on, "Electricity", "HBPH_Process")
        process.properties.ph.ph_equipment = mel
        room.properties.energy.add_process_load(process)
        for n in range(number_of_spaces):
            _add_space(room, f"{name}{n + 1}", x + n * 4 / number_of_spaces, 4 / number_of_spaces)
        rooms[name] = room
    return rooms


def _ventilation(name: str) -> PhVentilationSystem:
    ventilator = _named(Ventilator(), "HRV", sensible_heat_recovery=0.84, electric_efficiency=0.4)
    ducts = []
    for kind, duct_type in (("supply", 1), ("exhaust", 2)):
        duct = PhDuctElement(f"{name}-{kind}", duct_type)
        duct.identifier = identifier_of(f"{name}-{kind}")
        segment = PhDuctSegment(_line(3.0))
        segment.identifier = f"{name}-{kind}-segment"
        duct.add_segment(segment)
        ducts.append(duct)
    system = _named(PhVentilationSystem(), name, sys_type=1)
    system.ventilation_unit = ventilator
    system.supply_ducting, system.exhaust_ducting = [ducts[0]], [ducts[1]]
    return system


def _hot_water() -> PhHotWaterSystem:
    def pipe(name: str, length: float) -> PhHvacPipeElement:
        element = _named(PhHvacPipeElement(), name)
        segment = PhHvacPipeSegment(_line(length))
        segment.identifier = f"{name}-segment"
        element.add_segment(segment)
        return element

    branch = _named(PhHvacPipeBranch(), "Branch", pipe_element=pipe("Branch-pipe", 3.0))
    for i in range(4):
        branch.add_fixture(pipe(f"Fixture-{i}", 1.0))
    trunk = _named(PhHvacPipeTrunk(), "Trunk", pipe_element=pipe("Trunk-pipe", 5.0))
    trunk.add_branch(branch)
    system = _named(PhHotWaterSystem(), "DHW", tank_1=_named(PhHvacHotWaterTank(), "Tank", storage_capacity=300.0))
    system.add_heater(_named(PhHvacHotWaterHeaterElectric(), "Water heater"))
    system.add_distribution_piping(trunk)
    system.add_recirc_piping(pipe("Recirculation", 10.0))
    return system


def _heat_pump(system_class, name: str, heating: float, cooling: float, capacity: float):
    system = _named(system_class(), name, percent_coverage=heating)
    system.cooling_params.percent_coverage = cooling
    recirculation = system.cooling_params.recirculation
    recirculation.used, recirculation.capacity, recirculation.annual_COP = True, capacity, 3.5
    return system


def _slab() -> PhSlabOnGrade:
    return _named(
        PhSlabOnGrade(),
        "Slab",
        floor_slab_area_m2=96.0,
        floor_slab_exposed_perimeter_m=68.0,
        floor_slab_u_value=0.12,
    )


def _supportive(name: str, watts: float, khrs: float, quantity: int) -> PhSupportiveDevice:
    values = {"norm_energy_demand_W": watts, "annual_period_operation_khrs": khrs, "quantity": quantity}
    return _named(PhSupportiveDevice(), name, device_type=10, **values)


def _thermal_bridge(name: str, y: float, quantity: float, f_rsi: float) -> PhThermalBridge:
    line = LineSegment3D(Point3D(0, y, 0), Vector3D(3, 0, 0))
    run = PhThermalBridge(identifier_of(name), line)
    run.display_name, run.quantity, run.psi_value, run.fRsi_value = name, quantity, 0.10, f_rsi
    return run


def _array(name: str, kwh: float, size: float) -> PhPhotovoltaicDevice:
    return _named(PhPhotovoltaicDevice(), name, photovoltaic_renewable_energy=kwh, array_size=size)


def _add_thermal_bridges(rooms: dict[str, Room]) -> None:
    r1, r2 = _thermal_bridge("R1", 0.0, 1, 0.75), _thermal_bridge("R2", 2.0, 3, 0.56)
    try:
        from honeybee_ph.thermal_bridge_collection import ThermalBridgeCollection
    except ImportError:  # -- honeybee-ph 1.x
        segment = rooms["A"].properties.ph.ph_bldg_segment
        segment.add_new_thermal_bridge(r1)
        segment.add_new_thermal_bridge(r2)
        return
    everywhere = ThermalBridgeCollection([r1])
    for room in rooms.values():
        room.properties.ph.thermal_bridges = everywhere
    rooms["F"].properties.ph.thermal_bridges = everywhere.with_added([r2])


def every_category_model() -> Model:
    rooms = _rooms()
    hvac = {name: room.properties.ph_hvac for name, room in rooms.items()}

    for name, served in (("ERV-1", VENTILATED[:2]), ("ERV-2", VENTILATED[2:])):
        system = _ventilation(name)
        for key in served:
            hvac[key].set_ventilation_system(system)

    heater = _named(PhHeatingDirectElectric(), "Heater", percent_coverage=0.2)
    annual = _heat_pump(PhHeatPumpAnnual, "HP1", heating=0.5, cooling=0.6, capacity=8.0)
    monthly = _heat_pump(PhHeatPumpRatedMonthly, "HP2", heating=0.3, cooling=0.4, capacity=5.0)
    shared_array = _array("P1", 1000.0, 6.5)
    for properties in hvac.values():
        properties.add_heating_system(heater)
        properties.add_heat_pump_system(annual)
        properties.add_heat_pump_system(monthly)
        properties.add_renewable_device(shared_array)
    hvac["B"].add_renewable_device(_array("P2", 600.0, 4.0))

    hvac["A"].add_supportive_device(_supportive("Pump", 10.0, 1.0, 2))
    hvac["A"].add_supportive_device(_supportive("Controls", 5.0, 8.76, 1))
    dryer = _named(ExhaustVentDryer(), "Dryer", quantity=1, annual_runtime_minutes=600.0)
    dryer.exhaust_flow_rate_m3s = 0.05
    hvac["B"].add_exhaust_vent_device(dryer)
    hvac["C"].set_hot_water_system(_hot_water())
    rooms["D"].properties.ph.add_foundation(_slab())
    _add_thermal_bridges(rooms)
    return Model("every_category", list(rooms.values()))


if __name__ == "__main__":
    pathlib.Path(sys.argv[1]).write_text(json.dumps(every_category_model().to_dict()), encoding="utf-8")
