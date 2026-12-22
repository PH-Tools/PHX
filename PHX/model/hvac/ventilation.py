# -*- Python Version: 3.10 -*-

"""PHX mechanical ventilation device classes.

Includes balanced ventilation (HRV/ERV) devices and point-exhaust
ventilators (range hoods, dryers, user-defined).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import ClassVar, Union

from PHX.model.enums.hvac import DeviceType, PhxExhaustVentType, SystemType
from PHX.model.hvac import _base
from PHX.model.identity import IdentityNamespaces, allocate_identity


@dataclass
class PhxDeviceVentilation(_base.PhxMechanicalDevice):
    """Base class for all PHX balanced ventilation devices (HRV/ERV)."""

    def __post_init__(self):
        super().__post_init__()
        self.usage_profile.ventilation = True


# -- HRV / ERV Air  -----------------------------------------------------------


@dataclass
class PhxDeviceVentilatorParams(_base.PhxMechanicalDeviceParams):
    """Performance parameters for a balanced ventilation unit (HRV/ERV).

    Attributes:
        sensible_heat_recovery (float): Sensible heat recovery efficiency (0.0-1.0). Default: 0.0.
        latent_heat_recovery (float): Latent (moisture) recovery efficiency (0.0-1.0). Default: 0.0.
        quantity (int): Number of identical ventilation units. Default: 1.
        electric_efficiency (float): Specific fan power / electric efficiency (Wh/m3). Default: 0.55.
        frost_protection_reqd (bool): Whether frost/defrost protection is required. Default: True.
        temperature_below_defrost_used (float): Outdoor temp (C) below which defrost activates.
            Default: -5.0.
        subsoil_heat_exchange_efficiency (float | None): PHPP Addl Vent X97 ground-loop effectiveness coefficient.
            Default: None (no subsoil heat exchanger).
        preheated_intake_temperature_c (float | None): PHPP Addl Vent G20 intake-air temperature after the
            ground loop, in C. Default: None (no subsoil heat exchanger).
        sys_type (int): PHPP Ventilation!K12 fresh-air system type (1 = Balanced PH ventilation with HR,
            2 = Extract air, 3 = Window ventilation). Mirrors honeybee-ph's
            `PhVentilationSystem.sys_type`. Default: 1 (balanced).
    """

    _sensible_heat_recovery: float = 0.0
    _latent_heat_recovery: float = 0.0
    _quantity: int = 1
    _electric_efficiency: float = 0.55
    _frost_protection_reqd: bool = True
    _temperature_below_defrost_used: float = -5.0
    _subsoil_heat_exchange_efficiency: float | None = None
    _preheated_intake_temperature_c: float | None = None
    _sys_type: int = 1

    @property
    def sensible_heat_recovery(self) -> float:
        return self._sensible_heat_recovery

    @sensible_heat_recovery.setter
    def sensible_heat_recovery(self, value: float | None) -> None:
        if value is not None:
            self._sensible_heat_recovery = value

    @property
    def latent_heat_recovery(self) -> float:
        return self._latent_heat_recovery

    @latent_heat_recovery.setter
    def latent_heat_recovery(self, value: float | None) -> None:
        if value is not None:
            self._latent_heat_recovery = value

    @property
    def quantity(self) -> int:
        return self._quantity

    @quantity.setter
    def quantity(self, value: int | None) -> None:
        if value is not None:
            self._quantity = value

    @property
    def electric_efficiency(self) -> float:
        return self._electric_efficiency

    @electric_efficiency.setter
    def electric_efficiency(self, value: float | None) -> None:
        if value is not None:
            self._electric_efficiency = value

    @property
    def frost_protection_reqd(self) -> bool:
        return self._frost_protection_reqd

    @frost_protection_reqd.setter
    def frost_protection_reqd(self, value: bool | None) -> None:
        if value is not None:
            self._frost_protection_reqd = value

    @property
    def temperature_below_defrost_used(self) -> float:
        return self._temperature_below_defrost_used

    @temperature_below_defrost_used.setter
    def temperature_below_defrost_used(self, value: float | None) -> None:
        if value is not None:
            self._temperature_below_defrost_used = value

    @property
    def subsoil_heat_exchange_efficiency(self) -> float | None:
        return self._subsoil_heat_exchange_efficiency

    @subsoil_heat_exchange_efficiency.setter
    def subsoil_heat_exchange_efficiency(self, value: float | None) -> None:
        self._subsoil_heat_exchange_efficiency = value

    @property
    def preheated_intake_temperature_c(self) -> float | None:
        return self._preheated_intake_temperature_c

    @preheated_intake_temperature_c.setter
    def preheated_intake_temperature_c(self, value: float | None) -> None:
        self._preheated_intake_temperature_c = value

    @property
    def sys_type(self) -> int:
        return self._sys_type

    @sys_type.setter
    def sys_type(self, value: int | None) -> None:
        if value is not None:
            self._sys_type = value

    @staticmethod
    def _merge_optional_average(value_a: float | None, value_b: float | None) -> float | None:
        if value_a is None:
            return value_b
        if value_b is None:
            return value_a
        return (value_a + value_b) / 2

    def __add__(self, other: PhxDeviceVentilatorParams) -> PhxDeviceVentilatorParams:
        base = super().__add__(other)
        new_obj = self.__class__(**vars(base))
        new_obj.sensible_heat_recovery = (self.sensible_heat_recovery + other.sensible_heat_recovery) / 2
        new_obj.latent_heat_recovery = (self.latent_heat_recovery + other.latent_heat_recovery) / 2
        new_obj.quantity = self.quantity + other.quantity
        new_obj.electric_efficiency = (self.electric_efficiency + other.electric_efficiency) / 2
        new_obj.frost_protection_reqd = any([self.frost_protection_reqd, other.frost_protection_reqd])
        new_obj.temperature_below_defrost_used = (
            self.temperature_below_defrost_used + other.temperature_below_defrost_used
        ) / 2
        new_obj.subsoil_heat_exchange_efficiency = self._merge_optional_average(
            self.subsoil_heat_exchange_efficiency,
            other.subsoil_heat_exchange_efficiency,
        )
        new_obj.preheated_intake_temperature_c = self._merge_optional_average(
            self.preheated_intake_temperature_c,
            other.preheated_intake_temperature_c,
        )
        # -- sys_type is a discrete PHPP K12 category, not an averageable quantity.
        # -- Preserve self's value; warn if the two devices disagree.
        if self.sys_type != other.sys_type:
            print(
                f"Warning: Merging ventilators with differing sys_type "
                f"({self.sys_type} != {other.sys_type}). Keeping {self.sys_type}."
            )
        new_obj.sys_type = self.sys_type
        return new_obj


@dataclass
class PhxDeviceVentilator(PhxDeviceVentilation):
    """A balanced ventilation unit (HRV or ERV) with sensible/latent recovery.

    Attributes:
        system_type (SystemType): Always SystemType.VENTILATION.
        device_type (DeviceType): Always DeviceType.VENTILATION.
        params (PhxDeviceVentilatorParams): HRV/ERV performance parameters.
    """

    system_type: SystemType = field(init=False, default=SystemType.VENTILATION)
    device_type: DeviceType = field(init=False, default=DeviceType.VENTILATION)
    params: PhxDeviceVentilatorParams = field(default_factory=PhxDeviceVentilatorParams)

    def __post_init__(self):
        super().__post_init__()

    def __add__(self, other: PhxDeviceVentilator) -> PhxDeviceVentilator:
        base = super().__add__(other)
        new_obj = self.__class__.from_kwargs(**vars(base))
        return new_obj


# -- Exhaust Ventilators (Kitchen/Dryer) --------------------------------------


@dataclass
class PhxExhaustVentilatorParams(_base.PhxMechanicalDeviceParams):
    """Performance parameters for a point-exhaust ventilator (range hood, dryer, etc.).

    Attributes:
        exhaust_type (PhxExhaustVentType): Category of exhaust device. Default: KITCHEN_HOOD.
        annual_runtime_minutes (float): Total annual operating time (minutes). Default: 0.0.
        exhaust_flow_rate_m3h (float): Exhaust air flow rate (m3/h); see PhxExhaustVentilatorBase
            for its meaning per device kind. Default: 0.0.
    """

    _exhaust_type: PhxExhaustVentType = PhxExhaustVentType.KITCHEN_HOOD
    _annual_runtime_minutes: float = 0.0
    _exhaust_flow_rate_m3h: float = 0.0

    @property
    def exhaust_type(self) -> PhxExhaustVentType:
        return self._exhaust_type

    @exhaust_type.setter
    def exhaust_type(self, value: PhxExhaustVentType | None) -> None:
        if value is not None:
            self._exhaust_type = value

    @property
    def annual_runtime_minutes(self) -> float:
        return self._annual_runtime_minutes

    @annual_runtime_minutes.setter
    def annual_runtime_minutes(self, value: float | None) -> None:
        if value is not None:
            self._annual_runtime_minutes = value

    @property
    def exhaust_flow_rate_m3h(self) -> float:
        return self._exhaust_flow_rate_m3h

    @exhaust_flow_rate_m3h.setter
    def exhaust_flow_rate_m3h(self, value: float | None) -> None:
        if value is not None:
            self._exhaust_flow_rate_m3h = value

    def _calc_flow_weighted_annual_minutes(self, other: PhxExhaustVentilatorParams) -> float:
        """Return the flow-weighted annual runtime minutes.

        ie: Device A (50 mins @ 450 m3/h) + Device B (40 mins @ 200 m3/h) -> 47 mins

        When the combined flow is 0 there are no flow weights to average with, so the
        unweighted mean of the two runtimes is returned. Params have no quantity: a device
        that merges zero-flow units weights their runtimes by quantity itself.
        """
        weighted_flow_a = self.annual_runtime_minutes * self.exhaust_flow_rate_m3h
        weighted_flow_b = other.annual_runtime_minutes * other.exhaust_flow_rate_m3h
        total_weighted_flow = weighted_flow_a + weighted_flow_b
        total_flow = self.exhaust_flow_rate_m3h + other.exhaust_flow_rate_m3h
        if total_flow == 0:
            return (self.annual_runtime_minutes + other.annual_runtime_minutes) / 2
        weighted_minutes = total_weighted_flow / total_flow
        return weighted_minutes

    def __add__(self, other: PhxExhaustVentilatorParams) -> PhxExhaustVentilatorParams:
        if self.exhaust_type != other.exhaust_type:
            msg = (
                f"Error: Cannot combine PHX Exhaust Ventilation Device of type "
                f"'{self.exhaust_type}' with device of type: '{other.exhaust_type}'"
            )
            raise Exception(msg)

        base = super().__add__(other)
        new_obj = self.__class__(**vars(base))

        if (self.annual_runtime_minutes > 0) or (other.annual_runtime_minutes > 0):
            new_obj.annual_runtime_minutes = self._calc_flow_weighted_annual_minutes(other)

        new_obj.exhaust_flow_rate_m3h = self.exhaust_flow_rate_m3h + other.exhaust_flow_rate_m3h
        return new_obj


@dataclass
class PhxExhaustVentilatorBase(_base.PhxMechanicalDevice):
    """Base class for all Exhaust Ventilation.

    `quantity` is the number of identical units the record stands for. WUFI-Passive
    and METr have no quantity on an exhaust record, so the flow carries the count
    where the target needs it (Phius 2024 §1.4.4.10, Phius 2021 §6.7.4):

    - Range hood and dryer: the flow of one unit. These types take their annual
      exhaust from the target's usage pattern, so the count does not scale it.
    - User-defined: the total flow of all units, run for the explicit
      `params.annual_runtime_minutes` of each unit.

    A merged record sums quantity, and keeps the meaning of its flow: a merged range hood
    or dryer has the average flow of one unit, a merged user-defined record the total flow.
    Its runtime is the average of the units merged, weighted by their flow, or by quantity
    alone when none of them has any flow.

    Note that the _count and id_num are implemented here to allow each unique
    type of device to increment the count at the base-class level without affecting
    the _base.PhxMechanicalDevice class.
    """

    _count: ClassVar[int] = 0
    id_num: int = field(init=False, default=0)

    def __post_init__(self):
        # Preserve the historical leaf-device allocation burn before assigning
        # the shared exhaust-device identity used by this family.
        super().__post_init__()
        self.id_num = allocate_identity(IdentityNamespaces.EXHAUST_DEVICES, PhxExhaustVentilatorBase)
        self.quantity = 1


def average_unit_params(
    _devices: Sequence[PhxExhaustVentilatorBase], _params: PhxExhaustVentilatorParams
) -> PhxExhaustVentilatorParams:
    """Return the params with the flow and runtime of the average unit of several range hoods or dryers.

    The runtime is weighted by flow, or by quantity alone when none of them has any flow.
    """
    units = [(d.quantity, d.params.exhaust_flow_rate_m3h, d.params.annual_runtime_minutes) for d in _devices]
    total_quantity = sum(quantity for quantity, _, _ in units)
    total_flow = sum(quantity * flow for quantity, flow, _ in units)
    if total_flow:
        minutes = sum(quantity * flow * minutes for quantity, flow, minutes in units) / total_flow
    else:
        minutes = sum(quantity * minutes for quantity, _, minutes in units) / total_quantity
    return replace(_params, _exhaust_flow_rate_m3h=total_flow / total_quantity, _annual_runtime_minutes=minutes)


@dataclass
class PhxExhaustVentilatorRangeHood(PhxExhaustVentilatorBase):
    """A kitchen range-hood exhaust ventilator.

    Attributes:
        system_type (SystemType): Always SystemType.VENTILATION.
        device_type (DeviceType): Always DeviceType.VENTILATION.
        params (PhxExhaustVentilatorParams): Exhaust parameters (type set to KITCHEN_HOOD).
    """

    system_type: SystemType = field(init=False, default=SystemType.VENTILATION)
    device_type: DeviceType = field(init=False, default=DeviceType.VENTILATION)
    params: PhxExhaustVentilatorParams = field(default_factory=PhxExhaustVentilatorParams)

    def __post_init__(self):
        super().__post_init__()
        self.params.exhaust_type = PhxExhaustVentType.KITCHEN_HOOD

    def __add__(self, other: PhxExhaustVentilatorRangeHood) -> PhxExhaustVentilatorRangeHood:
        base = super().__add__(other)
        new_obj = self.__class__.from_kwargs(**vars(base))
        new_obj.quantity = self.quantity + other.quantity
        new_obj.params = average_unit_params([self, other], new_obj.params)
        new_obj.display_name = f"Kitchen Hoods ({new_obj.quantity})"

        return new_obj

    def __str__(self):
        return f"{self.__class__.__name__}({self.display_name}, {self.params.exhaust_flow_rate_m3h:,.1f}m3/h)"


@dataclass
class PhxExhaustVentilatorDryer(PhxExhaustVentilatorBase):
    """A clothes-dryer exhaust ventilator.

    Attributes:
        system_type (SystemType): Always SystemType.VENTILATION.
        device_type (DeviceType): Always DeviceType.VENTILATION.
        params (PhxExhaustVentilatorParams): Exhaust parameters (type set to DRYER).
    """

    system_type: SystemType = field(init=False, default=SystemType.VENTILATION)
    device_type: DeviceType = field(init=False, default=DeviceType.VENTILATION)
    params: PhxExhaustVentilatorParams = field(default_factory=PhxExhaustVentilatorParams)

    def __post_init__(self):
        PhxExhaustVentilatorBase.__post_init__(self)
        self.params.exhaust_type = PhxExhaustVentType.DRYER

    def __add__(self, other: PhxExhaustVentilatorDryer) -> PhxExhaustVentilatorDryer:
        base = super().__add__(other)
        new_obj = self.__class__.from_kwargs(**vars(base))
        new_obj.quantity = self.quantity + other.quantity
        new_obj.params = average_unit_params([self, other], new_obj.params)
        new_obj.display_name = f"Dryers ({new_obj.quantity})"
        return new_obj

    def __str__(self):
        return f"{self.__class__.__name__}({self.display_name}, {self.params.exhaust_flow_rate_m3h:,.1f}m3/h)"


@dataclass
class PhxExhaustVentilatorUserDefined(PhxExhaustVentilatorBase):
    """A user-defined point-exhaust ventilator.

    Attributes:
        system_type (SystemType): Always SystemType.VENTILATION.
        device_type (DeviceType): Always DeviceType.VENTILATION.
        params (PhxExhaustVentilatorParams): Exhaust parameters (type set to USER_DEFINED).
    """

    system_type: SystemType = field(init=False, default=SystemType.VENTILATION)
    device_type: DeviceType = field(init=False, default=DeviceType.VENTILATION)
    params: PhxExhaustVentilatorParams = field(default_factory=PhxExhaustVentilatorParams)

    def __post_init__(self):
        super().__post_init__()
        self.params.exhaust_type = PhxExhaustVentType.USER_DEFINED

    def __add__(self, other: PhxExhaustVentilatorUserDefined) -> PhxExhaustVentilatorUserDefined:
        base = super().__add__(other)
        new_obj = self.__class__.from_kwargs(**vars(base))
        new_obj.quantity = self.quantity + other.quantity
        if new_obj.params.exhaust_flow_rate_m3h == 0 and new_obj.quantity:
            # -- No flow to weight the runtimes by, so weight them by quantity
            minutes = sum(d.quantity * d.params.annual_runtime_minutes for d in (self, other))
            new_obj.params.annual_runtime_minutes = minutes / new_obj.quantity
        new_obj.display_name = f"User-Determined ({new_obj.quantity})"
        return new_obj

    def __str__(self):
        return f"{self.__class__.__name__}({self.display_name}, {self.params.exhaust_flow_rate_m3h:,.1f}m3/h)"


# -----------------------------------------------------------------------------
# ---- Type Alias


AnyPhxVentilation = PhxDeviceVentilator

AnyPhxExhaustVent = Union[
    PhxExhaustVentilatorRangeHood,
    PhxExhaustVentilatorDryer,
    PhxExhaustVentilatorUserDefined,
]
