import pytest

from PHX.model.enums import hvac
from PHX.model.hvac import heating


def test_PhxHeatingDevice(reset_class_counters):
    d1 = heating.PhxHeatingDevice()
    d2 = heating.PhxHeatingDevice()

    assert d1.id_num == 1
    assert d2.id_num == 2


# -----------------------------------------------------------------------------
# Electric


def test_default_PhxHeaterElectric(reset_class_counters):
    d1 = heating.PhxHeaterElectric()
    d2 = heating.PhxHeaterElectric()

    assert d1.id_num == 1
    assert d2.id_num == 2


# -----------------------------------------------------------------------------
# Boilers


def test_default_PhxHeaterBoilerFossil(reset_class_counters):
    d1 = heating.PhxHeaterBoilerFossil()
    d2 = heating.PhxHeaterBoilerFossil()

    assert d1.id_num == 1
    assert d2.id_num == 2


def test_PhxHeaterBoilerFossil_set_fuel(reset_class_counters):
    d1 = heating.PhxHeaterBoilerFossil()
    d1.params.fuel = 1
    d2 = heating.PhxHeaterBoilerFossil()
    d2.params.fuel = 2

    assert d1.params.fuel == hvac.PhxFuelType.NATURAL_GAS
    assert d2.params.fuel == hvac.PhxFuelType.OIL


def test_default_PhxHeaterBoilerWood(reset_class_counters):
    d1 = heating.PhxHeaterBoilerWood()
    d2 = heating.PhxHeaterBoilerWood()

    assert d1.id_num == 1
    assert d2.id_num == 2


def test_PhxHeaterBoilerWood_set_fuel(reset_class_counters):
    d1 = heating.PhxHeaterBoilerWood()
    d1.params.fuel = 3
    d2 = heating.PhxHeaterBoilerWood()
    d2.params.fuel = 4

    assert d1.params.fuel == hvac.PhxFuelType.WOOD_LOG
    assert d2.params.fuel == hvac.PhxFuelType.WOOD_PELLET


# -----------------------------------------------------------------------------
# District Heat


def test_default_PhxHeaterDistrictHeat(reset_class_counters):
    d1 = heating.PhxHeaterDistrictHeat()
    d2 = heating.PhxHeaterDistrictHeat()

    assert d1.id_num == 1
    assert d2.id_num == 2


@pytest.mark.parametrize("params_class", [heating.PhxHeaterBoilerFossilParams, heating.PhxHeaterBoilerWoodParams])
@pytest.mark.parametrize(
    "fuel_input, fuel",
    [
        (hvac.PhxFuelType.OIL, hvac.PhxFuelType.OIL),
        ("1-Natural-Gas", hvac.PhxFuelType.NATURAL_GAS),
        ("1-Natural Gas", hvac.PhxFuelType.NATURAL_GAS),
        ("1-Gas", hvac.PhxFuelType.NATURAL_GAS),
        ("NATURAL_GAS", hvac.PhxFuelType.NATURAL_GAS),
        (" natural gas ", hvac.PhxFuelType.NATURAL_GAS),
        (1, hvac.PhxFuelType.NATURAL_GAS),
        ("1", hvac.PhxFuelType.NATURAL_GAS),
        (1.0, hvac.PhxFuelType.NATURAL_GAS),
        ("2-Oil", hvac.PhxFuelType.OIL),
        ("3-Logs", hvac.PhxFuelType.WOOD_LOG),
        ("4-Pellets", hvac.PhxFuelType.WOOD_PELLET),
    ],
)
def test_boiler_fuel_accepts_the_documented_inputs(params_class, fuel_input, fuel):
    params = params_class()
    params.fuel = fuel_input
    assert params.fuel is fuel


@pytest.mark.parametrize("params_class", [heating.PhxHeaterBoilerFossilParams, heating.PhxHeaterBoilerWoodParams])
@pytest.mark.parametrize("fuel_input", ["5", 0, "coal", "1-Coal", "1-Pellets", "", None, 1.5, "9" * 5000])
def test_boiler_fuel_error_names_the_input_and_the_options(params_class, fuel_input):
    with pytest.raises(ValueError) as error:
        params_class().fuel = fuel_input
    assert str(error.value).startswith(f"'{fuel_input}' is not a boiler fuel")
    for fuel in hvac.PhxFuelType:
        assert f"'{fuel.value}-{fuel.name}'" in str(error.value)
