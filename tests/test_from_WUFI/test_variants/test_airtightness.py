# -*- Python Version: 3.10 -*-

"""The airtightness read from a WUFI XML file whose building has no net volume."""

import pytest
from honeybee.model import Model
from honeybee.room import Room

from PHX import conversion
from PHX.model.certification import PhxPhBuildingData
from PHX.model.project import PhxProject
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_WUFI._round_trip import read_wufi_xml, round_trip


@pytest.fixture
def project_without_spaces(reset_class_counters) -> PhxProject:
    """A one-room project with no PH Spaces, so its building has no net volume."""
    project = conversion.from_honeybee(Model("one_room", [Room.from_box("House", 4, 4, 3)]))
    assert project.variants[0].building.net_volume == 0.0
    return project


def _building_data(_project: PhxProject) -> PhxPhBuildingData:
    return _project.variants[0].phius_cert.ph_building_data


def test_project_without_spaces_round_trips(project_without_spaces: PhxProject) -> None:
    _building_data(project_without_spaces).airtightness_q50 = 0.6

    result = round_trip(project_without_spaces)

    assert result.variants[0].building.net_volume == 0.0
    assert _building_data(result).airtightness_q50 == pytest.approx(0.6)
    assert _building_data(result).airtightness_n50 == pytest.approx(1.0)


def test_n50_in_the_file_is_kept_without_a_net_volume(project_without_spaces: PhxProject) -> None:
    tag = "</EnvelopeAirtightnessCoefficient>"
    xml_text = generate_WUFI_XML_from_object(project_without_spaces)
    assert xml_text.count(tag) == 1

    result = read_wufi_xml(xml_text.replace(tag, f"{tag}<InfiltrationACH50>0.45</InfiltrationACH50>"))

    assert _building_data(result).airtightness_n50 == pytest.approx(0.45)
