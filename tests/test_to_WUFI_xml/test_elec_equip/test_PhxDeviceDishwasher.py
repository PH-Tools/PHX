from PHX.model import elec_equip
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_to_WUFI_xml._utils import xml_string_to_list


def test_default_PhxDeviceDishwasher(reset_class_counters):
    d1 = elec_equip.PhxDeviceDishwasher()
    result = generate_WUFI_XML_from_object(d1, "", "_PhxElectricalDevice")
    assert xml_string_to_list(result) == [
        "<Comment>Kitchen Dishwasher</Comment>",
        "<ReferenceQuantity>1</ReferenceQuantity>",
        "<Quantity>1</Quantity>",
        "<InConditionedSpace>true</InConditionedSpace>",
        "<ReferenceEnergyDemandNorm>2</ReferenceEnergyDemandNorm>",
        "<EnergyDemandNorm>100.0</EnergyDemandNorm>",
        "<EnergyDemandNormUse>100.0</EnergyDemandNormUse>",
        "<CEF_CombinedEnergyFactor>0.0</CEF_CombinedEnergyFactor>",
        "<IHG_UtilizationFactor>0.3</IHG_UtilizationFactor>",
        "<Type>1</Type>",
        "<Connection>1</Connection>",
        "<DishwasherCapacityPreselection>1</DishwasherCapacityPreselection>",
        "<DishwasherCapacityInPlace>1.0</DishwasherCapacityInPlace>",
    ]
