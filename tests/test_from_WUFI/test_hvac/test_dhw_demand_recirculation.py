"""Demand recirculation values read from WUFI are kept: the distribution's (PHX#225) and each trunk's (PHX#226)."""

import pytest
from lxml import etree

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML.read_WUFI_XML_file import xml_to_dict
from PHX.from_WUFI_XML.wufi_file_schema import WufiDistributionDHW, WufiTrunc
from PHX.model.enums.hvac import PhxHotWaterPipingMaterial
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.piping import PhxPipeSegment, PhxPipeTrunk
from PHX.to_METr_JSON.metr_schemas import _build_default_distribution
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


@pytest.mark.parametrize("saved_value", [True, False])
def test_saved_distribution_value_is_written_back(saved_value):
    wufi_data = WufiDistributionDHW.model_validate(
        {
            "CalculationMethodIndividualPipes": 3,
            "DemandRecirculation": saved_value,
            "SelectionhotWaterFixtureEff": 2,
            "AllPipesAreInsulated": True,
            "SelectionUnitsOrFloors": 2,
            "PipeMaterialSimplifiedMethod": 2,
        }
    )
    collection = PhxMechanicalSystemCollection()
    collection._distribution_hw_recirculation_params = phx_schemas._PhxRecirculationParameters(wufi_data)
    collection.add_distribution_piping(PhxPipeTrunk(demand_recirculation=not saved_value))

    wufi_xml = generate_WUFI_XML_from_object(collection, _header="", _schema_name="_DistributionDHW")
    distribution_xml, _ = wufi_xml.split("<Truncs", maxsplit=1)

    assert f"<DemandRecirculation>{str(saved_value).lower()}</DemandRecirculation>" in distribution_xml
    assert _build_default_distribution(collection)["drecW"] is saved_value


@pytest.mark.parametrize("demand_recirculation", [True, False])
def test_trunk_value_round_trips(demand_recirculation):
    trunk = PhxPipeTrunk(demand_recirculation=demand_recirculation)
    trunk.pipe_element.add_segment(
        PhxPipeSegment.from_length("trunk", 5.0, PhxHotWaterPipingMaterial.COPPER_L, pipe_diameter_m=0.0254)
    )
    xml_text = generate_WUFI_XML_from_object(trunk, _header="Trunc", _schema_name="_DistributionDHWTrunc")
    wufi_trunk = WufiTrunc.model_validate(xml_to_dict(etree.fromstring(xml_text.encode("utf-8"))))
    assert phx_schemas._Trunc(wufi_trunk).demand_recirculation is demand_recirculation
