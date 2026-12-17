"""The project data PHX reads from the Honeybee Model's project team (PH-Tools/PHX#237)."""

from pathlib import Path
from xml.etree import ElementTree

from honeybee.model import Model
from honeybee_ph.team import ProjectTeamMember

from PHX.from_HBJSON import read_HBJSON_file
from PHX.from_HBJSON.create_project import (
    convert_hb_model_to_PhxProject,
    get_project_data_from_hb_model,
    hb_team_member_to_phx_agent,
)
from PHX.to_METr_JSON import metr_builder
from PHX.to_WUFI_XML import xml_builder


def test_team_member_license_number_reaches_the_agent():
    member = ProjectTeamMember(_name="A. Designer", _license_number="12345")
    assert hb_team_member_to_phx_agent(member).license_number == "12345"


def test_project_name_year_and_owner_is_client_are_read_from_the_team():
    hb_model = Model("example_model")
    team = hb_model.properties.ph.team
    team.project_name = "Example Project"
    team.year_constructed = 1931
    team.owner_is_client = True

    project_data = get_project_data_from_hb_model(hb_model)

    assert project_data.project_name == "Example Project"
    assert project_data.year_constructed == 1931
    assert project_data.owner_is_client is True


def test_a_team_with_no_project_data_keeps_the_defaults():
    project_data = get_project_data_from_hb_model(Model("example_model"))

    assert project_data.project_name is None
    assert project_data.year_constructed == 0
    assert project_data.owner_is_client is False


def test_project_data_reaches_metr_and_wufi_passive():
    file_path = Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "Default_Model_Single_Zone.hbjson")
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(file_path))
    team = hb_model.properties.ph.team
    team.project_name = "Example Project"
    team.year_constructed = 1931
    team.owner_is_client = True
    team.designer.license_number = "12345"

    phx_project = convert_hb_model_to_PhxProject(hb_model)
    projD = metr_builder.generate_metr_json_dict(phx_project)["projD"]
    wufi = ElementTree.fromstring(xml_builder.generate_WUFI_XML_from_object(phx_project)).find("ProjectData")

    assert (projD["pN"], projD["bYCon"], projD["oIsC"], projD["rLic"]) == ("Example Project", "1931", True, "12345")
    assert wufi is not None
    assert wufi.findtext("Year_Construction") == "1931"
    assert wufi.findtext("OwnerIsClient") == "true"
    assert wufi.findtext("Responsible_LicenseNr") == "12345"
