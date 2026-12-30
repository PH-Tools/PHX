# -*- Python Version: 3.10 -*-

"""Tests that attached zones (PhAdditionalZone) do not receive a copy of the foundation interfaces."""

import xml.etree.ElementTree as ET

from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy_ph.boundarycondition import PhAdditionalZone
from honeybee_ph.foundations import PhHeatedBasement, PhSlabOnGrade

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.enums.building import ZoneType
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _model_with_attached_zone_and_two_foundations() -> Model:
    house = Room.from_box("House", 4, 4, 3)
    house.faces[1].boundary_condition = PhAdditionalZone(
        identifier="atz_garage",
        zone_name="Garage",
        temperature_reduction_factor=0.95,
    )
    for foundation in (PhHeatedBasement(), PhSlabOnGrade()):
        house.properties.ph.add_foundation(foundation)
    return Model("house_with_garage", rooms=[house])


def test_metr_json_writes_foundations_on_the_heated_zone_only():
    project = convert_hb_model_to_PhxProject(_model_with_attached_zone_and_two_foundations())

    zones = {z["typeZ"]: z for z in generate_metr_json_dict(project)["lVariant"][0]["building"]["lZone"]}
    heated, attached = zones[ZoneType.SIMULATED.value], zones[ZoneType.ATTACHED.value]

    assert sorted(f["typFound"] for f in heated["lFoundPH"]) == [1, 3]
    assert {f["idZrel"] for f in heated["lFoundPH"]} == {-1}
    assert heated["typFoundSel"] == 6
    assert attached["typFoundSel"] == 6
    assert attached["lFoundPH"] == []
    assert heated["tAttZ"] == 0
    assert heated["desCondZ"]["TRedUD"] == 1.0
    assert attached["tAttZ"] == 1
    assert attached["desCondZ"]["TRedUD"] == 0.95


def test_wufi_xml_writes_each_foundation_once():
    project = convert_hb_model_to_PhxProject(_model_with_attached_zone_and_two_foundations())

    root = ET.fromstring(generate_WUFI_XML_from_object(project))

    assert len(root.findall(".//Building/Zones/Zone")) == 2
    assert len(root.findall(".//FoundationInterface")) == 2
    assert len(root.findall(".//PH_Building/FoundationInterfaces/FoundationInterface")) == 2
