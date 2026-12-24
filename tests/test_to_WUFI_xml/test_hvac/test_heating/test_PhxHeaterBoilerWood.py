import xml.etree.ElementTree as ET

from PHX.model.hvac import collection, heating
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_to_WUFI_xml._utils import xml_string_to_list


def test_default_PhxHeaterBoilerWood(reset_class_counters):
    h1 = heating.PhxHeaterBoilerWood()
    h1.usage_profile.space_heating_percent = 1.0
    coll = collection.PhxMechanicalSystemCollection()
    coll.add_new_mech_device(h1.identifier, h1)
    result = generate_WUFI_XML_from_object(coll, _header="")
    assert xml_string_to_list(result) == [
        "<Name>Ideal Air System</Name>",
        '<Type choice="User defined (ideal system)">1</Type>',
        "<IdentNr>1</IdentNr>",
        '<ZonesCoverage count="1">',
        '<ZoneCoverage index="0">',
        "<IdentNrZone>1</IdentNrZone>",
        "<CoverageHeating>1.0</CoverageHeating>",
        "<CoverageCooling>1.0</CoverageCooling>",
        "<CoverageVentilation>1.0</CoverageVentilation>",
        "<CoverageHumidification>1.0</CoverageHumidification>",
        "<CoverageDehumidification>1.0</CoverageDehumidification>",
        "</ZoneCoverage>",
        "</ZonesCoverage>",
        '<Devices count="1">',
        '<Device index="0">',
        "<Name>_unnamed_equipment_</Name>",
        "<IdentNr>1</IdentNr>",
        "<SystemType>3</SystemType>",
        "<TypeDevice>3</TypeDevice>",
        "<UsedFor_Heating>true</UsedFor_Heating>",
        "<UsedFor_DHW>false</UsedFor_DHW>",
        "<UsedFor_Cooling>false</UsedFor_Cooling>",
        "<UsedFor_Ventilation>false</UsedFor_Ventilation>",
        "<UsedFor_Humidification>false</UsedFor_Humidification>",
        "<UsedFor_Dehumidification>false</UsedFor_Dehumidification>",
        "<PH_Parameters>",
        "<EnergySourceBoilerType>3</EnergySourceBoilerType>",
        "<MaximalBoilerPower>15.0</MaximalBoilerPower>",
        "<SolarFractionBoilerSpaceHeating/>",
        "<EfficiencyHeatGeneratorBasicCycle>0.6</EfficiencyHeatGeneratorBasicCycle>",
        "<EfficiencyHeatGeneratorConstantOperation>0.7</EfficiencyHeatGeneratorConstantOperation>",
        "<AverageFractionHeatOutputReleasedHeatingCircuit>0.4</AverageFractionHeatOutputReleasedHeatingCircuit>",
        "<TemperatureDifferencePowerOnPowerOff>30.0</TemperatureDifferencePowerOnPowerOff>",
        "<UsefulHeatOutputBasicCycle>13.5</UsefulHeatOutputBasicCycle>",
        "<AveragePowerOutputHeatGenerator>7.5</AveragePowerOutputHeatGenerator>",
        "<DemandBasicCycle>1.0</DemandBasicCycle>",
        "<PowerConsumptionStationarRun>1.0</PowerConsumptionStationarRun>",
        "<NoTransportPellets/>",
        "<OnlyControl/>",
        "<AreaMechanicalRoom/>",
        "<AuxiliaryEnergy/>",
        "<AuxiliaryEnergyDHW/>",
        "<InConditionedSpace>true</InConditionedSpace>",
        "</PH_Parameters>",
        "<DHW_Parameters>",
        "<CoverageWithinSystem>0.0</CoverageWithinSystem>",
        "<Unit>0.0</Unit>",
        "<Selection>1</Selection>",
        "</DHW_Parameters>",
        "<Heating_Parameters>",
        "<CoverageWithinSystem>1.0</CoverageWithinSystem>",
        "<Unit>0.0</Unit>",
        "<Selection>1</Selection>",
        "</Heating_Parameters>",
        "</Device>",
        "</Devices>",
        "<PHDistribution>",
        "<DistributionDHW>",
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
        '<Truncs count="0"/>',
        "</DistributionDHW>",
        "<DistributionCooling/>",
        '<DistributionVentilation count="0"/>',
        "<UseDefaultValues>false</UseDefaultValues>",
        "<DeviceInConditionedSpace>true</DeviceInConditionedSpace>",
        '<SupportiveDevices count="0"/>',
        "</PHDistribution>",
    ]


def test_each_power_and_heat_output_reaches_its_own_element():
    boiler = heating.PhxHeaterBoilerWood()
    boiler.params.rated_capacity = 20.0
    boiler.params.useful_heat_output = 17.0
    boiler.params.avg_power_output = 9.0
    boiler.params.power_stationary_run = 11.0
    boiler.params.power_standard_run = 22.0  # -- WUFI has no element for it
    xml_text = generate_WUFI_XML_from_object(boiler, _header="Device", _schema_name="_PhxDeviceHeaterBoiler")
    parameters = ET.fromstring(xml_text).find("PH_Parameters")
    assert parameters is not None
    assert parameters.findtext("MaximalBoilerPower") == "20.0"
    assert parameters.findtext("UsefulHeatOutputBasicCycle") == "17.0"
    assert parameters.findtext("AveragePowerOutputHeatGenerator") == "9.0"
    assert parameters.findtext("PowerConsumptionStationarRun") == "11.0"
    assert "22.0" not in xml_text
