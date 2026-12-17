import pytest

from PHX.from_WUFI_XML import phx_schemas
from PHX.model.project import PhxProject


def _pipe_diameters_mm(_project: PhxProject) -> list[float]:
    return [
        collection._distribution_hw_recirculation_params.pipe_diameter
        for variant in _project.variants
        for collection in variant.mech_collections
    ]


def test_wufi_saved_size_index_reads_as_mm(
    phx_project_from_wufi_xml_MF_10_STORY_NO_WIN: PhxProject, phx_project_from_wufi_xml_SCHOOL: PhxProject
) -> None:
    # -- WUFI-saved files: index 1 (choice="3/8"), index 2 (choice="1/2")
    assert _pipe_diameters_mm(phx_project_from_wufi_xml_MF_10_STORY_NO_WIN)[0] == pytest.approx(9.525)
    assert _pipe_diameters_mm(phx_project_from_wufi_xml_SCHOOL)[0] == pytest.approx(12.7)


def test_nominal_diameter_survives_phx_written_xml_round_trip(phx_project_from_wufi_xml: PhxProject) -> None:
    # -- Multi_Room_Complete.xml was written by PHX from the 25.4 mm default (index 5, 1 in).
    assert _pipe_diameters_mm(phx_project_from_wufi_xml)[0] == pytest.approx(25.4)


def test_legacy_phx_mm_value_reads_as_mm() -> None:
    assert phx_schemas._simplified_pipe_diameter_mm(25.4) == pytest.approx(25.4)


def test_missing_or_zero_value_is_unset() -> None:
    assert phx_schemas._simplified_pipe_diameter_mm(None) is None
    assert phx_schemas._simplified_pipe_diameter_mm(0.0) is None
