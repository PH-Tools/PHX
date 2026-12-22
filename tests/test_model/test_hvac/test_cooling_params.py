import pytest

from PHX.model.hvac import cooling_params

# -- Ventilation Cooling ------------------------------------------------------


def test_default_PhxCoolingVentilationParams(reset_class_counters):
    p1 = cooling_params.PhxCoolingVentilationParams()
    p2 = cooling_params.PhxCoolingVentilationParams()

    p3 = p1 + p2
    assert p3 == p2 == p1

    # -- Base attrs
    assert p3.aux_energy == p1.aux_energy
    assert p3.aux_energy_dhw == p1.aux_energy_dhw
    assert p3.solar_fraction == p1.solar_fraction
    assert p3.in_conditioned_space == p1.in_conditioned_space

    # -- Class-specific attrs
    assert p3.single_speed == p1.single_speed
    assert p3.min_coil_temp == p1.min_coil_temp
    assert p3.capacity == p1.capacity
    assert p3.annual_COP == p1.annual_COP
    assert p3.total_system_perf_ratio == p1.total_system_perf_ratio


def test_add_PhxCoolingVentilationParams(reset_class_counters):
    p1 = cooling_params.PhxCoolingVentilationParams(
        used=True,
        single_speed=True,
        min_coil_temp=20,
        capacity=20,
        annual_COP=6,
    )
    p2 = cooling_params.PhxCoolingVentilationParams(
        used=True,
        single_speed=False,
        min_coil_temp=10,
        capacity=10,
        annual_COP=4,
    )

    p3 = p1 + p2
    assert p3 != p2 != p1

    # -- Base attrs
    assert p3.aux_energy == p1.aux_energy
    assert p3.aux_energy_dhw == p1.aux_energy_dhw
    assert p3.solar_fraction == p1.solar_fraction
    assert p3.in_conditioned_space == p1.in_conditioned_space

    # -- Class-specific attrs
    assert p3.single_speed
    assert p3.min_coil_temp == 10
    assert p3.capacity == 30
    assert p3.annual_COP == pytest.approx(4.8)  # -- 2 / (1/6 + 1/4)
    assert p3.total_system_perf_ratio == pytest.approx(1 / 4.8)


# -- Recirculation Cooling ------------------------------------------------------


def test_default_PhxCoolingRecirculationParams(reset_class_counters):
    p1 = cooling_params.PhxCoolingRecirculationParams()
    p2 = cooling_params.PhxCoolingRecirculationParams()

    p3 = p1 + p2
    assert p3 == p2 == p1

    # -- Base attrs
    assert p3.aux_energy == p1.aux_energy
    assert p3.aux_energy_dhw == p1.aux_energy_dhw
    assert p3.solar_fraction == p1.solar_fraction
    assert p3.in_conditioned_space == p1.in_conditioned_space

    # -- Class-specific attrs
    assert p3.single_speed == p1.single_speed
    assert p3.min_coil_temp == p1.min_coil_temp
    assert p3.capacity == p1.capacity
    assert p3.annual_COP == p1.annual_COP
    assert p3.total_system_perf_ratio == p1.total_system_perf_ratio
    assert p3.flow_rate_m3_hr == p1.flow_rate_m3_hr
    assert p3.flow_rate_variable == p1.flow_rate_variable


def test_add_PhxCoolingRecirculationParams(reset_class_counters):
    p1 = cooling_params.PhxCoolingRecirculationParams(
        used=True,
        single_speed=True,
        min_coil_temp=20,
        capacity=20,
        annual_COP=6,
        flow_rate_m3_hr=100,
        flow_rate_variable=True,
    )
    p2 = cooling_params.PhxCoolingRecirculationParams(
        used=True,
        single_speed=False,
        min_coil_temp=10,
        capacity=10,
        annual_COP=4,
        flow_rate_m3_hr=50,
        flow_rate_variable=False,
    )

    p3 = p1 + p2
    assert p3 != p2 != p1

    # -- Base attrs
    assert p3.aux_energy == p1.aux_energy
    assert p3.aux_energy_dhw == p1.aux_energy_dhw
    assert p3.solar_fraction == p1.solar_fraction
    assert p3.in_conditioned_space == p1.in_conditioned_space

    # -- Class-specific attrs
    assert p3.single_speed
    assert p3.min_coil_temp == 10
    assert p3.capacity == 30
    assert p3.annual_COP == pytest.approx(4.8)  # -- 2 / (1/6 + 1/4)
    assert p3.total_system_perf_ratio == pytest.approx(1 / 4.8)
    assert p3.flow_rate_m3_hr == 150
    assert p3.flow_rate_variable


# -- Dehumidification ---------------------------------------------------------


def test_default_PhxCoolingDehumidificationParams(reset_class_counters):
    p1 = cooling_params.PhxCoolingDehumidificationParams()
    p2 = cooling_params.PhxCoolingDehumidificationParams()

    p3 = p1 + p2
    assert p3 == p2 == p1

    # -- Base attrs
    assert p3.aux_energy == p1.aux_energy
    assert p3.aux_energy_dhw == p1.aux_energy_dhw
    assert p3.solar_fraction == p1.solar_fraction
    assert p3.in_conditioned_space == p1.in_conditioned_space

    # -- Class-specific attrs
    assert p3.annual_COP == p1.annual_COP
    assert p3.total_system_perf_ratio == p1.total_system_perf_ratio
    assert p3.useful_heat_loss == p1.useful_heat_loss


def test_add_PhxCoolingDehumidificationParams(reset_class_counters):
    p1 = cooling_params.PhxCoolingDehumidificationParams(used=True, annual_COP=6, useful_heat_loss=False)
    p2 = cooling_params.PhxCoolingDehumidificationParams(used=True, annual_COP=4, useful_heat_loss=True)

    p3 = p1 + p2
    assert p3 != p2 != p1

    # -- Base attrs
    assert p3.aux_energy == p1.aux_energy
    assert p3.aux_energy_dhw == p1.aux_energy_dhw
    assert p3.solar_fraction == p1.solar_fraction
    assert p3.in_conditioned_space == p1.in_conditioned_space

    # -- Class-specific attrs
    assert p3.annual_COP == pytest.approx(4.8)  # -- 2 / (1/6 + 1/4)
    assert p3.total_system_perf_ratio == pytest.approx(1 / 4.8)
    assert p3.useful_heat_loss


# -- Panel Cooling ------------------------------------------------------------


def test_default_PhxCoolingPanelParams(reset_class_counters):
    p1 = cooling_params.PhxCoolingPanelParams()
    p2 = cooling_params.PhxCoolingPanelParams()

    p3 = p1 + p2
    assert p3 == p2 == p1

    # -- Base attrs
    assert p3.aux_energy == p1.aux_energy
    assert p3.aux_energy_dhw == p1.aux_energy_dhw
    assert p3.solar_fraction == p1.solar_fraction
    assert p3.in_conditioned_space == p1.in_conditioned_space

    # -- Class-specific attrs
    assert p3.annual_COP == p1.annual_COP
    assert p3.total_system_perf_ratio == p1.total_system_perf_ratio


def test_add_PhxCoolingPanelParams(reset_class_counters):
    p1 = cooling_params.PhxCoolingPanelParams(used=True, annual_COP=6)
    p2 = cooling_params.PhxCoolingPanelParams(used=True, annual_COP=4)

    p3 = p1 + p2
    assert p3 != p2 != p1

    # -- Base attrs
    assert p3.aux_energy == p1.aux_energy
    assert p3.aux_energy_dhw == p1.aux_energy_dhw
    assert p3.solar_fraction == p1.solar_fraction
    assert p3.in_conditioned_space == p1.in_conditioned_space

    # -- Class-specific attrs
    assert p3.annual_COP == pytest.approx(4.8)  # -- 2 / (1/6 + 1/4)
    assert p3.total_system_perf_ratio == pytest.approx(1 / 4.8)


# -- Several devices together -------------------------------------------------


def test_combined_params_use_the_electricity_of_the_separate_devices():
    """The combined COP gives the electricity of each device serving its own share of the cooling."""
    devices = []
    for coverage, capacity, cop in ((0.2, 3.0, 2.0), (0.3, 5.0, 3.0), (0.5, 9.0, 5.0)):
        params = cooling_params.PhxCoolingParams()
        params.recirculation = cooling_params.PhxCoolingRecirculationParams(
            used=True, capacity=capacity, annual_COP=cop, flow_rate_m3_hr=capacity * 100
        )
        params.panel = cooling_params.PhxCoolingPanelParams(used=True, annual_COP=cop)
        devices.append((params, coverage))

    for order in (devices, devices[::-1]):
        combined = cooling_params.PhxCoolingParams.combined(order)
        assert (combined.recirculation.capacity, combined.recirculation.flow_rate_m3_hr) == (17.0, 1700.0)
        for mode in (combined.recirculation, combined.panel):
            assert 1 / mode.annual_COP == pytest.approx(0.2 / 2.0 + 0.3 / 3.0 + 0.5 / 5.0)
        assert not combined.ventilation.used and not combined.dehumidification.used
    assert [p.recirculation.capacity for p, _ in devices] == [3.0, 5.0, 9.0]  # -- The devices are not changed


def test_combined_params_of_no_devices_use_no_mode():
    assert cooling_params.PhxCoolingParams.combined([]) == cooling_params.PhxCoolingParams()


def test_a_COP_of_zero_combines_without_dividing_by_zero():
    zero, four = (cooling_params.PhxCoolingPanelParams(used=True, annual_COP=cop) for cop in (0.0, 4.0))
    assert (zero + four).annual_COP == 0.0


def test_a_device_which_covers_no_cooling_is_left_out():
    def params(cop):
        recirculation = cooling_params.PhxCoolingRecirculationParams(used=True, capacity=5.0, annual_COP=cop)
        return cooling_params.PhxCoolingParams(recirculation=recirculation)

    combined = cooling_params.PhxCoolingParams.combined([(params(3.0), 0.0), (params(4.0), 0.5)])
    assert (combined.recirculation.capacity, combined.recirculation.annual_COP) == (5.0, 4.0)
    none = cooling_params.PhxCoolingParams.combined([(params(3.0), 0.0), (params(4.0), 0.0)])
    assert not none.recirculation.used


def test_adding_cooling_params_combines_the_inherited_values_in_either_order():
    a = cooling_params.PhxCoolingPanelParams(used=True, aux_energy=1.0, in_conditioned_space=False)
    b = cooling_params.PhxCoolingPanelParams(used=True, aux_energy=2.0, in_conditioned_space=True)
    for total in (a + b, b + a):
        assert (total.aux_energy, total.in_conditioned_space) == (3.0, True)
