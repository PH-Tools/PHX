# -*- Python Version: 3.10 -*-

"""Shared collections v2 phase 11: all ten kinds of shared object together in one HB Model.

However the Model reaches PHX (live, from a v2 file, from a file the released v1 packages wrote, duplicated,
moved or in another HB Room order), WUFI XML and METr JSON carry the same quantities.
https://github.com/PH-Tools/honeybee_ph/issues/225
"""

import json
import re
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from ladybug_geometry.geometry3d import Vector3D

from PHX.from_HBJSON import create_variant
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_PPP.ppp_builder import build_ppp_file
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.conftest import _reset_phx_class_counters
from tests.test_from_HBJSON._every_category import MEL_KWH, V1_FILE, every_category_model, identifier_of

EXPECTED = {
    # -- (heating, hot water, cooling) coverage; a ventilator has none
    "devices": [
        ("HP1", (0.5, 0.0, 0.6)),
        ("HP2", (0.3, 0.0, 0.4)),
        ("HRV", (0.0, 0.0, 0.0)),
        ("HRV", (0.0, 0.0, 0.0)),
        ("Heater", (0.2, 0.0, 0.0)),
        ("P1", (0.0, 0.0, 0.0)),
        ("P2", (0.0, 0.0, 0.0)),
        ("Tank", (0.0, 1.0, 0.0)),
        ("Water heater", (0.0, 1.0, 0.0)),
    ],
    "pv": [("P1", 6.5, 1000.0), ("P2", 4.0, 600.0)],
    # -- PH Space -> the ducts of the ventilator it is served by
    "service": {
        "-A1": ["ERV-1-exhaust", "ERV-1-supply"],
        "-A2": ["ERV-1-exhaust", "ERV-1-supply"],
        "-B1": ["ERV-1-exhaust", "ERV-1-supply"],
        "-E1": ["ERV-2-exhaust", "ERV-2-supply"],
        "-F1": ["ERV-2-exhaust", "ERV-2-supply"],
        "-F2": ["ERV-2-exhaust", "ERV-2-supply"],
    },
    "supportive": [("Controls", 1, 5.0, 8.76), ("Pump", 2, 10.0, 1.0)],
    "exhaust": [("Dryer", 180.0, 600.0)],
    "pipes": [("Trunk", 5.0, [("Branch", 3.0, 4)])],
    "recirculation": 10.0,
    "foundations": [("Slab", 96.0, 68.0)],
    "thermal_bridges": [("R1", 3.0, 0.1), ("R2", 9.0, 0.1)],  # -- R2: 3 m, quantity 3
    "occupants": {"-A1": 0.4, "-A2": 0.4, "-B1": 0.8, "-C1": 0.8, "-E1": 0.8, "-F1": 0.4, "-F2": 0.4},
}


def _from_file(model: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))


def _v1_file(_: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(V1_FILE.read_text(encoding="utf-8")))


def _reversed(model: Model) -> Model:
    return Model("m", [room.duplicate() for room in reversed(model.rooms)])


def _moved(model: Model) -> Model:
    """As HB Move does without a prefix: copy, then move each HB Room."""
    copied = model.duplicate()
    copied.move(Vector3D(10, 0, 0))
    return copied


ROUTES = {
    "live": lambda m: m,
    "file": _from_file,
    "file twice": lambda m: _from_file(_from_file(m)),
    "v1 file": _v1_file,
    "v1 file, duplicated and saved": lambda m: _from_file(_v1_file(m).duplicate()),
    "reversed": _reversed,
    "reversed file": lambda m: _from_file(_reversed(m)),
    "duplicated": lambda m: _from_file(m.duplicate()),
    "moved": lambda m: _from_file(_moved(m)),
}


def _service(served_by: dict[str, int], ducts: list[tuple[str, int]], ventilators: list[int]) -> dict[str, list[str]]:
    assert len(ventilators) == len(set(ventilators))
    assert {unit for _, unit in ducts} | {unit for unit in served_by.values() if unit} == set(ventilators)
    return {
        space: sorted(n for n, unit in ducts if unit == served_by[space]) for space in served_by if served_by[space]
    }


def _metr(project: PhxProject) -> dict:
    (variant,) = generate_metr_json_dict(project)["lVariant"]
    return metr_case(variant)


def metr_case(variant: dict) -> dict:
    """The quantities of one METr case, in the shape of EXPECTED."""
    (zone,), (system,) = variant["building"]["lZone"], variant["HVAC"]["lSystem"]
    devices, distribution = system["lDevice"], system["distrib"]
    ducts = [(d["n"], unit) for d in distribution["lVentDuct"] for unit in d["lassVU"]]
    ventilators = [d["id"] for d in devices if d["typeDev"] == 1]
    supportive = system["suppDev"]["lSuppDev"]
    return {
        "devices": sorted((d["n"], tuple(c or 0.0 for c in d["cHWCVHD"][:3])) for d in devices),
        "pv": sorted((d["n"], d["aSizePV"], d["renEnPV"]) for d in devices if d["typeDev"] == 10),
        "service": _service({r["n"]: r["idVUnit"] for r in zone["lRoom"]}, ducts, ventilators),
        "supportive": sorted((d["n"], d["quantity"], d["nEdem"], d["poOper"]) for d in supportive),
        "exhaust": [(d["n"], round(d["ExhVfR"], 6), d["runTU"]) for d in zone["lExhVent"]],
        "pipes": [
            (t["n"], t["plW"], [(b["n"], b["plW"], len(b["lTwigW"])) for b in t["lBranchW"]])
            for t in distribution["lTruncW"]
        ],
        "recirculation": distribution["lcpW"][0],
        "foundations": [(f["n"], f["flSArea"][0][0][0], f["flPer"][0][0][0]) for f in zone["lFoundPH"]],
        "thermal_bridges": sorted((b["n"], b["lengthTbZ"], b["psiTbZ"]) for b in zone["lTbZ"]),
        "occupants": {p["n"]: p["nOcc"] for p in zone["loadsZ"]["lPersZ"]},
    }


def _wufi(project: PhxProject) -> dict:
    (variant,) = ET.fromstring(generate_WUFI_XML_from_object(project)).iter("Variant")
    return wufi_case(variant)


def wufi_case(root: ET.Element) -> dict:
    """The quantities of one WUFI-Passive case, in the shape of EXPECTED."""

    def num(element: ET.Element, *tags: str) -> tuple[float, ...]:
        return tuple(float(element.findtext(tag) or 0.0) for tag in tags)

    def name(element: ET.Element) -> str:
        return str(element.findtext("Name"))

    (systems,) = root.iter("Systems")
    devices = list(systems.iter("Device"))
    uses = [f"{use}_Parameters/CoverageWithinSystem" for use in ("Heating", "DHW", "Cooling")]

    def coverage(device: ET.Element) -> tuple[float, ...]:
        if device.findtext("TypeDevice") == "8":  # -- WUFI gives a tank a use, and no coverage
            return (0.0, float(device.findtext("UsedFor_DHW") == "true"), 0.0)
        return num(device, *uses)

    pv = ("PH_Parameters/ArraySizePV", "PH_Parameters/PhotovoltaicRenewableEnergy")
    ducts = [(name(d), int(str(unit.text))) for d in root.iter("Duct") for unit in d.iter("IdentNrVentUnit")]
    ventilators = [int(num(d, "IdentNr")[0]) for d in devices if d.findtext("TypeDevice") == "1"]
    spaces = [r for rooms in root.iter("RoomsVentilation") for r in rooms]
    return {
        "devices": sorted((name(d), coverage(d)) for d in devices),
        "pv": sorted((name(d), *num(d, *pv)) for d in devices if d.findtext("TypeDevice") == "10"),
        "service": _service({name(r): int(num(r, "IdentNrVentilationUnit")[0]) for r in spaces}, ducts, ventilators),
        "supportive": sorted(
            (name(d), *num(d, "Quantity", "NormEnergyDemand", "PeriodOperation")) for d in root.iter("SupportiveDevice")
        ),
        "exhaust": [
            (name(d), *(round(v, 6) for v in num(d, "ExhaustVolumeFlowRate", "RunTimePerYear")))
            for d in root.iter("ExhaustVent")
        ],
        "pipes": [
            (
                name(t),
                *num(t, "PipingLength"),
                [(name(b), *num(b, "PipingLength"), len(list(b.iter("Twig")))) for b in t.iter("Branch")],
            )
            for t in root.iter("Trunc")
        ],
        "recirculation": float(str(next(root.iter("LengthCirculationPipes_WR")).text)),
        "foundations": [
            (name(f), *num(f, "FloorSlabArea", "FloorSlabPerimeter")) for f in root.iter("FoundationInterface")
        ],
        "thermal_bridges": sorted((name(b), *num(b, "Length", "PsiValue")) for b in root.iter("ThermalBridge")),
        "occupants": {name(p): num(p, "NumberOccupants")[0] for p in root.iter("LoadPerson")},
    }


@pytest.mark.parametrize("group_components", [True, False], ids=["grouped", "ungrouped"])
@pytest.mark.parametrize("route", ROUTES)
def test_every_quantity_reaches_wufi_and_metr_whatever_way_the_model_came(route, group_components):
    project = convert_hb_model_to_PhxProject(ROUTES[route](every_category_model()), _group_components=group_components)

    assert _metr(project) == EXPECTED
    assert _wufi(project) == EXPECTED
    (zone,) = project.variants[0].building.zones
    assert {tb.display_name: tb.fRsi_value for tb in zone.thermal_bridges} == {"R1": 0.75, "R2": 0.56}
    equipment = zone.elec_equipment_collection.devices
    assert sum(d.get_energy_demand() * d.get_quantity() for d in equipment) == pytest.approx(MEL_KWH)


def _without_ids(text: str) -> str:
    """Leave out what is new on every export: generated identifiers and the time stamp."""
    text = re.sub(r"[0-9a-f]{8}(-?[0-9a-f]{4}){3}-?[0-9a-f]{12}", "<id>", text)
    text = re.sub(r"imported from PHX [-0-9: ]+", "imported from PHX", text)
    text = re.sub(r"<Date_Project>.*?</Date_Project>", "", text, flags=re.DOTALL)
    return re.sub(r'"date": \[[0-9, ]+\]', '"date": []', text)


@pytest.mark.parametrize(
    "write",
    [
        generate_WUFI_XML_from_object,
        lambda p: json.dumps(generate_metr_json_dict(p)),
        lambda p: str(build_ppp_file(p)),
    ],
    ids=["WUFI XML", "METr JSON", "PPP"],
)
@pytest.mark.parametrize("route", ["file twice", "v1 file", "duplicated"])
def test_every_way_through_a_file_writes_the_same_text(route, write, reset_class_counters):
    """Only the live Model is left out: honeybee-core starts each Face at another vertex once it is reloaded."""
    once = _without_ids(write(convert_hb_model_to_PhxProject(ROUTES["file"](every_category_model()))))
    _reset_phx_class_counters()

    assert _without_ids(write(convert_hb_model_to_PhxProject(ROUTES[route](every_category_model())))) == once


def test_conversion_changes_nothing_in_the_source_model():
    model = every_category_model()
    before = json.dumps(model.to_dict(), sort_keys=True)
    for _ in range(2):
        assert _metr(convert_hb_model_to_PhxProject(model)) == EXPECTED
    assert json.dumps(model.to_dict(), sort_keys=True) == before


def test_importing_every_mechanical_system_again_adds_nothing():
    model = every_category_model()
    project = convert_hb_model_to_PhxProject(model)
    (variant,) = project.variants
    importers = [
        create_variant.add_ventilation_systems_from_hb_rooms,
        create_variant.add_exhaust_vent_devices_from_hb_rooms,
        create_variant.add_heating_systems_from_hb_rooms,
        create_variant.add_heat_pump_systems_from_hb_rooms,
        create_variant.add_shw_storage_from_hb_rooms,
        create_variant.add_shw_heaters_from_hb_rooms,
        create_variant.add_shw_piping_from_hb_rooms,
        create_variant.add_supportive_devices_from_hb_room,
        create_variant.add_renewable_devices_from_hb_room,
    ]
    for add in importers:
        add(variant, model.rooms[0], _source_hb_rooms=model.rooms)

    assert _metr(project) == EXPECTED
    assert _wufi(project) == EXPECTED


def _source_identifiers(variant: PhxVariant) -> dict[str, list[tuple[str, str]]]:
    """The (name, identifier) of every PHX object whose source identifier PHX keeps."""
    (zone,) = variant.building.zones
    mech = variant.default_mech_collection

    def of(items) -> list[tuple[str, str]]:
        return sorted((str(i.display_name), str(i.identifier)) for i in items)

    trunks = list(mech.dhw_distribution_trunks)
    branches = [b for t in trunks for b in t.branches]
    return {
        "thermal_bridges": of(zone.thermal_bridges),
        "foundations": of(variant.phius_cert.ph_building_data.foundations),
        "devices": of(mech.devices),
        "supportive": of(mech.supportive_devices.devices),
        "pv": of(mech.renewable_devices.devices),
        "exhaust": of(zone.exhaust_ventilator_collection.devices),
        "ducts": of(mech.vent_ducting),
        "pipes": of(trunks + branches + [f for b in branches for f in b.fixtures]),
    }


@pytest.mark.parametrize("route", ["live", "file", "v1 file"])
def test_source_identifiers_reach_their_own_phx_objects(route):
    (variant,) = convert_hb_model_to_PhxProject(ROUTES[route](every_category_model())).variants

    def ids(*names: str) -> list[tuple[str, str]]:
        return sorted((name, identifier_of(name)) for name in names)

    assert _source_identifiers(variant) == {
        "thermal_bridges": ids("R1", "R2"),
        "foundations": ids("Slab"),
        # -- A ventilator keeps its own identifier; its system's is what the PH Spaces are matched by
        "devices": ids("Heater", "HP1", "HP2", "HRV", "HRV", "Tank", "Water heater"),
        "supportive": ids("Pump", "Controls"),
        "pv": ids("P1", "P2"),
        "exhaust": ids("Dryer"),
        "ducts": ids("ERV-1-supply", "ERV-1-exhaust", "ERV-2-supply", "ERV-2-exhaust"),
        "pipes": ids("Trunk", "Branch", *(f"Fixture-{i}" for i in range(4))),
    }


def _coverage_warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "PHX.from_HBJSON.create_hvac"]


def test_a_prefixed_copy_of_the_building_doubles_every_installation(caplog):
    model = every_category_model()
    convert_hb_model_to_PhxProject(model)
    assert _coverage_warnings(caplog) == []  # -- Heating and cooling each add up to 100%
    copied = model.duplicate()
    for room in copied.rooms:
        room.move(Vector3D(0, 50, 0))
        room.add_prefix("Bldg2")

    site = _metr(convert_hb_model_to_PhxProject(_from_file(Model("site", model.rooms + copied.rooms))))

    # -- The Foundation is not an installation: both copies refer to the one ground interface (phase 03)
    assert site["foundations"] == EXPECTED["foundations"]
    assert sum(length * psi for _, length, psi in site["thermal_bridges"]) == pytest.approx(2 * 1.2)
    assert sum(kwh for *_, kwh in site["pv"]) == 2 * 1600.0
    for kind in ("devices", "supportive", "pipes"):
        assert len(site[kind]) == 2 * len(EXPECTED[kind]), kind
    assert site["exhaust"] == [("Dryers (2)", 180.0, 600.0)]  # -- One dryer line, at the flow of one dryer
    heating, cooling = _coverage_warnings(caplog)  # -- Two of everything, in one Building Segment
    assert "cover 200% of its heating load" in heating and "cover 200% of its cooling load" in cooling
