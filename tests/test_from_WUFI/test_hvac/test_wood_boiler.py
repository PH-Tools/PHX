# -*- Python Version: 3.10 -*-

"""Tests that a wood boiler's fuel and performance survive WUFI XML (#298)."""

import dataclasses

import pytest
from lxml import etree

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML.read_WUFI_XML_file import xml_to_dict
from PHX.from_WUFI_XML.wufi_file_schema import WufiDevice
from PHX.model.hvac.heating import PhxHeaterBoilerWood, PhxHeaterBoilerWoodParams
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

PELLET_BOILER = {
    "fuel": "WOOD_PELLET",
    "in_conditioned_space": False,
    "rated_capacity": 22.0,
    "solar_fraction": 0.2,
    "effic_in_basic_cycle": 0.72,
    "effic_in_const_operation": 0.81,
    "avg_frac_heat_output": 0.5,
    "temp_diff_on_off": 10.0,
    "useful_heat_output": 19.0,
    "avg_power_output": 11.5,
    "demand_basic_cycle": 1.5,
    "power_stationary_run": 12.0,
    "no_transport_pellets": True,
    "only_control": True,
    "area_mech_room": 6.5,
    "aux_energy": 30.0,
    "aux_energy_dhw": 40.0,
}

USES = ("Heating", "DHW", "Cooling", "Ventilation", "Humidification", "Dehumidification")


def _boiler(**_params) -> PhxHeaterBoilerWood:
    boiler = PhxHeaterBoilerWood()
    boiler.display_name = "Pellet boiler"
    boiler.usage_profile.space_heating_percent = 1.0
    for name, value in _params.items():
        setattr(boiler.params, name, value)
    return boiler


def test_every_parameter_is_covered():
    """WUFI has no element for 'power_standard_run'."""
    names = {f.name.lstrip("_") for f in dataclasses.fields(PhxHeaterBoilerWoodParams)}
    assert names - set(PELLET_BOILER) == {"power_standard_run"}


@pytest.mark.parametrize(
    "params",
    [PELLET_BOILER, {}, {"power_stationary_run": 0.0, "useful_heat_output": 0.0, "area_mech_room": 0.0}],
    ids=["every value set", "defaults, with blanks", "zeros"],
)
def test_wood_boiler_round_trips(params, reset_class_counters):
    boiler = _boiler(**params)
    xml_text = generate_WUFI_XML_from_object(boiler, _header="Device", _schema_name="_PhxDeviceHeaterBoiler")
    device = WufiDevice.model_validate(xml_to_dict(etree.fromstring(xml_text.encode("utf-8"))))
    read = phx_schemas._PhxMechanicalDevice(device)
    assert isinstance(read, PhxHeaterBoilerWood)
    assert read.display_name == "Pellet boiler"
    for name in PELLET_BOILER:
        assert getattr(read.params, name) == getattr(boiler.params, name), name


def test_blank_outputs_follow_the_boilers_own_rated_capacity():
    parameters = {"EnergySourceBoilerType": 4, "MaximalBoilerPower": 5.0}
    device = {"IdentNr": 1, "SystemType": 3, "TypeDevice": 3, "PH_Parameters": parameters}
    device.update({f"UsedFor_{use}": False for use in USES})
    params = phx_schemas._PhxHeaterBoilerWood(WufiDevice.model_validate(device)).params
    assert (params.rated_capacity, params.useful_heat_output, params.avg_power_output) == (5.0, 4.5, 2.5)


def test_ip_units_are_converted():
    parameters = {
        "EnergySourceBoilerType": 4,
        "MaximalBoilerPower": {"value": "34.1214", "unit_type": "KBTU/HR"},
        "UsefulHeatOutputBasicCycle": {"value": "68.2428", "unit_type": "KBTU"},
        "AveragePowerOutputHeatGenerator": {"value": "17.0607", "unit_type": "KBTU/HR"},
        "TemperatureDifferencePowerOnPowerOff": {"value": "18", "unit_type": "°F"},
        "AreaMechanicalRoom": {"value": "107.639", "unit_type": "FT2"},
    }
    device = {"IdentNr": 1, "SystemType": 3, "TypeDevice": 3, "PH_Parameters": parameters}
    device.update({f"UsedFor_{use}": False for use in USES})
    params = phx_schemas._PhxHeaterBoilerWood(WufiDevice.model_validate(device)).params
    assert params.rated_capacity == pytest.approx(10.0, rel=1e-3)
    assert params.useful_heat_output == pytest.approx(20.0, rel=1e-3)
    assert params.avg_power_output == pytest.approx(5.0, rel=1e-3)
    assert params.temp_diff_on_off == pytest.approx(10.0)
    assert params.area_mech_room == pytest.approx(10.0, rel=1e-3)
