import pytest

from PHX.from_WUFI_XML.wufi_file_schema import (
    WufiClimateLocation,
    WufiCO2FactorsUserDef,
    WufiPassivehouseData,
    WufiPEFactorsUserDef,
    WufiPH_ClimateLocation,
    WufiVariant,
)
from PHX.model.enums.phius_certification import PhiusCertificationProgram
from PHX.model.phx_site import PhxSiteEnergyFactors


@pytest.mark.parametrize("program", list(PhiusCertificationProgram))
def test_every_certification_program_has_standard_factors(program: PhiusCertificationProgram) -> None:
    climate = WufiPH_ClimateLocation.model_construct()
    climate.set_standard_pe_factors(program.value)
    climate.set_standard_co2_factors(program.value)

    assert climate.PEFactorsUserDef is not None
    assert climate.CO2FactorsUserDef is not None
    assert len(climate.PEFactorsUserDef) == 16
    assert len(climate.CO2FactorsUserDef) == 16
    assert climate.PEFactorsUserDef[6].root == 0.7
    assert climate.CO2FactorsUserDef[4].root == 50.0


@pytest.mark.parametrize(
    "program, electricity_mix",
    [
        (PhiusCertificationProgram.PHIUS_2018_CORE, 2.8),
        (PhiusCertificationProgram.PHIUS_2021_CORE, 1.832),
        (PhiusCertificationProgram.PHIUS_2024_CORE, 2.014),
        (PhiusCertificationProgram.PHIUS_2024_ZERO, 2.014),
    ],
)
def test_grid_electricity_factor_follows_the_program_year(
    program: PhiusCertificationProgram, electricity_mix: float
) -> None:
    climate = WufiPH_ClimateLocation.model_construct()
    climate.set_standard_pe_factors(program.value)

    assert climate.PEFactorsUserDef is not None
    assert climate.PEFactorsUserDef[5].root == electricity_mix


def test_phx_site_energy_factors_defaults_match_published_phius_2021() -> None:
    factors = PhxSiteEnergyFactors()
    assert factors.pe_factors["ELECTRICITY_MIX"].value == 1.832
    assert factors.pe_factors["ELECTRICITY_PV"].value == 0.7
    assert factors.co2_factors["WOOD"].value == 50.0


@pytest.mark.parametrize("empty_value", [None, []])
def test_check_source_energy_factors_populates_only_missing_pe_list(empty_value) -> None:
    custom_co2 = [WufiCO2FactorsUserDef.model_construct(root=999.0)]
    ph_climate = WufiPH_ClimateLocation.model_construct(
        PEFactorsUserDef=empty_value,
        CO2FactorsUserDef=custom_co2,
    )
    variant = WufiVariant.model_construct(
        PassivehouseData=WufiPassivehouseData.model_construct(
            PH_CertificateCriteria=PhiusCertificationProgram.PHIUS_2024_CORE.value
        ),
        ClimateLocation=WufiClimateLocation.model_construct(PH_ClimateLocation=ph_climate),
    )

    variant.check_source_energy_factors()

    assert ph_climate.PEFactorsUserDef is not None
    assert len(ph_climate.PEFactorsUserDef) == 16
    assert ph_climate.PEFactorsUserDef[5].root == 2.014
    assert ph_climate.CO2FactorsUserDef is custom_co2
    assert ph_climate.CO2FactorsUserDef[0].root == 999.0


@pytest.mark.parametrize("empty_value", [None, []])
def test_check_source_energy_factors_populates_only_missing_co2_list(empty_value) -> None:
    custom_pe = [WufiPEFactorsUserDef.model_construct(root=4.2)]
    ph_climate = WufiPH_ClimateLocation.model_construct(
        PEFactorsUserDef=custom_pe,
        CO2FactorsUserDef=empty_value,
    )
    variant = WufiVariant.model_construct(
        PassivehouseData=WufiPassivehouseData.model_construct(
            PH_CertificateCriteria=PhiusCertificationProgram.PHIUS_2021_CORE.value
        ),
        ClimateLocation=WufiClimateLocation.model_construct(PH_ClimateLocation=ph_climate),
    )

    variant.check_source_energy_factors()

    assert ph_climate.PEFactorsUserDef is custom_pe
    assert ph_climate.PEFactorsUserDef[0].root == 4.2
    assert ph_climate.CO2FactorsUserDef is not None
    assert len(ph_climate.CO2FactorsUserDef) == 16
    assert ph_climate.CO2FactorsUserDef[4].root == 50.0
