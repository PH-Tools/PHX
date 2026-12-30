# -*- Python Version: 3.10 -*-

"""Tests that heaters, heat pumps and hot water tanks keep their auxiliary energy and location through WUFI XML (#396, #402)."""

import pytest
from lxml import etree

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML.read_WUFI_XML_file import xml_to_dict
from PHX.from_WUFI_XML.wufi_file_schema import WufiDevice, WufiSupportiveDevice
from PHX.model.hvac.heat_pumps import PhxHeatPumpAnnual, PhxHeatPumpCombined, PhxHeatPumpHotWater, PhxHeatPumpMonthly
from PHX.model.hvac.heating import PhxHeaterBoilerFossil, PhxHeaterElectric
from PHX.model.hvac.water import PhxHotWaterTank
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

WRITER_SCHEMAS = {
    PhxHeaterElectric: "_PhxDeviceHeaterElec",
    PhxHeaterBoilerFossil: "_PhxDeviceHeaterBoiler",
    PhxHeatPumpAnnual: "_PhxDeviceHeaterHeatPump",
    PhxHeatPumpMonthly: "_PhxDeviceHeaterHeatPump",
    PhxHeatPumpHotWater: "_PhxDeviceHeaterHeatPump",
    PhxHeatPumpCombined: "_PhxDeviceHeaterHeatPump",
    PhxHotWaterTank: "_PhxDeviceWaterStorage",
}


@pytest.mark.parametrize("device_class", WRITER_SCHEMAS, ids=lambda cls: cls.__name__)
@pytest.mark.parametrize(
    "aux_energy, aux_energy_dhw, in_conditioned_space",
    [(30.0, 40.0, False), (0.0, 0.0, True), (None, None, None)],
    ids=["every value set", "zeros", "blanks"],
)
def test_auxiliary_energy_and_location_round_trip(
    device_class, aux_energy, aux_energy_dhw, in_conditioned_space, reset_class_counters
):
    device = device_class()
    device.display_name = "Device A"
    device.params.aux_energy = aux_energy
    device.params.aux_energy_dhw = aux_energy_dhw
    device.params.in_conditioned_space = in_conditioned_space is not False

    xml_text = generate_WUFI_XML_from_object(device, _header="Device", _schema_name=WRITER_SCHEMAS[device_class])
    if in_conditioned_space is None:
        assert xml_text.count("<InConditionedSpace>true</InConditionedSpace>") == 1
        xml_text = xml_text.replace("<InConditionedSpace>true</InConditionedSpace>", "<InConditionedSpace/>")
    wufi_device = WufiDevice.model_validate(xml_to_dict(etree.fromstring(xml_text.encode("utf-8"))))
    assert wufi_device.PH_Parameters.InConditionedSpace is in_conditioned_space
    read = phx_schemas._PhxMechanicalDevice(wufi_device)

    assert isinstance(read, device_class)
    assert (read.params.aux_energy, read.params.aux_energy_dhw) == (aux_energy, aux_energy_dhw)
    assert read.params.in_conditioned_space is (in_conditioned_space is not False)  # -- Blank: the default, True


def test_an_electric_heater_without_ph_parameters_keeps_its_name_and_the_defaults():
    device = {"Name": "Heater A", "IdentNr": 1, "SystemType": 2, "TypeDevice": 2, "PH_Parameters": None}
    used_for = ("Heating", "DHW", "Cooling", "Ventilation", "Humidification", "Dehumidification")
    device.update({f"UsedFor_{use}": False for use in used_for})
    heater = phx_schemas._PhxMechanicalDevice(WufiDevice.model_validate(device))
    assert heater.display_name == "Heater A"
    assert heater.params == PhxHeaterElectric().params


@pytest.mark.parametrize("schema_name", ["_PhxDevice_Ventilation", "_PhxDevice_UserDefined"])
@pytest.mark.parametrize("in_conditioned_space, expected", [(None, True), (False, False)])
def test_a_blank_in_conditioned_space_keeps_the_default(schema_name, in_conditioned_space, expected):
    device = {
        "Name": "Device A",
        "IdentNr": 1,
        "SystemType": 2,
        "TypeDevice": 2,
        "PH_Parameters": {"InConditionedSpace": in_conditioned_space},
    }
    used_for = ("Heating", "DHW", "Cooling", "Ventilation", "Humidification", "Dehumidification")
    device.update({f"UsedFor_{use}": False for use in used_for})
    read = getattr(phx_schemas, schema_name)(WufiDevice.model_validate(device))
    assert read.params.in_conditioned_space is expected


@pytest.mark.parametrize("in_conditioned_space, expected", [(None, True), (False, False)])
def test_a_supportive_device_with_a_blank_in_conditioned_space_keeps_the_default(in_conditioned_space, expected):
    data = WufiSupportiveDevice(Name="Pump", Type=10, Quantity=1, InConditionedSpace=in_conditioned_space)
    assert phx_schemas._PhxSupportiveDevice(data).params.in_conditioned_space is expected
