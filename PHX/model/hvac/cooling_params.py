# -*- Python Version: 3.10 -*-

"""PHX cooling parameter classes for heat pump cooling modes.

Defines parameter sets for each cooling distribution strategy: supply-air
ventilation, recirculation, dehumidification, and radiant panel.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import reduce
from typing import Any, TypeVar, Union

from PHX.model.hvac import _base

# -- Combining several devices ------------------------------------------------

T = TypeVar("T", bound="AnyPhxCoolingParamsType")


def _combine_COPs(_COPs: Sequence[float], _coverages: Sequence[float]) -> float:
    """Return the COP at which one device uses the electricity of several, each serving its share of the cooling.

    ie: 50% of the cooling at COP 3 + 50% at COP 4 -> 1 / (0.5 / 3 + 0.5 / 4) = 3.43
    """
    if len(set(_COPs)) == 1:
        return _COPs[0]
    if not all(_COPs):
        return 0.0  # -- A COP of 0 is unlimited electricity, whatever the others are
    return sum(_coverages) / sum(coverage / cop for coverage, cop in zip(_coverages, _COPs))


def _combine_cooling_mode(_params: Sequence[T], _coverages: Sequence[float]) -> T:
    """Return one set of parameters for a single cooling mode, from the devices which use that mode to cool.

    Capacity and airflow add up. The COP is weighted by cooling coverage (see `_combine_COPs`). The coil
    temperature is the lowest, and an on/off setting is on if any device has it on.
    """
    in_use = [(params, coverage) for params, coverage in zip(_params, _coverages) if params.used and coverage]
    if not in_use:
        return type(_params[0])()
    if len(in_use) == 1:
        return in_use[0][0]

    params, coverages = zip(*in_use)
    combine_by_field = {
        "capacity": sum,
        "flow_rate_m3_hr": sum,
        "min_coil_temp": min,
        "single_speed": any,
        "flow_rate_variable": any,
        "useful_heat_loss": any,
    }
    values: dict[str, Any] = {
        name: combine([getattr(p, name) for p in params])
        for name, combine in combine_by_field.items()
        if hasattr(params[0], name)
    }
    base = reduce(_base.PhxMechanicalDeviceParams.__add__, params)
    return replace(base, used=True, annual_COP=_combine_COPs([p.annual_COP for p in params], coverages), **values)


def _add_cooling_params(self: T, other: T) -> T:
    """Combine two devices' parameters, each covering the same share of the cooling.

    Use `PhxCoolingParams.combined` for more than two devices, or for different coverages.
    """
    return _combine_cooling_mode([self, other], [1.0, 1.0]) if other else self


# -- Cooling Parameter Types --------------------------------------------------


@dataclass
class PhxCoolingVentilationParams(_base.PhxMechanicalDeviceParams):
    """Parameters for cooling via the ventilation supply air (cooling coil in AHU).

    Attributes:
        used (bool): True if this cooling mode is active. Default: False.
        single_speed (bool): True if the unit is single-speed. Default: False.
        min_coil_temp (float): Minimum cooling coil surface temperature (C). Default: 12.
        capacity (float): Cooling capacity (kW). Default: 10.
        annual_COP (float): Annual coefficient of performance (W/W). Default: 4.
    """

    used: bool = False
    single_speed: bool = False
    min_coil_temp: float = 12  # C
    capacity: float = 10  # kW
    annual_COP: float = 4  # W/W

    @property
    def total_system_perf_ratio(self):
        """Reciprocal of annual COP (kW-input / kW-cooling)."""
        return 1 / self.annual_COP

    __add__ = _add_cooling_params


@dataclass
class PhxCoolingRecirculationParams(_base.PhxMechanicalDeviceParams):
    """Parameters for cooling via recirculated air (fan coil, mini-split, etc.).

    Attributes:
        used (bool): True if this cooling mode is active. Default: False.
        single_speed (bool): True if the unit is single-speed. Default: False.
        min_coil_temp (float): Minimum cooling coil surface temperature (C). Default: 12.
        capacity (float): Cooling capacity (kW). Default: 10.
        annual_COP (float): Annual coefficient of performance (W/W). Default: 4.
        flow_rate_m3_hr (float): Recirculation air flow rate (m3/h). Default: 100.
        flow_rate_variable (bool): True if the flow rate is variable-speed. Default: True.
    """

    used: bool = False
    single_speed: bool = False
    min_coil_temp: float = 12  # C
    capacity: float = 10  # kW
    annual_COP: float = 4  # W/W
    flow_rate_m3_hr: float = 100
    flow_rate_variable: bool = True

    @property
    def total_system_perf_ratio(self):
        """Reciprocal of annual COP (kW-input / kW-cooling)."""
        return 1 / self.annual_COP

    __add__ = _add_cooling_params


@dataclass
class PhxCoolingDehumidificationParams(_base.PhxMechanicalDeviceParams):
    """Parameters for active dehumidification cooling.

    Attributes:
        used (bool): True if this cooling mode is active. Default: False.
        annual_COP (float): Annual coefficient of performance (W/W). Default: 4.
        useful_heat_loss (bool): True if rejected heat is recovered. Default: False.
    """

    used: bool = False
    annual_COP: float = 4  # W/W
    useful_heat_loss: bool = False

    @property
    def total_system_perf_ratio(self):
        """Reciprocal of annual COP (kW-input / kW-cooling)."""
        return 1 / self.annual_COP

    __add__ = _add_cooling_params


@dataclass
class PhxCoolingPanelParams(_base.PhxMechanicalDeviceParams):
    """Parameters for radiant cooling panel distribution.

    Attributes:
        used (bool): True if this cooling mode is active. Default: False.
        annual_COP (float): Annual coefficient of performance (W/W). Default: 4.
    """

    used: bool = False
    annual_COP: float = 4  # W/W

    @property
    def total_system_perf_ratio(self):
        """Reciprocal of annual COP (kW-input / kW-cooling)."""
        return 1 / self.annual_COP

    __add__ = _add_cooling_params


AnyPhxCoolingParamsType = Union[
    PhxCoolingVentilationParams,
    PhxCoolingRecirculationParams,
    PhxCoolingDehumidificationParams,
    PhxCoolingPanelParams,
]

# -- Param Collection ---------------------------------------------------------


@dataclass
class PhxCoolingParams:
    """Collection of cooling parameters across all four distribution strategies.

    A heat pump device holds one PhxCoolingParams instance. Each sub-param
    has a `used` flag; if none are active, the collection is falsy.

    Attributes:
        ventilation (PhxCoolingVentilationParams): Supply-air cooling parameters.
        recirculation (PhxCoolingRecirculationParams): Recirculated-air cooling parameters.
        dehumidification (PhxCoolingDehumidificationParams): Active dehumidification parameters.
        panel (PhxCoolingPanelParams): Radiant cooling panel parameters.
    """

    ventilation: PhxCoolingVentilationParams = field(default_factory=PhxCoolingVentilationParams)
    recirculation: PhxCoolingRecirculationParams = field(default_factory=PhxCoolingRecirculationParams)
    dehumidification: PhxCoolingDehumidificationParams = field(default_factory=PhxCoolingDehumidificationParams)
    panel: PhxCoolingPanelParams = field(default_factory=PhxCoolingPanelParams)

    def __bool__(self) -> bool:
        return any([self.ventilation, self.recirculation, self.dehumidification, self.panel])

    @classmethod
    def combined(cls, _devices: Iterable[tuple[PhxCoolingParams, float]]) -> PhxCoolingParams:
        """Return the parameters of several devices as one, mode by mode. Only devices which use a mode count in it.

        WUFI-Passive and METr hold one set of cooling values per mechanical system, not per device.

        Arguments:
        ----------
            * _devices (Iterable[tuple[PhxCoolingParams, float]]): Each device's cooling
                parameters, and the fraction of the cooling demand it covers.

        Returns:
        --------
            * (PhxCoolingParams): With no mode in use if there are no devices.
        """
        devices = list(_devices)
        if not devices:
            return cls()

        coverages = [coverage for _, coverage in devices]
        return cls(
            ventilation=_combine_cooling_mode([p.ventilation for p, _ in devices], coverages),
            recirculation=_combine_cooling_mode([p.recirculation for p, _ in devices], coverages),
            dehumidification=_combine_cooling_mode([p.dehumidification for p, _ in devices], coverages),
            panel=_combine_cooling_mode([p.panel for p, _ in devices], coverages),
        )
