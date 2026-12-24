import pytest

from PHX.model import elec_equip
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_to_WUFI_xml._utils import xml_string_to_list


def test_default_PhxDeviceClothesDryer(reset_class_counters):
    d1 = elec_equip.PhxDeviceClothesDryer()
    result = generate_WUFI_XML_from_object(d1, "", "_PhxElectricalDevice")
    assert xml_string_to_list(result) == [
        "<Comment>Laundry - dryer</Comment>",
        "<ReferenceQuantity>1</ReferenceQuantity>",
        "<Quantity>1</Quantity>",
        "<InConditionedSpace>true</InConditionedSpace>",
        "<ReferenceEnergyDemandNorm>2</ReferenceEnergyDemandNorm>",
        "<EnergyDemandNorm>100.0</EnergyDemandNorm>",
        "<EnergyDemandNormUse>100.0</EnergyDemandNormUse>",
        "<CEF_CombinedEnergyFactor>0.0</CEF_CombinedEnergyFactor>",
        "<IHG_UtilizationFactor>0.7</IHG_UtilizationFactor>",
        "<Type>3</Type>",
        "<Dryer_Choice>4</Dryer_Choice>",
        "<GasConsumption>0.0</GasConsumption>",
        "<EfficiencyFactorGas>2.67</EfficiencyFactorGas>",
        "<FieldUtilizationFactorPreselection>1</FieldUtilizationFactorPreselection>",
        "<FieldUtilizationFactor>1.18</FieldUtilizationFactor>",
    ]


@pytest.mark.parametrize("dryer_type, dryer_choice", [(5, 5), (7, 4)])  # -- 7 (METr heat pump) falls back to 4
def test_PhxDeviceClothesDryer_dryer_choice(reset_class_counters, dryer_type, dryer_choice):
    d1 = elec_equip.PhxDeviceClothesDryer()
    d1.dryer_type = dryer_type
    result = generate_WUFI_XML_from_object(d1, "", "_PhxElectricalDevice")
    assert f"<Dryer_Choice>{dryer_choice}</Dryer_Choice>" in xml_string_to_list(result)
