# -*- Python Version: 3.10 -*-

"""Tests that an exhaust device's quantity reaches the WUFI XML and METr JSON (PHX#177).

Neither target has a quantity on an exhaust record, so each record carries the total
flow of its units and the per-unit annual runtime.
"""

import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee_phhvac.supportive_device import PhSupportiveDevice
from honeybee_phhvac.ventilation import ExhaustVentDryer, ExhaustVentKitchenHood, ExhaustVentUserDefined

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.enums.building import ZoneType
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


def _outputs(model: Model, merge: bool) -> tuple[list, list[tuple[float, float]], list[tuple[float, float]]]:
    """Return the PHX devices and the (flow, runtime) pairs, rounded, written to WUFI XML and METr JSON."""
    project = convert_hb_model_to_PhxProject(model, _merge_exhaust_vent_devices=merge)
    zone = next(z for z in project.variants[0].building.zones if z.zone_type == ZoneType.SIMULATED)

    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    wufi = [
        (round(float(v.findtext("ExhaustVolumeFlowRate")), 6), round(float(v.findtext("RunTimePerYear")), 6))
        for v in root.findall(".//Building/Zones/Zone/ExhaustVents/ExhaustVent")
    ]
    metr_zone = generate_metr_json_dict(project)["lVariant"][0]["building"]["lZone"][0]
    metr = [(round(v["ExhVfR"], 6), round(v["runTU"], 6)) for v in metr_zone["lExhVent"]]
    return zone.exhaust_ventilator_collection.devices, wufi, metr


@pytest.mark.parametrize("merge", [False, True])
@pytest.mark.parametrize("quantity", [1, 3])
@pytest.mark.parametrize("device_class", [ExhaustVentKitchenHood, ExhaustVentDryer, ExhaustVentUserDefined])
def test_exhaust_quantity_scales_record_flow_once(device_class, quantity, merge):
    device = _exhaust_device(device_class, "fan", quantity, flow_m3h=100.0, runtime_minutes=60.0)
    model = Model("m", rooms=[_room_with_exhaust_vents([device])])

    phx_devices, wufi, metr = _outputs(model, merge)

    assert [d.quantity for d in phx_devices] == [quantity]
    assert wufi == [(100.0 * quantity, 60.0)]
    assert metr == [(100.0 * quantity, 60.0)]


@pytest.mark.parametrize("merge", [False, True])
def test_mixed_quantity_hoods_total_exhaust_volume(merge):
    hoods = [
        _exhaust_device(ExhaustVentKitchenHood, "hood_a", 3, flow_m3h=100.0, runtime_minutes=60.0),
        _exhaust_device(ExhaustVentKitchenHood, "hood_b", 1, flow_m3h=200.0, runtime_minutes=30.0),
    ]
    model = Model("m", rooms=[_room_with_exhaust_vents(hoods)])

    phx_devices, wufi, metr = _outputs(model, merge)

    # -- 3 x 100 m3/h x 60 min + 1 x 200 m3/h x 30 min, whether merged or not.
    for records in (wufi, metr):
        assert sum(flow * runtime for flow, runtime in records) == pytest.approx(24_000.0)
        assert sum(flow for flow, _ in records) == pytest.approx(500.0)
    assert sum(d.quantity for d in phx_devices) == 4
    if merge:
        assert wufi == [(500.0, 48.0)]
        assert metr == [(500.0, 48.0)]


def test_supportive_device_quantity_unchanged_beside_exhaust_quantity():
    hood = _exhaust_device(ExhaustVentKitchenHood, "hood", 3, flow_m3h=100.0, runtime_minutes=60.0)
    room = _room_with_exhaust_vents([hood])
    fan = PhSupportiveDevice()
    fan.display_name = "hood fan"
    fan.quantity = 3
    fan.norm_energy_demand_W = 50.0
    room.properties.ph_hvac.add_supportive_device(fan)
    project = convert_hb_model_to_PhxProject(Model("m", rooms=[room]))

    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    supp = [d for d in root.findall(".//SupportiveDevices/SupportiveDevice") if d.findtext("Name") == "hood fan"]

    assert [(d.findtext("Quantity"), float(d.findtext("NormEnergyDemand"))) for d in supp] == [("3", 50.0)]
