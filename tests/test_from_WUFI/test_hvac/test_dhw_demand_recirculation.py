"""A distribution demand recirculation value read from WUFI is kept, whatever its trunks say (PHX#225)."""

import pytest

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML.wufi_file_schema import WufiDistributionDHW
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.piping import PhxPipeTrunk
from PHX.to_METr_JSON.metr_schemas import _build_default_distribution
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


@pytest.mark.parametrize("saved_value", [True, False])
def test_saved_distribution_value_is_written_back(reset_class_counters, saved_value):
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
