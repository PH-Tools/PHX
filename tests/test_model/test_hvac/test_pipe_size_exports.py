# -*- Python Version: 3.10 -*-

"""Tests that the WUFI and METr exports give a hot water pipe the same listed size (PHX#490)."""

import re

import pytest

from PHX.model.enums.hvac import PhxHotWaterPipingInchDiameterType, PhxHotWaterPipingMaterial
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.piping import PhxPipeBranch, PhxPipeElement, PhxPipeSegment, PhxPipeTrunk
from PHX.to_METr_JSON.metr_schemas import _build_default_distribution
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

Size = PhxHotWaterPipingInchDiameterType

MIDPOINTS = [
    (7 / 16, Size._0_3_8_IN),
    (9 / 16, Size._0_1_2_IN),
    (11 / 16, Size._0_5_8_IN),
    (7 / 8, Size._0_3_4_IN),
    (1 + 1 / 8, Size._1_0_0_IN),
    (1 + 3 / 8, Size._1_1_4_IN),
    (1 + 3 / 4, Size._1_1_2_IN),
]


def _pipe(_diameter_mm: float, _lengths_m: tuple[float, ...]) -> PhxPipeElement:
    element = PhxPipeElement()
    for i, length_m in enumerate(_lengths_m):
        element.add_segment(
            PhxPipeSegment.from_length(f"seg-{i}", length_m, PhxHotWaterPipingMaterial.COPPER_L, _diameter_mm / 1000)
        )
    return element


def _collection(_diameter_mm: float, _lengths_m: tuple[float, ...] = (1.0,)) -> PhxMechanicalSystemCollection:
    """Return a collection with one trunk, branch and fixture, all of one diameter."""
    branch = PhxPipeBranch(pipe_element=_pipe(_diameter_mm, _lengths_m))
    branch.add_fixture(_pipe(_diameter_mm, _lengths_m))
    trunk = PhxPipeTrunk(pipe_element=_pipe(_diameter_mm, _lengths_m))
    trunk.add_branch(branch)

    collection = PhxMechanicalSystemCollection()
    collection.add_distribution_piping(trunk)
    collection._distribution_hw_recirculation_params.pipe_diameter = _diameter_mm
    return collection


def _wufi_sizes(_collection: PhxMechanicalSystemCollection) -> list[int]:
    """Return the sizes in the WUFI XML: simplified method, trunk, branch, fixture."""
    xml = generate_WUFI_XML_from_object(_collection, _header="", _schema_name="_DistributionDHW")
    return [int(_) for _ in re.findall(r"<(?:PipeDiameterSimplifiedMethod|PipingDiameter)>(\d+)<", xml)]


def _metr_sizes(_collection: PhxMechanicalSystemCollection) -> list[int]:
    """Return the sizes in the METr JSON: simplified method, trunk, branch, fixture."""
    distribution = _build_default_distribution(_collection)
    trunk = distribution["lTruncW"][0]
    branch = trunk["lBranchW"][0]
    return [distribution["pdW"], trunk["pdW"], branch["pdW"], branch["lTwigW"][0]["pdW"]]


@pytest.mark.parametrize("inches, smaller_size", MIDPOINTS)
def test_midpoint_diameter_exports_as_the_smaller_size(reset_class_counters, inches, smaller_size):
    collection = _collection(inches * 25.4)

    assert _wufi_sizes(collection) == [smaller_size.value] * 4
    assert _metr_sizes(collection) == [smaller_size.value] * 4


@pytest.mark.parametrize("inches, smaller_size", MIDPOINTS)
def test_midpoint_run_of_several_segments_exports_as_the_smaller_size(reset_class_counters, inches, smaller_size):
    # -- With these lengths, the length-weighted average diameter comes out just above the midpoint
    collection = _collection(inches * 25.4, (1.1, 2.2, 3.3))

    assert _wufi_sizes(collection) == [smaller_size.value] * 4
    assert _metr_sizes(collection) == [smaller_size.value] * 4


@pytest.mark.parametrize(
    "diameter_mm, size",
    [
        (22.225 - 0.01, Size._0_3_4_IN),
        (22.225 + 0.01, Size._1_0_0_IN),
        (0.0, Size._0_3_8_IN),
        (100.0, Size._2_0_0_IN),
    ],
)
def test_other_diameters_export_as_the_nearest_size(reset_class_counters, diameter_mm, size):
    collection = _collection(diameter_mm)

    assert _wufi_sizes(collection) == [size.value] * 4
    assert _metr_sizes(collection) == [size.value] * 4
