import pytest
from honeybee_phhvac.ventilation import PhVentilationSystem, Ventilator

from PHX.from_HBJSON.create_hvac import build_phx_ventilator
from PHX.model.hvac import PhxDeviceVentilator


def test_build_phx_ventilator_maps_subsoil_heat_exchange_fields(reset_class_counters):
    hb_ventilator = Ventilator()
    hb_ventilator.subsoil_heat_exchange_efficiency = 0.3
    hb_ventilator.preheated_intake_temperature_c = 8.0

    hb_vent_system = PhVentilationSystem()
    hb_vent_system.ventilation_unit = hb_ventilator

    phx_ventilator = build_phx_ventilator(hb_vent_system)

    assert phx_ventilator.params.subsoil_heat_exchange_efficiency == 0.3
    assert phx_ventilator.params.preheated_intake_temperature_c == 8.0


def test_build_phx_ventilator_defaults_sys_type_to_balanced(reset_class_counters):
    hb_vent_system = PhVentilationSystem()
    hb_vent_system.ventilation_unit = Ventilator()

    phx_ventilator = build_phx_ventilator(hb_vent_system)

    assert phx_ventilator.params.sys_type == 1


def test_build_phx_ventilator_maps_sys_type(reset_class_counters):
    hb_vent_system = PhVentilationSystem()
    hb_vent_system.ventilation_unit = Ventilator()
    hb_vent_system.sys_type = 2  # Extract-air

    phx_ventilator = build_phx_ventilator(hb_vent_system)

    assert phx_ventilator.params.sys_type == 2


def test_build_phx_ventilator_rejects_missing_source_unit_before_placeholder_creation(
    reset_class_counters,
):
    hb_vent_system = PhVentilationSystem()
    initial_count = PhxDeviceVentilator._count

    with pytest.raises(ValueError, match="ventilation_unit"):
        build_phx_ventilator(hb_vent_system)

    assert PhxDeviceVentilator._count == initial_count


@pytest.mark.parametrize("has_summer_bypass", [True, False])
def test_build_phx_ventilator_maps_has_summer_bypass(reset_class_counters, has_summer_bypass):
    hb_vent_system = PhVentilationSystem()
    hb_vent_system.ventilation_unit = Ventilator()
    hb_vent_system.ventilation_unit.has_summer_bypass = has_summer_bypass

    phx_ventilator = build_phx_ventilator(hb_vent_system)

    assert phx_ventilator.params.has_summer_bypass is has_summer_bypass


def test_build_phx_ventilator_from_honeybee_ph_without_has_summer_bypass(reset_class_counters):
    """honeybee-ph releases before the field have no such attribute on the Ventilator."""
    hb_vent_system = PhVentilationSystem()
    hb_vent_system.ventilation_unit = Ventilator()
    vars(hb_vent_system.ventilation_unit).pop("has_summer_bypass", None)

    phx_ventilator = build_phx_ventilator(hb_vent_system)

    assert phx_ventilator.params.has_summer_bypass is True
