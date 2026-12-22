# -*- Python Version: 3.10 -*-

"""PHX renewable energy device classes (photovoltaic systems)."""

from __future__ import annotations

from dataclasses import dataclass, field

from PHX.model.enums.hvac import DeviceType, SystemType
from PHX.model.hvac import _base


@dataclass
class PhxDevicePhotovoltaicParams(_base.PhxMechanicalDeviceParams):
    """Performance parameters for a photovoltaic (PV) system.

    Attributes:
        location_type (int | None): Where the array is: 1 on-site, 2 off-site. Default: None
            (each exporter writes its own default).
        onsite_utilization_type (int | None): How the utilization of an on-site array is found:
            1 user defined, 2 PV utilization calculator. Default: None (as above).
        utilization_type (int | None): The kind of off-site array: 1 directly owned off-site,
            2 community, 3 virtual power purchase agreement, 4 renewable energy certificates
            (RECs). Default: None (as above).
        array_size (float): Total PV array capacity (kW). Default: 0.0.
        photovoltaic_renewable_energy (float): Annual PV generation (kWh/a). Default: 0.0.
        onsite_utilization_factor (float): Fraction of generation used on-site (0.0-1.0).
            Default: 1.0.
        auxiliary_energy (float): Auxiliary energy consumption (kWh/a). Default: 0.0.
        auxiliary_energy_DHW (float): Auxiliary energy allocated to DHW (kWh/a). Default: 0.0.
        in_conditioned_space (bool): True if inverter/equipment is inside the thermal envelope.
            Default: False.
    """

    _location_type: int | None = None
    _onsite_utilization_type: int | None = None
    _utilization_type: int | None = None

    _array_size: float = 0.0
    _photovoltaic_renewable_energy: float = 0.0
    _onsite_utilization_factor: float = 1.0
    _auxiliary_energy: float = 0.0
    _auxiliary_energy_DHW: float = 0.0
    _in_conditioned_space: bool = False

    @property
    def location_type(self) -> int | None:
        return self._location_type

    @location_type.setter
    def location_type(self, value: int | None) -> None:
        if value is not None:
            self._location_type = value

    @property
    def onsite_utilization_type(self) -> int | None:
        return self._onsite_utilization_type

    @onsite_utilization_type.setter
    def onsite_utilization_type(self, value: int | None) -> None:
        if value is not None:
            self._onsite_utilization_type = value

    @property
    def utilization_type(self) -> int | None:
        return self._utilization_type

    @utilization_type.setter
    def utilization_type(self, value: int | None) -> None:
        if value is not None:
            self._utilization_type = value

    @property
    def array_size(self) -> float:
        return self._array_size

    @array_size.setter
    def array_size(self, value: float | None) -> None:
        if value is not None:
            self._array_size = value

    @property
    def photovoltaic_renewable_energy(self) -> float:
        return self._photovoltaic_renewable_energy

    @photovoltaic_renewable_energy.setter
    def photovoltaic_renewable_energy(self, value: float | None) -> None:
        if value is not None:
            self._photovoltaic_renewable_energy = value

    @property
    def onsite_utilization_factor(self) -> float:
        return self._onsite_utilization_factor

    @onsite_utilization_factor.setter
    def onsite_utilization_factor(self, value: float | None) -> None:
        if value is not None:
            self._onsite_utilization_factor = value

    @property
    def auxiliary_energy(self) -> float:
        return self._auxiliary_energy

    @auxiliary_energy.setter
    def auxiliary_energy(self, value: float | None) -> None:
        if value is not None:
            self._auxiliary_energy = value

    @property
    def auxiliary_energy_DHW(self) -> float:
        return self._auxiliary_energy_DHW

    @auxiliary_energy_DHW.setter
    def auxiliary_energy_DHW(self, value: float | None) -> None:
        if value is not None:
            self._auxiliary_energy_DHW = value

    @property
    def in_conditioned_space(self) -> bool:
        return self._in_conditioned_space

    @in_conditioned_space.setter
    def in_conditioned_space(self, value: bool | None) -> None:
        if value is not None:
            self._in_conditioned_space = value

    def __add__(self, other: PhxDevicePhotovoltaicParams) -> PhxDevicePhotovoltaicParams:
        # -- One merged device keeps one set of choices, so two arrays that differ in
        # -- where they are or how their energy is used cannot become one device.
        for choice in ("location_type", "onsite_utilization_type", "utilization_type"):
            if getattr(self, choice) != getattr(other, choice):
                raise ValueError(
                    f"Error: Cannot add PV devices with different {choice}: "
                    f"{getattr(self, choice)} and {getattr(other, choice)}"
                )
        # -- Weighted by annual generation, so a large array counts for more. While any array has
        # -- generation, merging three or more of them does not depend on their order.
        energy_self = self.photovoltaic_renewable_energy
        energy_other = other.photovoltaic_renewable_energy
        total_energy = energy_self + energy_other
        if total_energy > 0:
            onsite_utilization_factor = (
                energy_self * self.onsite_utilization_factor + energy_other * other.onsite_utilization_factor
            ) / total_energy
        else:
            onsite_utilization_factor = (self.onsite_utilization_factor + other.onsite_utilization_factor) / 2

        return PhxDevicePhotovoltaicParams(
            _location_type=self.location_type,
            _onsite_utilization_type=self.onsite_utilization_type,
            _utilization_type=self.utilization_type,
            _array_size=self.array_size + other.array_size,
            _photovoltaic_renewable_energy=self.photovoltaic_renewable_energy + other.photovoltaic_renewable_energy,
            _onsite_utilization_factor=onsite_utilization_factor,
            _auxiliary_energy=self.auxiliary_energy + other.auxiliary_energy,
            _auxiliary_energy_DHW=self.auxiliary_energy_DHW + other.auxiliary_energy_DHW,
            _in_conditioned_space=any([self.in_conditioned_space, other.in_conditioned_space]),
        )


@dataclass
class PhxDevicePhotovoltaic(_base.PhxMechanicalDevice):
    """A photovoltaic panel system (PV array with inverter).

    Attributes:
        system_type (SystemType): Always SystemType.PHOTOVOLTAIC.
        device_type (DeviceType): Always DeviceType.PHOTOVOLTAIC.
        params (PhxDevicePhotovoltaicParams): PV system performance parameters.
    """

    system_type: SystemType = field(init=False, default=SystemType.PHOTOVOLTAIC)
    device_type: DeviceType = field(init=False, default=DeviceType.PHOTOVOLTAIC)
    params: PhxDevicePhotovoltaicParams = field(default_factory=PhxDevicePhotovoltaicParams)

    def __post_init__(self) -> None:
        super().__post_init__()

    def __add__(self, other: PhxDevicePhotovoltaic) -> PhxDevicePhotovoltaic:
        if self.system_type.value != other.system_type.value:
            raise ValueError(f"Error: Cannot add {self.system_type.value} to {other.system_type.value}")
        if self.device_type.value != other.device_type.value:
            raise ValueError(f"Error: Cannot add {self.device_type.value} to {other.device_type.value}")
        return super().__add__(other)


AnyRenewableDevice = PhxDevicePhotovoltaic
