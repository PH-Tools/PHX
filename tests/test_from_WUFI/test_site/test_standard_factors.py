import pytest

from PHX.from_WUFI_XML.wufi_file_schema import WufiPH_ClimateLocation
from PHX.model.enums.phius_certification import PhiusCertificationProgram


@pytest.mark.parametrize("program", list(PhiusCertificationProgram))
def test_every_certification_program_has_standard_factors(program: PhiusCertificationProgram) -> None:
    climate = WufiPH_ClimateLocation.model_construct()
    climate.set_standard_pe_factors(program.value)
    climate.set_standard_co2_factors(program.value)

    assert climate.PEFactorsUserDef is not None
    assert climate.CO2FactorsUserDef is not None
    assert len(climate.PEFactorsUserDef) == 16
    assert len(climate.CO2FactorsUserDef) == 16


@pytest.mark.parametrize(
    "program, electricity_mix",
    [
        (PhiusCertificationProgram.PHIUS_2018_CORE, 2.8),
        (PhiusCertificationProgram.PHIUS_2021_CORE, 1.8),
        (PhiusCertificationProgram.PHIUS_2024_CORE, 2.0),
        (PhiusCertificationProgram.PHIUS_2024_ZERO, 2.0),
    ],
)
def test_grid_electricity_factor_follows_the_program_year(
    program: PhiusCertificationProgram, electricity_mix: float
) -> None:
    climate = WufiPH_ClimateLocation.model_construct()
    climate.set_standard_pe_factors(program.value)

    assert climate.PEFactorsUserDef is not None
    assert climate.PEFactorsUserDef[5].root == electricity_mix
