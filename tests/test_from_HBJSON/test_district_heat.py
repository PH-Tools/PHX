# -*- Python Version: 3.10 -*-

"""Tests that a district heat connection reaches WUFI and METr from a serialized HBJSON (#297)."""

import json
import logging

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac import fuels
from honeybee_phhvac.heating import PhHeatingDistrict
from honeybee_phhvac.hot_water_devices import PhHvacHotWaterHeaterDistrict
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from lxml import etree

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML.read_WUFI_XML_file import xml_to_dict
from PHX.from_WUFI_XML.wufi_file_schema import WufiDevice
from PHX.model.enums.hvac import PhxDistrictHeatEnergyCarrier
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _space_heating(**_settings) -> PhHeatingDistrict:
    heater = PhHeatingDistrict()
    heater.display_name = "District A"
    for name, value in _settings.items():
        setattr(heater, name, value)
    return heater


def _hot_water(**_settings) -> PhHvacHotWaterHeaterDistrict:
    heater = PhHvacHotWaterHeaterDistrict()
    heater.display_name = "District A"
    for name, value in _settings.items():
        setattr(heater, name, value)
    return heater


def _export(_heater: PhHeatingDistrict | PhHvacHotWaterHeaterDistrict):
    """Return the heater's WUFI <Device> and METr device, by way of an HBJSON dict."""
    room = Room.from_box("Room", 4, 4, 3)
    if isinstance(_heater, PhHeatingDistrict):
        room.properties.ph_hvac.add_heating_system(_heater)
    else:
        system = PhHotWaterSystem()
        system.add_heater(_heater)
        room.properties.ph_hvac.set_hot_water_system(system)
    hbjson = json.loads(json.dumps(Model("house", rooms=[room]).to_dict()))
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hbjson))

    wufi = etree.fromstring(generate_WUFI_XML_from_object(project).encode("utf-8")).find(".//Device")
    (metr,) = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"][0]["lDevice"]
    return wufi, metr


def _carriers(_heater) -> tuple[str, int]:
    """Return the energy carrier code in WUFI and in METr."""
    wufi, metr = _export(_heater)
    return wufi.findtext("PH_Parameters/EnergyCarrierDistrictHeat"), metr["eCarrDH"]


def _carrier_warnings(_caplog) -> list[str]:
    """Return the warnings about an energy carrier: the bare test model logs others."""
    return [r.getMessage() for r in _caplog.records if "energy carrier" in r.getMessage()]


def _coverage(_wufi_device) -> tuple[str, str]:
    """Return the WUFI (space heating, hot water) coverage."""
    blocks = ("Heating_Parameters", "DHW_Parameters")
    return tuple(_wufi_device.findtext(f"{block}/CoverageWithinSystem") for block in blocks)


@pytest.mark.parametrize(
    "name, code",
    [
        (fuels.HARD_COAL_CGS_70_PHC, 2),
        (fuels.HARD_COAL_CGS_35_PHC, 3),
        (fuels.HARD_COAL_HS_0_PHC, 4),
        (fuels.GAS_CGS_70_PHC, 5),
        (fuels.GAS_CGS_35_PHC, 6),
        (fuels.GAS_HS_0_PHC, 7),
        (fuels.OIL_CGS_70_PHC, 8),
        (fuels.OIL_CGS_35_PHC, 9),
        (fuels.OIL_HS_0_PHC, 10),
    ],
)
def test_a_space_heating_carrier_is_mapped_by_name(name, code, caplog):
    with caplog.at_level(logging.WARNING):
        assert _carriers(_space_heating(fuel=name)) == (str(code), code)
    assert not _carrier_warnings(caplog)


@pytest.mark.parametrize("carrier, code", [(n, n) for n in range(1, 11)] + [("7", 7), (7.0, 7)])
def test_a_hot_water_carrier_is_a_number_in_the_same_list(carrier, code, caplog):
    with caplog.at_level(logging.WARNING):
        assert _carriers(_hot_water(energy_carrier=carrier)) == (str(code), code)
    assert not _carrier_warnings(caplog)


@pytest.mark.parametrize(
    "heater, source",
    [
        (_space_heating(fuel="COAL"), "Heating System 'District A'"),
        (_space_heating(fuel=fuels.NATURAL_GAS), "Heating System 'District A'"),
        (_hot_water(energy_carrier=0), "Hot water heater 'District A'"),
        (_hot_water(energy_carrier=11), "Hot water heater 'District A'"),
        (_hot_water(energy_carrier=2.5), "Hot water heater 'District A'"),
        (_hot_water(energy_carrier=True), "Hot water heater 'District A'"),
    ],
    ids=["unknown name", "boiler fuel", "below", "above", "fraction", "bool"],
)
def test_a_carrier_outside_the_list_is_reported_and_written_as_none(heater, source, caplog):
    with caplog.at_level(logging.WARNING):
        assert _carriers(heater) == ("1", 1)
    (message,) = _carrier_warnings(caplog)
    assert message.startswith(source) and "not a district heat energy carrier" in message
    assert "1-NONE" in message and "10-OIL_HS_0_PHC" in message


@pytest.mark.parametrize("heater", [_space_heating(fuel=None), _hot_water(energy_carrier=None)], ids=["heating", "dhw"])
def test_a_blank_carrier_is_none(heater, caplog):
    with caplog.at_level(logging.WARNING):
        assert _carriers(heater) == ("1", 1)
    assert not _carrier_warnings(caplog)


def test_a_space_heating_connection_reaches_the_targets():
    heater = _space_heating(fuel=fuels.OIL_HS_0_PHC, util_factor_of_heat_transfer_station=0.83, percent_coverage=0.7)
    wufi, metr = _export(heater)

    assert wufi.findtext("PH_Parameters/EnergyCarrierDistrictHeat") == "10"
    assert wufi.findtext("PH_Parameters/UtilizationFactorHeatTransferStation") == "0.83"
    assert wufi.findtext("PH_Parameters/SolarFractionDistrictHSpaceHeating") == ""  # -- Honeybee-PH has none
    assert _coverage(wufi) == ("0.7", "0.0")
    assert (metr["eCarrDH"], metr["uFTrSDH"], metr["solFrDH"]) == (10, 0.83, 0.0)
    assert metr["cHWCVHD"][:2] == [0.7, 0.0]


def test_a_hot_water_connection_reaches_the_targets():
    heater = _hot_water(
        energy_carrier=6,
        solar_fraction=0.25,
        util_fact_heat_transfer=0.77,
        percent_coverage=0.6,
        in_conditioned_space=False,
    )
    wufi, metr = _export(heater)

    assert wufi.findtext("PH_Parameters/EnergyCarrierDistrictHeat") == "6"
    assert wufi.findtext("PH_Parameters/SolarFractionDistrictHSpaceHeating") == "0.25"
    assert wufi.findtext("PH_Parameters/UtilizationFactorHeatTransferStation") == "0.77"
    assert wufi.findtext("PH_Parameters/InConditionedSpace") == "false"
    assert _coverage(wufi) == ("0.0", "0.6")
    assert (metr["eCarrDH"], metr["solFrDH"], metr["uFTrSDH"], metr["inCondSp"]) == (6, 0.25, 0.77, False)
    assert metr["cHWCVHD"][:2] == [0.0, 0.6]


def test_a_heating_only_connection_reads_back_from_wufi_without_hot_water():
    heater = _space_heating(fuel=fuels.GAS_HS_0_PHC, util_factor_of_heat_transfer_station=0.83, percent_coverage=0.7)
    wufi, _ = _export(heater)
    read = phx_schemas._PhxMechanicalDevice(WufiDevice.model_validate(xml_to_dict(wufi)))

    assert (read.usage_profile.space_heating_percent, read.usage_profile.dhw_heating_percent) == (0.7, 0.0)
    assert (read.usage_profile.space_heating, read.usage_profile.dhw_heating) == (True, False)
    assert read.params.energy_carrier is PhxDistrictHeatEnergyCarrier.GAS_HS_0_PHC
    assert read.params.util_factor_of_heat_transfer_station == 0.83
