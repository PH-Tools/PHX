import pytest

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML import wufi_file_schema as wufi_xml
from PHX.from_WUFI_XML.read_WUFI_XML_file import Tag
from PHX.model.hvac.heating import PhxHeaterUserDefined


def _wufi_device(**ph_params) -> wufi_xml.WufiDevice:
    return wufi_xml.WufiDevice.model_validate(
        {
            "Name": "Tankless",
            "IdentNr": 1,
            "SystemType": 7,
            "TypeDevice": 7,
            "UsedFor_Heating": False,
            "UsedFor_DHW": True,
            "UsedFor_Cooling": False,
            "UsedFor_Ventilation": False,
            "UsedFor_Humidification": False,
            "UsedFor_Dehumidification": False,
            "PH_Parameters": ph_params,
            "DHW_Parameters": {"CoverageWithinSystem": 0.75, "Unit": 0.0, "Selection": 1},
        }
    )


@pytest.mark.parametrize(
    "source_energy_tag, co2_tag",
    [
        (Tag("1.5", "PrimaryEnergyFactor", {}), Tag("341.2141", "CO2EmissionFactor", {})),
        (
            Tag("1.5", "PrimaryEnergyFactor", {"unit": "Btu/Btu"}),
            Tag("100.0", "CO2EmissionFactor", {"unit": "g/kBtu"}),
        ),
    ],
    ids=["SI without units", "IP units"],
)
def test_wufi_user_defined_heater_is_read_in_si(source_energy_tag, co2_tag):
    device = _wufi_device(
        PerformanceRatioHeatGenerator=Tag("1.25", "PerformanceRatioHeatGenerator", {"unit": "-"}),
        PrimaryEnergyFactor=source_energy_tag,
        CO2EmissionFactor=co2_tag,
        InConditionedSpace=True,
    )

    heater = phx_schemas._PhxMechanicalDevice(device)

    assert isinstance(heater, PhxHeaterUserDefined)
    assert heater.display_name == "Tankless"
    assert heater.usage_profile.dhw_heating_percent == 0.75
    assert heater.params.performance_ratio == 1.25
    assert heater.params.source_energy_factor == pytest.approx(1.5)
    assert heater.params.co2e_factor == pytest.approx(341.2141, abs=0.1)
    assert heater.params.in_conditioned_space is True


def test_wufi_user_defined_heater_with_blank_values_reads_none():
    blank = {
        name: Tag(None, name, {"unit": unit})
        for name, unit in (
            ("PerformanceRatioHeatGenerator", "-"),
            ("PrimaryEnergyFactor", "Btu/Btu"),
            ("CO2EmissionFactor", "g/kBtu"),
        )
    }

    params = phx_schemas._PhxMechanicalDevice(_wufi_device(**blank)).params

    assert (params.performance_ratio, params.source_energy_factor, params.co2e_factor) == (None, None, None)
