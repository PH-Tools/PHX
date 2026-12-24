# -*- Python Version: 3.10 -*-

"""Shared collections v2 phase 09: a shared Heating System in PHX.

One heater assigned to many HB Rooms is one device per Variant with its own coverage, whatever the
number of HB Rooms, and it never takes the place of another mechanical device.
https://github.com/PH-Tools/honeybee_ph/issues/221
"""

import json
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_phhvac import fuels
from honeybee_phhvac.heat_pumps import PhHeatPumpAnnual
from honeybee_phhvac.heating import (
    PhHeatingDirectElectric,
    PhHeatingDistrict,
    PhHeatingFossilBoiler,
    PhHeatingSystem,
    PhHeatingWoodBoiler,
)
from honeybee_phhvac.hot_water_devices import PhHvacHotWaterHeaterElectric, PhHvacHotWaterTank
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from honeybee_phhvac.ventilation import PhVentilationSystem, Ventilator
from ladybug_geometry.geometry3d import Point3D

from PHX.from_HBJSON import create_project
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.create_variant import add_heating_systems_from_hb_rooms
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.enums.hvac import PhxFuelType
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

# -- Class, and the target's device type code
KINDS = [(PhHeatingDirectElectric, 2), (PhHeatingFossilBoiler, 3), (PhHeatingWoodBoiler, 3), (PhHeatingDistrict, 4)]


def _segment(name: str = "Building", is_certified: bool | None = True) -> BldgSegment:
    segment = BldgSegment()
    segment.display_name = segment.identifier = name
    segment.is_certified = is_certified
    return segment


def _rooms(n: int, segment: BldgSegment | None = None, x0: float = 0.0) -> list[Room]:
    segment = segment or _segment()
    rooms = []
    for i in range(n):
        name = f"{segment.identifier.replace(' ', '_')}_R{i}"
        room = Room.from_box(name, 4, 4, 3, origin=Point3D(x0 + 6 * i, 0, 0))
        room.properties.ph.ph_bldg_segment = segment
        rooms.append(room)
    return rooms


def _heater(system_class=PhHeatingDirectElectric, name="Heater", coverage=1.0, identifier=None, **settings):
    system = system_class()
    system.display_name = name
    system.identifier = identifier or f"id-{name}"
    system.percent_coverage = coverage
    for key, value in settings.items():
        setattr(system, key, value)
    return system.as_read_only()  # -- Shared, as the Grasshopper components assign it


def _serve(rooms: list[Room], *systems: PhHeatingSystem) -> None:
    for room in rooms:
        for system in systems:
            room.properties.ph_hvac.add_heating_system(system)


def _from_file(model: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))


live_and_file = pytest.mark.parametrize("read", [lambda m: m, _from_file], ids=["live", "file"])


def _heaters(project: PhxProject, variant: int = 0) -> list:
    devices = project.variants[variant].default_mech_collection.devices
    return [d for d in devices if d.usage_profile.space_heating]


def _uses(project: PhxProject) -> list[list[tuple[str, float]]]:
    """Per Variant, the (name, heating coverage) of each heating device, once WUFI XML and METr JSON are seen to agree."""
    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    wufi = [
        [
            (str(d.findtext("Name")), float(str(d.findtext("Heating_Parameters/CoverageWithinSystem"))))
            for d in variant.iter("Device")
            if d.findtext("UsedFor_Heating") == "true"
        ]
        for variant in root.iter("Variant")
    ]
    metr = [
        [
            (d["n"], d["cHWCVHD"][0])
            for system in variant["HVAC"]["lSystem"]
            for d in system["lDevice"]
            if d["uHWCVHD"][0]
        ]
        for variant in generate_metr_json_dict(project)["lVariant"]
    ]
    assert [sorted(v) for v in wufi] == [sorted(v) for v in metr]
    return [sorted(v) for v in wufi]


def _metr_devices(project: PhxProject) -> list[dict]:
    systems = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"]
    return [d for system in systems for d in system["lDevice"]]


@pytest.fixture
def nothing_built(monkeypatch):
    """Fail the test if conversion gets as far as building a PHX Project."""

    def refuse_to_build(*args, **kwargs):
        raise AssertionError("A PHX Project was built before the model was refused.")

    monkeypatch.setattr(create_project, "PhxProject", refuse_to_build)


@live_and_file
@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_two_heaters_across_six_hb_rooms_are_two_uses_with_their_own_coverage(read, order):
    heaters = [_heater(name="Main", coverage=0.6), _heater(PhHeatingFossilBoiler, "Backup", 0.4)]
    rooms = _rooms(6)
    _serve(rooms, *(heaters[i] for i in order))
    _serve(rooms, heaters[0])  # -- Assigned again: the same installation
    rooms[2].properties.ph_hvac.remove_heating_system(heaters[1])

    model = read(Model("m", rooms))
    project = convert_hb_model_to_PhxProject(model)
    assert _uses(project) == [[("Backup", 0.4), ("Main", 0.6)]]
    assert sorted(d.identifier for d in _heaters(project)) == ["id-Backup", "id-Main"]

    add_heating_systems_from_hb_rooms(project.variants[0], model.rooms[0], _source_hb_rooms=model.rooms)
    assert _uses(project) == [[("Backup", 0.4), ("Main", 0.6)]]  # -- A second import adds nothing


def test_equal_heaters_with_their_own_identifiers_stay_two():
    rooms = _rooms(3)
    _serve(
        rooms, _heater(name="Same", coverage=0.5, identifier="a"), _heater(name="Same", coverage=0.5, identifier="b")
    )

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert _uses(project) == [[("Same", 0.5), ("Same", 0.5)]]


@live_and_file
@pytest.mark.parametrize("system_class, type_code", KINDS)
@pytest.mark.parametrize("coverage", [0.7, 0.0])
def test_every_type_reaches_the_targets_once_at_its_coverage(read, system_class, type_code, coverage):
    rooms = _rooms(5)
    _serve(rooms, _heater(system_class, coverage=coverage))

    project = convert_hb_model_to_PhxProject(read(Model("m", rooms)))
    (wufi,) = ET.fromstring(generate_WUFI_XML_from_object(project)).iter("Device")
    (metr,) = _metr_devices(project)
    assert wufi.findtext("TypeDevice") == str(type_code) and metr["typeDev"] == type_code
    assert float(str(wufi.findtext("Heating_Parameters/CoverageWithinSystem"))) == metr["cHWCVHD"][0] == coverage
    assert (wufi.findtext("UsedFor_Heating") == "true") == metr["uHWCVHD"][0] == bool(coverage)


@pytest.mark.parametrize(
    "system_class, fuel, phx_fuel",
    [
        (PhHeatingFossilBoiler, fuels.NATURAL_GAS, PhxFuelType.NATURAL_GAS),
        (PhHeatingFossilBoiler, fuels.OIL, PhxFuelType.OIL),
        (PhHeatingWoodBoiler, fuels.WOOD_LOG, PhxFuelType.WOOD_LOG),  # -- Stopped conversion in v1
        (PhHeatingWoodBoiler, fuels.WOOD_PELLET, PhxFuelType.WOOD_PELLET),
        (PhHeatingWoodBoiler, 4, PhxFuelType.WOOD_PELLET),  # -- The option number, as older files hold it
    ],
)
def test_a_boilers_fuel_and_efficiency_reach_the_targets(system_class, fuel, phx_fuel):
    field = "effic_at_nominal_load" if system_class is PhHeatingFossilBoiler else "effic_in_const_operation"
    rooms = _rooms(2)
    _serve(rooms, _heater(system_class, fuel=fuel, **{field: 0.81}))

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    (boiler,) = _heaters(project)
    assert (boiler.params.fuel, getattr(boiler.params, field)) == (phx_fuel, 0.81)
    parameters = ET.fromstring(generate_WUFI_XML_from_object(project)).find(".//Device/PH_Parameters")
    fossil = system_class is PhHeatingFossilBoiler
    tag = "BoilerEfficiencyNominalOutput" if fossil else "EfficiencyHeatGeneratorConstantOperation"
    assert parameters.findtext("EnergySourceBoilerType") == str(phx_fuel.value)
    assert parameters.findtext(tag) == "0.81"
    (metr,) = _metr_devices(project)
    assert (metr["enSB"], metr["effNOB" if fossil else "effcB"]) == (phx_fuel.value, 0.81)


@pytest.mark.parametrize(
    "system_class, fuel, allowed",
    [
        (PhHeatingWoodBoiler, fuels.NATURAL_GAS, "WOOD_LOG or WOOD_PELLET"),
        (PhHeatingFossilBoiler, fuels.WOOD_LOG, "NATURAL_GAS or OIL"),
        (PhHeatingFossilBoiler, 4, "NATURAL_GAS or OIL"),
    ],
)
def test_a_fuel_the_boiler_does_not_burn_is_refused(system_class, fuel, allowed):
    rooms = _rooms(1)
    _serve(rooms, _heater(system_class, fuel=fuel))

    with pytest.raises(ValueError, match=f"Heating System 'Heater'.*must be {allowed}"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


def test_a_wood_boilers_power_and_heat_output_reach_the_targets():
    rooms = _rooms(1)
    _serve(rooms, _heater(PhHeatingWoodBoiler, rated_capacity=20, power_stationary_run=11, power_standard_run=22))

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    (boiler,) = _heaters(project)
    assert boiler.params.power_standard_run == 22  # -- Held by the model only: neither target has a field for it
    parameters = ET.fromstring(generate_WUFI_XML_from_object(project)).find(".//Device/PH_Parameters")
    (metr,) = _metr_devices(project)
    for tag, key, value in (
        ("MaximalBoilerPower", "mPowB", 20),
        ("UsefulHeatOutputBasicCycle", "uHbcB", 18),  # -- Honeybee-PH: 0.9 of the rated capacity
        ("AveragePowerOutputHeatGenerator", "avPowB", 10),  # -- and 0.5 of it
        ("PowerConsumptionStationarRun", "psRunB", 11),
    ):
        assert (float(parameters.findtext(tag)), metr[key]) == (value, value), tag


def test_conversion_leaves_the_source_heaters_unchanged():
    rooms = _rooms(2)
    _serve(rooms, _heater())
    model = Model("m", rooms)
    before = [d.to_dict() for d in model.properties.ph_hvac.heating_systems]

    for _ in range(2):  # -- v1 wrote its ID-Number onto the source, which the next conversion read back
        assert _uses(convert_hb_model_to_PhxProject(model)) == [[("Heater", 1.0)]]
    (source,) = model.properties.ph_hvac.heating_systems
    assert [source.to_dict()] == before and not hasattr(source, "id_num")


# -----------------------------------------------------------------------------
# -- Certified segments


def test_a_central_heater_serves_two_certified_segments_each_at_its_own_coverage():
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Bldg B"), x0=20)
    _serve(rooms, _heater(PhHeatingFossilBoiler, "Central", 0.6))
    _serve(rooms[1:], _heater(name="B only", coverage=0.4))

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert _uses(project) == [[("Central", 0.6)], [("B only", 0.4), ("Central", 0.6)]]
    central = [next(d for d in _heaters(project, i) if d.display_name == "Central") for i in range(2)]
    assert central[0] is not central[1] and central[0].identifier == central[1].identifier


def test_a_neighbor_outside_certification_may_share_a_heater():
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Neighbor", is_certified=False), x0=20)
    _serve(rooms, _heater())
    _serve(rooms[1:], _heater(name="Neighbor only", coverage=60))  # -- Not converted, so its coverage is not checked

    assert _uses(convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))) == [[("Heater", 1.0)]]


# -----------------------------------------------------------------------------
# -- Refused before anything is built


@live_and_file
@pytest.mark.parametrize("category", ["Ventilation System", "Heat Pump System", "Hot Water Tank", "Hot Water Heater"])
def test_a_heater_sharing_an_identifier_with_another_mechanical_device_is_refused(nothing_built, category, read):
    """v1 kept one of the two: the heater replaced the Ventilation System."""
    rooms = _rooms(2)
    hvac = rooms[0].properties.ph_hvac
    if category == "Ventilation System":
        ventilation = PhVentilationSystem()
        ventilation.ventilation_unit = Ventilator()
        ventilation.identifier = "shared"
        hvac.set_ventilation_system(ventilation)
    elif category == "Heat Pump System":
        heat_pump = PhHeatPumpAnnual()
        heat_pump.identifier = "shared"
        hvac.add_heat_pump_system(heat_pump)
    else:
        hot_water = PhHotWaterSystem()
        if category == "Hot Water Tank":
            hot_water.tank_1 = PhHvacHotWaterTank()
            hot_water.tank_1.identifier = "shared"
        else:
            heater = PhHvacHotWaterHeaterElectric()
            heater.identifier = "shared"
            hot_water.add_heater(heater)
        hvac.set_hot_water_system(hot_water)
    _serve(rooms[1:], _heater(name="Baseboard", identifier="shared"))

    with pytest.raises(ValueError, match=f"{category} '.*'Baseboard'.*share the identifier 'shared'"):
        convert_hb_model_to_PhxProject(read(Model("m", rooms)))


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_two_heaters_under_one_identifier_are_refused(nothing_built, order):
    heaters = [_heater(coverage=0.6, identifier="h"), _heater(coverage=0.4, identifier="h")]
    rooms = _rooms(2)
    for i, room in zip(order, rooms):
        _serve([room], heaters[i])

    with pytest.raises(ValueError, match="Two different Heating Systems share the identifier 'h'.*percent_coverage"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


@pytest.mark.parametrize("coverage", [60, -0.1, float("nan"), None, "0.6", True])
def test_a_coverage_that_is_not_a_fraction_is_refused(nothing_built, coverage):
    rooms = _rooms(2)
    _serve(rooms, _heater(coverage=coverage))

    with pytest.raises(ValueError, match="Heating System 'Heater'.*must be a fraction from 0 to 1"):
        convert_hb_model_to_PhxProject(Model("m", rooms))
