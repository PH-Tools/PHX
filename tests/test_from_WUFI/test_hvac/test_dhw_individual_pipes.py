"""WUFI import keeps the saved Simplified Individual Pipes length and diameter (PHX#194)."""

import pytest

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML.wufi_file_schema import WufiDistributionDHW
from PHX.model.enums.hvac import PhxHotWaterPipingMaterial
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.piping import PhxPipeElement, PhxPipeSegment, PhxPipeTrunk


def _wufi_dhw(_calc_method: int) -> WufiDistributionDHW:
    return WufiDistributionDHW.model_validate(
        {
            "CalculationMethodIndividualPipes": _calc_method,
            "DemandRecirculation": True,
            "SelectionhotWaterFixtureEff": 2,
            "AllPipesAreInsulated": True,
            "SelectionUnitsOrFloors": 2,
            "PipeMaterialSimplifiedMethod": 2,
            "LengthIndividualPipes_WR": 10.0,
            "ExteriorPipeDiameter_WR": {"value": "0.5", "unit_type": "IN"},
        }
    )


def _collection_with_drawn_trunk(_wufi_data: WufiDistributionDHW) -> PhxMechanicalSystemCollection:
    collection = PhxMechanicalSystemCollection()
    collection._distribution_hw_recirculation_params = phx_schemas._PhxRecirculationParameters(_wufi_data)
    element = PhxPipeElement()
    element.add_segment(PhxPipeSegment.from_length("seg", 10.0, PhxHotWaterPipingMaterial.COPPER_L, 0.0127))
    collection.add_distribution_piping(PhxPipeTrunk(multiplier=2, pipe_element=element))
    return collection


def test_method_1_saved_length_and_exterior_diameter_are_written_back(reset_class_counters):
    collection = _collection_with_drawn_trunk(_wufi_dhw(1))

    assert collection.dhw_individual_pipes_length_m == pytest.approx(10.0)
    assert collection.dhw_individual_pipes_diameter_mm == pytest.approx(12.7)


def test_other_methods_ignore_the_saved_individual_pipes_values(reset_class_counters):
    params = phx_schemas._PhxRecirculationParameters(_wufi_dhw(3))

    assert params.individual_pipes_length_m is None
    assert params.individual_pipes_diameter_mm is None
