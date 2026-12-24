# -*- Python Version: 3.10 -*-

"""Tests that a district heat connection survives WUFI XML (#297)."""

import dataclasses
import logging

import pytest
from lxml import etree

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML.read_WUFI_XML_file import xml_to_dict
from PHX.from_WUFI_XML.wufi_file_schema import WufiDevice
from PHX.model.enums.hvac import PhxDistrictHeatEnergyCarrier
from PHX.model.hvac.heating import PhxHeaterDistrictHeat, PhxHeaterDistrictHeatParams
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

EVERY_VALUE = {
    "energy_carrier": PhxDistrictHeatEnergyCarrier.OIL_CGS_35_PHC,
    "solar_fraction": 0.2,
    "util_factor_of_heat_transfer_station": 0.83,
    "aux_energy": 30.0,
    "aux_energy_dhw": 40.0,
    "in_conditioned_space": False,
}


def _read(_ph_parameters: dict | None) -> PhxHeaterDistrictHeat:
    device = {"Name": "District A", "IdentNr": 1, "SystemType": 4, "TypeDevice": 4, "PH_Parameters": _ph_parameters}
    used_for = ("Heating", "DHW", "Cooling", "Ventilation", "Humidification", "Dehumidification")
    device.update({f"UsedFor_{use}": False for use in used_for})
    return phx_schemas._PhxMechanicalDevice(WufiDevice.model_validate(device))


def test_every_parameter_is_covered():
    assert {f.name for f in dataclasses.fields(PhxHeaterDistrictHeatParams)} == set(EVERY_VALUE)


@pytest.mark.parametrize(
    "params",
    [EVERY_VALUE, {}, {"solar_fraction": 0.0, "util_factor_of_heat_transfer_station": 0.0}],
    ids=["every value set", "defaults, with blanks", "zeros"],
)
def test_district_heat_round_trips(params, reset_class_counters):
    heater = PhxHeaterDistrictHeat()
    heater.display_name = "District A"
    heater.usage_profile.space_heating_percent = 0.7
    heater.usage_profile.dhw_heating_percent = 0.4
    for name, value in params.items():
        setattr(heater.params, name, value)

    xml_text = generate_WUFI_XML_from_object(heater, _header="Device", _schema_name="_PhxDeviceHeaterDistrict")
    device = WufiDevice.model_validate(xml_to_dict(etree.fromstring(xml_text.encode("utf-8"))))
    read = phx_schemas._PhxMechanicalDevice(device)
    assert isinstance(read, PhxHeaterDistrictHeat)
    assert read.display_name == "District A"
    assert read.params == heater.params
    assert (read.usage_profile.space_heating_percent, read.usage_profile.dhw_heating_percent) == (0.7, 0.4)


def test_a_connection_without_ph_parameters_keeps_its_name():
    heater = _read(None)
    assert heater.display_name == "District A"
    assert heater.params == PhxHeaterDistrictHeatParams()


def test_an_unknown_carrier_is_reported_and_read_as_none(caplog):
    with caplog.at_level(logging.WARNING):
        heater = _read({"EnergyCarrierDistrictHeat": 11, "UtilizationFactorHeatTransferStation": 0.83})
    assert heater.params.energy_carrier is PhxDistrictHeatEnergyCarrier.NONE
    assert heater.params.util_factor_of_heat_transfer_station == 0.83
    assert "'District A'" in caplog.text and "'11' is not a district heat energy carrier" in caplog.text
