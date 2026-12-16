# -*- Python Version: 3.10 -*-

"""Tests for the Phius certification settings read from a Honeybee-Room's Building Segment."""

import pytest
from honeybee.room import Room
from honeybee_ph.phius import PhiusBuildingCertificationProgram

from PHX.from_HBJSON.create_variant import add_phius_certification_from_hb_room
from PHX.model.enums.phius_certification import PhiusCertificationProgram
from PHX.model.project import PhxVariant
from PHX.to_METr_JSON.metr_schemas import _PhxSite
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def test_phx_program_values_are_the_honeybee_ph_numbers() -> None:
    assert {p.name: p.value for p in PhiusCertificationProgram} == {
        "DEFAULT": 1,
        "PHIUS_2015": 2,
        "PHIUS_2018": 3,
        "ITALIAN": 4,
        "PHIUS_2018_CORE": 5,
        "PHIUS_2018_ZERO": 6,
        "PHIUS_2021_CORE": 7,
        "PHIUS_2021_ZERO": 8,
        "PHIUS_2024_CORE": 9,
        "PHIUS_2024_ZERO": 10,
    }


def test_default_program_is_phius_2021_core() -> None:
    settings = PhxVariant().phius_cert.phius_certification_settings
    assert settings.phius_building_certification_program == PhiusCertificationProgram.PHIUS_2021_CORE


@pytest.mark.skipif(
    len(PhiusBuildingCertificationProgram.allowed) < 10,
    reason="the installed honeybee-ph has no Phius 2024 certification programs",
)
@pytest.mark.parametrize(
    "hbph_program, phx_program",
    [
        ("9-PHIUS 2024 CORE", "PHIUS_2024_CORE"),
        ("10-PHIUS 2024 ZERO", "PHIUS_2024_ZERO"),
    ],
)
def test_phius_2024_program_is_read_from_the_building_segment(hbph_program: str, phx_program: str) -> None:
    room = Room.from_box("Room", 4, 4, 3)
    room.properties.ph.ph_bldg_segment.phius_certification.certification_program = hbph_program

    variant = PhxVariant()
    add_phius_certification_from_hb_room(variant, room)

    settings = variant.phius_cert.phius_certification_settings
    assert settings.phius_building_certification_program.name == phx_program


def test_target_data_selection_reaches_wufi_and_metr() -> None:
    room = Room.from_box("Room", 4, 4, 3)
    room.properties.ph.ph_bldg_segment.phius_certification.localization_selection_type = 1

    variant = PhxVariant()
    add_phius_certification_from_hb_room(variant, room)

    criteria = variant.phius_cert.phius_certification_criteria
    assert "<PH_SelectionTargetData>1</PH_SelectionTargetData>" in generate_WUFI_XML_from_object(
        variant.phius_cert, _header=""
    )
    assert _PhxSite(variant.site, criteria)["selSpCtD"] == 1
