# -*- Python Version: 3.10 -*-

"""Shared collections v2 phase 10: a shared Heat Pump System in PHX.

One heat pump assigned to many HB Rooms is one device per Variant with its own heating and cooling
coverage, whatever the number of HB Rooms, and its Cooling Params reach both targets.
https://github.com/PH-Tools/honeybee_ph/issues/223
"""

import json
import logging
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_phhvac.heat_pumps import PhHeatPumpAnnual, PhHeatPumpRatedMonthly, PhHeatPumpSystem
from honeybee_phhvac.heating import PhHeatingDirectElectric
from honeybee_phhvac.hot_water_devices import PhHvacHotWaterHeaterElectric, PhHvacHotWaterTank
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from honeybee_phhvac.ventilation import PhVentilationSystem, Ventilator
from ladybug_geometry.geometry3d import Point3D

from PHX.from_HBJSON import create_project
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.create_variant import add_heat_pump_systems_from_hb_rooms
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML._bug_fixes import split_cooling_into_multiple_systems
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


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


def _heat_pump(
    system_class=PhHeatPumpAnnual,
    name="Heat pump",
    heating=1.0,
    cooling=1.0,
    identifier=None,
    cooling_modes: dict | None = None,
    **settings,
) -> PhHeatPumpSystem:
    """A shared heat pump. Each cooling mode given is used, with the settings given for it."""
    system = system_class()
    system.display_name = name
    system.identifier = identifier or f"id-{name}"
    system.percent_coverage = heating
    system.cooling_params.percent_coverage = cooling
    for key, value in settings.items():
        setattr(system, key, value)
    for mode, mode_settings in (cooling_modes or {}).items():
        params = getattr(system.cooling_params, mode)
        params.used = True
        for key, value in mode_settings.items():
            assert hasattr(params, key), key
            setattr(params, key, value)
    return system.as_read_only()  # -- Shared, as the Grasshopper components assign it


def _heater(name="Heater", coverage=1.0, identifier=None) -> PhHeatingDirectElectric:
    system = PhHeatingDirectElectric()
    system.display_name = name
    system.identifier = identifier or f"id-{name}"
    system.percent_coverage = coverage
    return system.as_read_only()


def _serve(rooms: list[Room], *systems) -> None:
    for room in rooms:
        for system in systems:
            hvac = room.properties.ph_hvac
            add = hvac.add_heat_pump_system if isinstance(system, PhHeatPumpSystem) else hvac.add_heating_system
            add(system)


def _from_file(model: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))


live_and_file = pytest.mark.parametrize("read", [lambda m: m, _from_file], ids=["live", "file"])


def _xml(project: PhxProject) -> ET.Element:
    return ET.fromstring(generate_WUFI_XML_from_object(project))


def _metr_systems(project: PhxProject, variant: int = 0) -> list[dict]:
    return generate_metr_json_dict(project)["lVariant"][variant]["HVAC"]["lSystem"]


def _uses(project: PhxProject) -> list[list[tuple[str, float, float]]]:
    """Per Variant, each device's (name, heating, cooling coverage), once WUFI XML and METr JSON are seen to agree."""

    def wufi_use(device: ET.Element, use: str) -> float:
        coverage = float(device.findtext(f"{use}_Parameters/CoverageWithinSystem") or 0)
        assert (device.findtext(f"UsedFor_{use}") == "true") == bool(coverage)
        return coverage

    root = _xml(project)
    wufi = [
        sorted((str(d.findtext("Name")), wufi_use(d, "Heating"), wufi_use(d, "Cooling")) for d in v.iter("Device"))
        for v in root.iter("Variant")
    ]
    metr = [
        sorted((d["n"], d["cHWCVHD"][0], d["cHWCVHD"][2]) for s in _metr_systems(project, i) for d in s["lDevice"])
        for i in range(len(wufi))
    ]
    assert wufi == metr
    return wufi


def _cooling_distributions(project: PhxProject) -> list[ET.Element]:
    return [d for d in _xml(project).iter("DistributionCooling") if len(d)]


@pytest.fixture
def nothing_built(monkeypatch):
    """Fail the test if conversion gets as far as building a PHX Project."""

    def refuse_to_build(*args, **kwargs):
        raise AssertionError("A PHX Project was built before the model was refused.")

    monkeypatch.setattr(create_project, "PhxProject", refuse_to_build)


@live_and_file
@pytest.mark.parametrize("order", [(0, 1, 2), (2, 1, 0)])
def test_a_heater_and_two_heat_pumps_on_six_hb_rooms_are_three_devices_with_their_own_uses(read, order):
    recirculation = {"recirculation": {"capacity": 6.0, "annual_COP": 3.7}}
    systems = [
        _heater(name="Backup", coverage=0.1),
        _heat_pump(name="HP1", heating=0.6, cooling=0.75, cooling_modes=recirculation, annual_COP=3.2),
        _heat_pump(PhHeatPumpRatedMonthly, "HP2", heating=0.3, cooling=0.25, cooling_modes=recirculation),
    ]
    rooms = _rooms(6)
    _serve(rooms, *(systems[i] for i in order))
    _serve(rooms, systems[1])  # -- Assigned again: the same installation

    model = read(Model("m", rooms))
    project = convert_hb_model_to_PhxProject(model)
    expected = [[("Backup", 0.1, 0.0), ("HP1", 0.6, 0.75), ("HP2", 0.3, 0.25)]]
    assert _uses(project) == expected
    devices = project.variants[0].default_mech_collection.devices
    assert sorted(d.identifier for d in devices) == ["id-Backup", "id-HP1", "id-HP2"]

    add_heat_pump_systems_from_hb_rooms(project.variants[0], model.rooms[0], _source_hb_rooms=model.rooms)
    assert _uses(project) == expected  # -- A second import adds nothing


def test_heat_pumps_with_one_name_and_their_own_identifiers_stay_two():
    rooms = _rooms(3)
    _serve(
        rooms,
        _heat_pump(name="Same", heating=0.5, identifier="a"),
        _heat_pump(name="Same", heating=0.5, identifier="b"),
    )

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert _uses(project) == [[("Same", 0.5, 0.0), ("Same", 0.5, 0.0)]]


@live_and_file
def test_performance_values_reach_the_targets_in_their_order_zeros_included(read):
    rooms = _rooms(2)
    monthly = {"monthly_COPS": [2.1, 4.3], "monthly_temps": [-8.0, 0]}
    _serve(rooms, _heat_pump(name="A", heating=0.0, annual_COP=3.2, total_system_perf_ratio=0.31))
    _serve(rooms, _heat_pump(PhHeatPumpRatedMonthly, "M", **monthly))

    project = convert_hb_model_to_PhxProject(read(Model("m", rooms)))
    assert _uses(project) == [[("A", 0.0, 0.0), ("M", 1.0, 0.0)]]
    annual, rated = [
        d.find("PH_Parameters") for d in sorted(_xml(project).iter("Device"), key=lambda d: d.findtext("Name"))
    ]
    assert [annual.findtext(t) for t in ("AnnualCOP", "TotalSystemPerformanceRatioHeatGenerator")] == ["3.2", "0.31"]
    tags = ("RatedCOP1", "RatedCOP2", "AmbientTemperature1", "AmbientTemperature2")
    assert [float(rated.findtext(t)) for t in tags] == [2.1, 4.3, -8.0, 0.0]

    a, m = sorted((d for s in _metr_systems(project) for d in s["lDevice"]), key=lambda d: d["n"])
    assert (a["aCOPHP"], a["tSysPHP"]) == (3.2, 0.31)
    assert [m[k] for k in ("rCOP1HP", "rCOP2HP", "aT1HP", "aT2HP")] == [2.1, 4.3, -8.0, 0]


MODES = {
    "ventilation": (
        {"single_speed": True, "min_coil_temp": 0, "capacity": 5.5, "annual_COP": 3.1},
        {
            "CoolingViaVentilationAir": "true",
            "SupplyAirCoolingOnOff": "true",
            "MaxSupplyAirCoolingPower": "5.5",
            "MinTemperatureCoolingCoilSupplyAir": "0.0",
            "SupplyAirCoolinCOP": "3.1",
        },
        {"ventC": True, "sassC": True, "mcpC": 5.5, "cTC": 0, "copAC": 3.1},
    ),
    "recirculation": (
        {
            "single_speed": True,
            "min_coil_temp": 9.0,
            "capacity": 7.5,
            "annual_COP": 3.3,
            "flow_rate_m3_hr": 420.0,
            "flow_rate_variable": False,
        },
        {
            "CoolingViaRecirculation": "true",
            "RecirculatingAirOnOff": "true",
            "MaxRecirculationAirCoolingPower": "7.5",
            "MinTempCoolingCoilRecirculatingAir": "9.0",
            "RecirculationCoolingCOP": "3.3",
            "RecirculationAirVolume": "420.0",
            "ControlledRecirculationVolumeFlow": "false",
        },
        {"recC": True, "rassC": True, "mrcpC": 7.5, "crTC": 9.0, "rcopC": 3.3, "recfC": 420.0, "crdC": False},
    ),
    "dehumidification": (
        {"useful_heat_loss": True, "annual_COP": 1.7},
        {"Dehumidification": "true", "UsefullDehumidificationHeatLoss": "true", "DehumdificationCOP": "1.7"},
        {"dehumC": True, "udhlC": True, "dcopC": 1.7},
    ),
    "panel": (
        {"annual_COP": 4.9},
        {"PanelCooling": "true", "DehumdificationCOP": "4.9"},
        {"panelC": True, "pcopC": 4.9},
    ),
}


@live_and_file
@pytest.mark.parametrize(
    "modes", [["ventilation"], ["recirculation"], ["dehumidification"], ["panel"], list(MODES)[:3]]
)
def test_every_cooling_mode_reaches_the_targets_and_only_the_modes_used(read, modes):
    rooms = _rooms(3)
    _serve(rooms, _heat_pump(cooling=0.8, cooling_modes={m: MODES[m][0] for m in modes}))

    project = convert_hb_model_to_PhxProject(read(Model("m", rooms)))
    assert _uses(project) == [[("Heat pump", 1.0, 0.8)]]
    (wufi,) = _cooling_distributions(project)
    written = sorted((n.tag, n.text) for n in wufi if n.text)
    assert written == sorted(item for m in modes for item in MODES[m][1].items())
    metr = _metr_systems(project)[0]["distrib"]
    for mode, (_, _, fields) in MODES.items():
        flag = next(iter(fields))
        assert metr[flag] is (mode in modes)
        if mode in modes:
            assert {k: metr[k] for k in fields} == fields


def test_a_heating_only_heat_pump_has_no_cooling_use_whatever_its_cooling_coverage():
    rooms = _rooms(2)
    _serve(rooms, _heat_pump(cooling=60))  # -- No cooling mode is used, so its coverage means nothing

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert _uses(project) == [[("Heat pump", 1.0, 0.0)]] and _cooling_distributions(project) == []


def test_conversion_leaves_the_source_heat_pumps_unchanged():
    rooms = _rooms(2)
    _serve(rooms, _heat_pump(cooling_modes={"panel": {}}))
    model = Model("m", rooms)
    before = [d.to_dict() for d in model.properties.ph_hvac.heat_pump_systems]

    for _ in range(2):  # -- v1 wrote its ID-Number onto the source, which the next conversion read back
        assert _uses(convert_hb_model_to_PhxProject(model)) == [[("Heat pump", 1.0, 1.0)]]
    (source,) = model.properties.ph_hvac.heat_pump_systems
    assert [source.to_dict()] == before and not hasattr(source, "id_num")


# -----------------------------------------------------------------------------
# -- Certified segments


def test_a_central_heat_pump_serves_two_certified_segments_each_at_its_own_coverage():
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Bldg B"), x0=20)
    _serve(rooms, _heat_pump(name="Central", heating=0.6, cooling=0.7, cooling_modes={"panel": {}}))
    _serve(rooms[1:], _heat_pump(name="B only", heating=0.4))

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert _uses(project) == [[("Central", 0.6, 0.7)], [("B only", 0.4, 0.0), ("Central", 0.6, 0.7)]]


def test_a_neighbor_outside_certification_may_share_a_heat_pump():
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Neighbor", is_certified=False), x0=20)
    _serve(rooms, _heat_pump())
    _serve(rooms[1:], _heat_pump(name="Neighbor only", heating=60))  # -- Not converted, so not checked

    assert _uses(convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))) == [[("Heat pump", 1.0, 0.0)]]


# -----------------------------------------------------------------------------
# -- Refused before anything is built


@live_and_file
@pytest.mark.parametrize("category", ["Ventilation System", "Hot Water Tank", "Hot Water Heater"])
def test_a_heat_pump_sharing_an_identifier_with_another_mechanical_device_is_refused(nothing_built, category, read):
    """A heater sharing one is tested in test_heating_sharing.py."""
    rooms = _rooms(2)
    hvac = rooms[0].properties.ph_hvac
    if category == "Ventilation System":
        ventilation = PhVentilationSystem()
        ventilation.ventilation_unit = Ventilator()
        ventilation.identifier = "shared"
        hvac.set_ventilation_system(ventilation)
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
    _serve(rooms[1:], _heat_pump(name="Minisplit", identifier="shared"))

    with pytest.raises(ValueError, match=f"{category} '.*'Minisplit'.*share the identifier 'shared'"):
        convert_hb_model_to_PhxProject(read(Model("m", rooms)))


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_two_heat_pumps_with_different_cooling_under_one_identifier_are_refused(nothing_built, order):
    pumps = [_heat_pump(identifier="hp", cooling_modes={"panel": {"annual_COP": cop}}) for cop in (3.0, 4.0)]
    rooms = _rooms(2)
    for i, room in zip(order, rooms):
        _serve([room], pumps[i])

    with pytest.raises(ValueError, match="Two different Heat Pump Systems share the identifier 'hp'.*cooling_params"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


@pytest.mark.parametrize("load", ["heating", "cooling"])
@pytest.mark.parametrize("coverage", [60, -0.1, float("nan"), None, "0.6", True])
def test_a_coverage_that_is_not_a_fraction_is_refused(nothing_built, load, coverage):
    rooms = _rooms(2)
    _serve(rooms, _heat_pump(cooling_modes={"panel": {}}, **{load: coverage}))

    with pytest.raises(ValueError, match=f"Heat Pump System 'Heat pump'.*{load} load.*must be a fraction from 0 to 1"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


# -----------------------------------------------------------------------------
# -- More than the whole load


def _coverage_warnings(caplog, *systems) -> list[str]:
    rooms = _rooms(3)
    _serve(rooms, *systems)
    with caplog.at_level(logging.WARNING, logger="PHX.from_HBJSON.create_hvac"):
        convert_hb_model_to_PhxProject(Model("m", rooms))
    return [r.getMessage() for r in caplog.records if r.name == "PHX.from_HBJSON.create_hvac"]


def test_systems_that_cover_more_than_the_whole_load_are_reported_not_refused(caplog):
    cooling = {"panel": {}}
    systems = (_heater("Boiler"), _heat_pump(name="HP1", heating=0.6, cooling_modes=cooling))
    heating, both = _coverage_warnings(
        caplog, *systems, _heat_pump(name="HP2", heating=0, cooling=0.5, cooling_modes=cooling)
    )

    assert "'Building' cover 160% of its heating load: 'Boiler' 100%, 'HP1' 60%, 'HP2' 0%." in heating
    assert "'Building' cover 150% of its cooling load: 'HP1' 100%, 'HP2' 50%." in both


def test_systems_that_make_up_the_whole_load_or_less_are_not_reported(caplog):
    cooling = {"panel": {}}
    pumps = [_heat_pump(name=f"HP{c}", heating=c, cooling=c / 2, cooling_modes=cooling) for c in (0.7, 0.2, 0.1 + 1e-9)]

    assert _coverage_warnings(caplog, *pumps) == []  # -- 1e-9 over the whole, as fractions may round


def test_a_small_overrun_is_reported_with_the_digits_that_explain_it(caplog):
    (heating,) = _coverage_warnings(caplog, *(_heat_pump(name=n, heating=0.501) for n in ("HP1", "HP2")))

    assert "cover 100.2% of its heating load: 'HP1' 50.1%, 'HP2' 50.1%." in heating


# -----------------------------------------------------------------------------
# -- Several heat pumps which cool: one set of cooling values in WUFI and METr (PHX#299)


def _cooling_values(project: PhxProject) -> dict[str, float]:
    """The project's one cooling distribution, once WUFI XML and METr JSON are seen to agree."""
    (wufi,) = _cooling_distributions(project)
    metr = _metr_systems(project)[0]["distrib"]
    values = {}
    for name, tag, field in (
        ("supply_kW", "MaxSupplyAirCoolingPower", "mcpC"),
        ("supply_COP", "SupplyAirCoolinCOP", "copAC"),
        ("kW", "MaxRecirculationAirCoolingPower", "mrcpC"),
        ("m3h", "RecirculationAirVolume", "recfC"),
        ("coil_C", "MinTempCoolingCoilRecirculatingAir", "crTC"),
        ("COP", "RecirculationCoolingCOP", "rcopC"),
    ):
        if wufi.findtext(tag) is not None:
            values[name] = float(wufi.findtext(tag))
            assert values[name] == metr[field], name
    # -- WUFI XML writes both of these under one tag, in this order
    others = {k: metr[f] for k, f in (("dry_COP", "dcopC"), ("panel_COP", "pcopC")) if metr[f] != "NaN"}
    assert [float(str(n.text)) for n in wufi.findall("DehumdificationCOP")] == list(others.values())
    return values | others


def _project_of(*pumps: PhHeatPumpSystem) -> PhxProject:
    rooms = _rooms(2)
    _serve(rooms, *pumps)
    return convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))


@pytest.mark.parametrize("order", [1, -1])
def test_heat_pumps_which_recirculate_add_capacity_and_airflow_and_weight_cop_by_coverage(order):
    small = {"capacity": 5.0, "annual_COP": 3.0, "flow_rate_m3_hr": 500.0, "min_coil_temp": 10.0}
    large = {"capacity": 8.0, "annual_COP": 4.0, "flow_rate_m3_hr": 900.0, "min_coil_temp": 8.0}
    names = ("A", "B")[::order]
    project = _project_of(
        _heat_pump(name=names[0], cooling=0.25, cooling_modes={"recirculation": small}),
        _heat_pump(name=names[1], cooling=0.75, cooling_modes={"recirculation": large}),
    )

    assert _cooling_values(project) == pytest.approx(
        {"kW": 13.0, "m3h": 1400.0, "coil_C": 8.0, "COP": 1 / (0.25 / 3.0 + 0.75 / 4.0)}
    )


def test_a_heat_pump_counts_only_in_the_cooling_modes_it_uses():
    project = _project_of(
        _heat_pump(name="Coil", cooling=0.5, cooling_modes={"recirculation": {"capacity": 5.0, "annual_COP": 3.0}}),
        _heat_pump(name="Panels", cooling=0.3, cooling_modes={"panel": {"annual_COP": 5.0}}),
        _heat_pump(
            name="DOAS",
            cooling=0.2,
            cooling_modes={
                "ventilation": {"capacity": 2.0, "annual_COP": 3.5},
                "dehumidification": {"annual_COP": 1.2},
            },
        ),
        _heat_pump(name="Off", cooling=0.0, cooling_modes={"recirculation": {"capacity": 99.0, "annual_COP": 9.0}}),
    )

    values = _cooling_values(project)
    assert {k: values[k] for k in ("supply_kW", "supply_COP", "kW", "COP", "dry_COP", "panel_COP")} == {
        "supply_kW": 2.0,
        "supply_COP": 3.5,
        "kW": 5.0,
        "COP": 3.0,
        "dry_COP": 1.2,
        "panel_COP": 5.0,
    }


def test_two_heat_pumps_keep_their_total_capacity_through_a_wufi_round_trip(tmp_path):
    """The WUFI import shares the system's total between its heat pumps, so writing it again gives the same total."""
    modes = {"recirculation": {"capacity": 6.0, "flow_rate_m3_hr": 700.0}, "ventilation": {"capacity": 2.0}}
    project = _project_of(*(_heat_pump(name=n, cooling=0.5, cooling_modes=modes) for n in "AB"))
    project.variants[0].building.zones[0].volume_net = 100.0  # -- The import needs one for the airtightness
    xml_file = tmp_path / "model.xml"
    xml_file.write_text(generate_WUFI_XML_from_object(project))

    wufi_model = WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(xml_file))
    imported = convert_WUFI_XML_to_PHX_project(wufi_model)

    recirculation = [d.params_cooling.recirculation for d in imported.variants[0].mech_collections[0].cooling_devices]
    assert [(p.capacity, p.flow_rate_m3_hr) for p in recirculation] == [(6.0, 700.0)] * 2
    for source in (project, imported):
        (d,) = _cooling_distributions(source)
        tags = ("MaxRecirculationAirCoolingPower", "RecirculationAirVolume", "MaxSupplyAirCoolingPower")
        assert [float(d.findtext(t)) for t in tags] == [12.0, 1400.0, 4.0]


# -----------------------------------------------------------------------------
# -- 200 kW or more of cooling, split for WUFI-Passive (PHX#106, PHX#235)


def _split(*pumps: PhHeatPumpSystem) -> PhxProject:
    rooms = _rooms(3)
    _serve(rooms, *pumps)
    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    return split_cooling_into_multiple_systems(project)  # -- As hbjson_to_wufi_xml.py does


def test_a_split_heat_pump_keeps_its_cooling_coverage_and_dehumidification_setting_in_wufi():
    recirculation = {"capacity": 450.0, "annual_COP": 3.7, "flow_rate_m3_hr": 9000.0, "single_speed": True}
    project = _split(_heat_pump(name="Chiller", cooling=0.6, cooling_modes={"recirculation": recirculation}))

    names_and_coverage = [
        (n, h, pytest.approx(0.2)) for n, h in [("Chiller", 1.0), *((f"Cooling System [{i}]", 0.0) for i in (2, 3))]
    ]
    assert _uses(project) == [names_and_coverage]
    for d in (distributions := _cooling_distributions(project)):
        tags = (
            "MaxRecirculationAirCoolingPower",
            "RecirculationCoolingCOP",
            "RecirculationAirVolume",
            "RecirculatingAirOnOff",
        )
        assert [d.findtext(t) for t in tags] == ["150.0", "3.7", "3000.0", "true"]
        assert d.find("Dehumidification") is None  # -- v1 turned it on, at a COP nobody entered
    assert len(distributions) == 3


def test_a_split_heat_pump_that_dehumidifies_gives_every_system_its_values():
    modes = {"recirculation": {"capacity": 450.0}, "dehumidification": {"annual_COP": 1.7, "useful_heat_loss": True}}
    distributions = _cooling_distributions(_split(_heat_pump(cooling_modes=modes)))

    tags = ("Dehumidification", "DehumdificationCOP", "UsefullDehumidificationHeatLoss")
    assert [[d.findtext(t) for t in tags] for d in distributions] == [["true", "1.7", "true"]] * 3


@pytest.mark.parametrize("cops", [(2.0, 4.0), (4.0, 2.0)])
def test_the_split_combines_the_dehumidification_cops_once_in_either_order(cops):
    pumps = [
        _heat_pump(
            name=f"HP{i}",
            cooling=0.5,
            cooling_modes={"recirculation": {"capacity": 150.0}, "dehumidification": {"annual_COP": cop}},
        )
        for i, cop in enumerate(cops)
    ]

    project = _split(*pumps, _heat_pump(name="Dry", cooling=0.0, cooling_modes={"recirculation": {"capacity": 99.0}}))
    devices = project.variants[0].mech_collections[0].cooling_devices + project.variants[0].mech_collections[1].devices
    assert [d.params_cooling.dehumidification.annual_COP for d in devices] == [pytest.approx(8 / 3)] * 3
    written = [float(d.findtext("DehumdificationCOP")) for d in _cooling_distributions(project)]
    assert written == [pytest.approx(8 / 3)] * 2  # -- 1 / (0.5 / 2 + 0.5 / 4)


def test_several_heat_pumps_keep_their_total_capacity_and_airflow_through_the_split():
    """Each WUFI system writes the sum of its heat pumps, so none may reach 200 kW and together they lose nothing."""
    modes = {"recirculation": {"capacity": 100.0, "flow_rate_m3_hr": 1000.0}}
    project = _split(*(_heat_pump(name=f"HP{i}", cooling=0.25, cooling_modes=modes) for i in range(4)))

    distributions = _cooling_distributions(project)
    capacities = [float(d.findtext("MaxRecirculationAirCoolingPower")) for d in distributions]
    assert capacities == [pytest.approx(400 / 3)] * 3
    assert sum(float(d.findtext("RecirculationAirVolume")) for d in distributions) == pytest.approx(4000.0)
    assert sum(cooling for _, _, cooling in _uses(project)[0]) == pytest.approx(1.0)


@pytest.mark.parametrize("mode, tag", [("ventilation", "SupplyAirCoolinCOP"), ("panel", "DehumdificationCOP")])
def test_the_split_keeps_the_cop_of_the_modes_it_does_not_split(mode, tag):
    def pump(name: str, cooling: float, cop: float) -> PhHeatPumpSystem:
        return _heat_pump(
            name=name, cooling=cooling, cooling_modes={"recirculation": {"capacity": 150.0}, mode: {"annual_COP": cop}}
        )

    project = _split(pump("A", 0.25, 2.0), pump("B", 0.75, 4.0))

    cops = [float(d.findtext(tag)) for d in _cooling_distributions(project) if d.find(tag) is not None]
    assert cops == [pytest.approx(1 / (0.25 / 2.0 + 0.75 / 4.0))]


def test_the_split_writes_one_dehumidification_cop_when_only_some_heat_pumps_dehumidify():
    """METr is not split, so every WUFI system must show the COP METr has."""
    recirculation = {"capacity": 150.0}
    pumps = [
        _heat_pump(
            name="Both",
            cooling=0.25,
            cooling_modes={"recirculation": recirculation, "dehumidification": {"annual_COP": 2.0}},
        ),
        _heat_pump(name="Coil", cooling=0.5, cooling_modes={"recirculation": recirculation}),
        _heat_pump(
            name="Dryer",
            cooling=0.25,
            cooling_modes={"dehumidification": {"annual_COP": 4.0, "useful_heat_loss": True}},
        ),
    ]
    metr = _metr_systems(_project_of(*pumps))[0]["distrib"]["dcopC"]

    distributions = _cooling_distributions(_split(*pumps))
    wufi = [float(d.findtext("DehumdificationCOP")) for d in distributions]
    assert [d.findtext("UsefullDehumidificationHeatLoss") for d in distributions] == ["true", "true"]
    assert metr == pytest.approx(8 / 3)
    assert wufi == [pytest.approx(metr)] * 2


def test_the_split_leaves_a_heat_pump_that_does_not_recirculate_as_it_is():
    chiller = _heat_pump(name="Chiller", cooling=0.8, cooling_modes={"recirculation": {"capacity": 300.0}})
    project = _split(chiller, _heat_pump(name="Panels", heating=0, cooling=0.2, cooling_modes={"panel": {}}))

    assert _uses(project) == [
        [("Chiller", 1.0, 0.4), ("Cooling System [2]", 0.0, 0.4), ("Panels", 0.0, 0.2)],
    ]
    panels = next(d for d in project.variants[0].default_mech_collection.devices if d.display_name == "Panels")
    assert not panels.params_cooling.recirculation.used and not panels.params_cooling.dehumidification.used
