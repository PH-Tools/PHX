import pytest

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML import wufi_file_schema as wufi_xml


@pytest.mark.parametrize(
    "ph_params, has_summer_bypass",
    [
        ({"Quantity": 1, "NoSummerBypass": True}, False),
        ({"Quantity": 1, "NoSummerBypass": False}, True),
        ({"Quantity": 1}, True),
    ],
)
def test_wufi_ventilator_reads_no_summer_bypass(reset_class_counters, ph_params, has_summer_bypass):
    wufi_device = wufi_xml.WufiDevice.model_validate(
        {
            "Name": "Ventilator",
            "IdentNr": 1,
            "SystemType": 1,
            "TypeDevice": 1,
            "UsedFor_Heating": False,
            "UsedFor_DHW": False,
            "UsedFor_Cooling": False,
            "UsedFor_Ventilation": True,
            "UsedFor_Humidification": False,
            "UsedFor_Dehumidification": False,
            "HeatRecovery": 0.75,
            "MoistureRecovery": 0.0,
            "PH_Parameters": ph_params,
        }
    )

    phx_ventilator = phx_schemas._PhxDevice_Ventilation(wufi_device)

    assert phx_ventilator.params.has_summer_bypass is has_summer_bypass
