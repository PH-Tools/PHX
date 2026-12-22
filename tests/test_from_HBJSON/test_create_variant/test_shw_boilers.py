# -*- Python Version: 3.10 -*-

"""Tests that hot water boilers reach METr and WUFI from a serialized HBJSON."""

import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac.hot_water_devices import (
    PhHvacHotWaterHeater,
    PhHvacHotWaterHeaterBoiler,
    PhHvacHotWaterHeaterBoilerWood,
)
from honeybee_phhvac.hot_water_system import PhHotWaterSystem

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _export(_heater: PhHvacHotWaterHeater) -> tuple[ET.Element, dict]:
    """Return the heater's WUFI <PH_Parameters> and METr device, by way of an HBJSON dict."""
    system = PhHotWaterSystem()
    system.add_heater(_heater)
    room = Room.from_box("Room", 4, 4, 3)
    room.properties.ph_hvac.set_hot_water_system(system)
    hb_model = convert_hbjson_dict_to_hb_model(Model("house", rooms=[room]).to_dict())
    phx_project = convert_hb_model_to_PhxProject(hb_model)

    wufi = ET.fromstring(generate_WUFI_XML_from_object(phx_project)).find(".//Device/PH_Parameters")
    assert wufi is not None
    (metr,) = generate_metr_json_dict(phx_project)["lVariant"][0]["HVAC"]["lSystem"][0]["lDevice"]
    return wufi, metr


@pytest.mark.parametrize(
    "heater_class, fuel, number",
    [
        (PhHvacHotWaterHeaterBoiler, None, 1),
        (PhHvacHotWaterHeaterBoiler, "1-Gas", 1),
        (PhHvacHotWaterHeaterBoiler, 2, 2),
        (PhHvacHotWaterHeaterBoiler, "2-Oil", 2),
        (PhHvacHotWaterHeaterBoilerWood, None, 4),  # -- The default is pellets
        (PhHvacHotWaterHeaterBoilerWood, 1, 4),
        (PhHvacHotWaterHeaterBoilerWood, "1", 4),
        (PhHvacHotWaterHeaterBoilerWood, "1-Pellets", 4),
        (PhHvacHotWaterHeaterBoilerWood, 2, 3),
        (PhHvacHotWaterHeaterBoilerWood, "2-Logs", 3),
        (PhHvacHotWaterHeaterBoilerWood, "WOOD_LOG", 3),
        (PhHvacHotWaterHeaterBoilerWood, 3, 3),  # -- PHX's own numbers
        (PhHvacHotWaterHeaterBoilerWood, 4, 4),
    ],
)
def test_boiler_fuel_reaches_the_targets(heater_class, fuel, number):
    heater = heater_class()
    if fuel is not None:
        heater.fuel = fuel
    wufi, metr = _export(heater)
    assert wufi.findtext("EnergySourceBoilerType") == str(number)
    assert metr["enSB"] == number


@pytest.mark.parametrize(
    "heater_class, fuel, options",
    [
        (PhHvacHotWaterHeaterBoiler, 3, "'1-NATURAL_GAS', '2-OIL'"),
        (PhHvacHotWaterHeaterBoiler, "WOOD_LOG", "'1-NATURAL_GAS', '2-OIL'"),
        (PhHvacHotWaterHeaterBoilerWood, "1-Gas", "'1-WOOD_PELLET', '2-WOOD_LOG'"),
        (PhHvacHotWaterHeaterBoilerWood, "OIL", "'1-WOOD_PELLET', '2-WOOD_LOG'"),
    ],
)
def test_a_fuel_the_boiler_does_not_burn_is_refused(heater_class, fuel, options):
    heater = heater_class()
    heater.display_name = "Boiler A"
    heater.fuel = fuel
    with pytest.raises(ValueError) as error:
        _export(heater)
    message = str(error.value)
    assert "Hot water heater 'Boiler A'" in message and f"'{fuel}' is not a boiler fuel" in message
    assert options in message
