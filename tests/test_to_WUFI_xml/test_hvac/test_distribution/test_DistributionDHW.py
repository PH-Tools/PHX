from PHX.model.enums.hvac import PhxHotWaterPipingCalcMethod
from PHX.model.geometry import PhxLineSegment, PhxVertix
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.piping import PhxHotWaterPipingMaterial, PhxPipeBranch, PhxPipeElement, PhxPipeSegment, PhxPipeTrunk
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_to_WUFI_xml._utils import xml_string_to_list


def test_add_Trunk_to_HW_System(reset_class_counters):
    phx_pipe_segment = PhxPipeSegment(
        identifier="test-id",
        display_name="test-display-name",
        geometry=PhxLineSegment(PhxVertix(0, 0, 0), PhxVertix(0, 0, 1)),
        pipe_material=PhxHotWaterPipingMaterial.COPPER_K,
        diameter_m=0.0254,
        insulation_thickness_m=25.4,
        insulation_conductivity=0.04,
        insulation_reflective=True,
        insulation_quality=None,
        daily_period=24,
    )
    phx_pipe_fixture = PhxPipeElement()
    phx_pipe_fixture.add_segment(phx_pipe_segment)

    phx_pipe_branch = PhxPipeBranch(display_name="test-branch")
    phx_pipe_branch.add_fixture(phx_pipe_fixture)

    phx_pipe_trunk = PhxPipeTrunk(display_name="test-trunk")

    phx_mech_collection = PhxMechanicalSystemCollection()
    phx_mech_collection.add_distribution_piping(phx_pipe_trunk)

    result = generate_WUFI_XML_from_object(phx_mech_collection, _header="", _schema_name="_DistributionDHW")
    assert xml_string_to_list(result) == [
        "<CalculationMethodIndividualPipes>4</CalculationMethodIndividualPipes>",
        "<DemandRecirculation>true</DemandRecirculation>",
        "<SelectionhotWaterFixtureEff>2</SelectionhotWaterFixtureEff>",
        "<HotWaterFixtureEffectiveness>0.95</HotWaterFixtureEffectiveness>",
        "<NumberOfBathrooms>1</NumberOfBathrooms>",
        "<AllPipesAreInsulated>true</AllPipesAreInsulated>",
        "<SelectionUnitsOrFloors>2</SelectionUnitsOrFloors>",
        "<PipeMaterialSimplifiedMethod>2</PipeMaterialSimplifiedMethod>",
        "<PipeDiameterSimplifiedMethod>5</PipeDiameterSimplifiedMethod>",
        "<TemperatureRoom_WR>20.0</TemperatureRoom_WR>",
        "<DesignFlowTemperature_WR>60.0</DesignFlowTemperature_WR>",
        "<DailyRunningHoursCirculation_WR>0.0</DailyRunningHoursCirculation_WR>",
        "<LengthCirculationPipes_WR>0</LengthCirculationPipes_WR>",
        "<HeatLossCoefficient_WR/>",
        "<LengthIndividualPipes_WR>0</LengthIndividualPipes_WR>",
        "<ExteriorPipeDiameter_WR/>",
        '<Truncs count="1">',
        '<Trunc index="0">',
        "<Name>test-trunk</Name>",
        "<IdentNr>1</IdentNr>",
        "<PipingLength>0</PipingLength>",
        "<PipeMaterial>3</PipeMaterial>",
        "<PipingDiameter>1</PipingDiameter>",
        "<CountUnitsOrFloors>1</CountUnitsOrFloors>",
        "<DemandRecirculation>false</DemandRecirculation>",
        '<Branches count="0"/>',
        "</Trunc>",
        "</Truncs>",
    ]


def test_simplified_pipe_diameter_written_as_size_index(reset_class_counters):
    phx_mech_collection = PhxMechanicalSystemCollection()
    phx_mech_collection._distribution_hw_recirculation_params.pipe_diameter = 12.7  # 1/2 in

    result = generate_WUFI_XML_from_object(phx_mech_collection, _header="", _schema_name="_DistributionDHW")
    assert "<PipeDiameterSimplifiedMethod>2</PipeDiameterSimplifiedMethod>" in xml_string_to_list(result)


def test_user_defined_fixture_effectiveness_writes_the_selection_and_the_number(reset_class_counters):
    phx_mech_collection = PhxMechanicalSystemCollection()
    phx_mech_collection._distribution_hw_recirculation_params.hot_water_fixtures = 3
    phx_mech_collection._distribution_hw_recirculation_params.hot_water_fixture_effectiveness = 0.1234

    result = xml_string_to_list(
        generate_WUFI_XML_from_object(phx_mech_collection, _header="", _schema_name="_DistributionDHW")
    )
    assert "<SelectionhotWaterFixtureEff>3</SelectionhotWaterFixtureEff>" in result
    assert "<HotWaterFixtureEffectiveness>0.1234</HotWaterFixtureEffectiveness>" in result


def test_individual_pipes_writes_the_explicit_length_and_exterior_diameter(reset_class_counters):
    phx_mech_collection = PhxMechanicalSystemCollection()
    params = phx_mech_collection._distribution_hw_recirculation_params
    params.calc_method = PhxHotWaterPipingCalcMethod.SIMPLIFIED_INDIVIDUAL_PIPES
    params.individual_pipes_length_m = 12.5
    params.individual_pipes_diameter_mm = 12.7

    result = xml_string_to_list(
        generate_WUFI_XML_from_object(phx_mech_collection, _header="", _schema_name="_DistributionDHW")
    )
    assert "<CalculationMethodIndividualPipes>1</CalculationMethodIndividualPipes>" in result
    assert "<LengthIndividualPipes_WR>12.5</LengthIndividualPipes_WR>" in result
    assert "<ExteriorPipeDiameter_WR>15.875</ExteriorPipeDiameter_WR>" in result
