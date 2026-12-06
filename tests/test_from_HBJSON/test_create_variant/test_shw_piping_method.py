# -*- Python Version: 3.10 -*-

"""Tests for reading the hot water piping method object from HBJSON (PHX#194)."""

import logging

import pytest
from honeybee.room import Room
from honeybee_ph.space import Space
from honeybee_phhvac import hot_water_piping_method as hwpm
from honeybee_phhvac.hot_water_system import PhHotWaterSystem

from PHX.from_HBJSON.create_variant import add_shw_piping_from_hb_rooms
from PHX.model.enums.hvac import (
    PhxHotWaterPipingCalcMethod,
    PhxHotWaterPipingMaterial,
    PhxHotWaterSelectionUnitsOrFloors,
)
from PHX.model.hvac.piping import PhxRecirculationParameters
from PHX.model.project import PhxVariant


def _hw_system(_name: str, _method: hwpm._PhHwPipingMethodBase | None) -> PhHotWaterSystem:
    system = PhHotWaterSystem()
    system.display_name = _name
    system.piping_method = _method
    return system


def _params_from(*_systems: PhHotWaterSystem) -> PhxRecirculationParameters:
    """Build one merged Room whose Spaces are hosted by one Room per Hot Water System."""
    merged = Room.from_box("Merged", 4, 4, 3)
    for i, system in enumerate(_systems):
        host = Room.from_box(f"Host_{i}", 4, 4, 3)
        host.properties.ph_hvac.set_hot_water_system(system)
        merged.properties.ph.add_new_space(Space(host))

    variant = PhxVariant()
    add_shw_piping_from_hb_rooms(variant, merged)
    return variant.default_mech_collection._distribution_hw_recirculation_params


def test_no_piping_method_leaves_the_defaults(reset_class_counters):
    assert _params_from(_hw_system("A", None)) == PhxRecirculationParameters(water_temp=60.0, daily_recirc_hours=24)


def test_method_1_individual_pipes(reset_class_counters):
    params = _params_from(_hw_system("A", hwpm.PhHwPipingMethodIndividualPipes(12.5, 19.05)))

    assert params.calc_method == PhxHotWaterPipingCalcMethod.SIMPLIFIED_INDIVIDUAL_PIPES
    assert params.individual_pipes_length_m == 12.5
    assert params.individual_pipes_diameter_mm == 19.05


def test_method_2_simplified_calculator(reset_class_counters):
    params = _params_from(_hw_system("A", hwpm.PhHwPipingMethodSimplifiedCalculator(6, 12.7, 3)))

    assert params.calc_method == PhxHotWaterPipingCalcMethod.SIMPLIFIED_HOT_WATER_CALCULATOR
    assert params.pipe_material == PhxHotWaterPipingMaterial.PEX
    assert params.pipe_diameter == 12.7
    assert params.num_bathrooms == 3


@pytest.mark.parametrize(
    "basis, calc_method",
    [
        ("unit", PhxHotWaterPipingCalcMethod.HOT_WATER_PIPING_UNIT_METHOD),
        ("floor", PhxHotWaterPipingCalcMethod.HOT_WATER_PIPING_FLOOR_METHOD),
    ],
)
def test_methods_3_and_4_calculator(reset_class_counters, basis, calc_method):
    params = _params_from(_hw_system("A", hwpm.PhHwPipingMethodCalculator(basis, 3, 0.8, False, 1)))

    assert params.calc_method == calc_method
    assert params.hot_water_fixtures == 3
    assert params.hot_water_fixture_effectiveness == 0.8
    assert params.all_pipes_insulated is False
    assert params.units_or_floors == PhxHotWaterSelectionUnitsOrFloors.PH_CASE
    assert params.pipe_diameter == PhxRecirculationParameters().pipe_diameter  # -- not this method's input


def test_systems_without_a_method_are_ignored(reset_class_counters):
    params = _params_from(_hw_system("A", None), _hw_system("B", hwpm.PhHwPipingMethodCalculator("unit")))

    assert params.calc_method == PhxHotWaterPipingCalcMethod.HOT_WATER_PIPING_UNIT_METHOD


def test_systems_that_disagree_warn_and_keep_the_defaults(reset_class_counters, caplog):
    with caplog.at_level(logging.WARNING):
        params = _params_from(
            _hw_system("System A", hwpm.PhHwPipingMethodCalculator("unit", 3, 0.5)),
            _hw_system("System B", hwpm.PhHwPipingMethodIndividualPipes(10.0)),
        )

    assert params == PhxRecirculationParameters(water_temp=60.0, daily_recirc_hours=24)
    assert "'System A'" in caplog.text and "'System B'" in caplog.text
