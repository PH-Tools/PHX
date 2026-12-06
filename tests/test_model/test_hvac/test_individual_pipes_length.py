# -*- Python Version: 3.10 -*-

"""Tests for the Simplified Individual Pipes (method 1) length and diameter (PHX#194)."""

import pytest

from PHX.model.enums.hvac import PhxHotWaterPipingCalcMethod, PhxHotWaterPipingMaterial
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.piping import PhxPipeBranch, PhxPipeElement, PhxPipeSegment, PhxPipeTrunk


def _pipe(_length_m: float, _diameter_mm: float = 12.7) -> PhxPipeElement:
    element = PhxPipeElement()
    element.add_segment(
        PhxPipeSegment.from_length("seg", _length_m, PhxHotWaterPipingMaterial.COPPER_L, _diameter_mm / 1000)
    )
    return element


def _trunk(_length_m: float, _branches: list[tuple[float, list[float]]], _multiplier: int = 1) -> PhxPipeTrunk:
    trunk = PhxPipeTrunk(multiplier=_multiplier, pipe_element=_pipe(_length_m))
    for branch_length, twig_lengths in _branches:
        branch = PhxPipeBranch(pipe_element=_pipe(branch_length))
        for twig_length in twig_lengths:
            branch.add_fixture(_pipe(twig_length))
        trunk.add_branch(branch)
    return trunk


def _collection(*_trunks: PhxPipeTrunk, _method_1: bool = True) -> PhxMechanicalSystemCollection:
    collection = PhxMechanicalSystemCollection()
    for trunk in _trunks:
        collection.add_distribution_piping(trunk)
    if _method_1:
        collection._distribution_hw_recirculation_params.calc_method = (
            PhxHotWaterPipingCalcMethod.SIMPLIFIED_INDIVIDUAL_PIPES
        )
    return collection


def test_method_1_length_is_the_source_to_tap_sum(reset_class_counters):
    collection = _collection(_trunk(10.0, [(5.0, [2.0, 3.0])]))

    assert collection.dhw_distribution_total_length_m == pytest.approx(20.0)
    assert collection.dhw_individual_pipes_length_m == pytest.approx(35.0)  # (10+5+2) + (10+5+3)


def test_method_1_length_applies_the_trunk_multiplier(reset_class_counters):
    collection = _collection(_trunk(10.0, [(5.0, [2.0, 3.0])], _multiplier=3))

    assert collection.dhw_individual_pipes_length_m == pytest.approx(105.0)


def test_method_1_length_counts_a_bare_trunk_or_branch_as_one_tap(reset_class_counters):
    collection = _collection(_trunk(4.0, []), _trunk(10.0, [(5.0, [])]))

    assert collection.dhw_individual_pipes_length_m == pytest.approx(4.0 + 15.0)


def test_method_1_explicit_length_and_diameter_win(reset_class_counters):
    collection = _collection(_trunk(10.0, [(5.0, [2.0, 3.0])]))
    collection._distribution_hw_recirculation_params.individual_pipes_length_m = 0.0
    collection._distribution_hw_recirculation_params.individual_pipes_diameter_mm = 19.05

    assert collection.dhw_individual_pipes_length_m == 0.0
    assert collection.dhw_individual_pipes_diameter_mm == pytest.approx(19.05 + 3.175)


def test_method_1_diameter_is_the_drawn_nominal_plus_one_eighth_inch(reset_class_counters):
    collection = _collection(_trunk(10.0, [(5.0, [2.0, 3.0])]))

    assert collection.dhw_individual_pipes_diameter_mm == pytest.approx(12.7 + 3.175)


def test_method_1_diameter_with_no_piping_and_no_explicit_value_is_none(reset_class_counters):
    assert _collection().dhw_individual_pipes_diameter_mm is None


def test_other_methods_write_the_drawn_total_length_and_diameter(reset_class_counters):
    collection = _collection(_trunk(10.0, [(5.0, [2.0, 3.0])], _multiplier=3), _method_1=False)
    collection._distribution_hw_recirculation_params.individual_pipes_length_m = 99.0

    assert collection.dhw_individual_pipes_length_m == pytest.approx(20.0)
    assert collection.dhw_individual_pipes_diameter_mm == pytest.approx(12.7)
