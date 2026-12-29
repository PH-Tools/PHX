import operator
from functools import reduce

import pytest

from PHX.model.components import PhxComponentThermalBridge
from PHX.model.enums.building import ThermalBridgeType


def test_PhxComponentThermalBridge_are_equal() -> None:
    thermal_bridge_a = PhxComponentThermalBridge()
    thermal_bridge_b = PhxComponentThermalBridge()

    assert thermal_bridge_a is not thermal_bridge_b
    assert thermal_bridge_a == thermal_bridge_b
    assert thermal_bridge_a.unique_key == thermal_bridge_b.unique_key


def test_PhxComponentThermalBridge_not_equal_different_length() -> None:
    thermal_bridge_a = PhxComponentThermalBridge()
    thermal_bridge_b = PhxComponentThermalBridge()

    thermal_bridge_b.length = 1

    assert thermal_bridge_a is not thermal_bridge_b
    assert thermal_bridge_a != thermal_bridge_b
    assert thermal_bridge_a.unique_key == thermal_bridge_b.unique_key


def test_PhxComponentThermalBridge_not_equal_different_type() -> None:
    thermal_bridge_a = PhxComponentThermalBridge()
    thermal_bridge_b = PhxComponentThermalBridge()

    thermal_bridge_a.group_type = ThermalBridgeType.PERIMETER
    thermal_bridge_b.group_type = ThermalBridgeType.AMBIENT

    assert thermal_bridge_a is not thermal_bridge_b
    assert thermal_bridge_a != thermal_bridge_b
    assert thermal_bridge_a.unique_key != thermal_bridge_b.unique_key


def test_PhxComponentThermalBridge_not_equal_different_psi_value() -> None:
    thermal_bridge_a = PhxComponentThermalBridge()
    thermal_bridge_b = PhxComponentThermalBridge()

    thermal_bridge_a.psi_value = 0.01
    thermal_bridge_b.psi_value = 0.02

    assert thermal_bridge_a is not thermal_bridge_b
    assert thermal_bridge_a != thermal_bridge_b
    assert thermal_bridge_a.unique_key != thermal_bridge_b.unique_key


def test_PhxComponentThermalBridge_not_equal_different_f_rsi() -> None:
    thermal_bridge_a = PhxComponentThermalBridge()
    thermal_bridge_b = PhxComponentThermalBridge()

    thermal_bridge_a.fRsi_value = 0.01
    thermal_bridge_b.fRsi_value = 0.02

    assert thermal_bridge_a is not thermal_bridge_b
    assert thermal_bridge_a != thermal_bridge_b
    # -- Different temperature factors must not merge into one reporting row (phase 01)
    assert thermal_bridge_a.unique_key != thermal_bridge_b.unique_key


def _thermal_bridge(quantity: float, psi_value: float, length: float) -> PhxComponentThermalBridge:
    thermal_bridge = PhxComponentThermalBridge()
    thermal_bridge.quantity = quantity
    thermal_bridge.psi_value = psi_value
    thermal_bridge.length = length
    return thermal_bridge


def test_adding_thermal_bridges_weights_the_psi_value_by_total_length() -> None:
    thermal_bridge_a = _thermal_bridge(quantity=2, psi_value=0.01, length=3)
    thermal_bridge_b = _thermal_bridge(quantity=1, psi_value=0.04, length=2)
    thermal_bridge_c = _thermal_bridge(quantity=1, psi_value=0.02, length=4)

    total = reduce(operator.add, [thermal_bridge_a, thermal_bridge_b, thermal_bridge_c])

    assert total.total_length == 12
    assert total.psi_value == pytest.approx((6 * 0.01 + 2 * 0.04 + 4 * 0.02) / 12)


def test_PhxComponentThermalBridge_default_is_interior_pipe() -> None:
    thermal_bridge = PhxComponentThermalBridge()
    assert thermal_bridge.is_interior_pipe is False


def test_PhxComponentThermalBridge_not_equal_different_is_interior_pipe() -> None:
    thermal_bridge_a = PhxComponentThermalBridge()
    thermal_bridge_b = PhxComponentThermalBridge()

    thermal_bridge_b.is_interior_pipe = True

    assert thermal_bridge_a != thermal_bridge_b
    assert thermal_bridge_a.unique_key != thermal_bridge_b.unique_key


def test_add_two_PhxComponentThermalBridge_carries_is_interior_pipe() -> None:
    thermal_bridge_a = PhxComponentThermalBridge()
    thermal_bridge_b = PhxComponentThermalBridge()

    thermal_bridge_a.is_interior_pipe = True
    thermal_bridge_a.quantity = 1
    thermal_bridge_a.length = 1
    thermal_bridge_b.is_interior_pipe = True
    thermal_bridge_b.quantity = 1
    thermal_bridge_b.length = 1

    thermal_bridge_c = thermal_bridge_a + thermal_bridge_b
    assert thermal_bridge_c.is_interior_pipe is True


def test_total_length_counts_every_identical_bridge() -> None:
    bridge = PhxComponentThermalBridge()
    bridge.length = 3.0
    assert bridge.total_length == 3.0

    bridge.quantity = 2.5
    assert bridge.total_length == 7.5
    assert (bridge + bridge).total_length == 15.0
