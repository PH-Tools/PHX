# -*- Python Version: 3.10 -*-

"""Tests that hot water boilers reach METr and WUFI from a serialized HBJSON."""

import logging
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
from PHX.from_HBJSON.create_shw_devices import build_phx_hw_heater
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


@pytest.mark.parametrize(
    "heater_class, field, value, wufi_tag, metr_key",
    [
        (PhHvacHotWaterHeaterBoiler, "effic_at_30_perc_load", 0.91, "BoilerEfficiency30", "eff30B"),
        (PhHvacHotWaterHeaterBoiler, "effic_at_nominal_load", 0.87, "BoilerEfficiencyNominalOutput", "effNOB"),
        (
            PhHvacHotWaterHeaterBoiler,
            "avg_return_temp_at_30_perc_load",
            33.0,
            "AverageReturnTemperatureMeasured30Load",
            "rTm30B",
        ),
        (PhHvacHotWaterHeaterBoiler, "avg_boiler_temp_at_70_55", 44.0, "AverageBoilerTemperatureDesign70_55", "t7055B"),
        (PhHvacHotWaterHeaterBoiler, "avg_boiler_temp_at_55_45", 38.0, "AverageBoilerTemperatureDesign55_45", "t5545B"),
        (PhHvacHotWaterHeaterBoiler, "avg_boiler_temp_at_35_28", 26.0, "AverageBoilerTemperatureDesign35_28", "t3528B"),
        (PhHvacHotWaterHeaterBoilerWood, "effic_in_basic_cycle", 0.61, "EfficiencyHeatGeneratorBasicCycle", "effbB"),
        (
            PhHvacHotWaterHeaterBoilerWood,
            "effic_in_const_operation",
            0.83,
            "EfficiencyHeatGeneratorConstantOperation",
            "effcB",
        ),
        (
            PhHvacHotWaterHeaterBoilerWood,
            "avg_frac_heat_released",
            0.55,
            "AverageFractionHeatOutputReleasedHeatingCircuit",
            "hrelcB",
        ),
        (PhHvacHotWaterHeaterBoilerWood, "on_off_temp_diff", 12.0, "TemperatureDifferencePowerOnPowerOff", "tOnOfB"),
    ],
)
def test_boiler_performance_reaches_the_targets(heater_class, field, value, wufi_tag, metr_key):
    heater = heater_class()
    assert getattr(heater, field) != value
    setattr(heater, field, value)
    wufi, metr = _export(heater)
    assert float(wufi.findtext(wufi_tag) or "nan") == value
    assert metr[metr_key] == value


def test_a_blank_heater_field_keeps_the_phx_default():
    heater = PhHvacHotWaterHeaterBoilerWood()
    heater.avg_frac_heat_released = None
    heater.fuel = None
    params = build_phx_hw_heater(heater).params
    assert (params.avg_frac_heat_output, params.fuel.name) == (0.4, "WOOD_LOG")


def test_condensing_and_location_reach_the_targets():
    heater = PhHvacHotWaterHeaterBoiler()
    heater.condensing = False
    heater.in_conditioned_space = False
    wufi, metr = _export(heater)
    assert (wufi.findtext("CondensingBoiler"), wufi.findtext("InConditionedSpace")) == ("false", "false")
    assert (metr["condB"], metr["inCondSp"]) == (False, False)


@pytest.mark.parametrize("heater_class", PhHvacHotWaterHeater.__subclasses__(), ids=lambda c: c.__name__)
def test_every_heater_field_has_a_phx_field_or_is_known_not_to(heater_class, caplog):
    """A Honeybee-PH field PHX does not know must not be dropped without a message."""
    with caplog.at_level(logging.WARNING):
        build_phx_hw_heater(heater_class())
    assert not caplog.records


@pytest.mark.parametrize("field", ["new_field", "_new_field"])
def test_an_unknown_heater_field_is_reported(field, caplog):
    heater = PhHvacHotWaterHeaterBoiler()
    heater.display_name = "Boiler A"
    setattr(heater, field, 1)
    with caplog.at_level(logging.WARNING):
        build_phx_hw_heater(heater)
    assert "Hot water heater 'Boiler A'" in caplog.text and "'new_field'" in caplog.text
