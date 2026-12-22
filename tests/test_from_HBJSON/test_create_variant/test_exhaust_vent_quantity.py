# -*- Python Version: 3.10 -*-

"""Tests that an exhaust device's quantity reaches the WUFI XML and METr JSON (PHX#177).

Neither target has a quantity on an exhaust record. A user-defined record writes the
total flow of its units at the per-unit runtime; a range hood or dryer writes the flow
of one unit, since those types take their exhaust from the target's usage pattern.
"""

import json
import xml.etree.ElementTree as ET
from functools import reduce
from pathlib import Path

import pytest
from honeybee.model import Model
from honeybee_phhvac.supportive_device import PhSupportiveDevice
from honeybee_phhvac.ventilation import ExhaustVentDryer, ExhaustVentKitchenHood, ExhaustVentUserDefined

from PHX.from_HBJSON import read_HBJSON_file
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.enums.building import ZoneType
from PHX.model.hvac.collection import PhxExhaustVentilatorCollection
from PHX.model.hvac.ventilation import (
    PhxExhaustVentilatorDryer,
    PhxExhaustVentilatorRangeHood,
    PhxExhaustVentilatorUserDefined,
)
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_HBJSON.test_create_variant.test_attached_zone_exhaust_vent import _room_with_exhaust_vents


def _exhaust_device(device_class, name: str, quantity: int, flow_m3h: float, runtime_minutes: float):
    device = device_class()
    device.display_name = name
    device.quantity = quantity
    device.exhaust_flow_rate_m3s = flow_m3h / 3600
    device.annual_runtime_minutes = runtime_minutes
    return device


def _project_via_hbjson(model: Model, tmp_path: Path, merge: bool = False) -> PhxProject:
    """Save the model as HBJSON, read it back through PHX's reader, and convert it."""
    hbjson_file = tmp_path / "model.hbjson"
    hbjson_file.write_text(json.dumps(model.to_dict()))
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(hbjson_file))
    return convert_hb_model_to_PhxProject(hb_model, _merge_exhaust_vent_devices=merge)


def _exhaust_outputs(
    project: PhxProject,
) -> tuple[list, list[tuple[int, float, float]], list[tuple[int, float, float]]]:
    """Return the PHX devices and the (type, flow, runtime) records, rounded, written to WUFI XML and METr JSON."""
    zone = next(z for z in project.variants[0].building.zones if z.zone_type == ZoneType.SIMULATED)

    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    wufi = [
        (
            int(v.findtext("Type")),
            round(float(v.findtext("ExhaustVolumeFlowRate")), 6),
            round(float(v.findtext("RunTimePerYear")), 6),
        )
        for v in root.findall(".//Building/Zones/Zone/ExhaustVents/ExhaustVent")
    ]
    metr_zone = generate_metr_json_dict(project)["lVariant"][0]["building"]["lZone"][0]
    metr = [(v["typeExhV"], round(v["ExhVfR"], 6), round(v["runTU"], 6)) for v in metr_zone["lExhVent"]]
    return zone.exhaust_ventilator_collection.devices, wufi, metr


@pytest.mark.parametrize("merge", [False, True])
@pytest.mark.parametrize("quantity", [1, 3])
@pytest.mark.parametrize(
    "device_class, type_code, scales_with_quantity",
    [(ExhaustVentDryer, 1, False), (ExhaustVentKitchenHood, 2, False), (ExhaustVentUserDefined, 3, True)],
)
def test_exhaust_quantity_scales_only_user_defined_flow(
    device_class, type_code, scales_with_quantity, quantity, merge, tmp_path
):
    device = _exhaust_device(device_class, "fan", quantity, flow_m3h=100.0, runtime_minutes=60.0)
    project = _project_via_hbjson(Model("m", rooms=[_room_with_exhaust_vents([device])]), tmp_path, merge)

    phx_devices, wufi, metr = _exhaust_outputs(project)

    expected_flow = 100.0 * quantity if scales_with_quantity else 100.0
    assert [d.quantity for d in phx_devices] == [quantity]
    assert wufi == [(type_code, expected_flow, 60.0)]
    assert metr == [(type_code, expected_flow, 60.0)]


@pytest.mark.parametrize("merge", [False, True])
def test_mixed_quantity_user_defined_total_exhaust_volume(merge, tmp_path):
    fans = [
        _exhaust_device(ExhaustVentUserDefined, "fan_a", 3, flow_m3h=100.0, runtime_minutes=60.0),
        _exhaust_device(ExhaustVentUserDefined, "fan_b", 1, flow_m3h=200.0, runtime_minutes=30.0),
    ]
    project = _project_via_hbjson(Model("m", rooms=[_room_with_exhaust_vents(fans)]), tmp_path, merge)

    phx_devices, wufi, metr = _exhaust_outputs(project)

    # -- 3 x 100 m3/h x 60 min + 1 x 200 m3/h x 30 min, whether merged or not.
    for records in (wufi, metr):
        assert sum(flow * runtime for _, flow, runtime in records) == pytest.approx(24_000.0)
    assert sum(d.quantity for d in phx_devices) == 4
    expected = [(3, 500.0, 48.0)] if merge else [(3, 200.0, 30.0), (3, 300.0, 60.0)]
    assert sorted(wufi) == expected
    assert sorted(metr) == expected


@pytest.mark.parametrize("merge", [False, True])
@pytest.mark.parametrize("device_class, type_code", [(ExhaustVentDryer, 1), (ExhaustVentKitchenHood, 2)])
def test_several_hoods_or_dryers_write_one_line_at_the_average_flow_of_a_unit(device_class, type_code, merge, tmp_path):
    """One line per built-in type, at the average flow of a unit (Phius 2024 1.4.4.10, Phius 2021 6.7.4; PHX#224)."""
    devices = [
        _exhaust_device(device_class, "a", 3, flow_m3h=100.0, runtime_minutes=60.0),
        _exhaust_device(device_class, "b", 1, flow_m3h=200.0, runtime_minutes=60.0),
    ]
    project = _project_via_hbjson(Model("m", rooms=[_room_with_exhaust_vents(devices)]), tmp_path, merge)

    for _ in range(2):  # -- Writing does not change the PHX devices
        phx_devices, wufi, metr = _exhaust_outputs(project)
        assert sorted(d.quantity for d in phx_devices) == ([4] if merge else [1, 3])
        assert wufi == metr == [(type_code, 125.0, 60.0)]


@pytest.mark.parametrize("merge", [False, True])
def test_only_the_user_defined_lines_follow_the_merge_option(merge, tmp_path):
    classes = (ExhaustVentKitchenHood, ExhaustVentDryer, ExhaustVentUserDefined)
    devices = [_exhaust_device(c, f"{c.__name__}_{i}", 1, 100.0 * i, 60.0) for c in classes for i in (1, 3)]
    project = _project_via_hbjson(Model("m", rooms=[_room_with_exhaust_vents(devices)]), tmp_path, merge)

    _, wufi, metr = _exhaust_outputs(project)

    fans = [(3, 400.0, 60.0)] if merge else [(3, 100.0, 60.0), (3, 300.0, 60.0)]
    assert sorted(wufi) == sorted(metr) == [(1, 200.0, 60.0), (2, 200.0, 60.0), *fans]


@pytest.mark.parametrize("merge", [False, True])
@pytest.mark.parametrize("device_class", [ExhaustVentKitchenHood, ExhaustVentDryer, ExhaustVentUserDefined])
def test_zero_quantity_exhaust_devices_are_left_out(device_class, merge, tmp_path):
    devices = [_exhaust_device(device_class, f"fan_{i}", 0, flow_m3h=100.0, runtime_minutes=60.0) for i in range(2)]
    project = _project_via_hbjson(Model("m", rooms=[_room_with_exhaust_vents(devices)]), tmp_path, merge)

    assert _exhaust_outputs(project) == ([], [], [])


@pytest.mark.parametrize("device_class, type_code", [(ExhaustVentDryer, 1), (ExhaustVentKitchenHood, 2)])
@pytest.mark.parametrize("runtimes", [(30.0, 60.0, 90.0), (90.0, 60.0, 30.0)])
def test_hoods_or_dryers_with_no_flow_still_write_one_line(device_class, type_code, runtimes, tmp_path):
    devices = [_exhaust_device(device_class, f"fan_{i}", 1, 0.0, runtime) for i, runtime in enumerate(runtimes)]
    project = _project_via_hbjson(Model("m", rooms=[_room_with_exhaust_vents(devices)]), tmp_path)

    _, wufi, metr = _exhaust_outputs(project)

    assert wufi == metr == [(type_code, 0.0, 60.0)]


def test_writing_exhaust_lines_uses_up_no_device_id_numbers():
    collection = PhxExhaustVentilatorCollection()
    for i in range(3):
        collection.add_new_ventilator(str(i), PhxExhaustVentilatorRangeHood())

    (line,) = collection.export_devices

    assert line.quantity == 3
    assert [d.quantity for d in collection.devices] == [1, 1, 1]
    assert PhxExhaustVentilatorRangeHood().id_num == collection.devices[-1].id_num + 1


@pytest.mark.parametrize("merge", [False, True])
@pytest.mark.parametrize(
    "device_class, type_code",
    [(ExhaustVentDryer, 1), (ExhaustVentKitchenHood, 2), (ExhaustVentUserDefined, 3)],
)
def test_zero_flow_devices_with_a_runtime_merge_to_one_zero_flow_record(device_class, type_code, merge, tmp_path):
    """Two zero-flow devices of one type merge into one record with flow 0 and a defined runtime (PHX#293).

    Range hoods and dryers write one line with merging off as well.
    """
    devices = [
        _exhaust_device(device_class, "fan_a", 1, flow_m3h=0.0, runtime_minutes=30.0),
        _exhaust_device(device_class, "fan_b", 1, flow_m3h=0.0, runtime_minutes=90.0),
    ]
    project = _project_via_hbjson(Model("m", rooms=[_room_with_exhaust_vents(devices)]), tmp_path, merge)

    phx_devices, wufi, metr = _exhaust_outputs(project)

    # -- No flow to weight the runtimes by, so one line for both units takes their mean (60 min) and flow 0.
    one_line = merge or device_class is not ExhaustVentUserDefined
    expected = [(type_code, 0.0, 60.0)] if one_line else [(type_code, 0.0, 30.0), (type_code, 0.0, 90.0)]
    assert sorted(wufi) == expected
    assert sorted(metr) == expected
    assert [d.quantity for d in phx_devices] == ([2] if merge else [1, 1])


@pytest.mark.parametrize(
    "device_class", [PhxExhaustVentilatorRangeHood, PhxExhaustVentilatorDryer, PhxExhaustVentilatorUserDefined]
)
@pytest.mark.parametrize("order", [(0, 1, 2), (2, 1, 0), (1, 2, 0)])
def test_merging_zero_flow_devices_weights_the_runtime_by_quantity_in_any_order(device_class, order):
    devices = []
    for quantity, runtime in ((1, 30.0), (1, 60.0), (2, 90.0)):
        device = device_class()
        device.quantity = quantity
        device.params.annual_runtime_minutes = runtime
        devices.append(device)

    merged = reduce(lambda d1, d2: d1 + d2, (devices[i] for i in order))

    assert merged.quantity == 4
    assert merged.params.exhaust_flow_rate_m3h == 0
    assert merged.params.annual_runtime_minutes == pytest.approx(67.5)


def test_merging_user_defined_flows_that_cancel_keeps_the_total_flow_at_zero():
    devices = []
    for quantity, total_flow, runtime in ((2, 180.0, 30.0), (1, -180.0, 90.0)):
        device = PhxExhaustVentilatorUserDefined()
        device.quantity = quantity
        device.params.exhaust_flow_rate_m3h = total_flow
        device.params.annual_runtime_minutes = runtime
        devices.append(device)

    merged = devices[0] + devices[1]

    assert merged.params.exhaust_flow_rate_m3h == 0
    assert merged.params.annual_runtime_minutes == pytest.approx(50.0)


@pytest.mark.parametrize("merge", [False, True])
@pytest.mark.parametrize("quantity", [1, 3])
@pytest.mark.parametrize("device_class", [ExhaustVentKitchenHood, ExhaustVentUserDefined])
def test_supportive_device_unchanged_beside_exhaust_quantity(device_class, quantity, merge, tmp_path):
    exhaust = _exhaust_device(device_class, "hood", quantity, flow_m3h=100.0, runtime_minutes=60.0)
    room = _room_with_exhaust_vents([exhaust])
    # -- The fan's electricity, authored as a supportive device sharing the exhaust device's identifier.
    fan = PhSupportiveDevice()
    fan.identifier = exhaust.identifier
    fan.display_name = "hood fan"
    fan.quantity = quantity
    fan.norm_energy_demand_W = 50.0
    fan.annual_period_operation_khrs = 0.5
    room.properties.ph_hvac.add_supportive_device(fan)
    project = _project_via_hbjson(Model("m", rooms=[room]), tmp_path, merge)

    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    wufi = [
        (int(d.findtext("Quantity")), float(d.findtext("NormEnergyDemand")), float(d.findtext("PeriodOperation")))
        for d in root.findall(".//SupportiveDevices/SupportiveDevice")
        if d.findtext("Name") == "hood fan"
    ]
    metr_systems = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"]
    metr = [
        (d["quantity"], d["nEdem"], d["poOper"])
        for s in metr_systems
        for d in s["suppDev"]["lSuppDev"]
        if d["n"] == "hood fan"
    ]

    assert wufi == [(quantity, 50.0, 0.5)]
    assert metr == [(quantity, 50.0, 0.5)]
