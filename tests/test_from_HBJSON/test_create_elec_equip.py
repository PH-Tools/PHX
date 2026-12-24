# -*- Python Version: 3.10 -*-

"""Tests for PHX.from_HBJSON.create_elec_equip: dryer type (PHX#160) and standard device names (PHX#234)."""

import pytest
from honeybee_energy_ph.load import ph_equipment
from honeybee_energy_ph.load.ph_equipment import PhClothesDryer, PhEquipmentBuilder
from honeybee_ph_standards.programtypes.default_elec_equip import ph_default_equip

from PHX.from_HBJSON.create_elec_equip import build_phx_elec_device
from PHX.to_METr_JSON.metr_schemas import _PhxElectricalDevice
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_to_WUFI_xml._utils import xml_string_to_list


def test_hbjson_heat_pump_dryer_reaches_metr_as_7_and_wufi_as_4(reset_class_counters):
    hbph_dryer = PhClothesDryer()
    hbph_dryer.dryer_type = 7
    hbph_dryer = PhEquipmentBuilder.from_dict(hbph_dryer.to_dict())  # -- as read from HBJSON

    device = build_phx_elec_device(hbph_dryer)

    assert _PhxElectricalDevice(device)["tDryer"] == 7
    wufi_xml = xml_string_to_list(generate_WUFI_XML_from_object(device, "", "_PhxElectricalDevice"))
    assert "<Dryer_Choice>4</Dryer_Choice>" in wufi_xml


@pytest.mark.parametrize("standard", ["phi_default", "phius_default"])
@pytest.mark.parametrize("equipment_type", ph_default_equip)
def test_standard_device_exports_its_built_in_name(reset_class_counters, equipment_type, standard):
    hbph_device = getattr(getattr(ph_equipment, equipment_type), standard)()

    device = build_phx_elec_device(hbph_device)

    assert device.comment == hbph_device.comment == "default"  # -- The model keeps what Honeybee-PH stores
    assert _PhxElectricalDevice(device)["Com"] == hbph_device.display_name
    wufi_xml = xml_string_to_list(generate_WUFI_XML_from_object(device, "", "_PhxElectricalDevice"))
    assert wufi_xml[0] == f"<Comment>{hbph_device.display_name}</Comment>"
