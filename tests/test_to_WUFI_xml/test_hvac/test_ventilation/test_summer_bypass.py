import pytest

from PHX.model.hvac.ventilation import PhxDeviceVentilatorParams
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


@pytest.mark.parametrize("has_summer_bypass, xml_value", [(True, "false"), (False, "true")])
def test_ventilator_ph_params_write_no_summer_bypass(reset_class_counters, has_summer_bypass, xml_value):
    params = PhxDeviceVentilatorParams()
    params.has_summer_bypass = has_summer_bypass

    result = generate_WUFI_XML_from_object(params, _header="", _schema_name="_DeviceVentilatorPhParams")

    assert f"<NoSummerBypass>{xml_value}</NoSummerBypass>" in result
