# -*- Python Version: 3.10 -*-

"""Tests that a user-defined hot water heater reaches METr and WUFI from a serialized HBJSON (ph-composer-skp#772)."""

import xml.etree.ElementTree as ET

from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac.hot_water_devices import PhHvacHotWaterHeaterUserDefined
from honeybee_phhvac.hot_water_system import PhHotWaterSystem

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def test_user_defined_heater_reaches_metr_and_wufi():
    heater = PhHvacHotWaterHeaterUserDefined()
    heater.display_name = "Tankless"
    heater.percent_coverage = 0.75
    heater.in_conditioned_space = False
    heater.performance_ratio = 1.25
    heater.source_energy_factor = 1.5
    heater.co2e_factor = 340.0
    system = PhHotWaterSystem()
    system.add_heater(heater)
    room = Room.from_box("Room", 4, 4, 3)
    room.properties.ph_hvac.set_hot_water_system(system)

    hb_model = convert_hbjson_dict_to_hb_model(Model("house", rooms=[room]).to_dict())
    phx_project = convert_hb_model_to_PhxProject(hb_model)

    metr = generate_metr_json_dict(phx_project)
    (device,) = metr["lVariant"][0]["HVAC"]["lSystem"][0]["lDevice"]
    keys = ("n", "typeDev", "perfHG", "pEF", "eCO2", "inTEnvUD")
    assert [device[k] for k in keys] == ["Tankless", 7, 1.25, 1.5, 340.0, False]
    assert device["cHWCVHD"][1] == 0.75

    wufi = ET.fromstring(generate_WUFI_XML_from_object(phx_project))
    (element,) = [d for d in wufi.iter("Device") if d.findtext("TypeDevice") == "7"]
    paths = (
        "Name",
        "SystemType",
        "UsedFor_DHW",
        "PH_Parameters/PerformanceRatioHeatGenerator",
        "PH_Parameters/PrimaryEnergyFactor",
        "PH_Parameters/CO2EmissionFactor",
        "PH_Parameters/InConditionedSpace",
        "DHW_Parameters/CoverageWithinSystem",
    )
    assert [element.findtext(path) for path in paths] == [
        "Tankless",
        "7",
        "true",
        "1.25",
        "1.5",
        "340.0",
        "false",
        "0.75",
    ]
