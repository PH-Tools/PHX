from copy import deepcopy
from pathlib import Path

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model.hvac.piping import PhxRecirculationParameters
from PHX.model.project import PhxProject
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _recirc_params(_project: PhxProject) -> list[PhxRecirculationParameters]:
    return [
        collection._distribution_hw_recirculation_params
        for variant in _project.variants
        for collection in variant.mech_collections
    ]


def test_wufi_saved_selection_is_read(
    phx_project_from_wufi_xml_MF_10_STORY_NO_WIN: PhxProject, phx_project_from_wufi_xml_SCHOOL: PhxProject
) -> None:
    # -- WUFI-saved files: Standard flow (1, number 1) and Low flow (2, number 0.95)
    mf_10_story = _recirc_params(phx_project_from_wufi_xml_MF_10_STORY_NO_WIN)[0]
    school = _recirc_params(phx_project_from_wufi_xml_SCHOOL)[0]
    assert (mf_10_story.hot_water_fixtures, mf_10_story.hot_water_fixture_effectiveness) == (1, pytest.approx(1.0))
    assert (school.hot_water_fixtures, school.hot_water_fixture_effectiveness) == (2, pytest.approx(0.95))


def test_user_defined_selection_and_number_survive_a_wufi_round_trip(
    phx_project_from_wufi_xml: PhxProject, tmp_path
) -> None:
    project = deepcopy(phx_project_from_wufi_xml)
    for params in _recirc_params(project):
        params.hot_water_fixtures = 3
        params.hot_water_fixture_effectiveness = 0.1234
    xml_file = tmp_path / "user_defined.xml"
    xml_file.write_text(generate_WUFI_XML_from_object(project), encoding="utf-8")

    round_tripped = convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(xml_file)))

    params = _recirc_params(round_tripped)[0]
    assert (params.hot_water_fixtures, params.hot_water_fixture_effectiveness) == (3, pytest.approx(0.1234))


def test_older_phx_export_without_the_number_keeps_the_default() -> None:
    # -- PHX wrote no HotWaterFixtureEffectiveness before #193.
    source = Path("tests", "reference_files", "from_WUFI", "wufi_xml", "_multifamily_midrise.xml")
    project = convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(source)))

    params = _recirc_params(project)[0]
    assert (params.hot_water_fixtures, params.hot_water_fixture_effectiveness) == (1, pytest.approx(1.0))
