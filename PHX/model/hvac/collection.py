# -*- Python Version: 3.10 -*-

"""PHX mechanical system collection classes.

Provides typed collections for organizing all HVAC devices (heating,
cooling, ventilation, DHW), distribution (piping, ducting), supportive
devices (pumps), and renewable energy devices (PV) within a project.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from copy import copy
from dataclasses import dataclass, field
from functools import reduce
from typing import ClassVar, TypeVar, Union

from PHX.model import hvac
from PHX.model.enums.hvac import DeviceType, PhxHotWaterPipingCalcMethod, PhxSupportiveDeviceType
from PHX.model.hvac.cooling_params import PhxCoolingParams
from PHX.model.hvac.heat_pumps import AnyPhxHeatPump
from PHX.model.hvac.heating import AnyPhxHeater
from PHX.model.hvac.piping import PhxRecirculationParameters
from PHX.model.hvac.renewable_devices import AnyRenewableDevice, PhxDevicePhotovoltaic
from PHX.model.hvac.supportive_devices import PhxSupportiveDevice
from PHX.model.hvac.ventilation import (
    AnyPhxExhaustVent,
    AnyPhxVentilation,
    PhxExhaustVentilatorDryer,
    PhxExhaustVentilatorRangeHood,
    PhxExhaustVentilatorUserDefined,
    average_unit_params,
)
from PHX.model.hvac.water import AnyWaterTank
from PHX.model.identity import IdentityNamespaces, allocate_identity
from PHX.model.refusal import ModelRefusedError

# -- Nominal to exterior pipe diameter (1/8 in), for the Simplified Individual Pipes method
NOMINAL_TO_EXTERIOR_PIPE_DIAMETER_MM = 3.175

# ------------------------------------------------------------------------------


class NoDeviceFoundError(Exception):
    def __init__(self, _id_num):
        self.msg = f"Error: Cannot locate the Mechanical Device with id num: {_id_num}"
        super().__init__(self.msg)


class NoSupportiveDeviceUnitFoundError(Exception):
    def __init__(self, _id_num):
        self.msg = f"Error: Cannot locate the Supportive Device with id num: {_id_num}"
        super().__init__(self.msg)


class NoRenewableDeviceUnitFoundError(Exception):
    def __init__(self, _id_num):
        self.msg = f"Error: Cannot locate the Renewable Device with id num: {_id_num}"
        super().__init__(self.msg)


# ------------------------------------------------------------------------------


@dataclass
class PhxZoneCoverage:
    """Percentage of each building load type covered by a mechanical subsystem for a given zone.

    Attributes:
        zone_num (int): Zone number this coverage applies to. Default: 1.
        heating (float): Fraction of heating demand covered (0.0-1.0). Default: 1.0.
        cooling (float): Fraction of cooling demand covered (0.0-1.0). Default: 1.0.
        ventilation (float): Fraction of ventilation demand covered (0.0-1.0). Default: 1.0.
        humidification (float): Fraction of humidification demand covered (0.0-1.0). Default: 1.0.
        dehumidification (float): Fraction of dehumidification demand covered (0.0-1.0).
            Default: 1.0.
    """

    zone_num: int = 1
    heating: float = 1.0
    cooling: float = 1.0
    ventilation: float = 1.0
    humidification: float = 1.0
    dehumidification: float = 1.0


AnyMechDevice = Union[AnyPhxVentilation, AnyPhxHeater, AnyPhxHeatPump, AnyWaterTank, AnyRenewableDevice]

D = TypeVar("D", bound=hvac.PhxMechanicalDevice)


def _key_by_identifier(_devices: Iterable[D]) -> dict[str, D]:
    """Return merged devices keyed by identifier. Raises ValueError if two of them share one."""
    keyed: dict[str, D] = {}
    for device in _devices:
        other = keyed.setdefault(device.identifier, device)
        if other is not device:
            raise ModelRefusedError(
                f"Cannot merge devices: '{other.display_name}' and '{device.display_name}' are different types of "
                f"device with the same identifier '{device.identifier}'. Give each its own identifier."
            )
    return keyed


# ------------------------------------------------------------------------------


@dataclass
class PhxRenewableDeviceCollection:
    """A keyed collection of PHX renewable energy devices (PV systems).

    Supports lookup by key or id, merging duplicate devices by identifier,
    and iteration over all contained devices.

    Attributes:
        id_num (int): Auto-incrementing instance number.
        display_name (str): Collection label. Default: "Renewable Energy Device Collection".
    """

    _count: ClassVar[int] = 0

    id_num: int = field(init=False, default=0)
    display_name: str = "Renewable Energy Device Collection"
    _devices: dict[str, AnyRenewableDevice] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.RENEWABLE_COLLECTIONS, self.__class__)

    @property
    def devices(self) -> list[AnyRenewableDevice]:
        """All renewable energy devices in the collection."""
        return list(self._devices.values())

    @property
    def pv_devices(self) -> list[PhxDevicePhotovoltaic]:
        """Return a List of all the Photovoltaic devices"""
        return [d for d in self.devices if d.device_type == DeviceType.PHOTOVOLTAIC]

    def clear_all_devices(self) -> None:
        """Reset the collection to an empty dictionary."""
        self._devices = {}

    def device_in_collection(self, _device_key) -> bool:
        """Return True if a PHX Renewable Device with the matching key is in the collection."""
        return _device_key in self._devices

    def get_device_by_key(self, _key: str) -> AnyRenewableDevice | None:
        """Returns the PHX Renewable Device with the matching key, or None if not found.

        Arguments:
        ----------
            * _key (str): The key to search the collection for.

        Returns:
        --------
            * (Optional[PhxRenewableDevice]) The supportive device with
                the matching key, or None if not found.
        """
        return self._devices.get(_key, None)

    def get_device_by_id(self, _id_num: int) -> AnyRenewableDevice:
        """Returns a PHX Renewable Device from the collection which has a matching id-num.

        Arguments:
        ----------
            * _id_num (int): The Renewable Device id-number to search for.

        Returns:
        --------
            * (AnyRenewableDevice): The Renewable Device found with the
                matching ID-Number. Or Error if not found.
        """
        for device in self._devices.values():
            if device.id_num == _id_num:
                return device

        raise NoRenewableDeviceUnitFoundError(_id_num)

    def add_new_device(self, _key: str, _d: AnyRenewableDevice) -> None:
        """Adds a new PHX Supportive Device to the collection.

        Arguments:
        ----------
            * _key (str): The key to use when storing the new device
            * _device (AnyRenewableDevice): The new PHX Renewable Device
                to add to the collection.

        Returns:
        --------
            * None
        """
        if not _d:
            return
        self._devices[_key] = _d

    def group_devices_by_identifier(self, _devices: list[AnyRenewableDevice]) -> dict[str, list[AnyRenewableDevice]]:
        d = defaultdict(list)
        for device in _devices:
            d[device.identifier].append(copy(device))
        return d

    def merge_group_of_devices(self, _groups: dict[str, list[AnyRenewableDevice]]) -> list[AnyRenewableDevice]:
        """Merge a group of Dict of device-groups together into a single device."""
        merged_devices = []
        for group in _groups.values():
            merged_devices.append(reduce(lambda d1, d2: d1 + d2, group))
        return merged_devices

    def merge_all_devices(self) -> None:
        """Merge all the devices in the collection together by identifier.

        If any of them cannot be merged this raises, and the collection keeps the devices it had.
        """
        merged = self.merge_group_of_devices(self.group_devices_by_identifier(self.pv_devices))
        self._devices = _key_by_identifier(merged)

    def __iter__(self):
        """Get each device in the PhxRenewableDeviceCollection, one at a time."""
        yield from self.devices

    def __len__(self) -> int:
        """Number of devices in the PhxRenewableDeviceCollection"""
        return len(self.devices)

    def __bool__(self) -> bool:
        return bool(self._devices)


@dataclass
class PhxSupportiveDeviceCollection:
    """A keyed collection of PHX supportive (auxiliary energy) devices.

    Groups devices by type: heat circulating pumps, DHW circulating pumps,
    DHW storage load pumps, and other devices.

    Attributes:
        id_num (int): Auto-incrementing instance number.
        display_name (str): Collection label. Default: "Supportive Device Collection".
    """

    _count: ClassVar[int] = 0

    id_num: int = field(init=False, default=0)
    display_name: str = "Supportive Device Collection"
    _devices: dict[str, PhxSupportiveDevice] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.SUPPORTIVE_COLLECTIONS, self.__class__)

    @property
    def devices(self) -> list[PhxSupportiveDevice]:
        """All supportive devices in the collection."""
        return list(self._devices.values())

    @property
    def heat_circulating_pumps(self) -> list[PhxSupportiveDevice]:
        """Return all heat-distribution circulating pump devices."""
        return [d for d in self.devices if d.device_type == PhxSupportiveDeviceType.HEAT_CIRCULATING_PUMP]

    @property
    def dhw_circulating_pumps(self) -> list[PhxSupportiveDevice]:
        """Return all DHW recirculation pump devices."""
        return [d for d in self.devices if d.device_type == PhxSupportiveDeviceType.DHW_CIRCULATING_PUMP]

    @property
    def dhw_storage_pumps(self) -> list[PhxSupportiveDevice]:
        """Return all DHW storage load pump devices."""
        return [d for d in self.devices if d.device_type == PhxSupportiveDeviceType.DHW_STORAGE_LOAD_PUMP]

    @property
    def other_devices(self) -> list[PhxSupportiveDevice]:
        """Return all supportive devices not classified as pumps."""
        return [d for d in self.devices if d.device_type == PhxSupportiveDeviceType.OTHER]

    def clear_all_devices(self) -> None:
        """Reset the collection to an empty dictionary."""
        self._devices = {}

    def device_in_collection(self, _device_key) -> bool:
        """Return True if a PHX Supportive Device with the matching key is in the collection."""
        return _device_key in self._devices

    def get_device_by_key(self, _key: str) -> PhxSupportiveDevice | None:
        """Returns the PHX Supportive Device with the matching key, or None if not found.

        Arguments:
        ----------
            * _key (str): The key to search the collection for.

        Returns:
        --------
            * (Optional[PhxSupportiveDevice]) The supportive device with
                the matching key, or None if not found.
        """
        return self._devices.get(_key, None)

    def get_device_by_id(self, _id_num: int) -> PhxSupportiveDevice:
        """Returns a PHX Supportive Device from the collection which has a matching id-num.

        Arguments:
        ----------
            * _id_num (int): The Supportive Device id-number to search for.

        Returns:
        --------
            * (PhxSupportiveDevice): The Supportive Device found with the
                matching ID-Number. Or Error if not found.
        """
        for device in self._devices.values():
            if device.id_num == _id_num:
                return device

        raise NoSupportiveDeviceUnitFoundError(_id_num)

    def add_new_device(self, _key: str, _d: PhxSupportiveDevice) -> None:
        """Adds a new PHX Supportive Device to the collection.

        Arguments:
        ----------
            * _key (str): The key to use when storing the new device
            * _device (hvac.ventilation.AnyPhxExhaustVent): The new PHX Supportive Device
                to add to the collection.

        Returns:
        --------
            * None
        """
        if not _d:
            return
        self._devices[_key] = _d

    def group_devices_by_identifier(self, _devices: list[PhxSupportiveDevice]) -> dict[str, list[PhxSupportiveDevice]]:
        d = defaultdict(list)
        for device in _devices:
            d[device.identifier].append(copy(device))
        return d

    def merge_group_of_devices(self, _groups: dict[str, list[PhxSupportiveDevice]]) -> list[PhxSupportiveDevice]:
        """Merge a group of Dict of device-groups together into a single device."""
        merged_devices = []
        for group in _groups.values():
            merged_devices.append(reduce(lambda d1, d2: d1 + d2, group))
        return merged_devices

    def merge_all_devices(self) -> None:
        """Merge all the devices in the collection together by identifier.

        If any of them cannot be merged, or two types of device share an identifier, this
        raises and the collection keeps the devices it had.
        """
        merged: list[PhxSupportiveDevice] = []
        for devices in (
            self.heat_circulating_pumps,
            self.dhw_circulating_pumps,
            self.dhw_storage_pumps,
            self.other_devices,
        ):
            merged += self.merge_group_of_devices(self.group_devices_by_identifier(devices))
        self._devices = _key_by_identifier(merged)

    def __iter__(self):
        """Get each device in the PhxSupportiveDeviceCollection, one at a time."""
        yield from self.devices

    def __len__(self) -> int:
        """Number of devices in the PhxSupportiveDeviceCollection"""
        return len(self.devices)

    def __bool__(self) -> bool:
        return bool(self._devices)


@dataclass
class PhxExhaustVentilatorCollection:
    """A keyed collection of PHX point-exhaust ventilation devices.

    Groups devices by type: kitchen hoods, dryers, and user-defined exhaust.
    Supports merging devices of the same type via reduce.

    Attributes:
        id_num (int): Auto-incrementing instance number.
        display_name (str): Collection label. Default: "Exhaust Ventilator Collection".
    """

    _count: ClassVar[int] = 0

    id_num: int = field(init=False, default=0)
    display_name: str = "Exhaust Ventilator Collection"
    _devices: dict[str, AnyPhxExhaustVent] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.EXHAUST_COLLECTIONS, self.__class__)

    @property
    def devices(self) -> list[AnyPhxExhaustVent]:
        """All exhaust ventilation devices in the collection."""
        return list(self._devices.values())

    @property
    def kitchen_hood_devices(self) -> list[PhxExhaustVentilatorRangeHood]:
        """Return a List of all the Kitchen Hood devices"""
        return [d for d in self.devices if isinstance(d, PhxExhaustVentilatorRangeHood)]

    @property
    def dryer_devices(self) -> list[PhxExhaustVentilatorDryer]:
        """Return a List of all the Dryer devices"""
        return [d for d in self.devices if isinstance(d, PhxExhaustVentilatorDryer)]

    @property
    def user_determined_devices(self) -> list[PhxExhaustVentilatorUserDefined]:
        """Return a List of all the User-Determined devices"""
        return [d for d in self.devices if isinstance(d, PhxExhaustVentilatorUserDefined)]

    def clear_all_devices(self) -> None:
        """Reset the collection to an empty dictionary."""
        self._devices = {}

    def device_in_collection(self, _device_key) -> bool:
        """Return True if a PHX Exhaust Ventilator with the matching key is in the collection."""
        return _device_key in self._devices

    def get_ventilator_by_key(self, _key: str) -> AnyPhxExhaustVent | None:
        """Returns the PHX Exhaust Ventilator with the matching key, or None if not found.

        Arguments:
        ----------
            * _key (str): The key to search the collection for.

        Returns:
        --------
            * (Optional[hvac.ventilation.AnyPhxExhaustVent]) The Mechanical device with
                the matching key, or None if not found.
        """
        return self._devices.get(_key, None)

    def get_ventilator_by_id(self, _id_num: int) -> AnyPhxExhaustVent:
        """Returns a PHX Exhaust Ventilator from the collection which has a matching id-num.

        Arguments:
        ----------
            * _id_num (int): The Exhaust Ventilator id-number to search for.

        Returns:
        --------
            * (hvac.ventilation.AnyPhxExhaustVent): The Exhaust Ventilator found with the
                matching ID-Number. Or Error if not found.
        """
        for device in self._devices.values():
            if device.id_num == _id_num:
                return device

        raise NoDeviceFoundError(_id_num)

    def add_new_ventilator(self, _key: str, _d: AnyPhxExhaustVent) -> None:
        """Adds a new PHX Exhaust Ventilator to the collection.

        Arguments:
        ----------
            * _key (str): The key to use when storing the new mechanical device
            * _device (hvac.ventilation.AnyPhxExhaustVent): The new PHX exhaust ventilator
                to add to the collection.

        Returns:
        --------
            * None
        """
        if not _d:
            return
        self._devices[_key] = _d

    @property
    def export_devices(self) -> list[AnyPhxExhaustVent]:
        """The devices as WUFI-Passive and METr need them: at most one range hood and one dryer.

        Each line of these two types accounts for the full annual use of the building's cooking or
        dryers, so a second line counts it again (Phius 2024 1.4.4.10, Phius 2021 6.7.4). The one line
        has the average flow of a unit. User-defined devices have their own runtime, so each keeps its line.
        """
        lines: dict[str | int, list[AnyPhxExhaustVent]] = defaultdict(list)
        for i, device in enumerate(self.devices):
            if isinstance(device, PhxExhaustVentilatorRangeHood):
                lines["Kitchen Hoods"].append(device)
            elif isinstance(device, PhxExhaustVentilatorDryer):
                lines["Dryers"].append(device)
            else:
                lines[i].append(device)

        export_devices = []
        for name, devices in lines.items():
            device = devices[0]
            if len(devices) > 1:
                # -- A copy, not a new device: writing an export must not use up device ID numbers
                device = copy(device)
                device.params = average_unit_params(devices, device.params)
                device.quantity = sum(d.quantity for d in devices)
                device.display_name = f"{name} ({device.quantity})"
            export_devices.append(device)
        return export_devices

    def merge_all_devices(self) -> None:
        """Merge all the devices in the collection together by type.

        If any of them cannot be merged, or two merged types share an identifier, this
        raises and the collection keeps the devices it had.
        """
        by_type = (self.kitchen_hood_devices, self.dryer_devices, self.user_determined_devices)
        merged = [reduce(lambda d1, d2: d1 + d2, devices) for devices in by_type if devices]
        self._devices = _key_by_identifier(merged)

    def __iter__(self):
        """Get each device in the PhxExhaustVentilatorCollection, one at a time."""
        yield from self.devices

    def __len__(self) -> int:
        """Number of devices in the PhxExhaustVentilatorCollection"""
        return len(self.devices)

    def __bool__(self) -> bool:
        return bool(self._devices)


# ------------------------------------------------------------------------------


@dataclass
class PhxMechanicalSystemCollection:
    """The top-level collection of all mechanical devices and distribution for a project variant.

    Holds heating, cooling, ventilation, and DHW devices alongside their
    distribution systems (piping trunks, recirculation piping, ducting),
    supportive devices (pumps), and renewable energy devices (PV).

    Attributes:
        id_num (int): Auto-incrementing instance number.
        display_name (str): System label. Default: "Ideal Air System".
        sys_type_num (int): System type number. Default: 1.
        sys_type_str (str): System type description. Default: "User defined (ideal system)".
        zone_coverage (PhxZoneCoverage): Per-zone load coverage fractions.
        supportive_devices (PhxSupportiveDeviceCollection): Auxiliary device collection.
        renewable_devices (PhxRenewableDeviceCollection): Renewable energy device collection.
    """

    _count: ClassVar[int] = 0

    id_num: int = field(init=False, default=0)
    display_name: str = "Ideal Air System"
    sys_type_num: int = 1
    sys_type_str: str = "User defined (ideal system)"
    zone_coverage: PhxZoneCoverage = field(default_factory=PhxZoneCoverage)

    _devices: dict[str, AnyMechDevice] = field(default_factory=dict)
    _distribution_hw_recirculation_params: PhxRecirculationParameters = field(
        default_factory=PhxRecirculationParameters
    )
    _distribution_piping_trunks: dict[str, hvac.PhxPipeTrunk] = field(default_factory=dict)
    _distribution_piping_recirc: dict[str, hvac.PhxPipeElement] = field(default_factory=dict)
    _distribution_num_hw_tap_points: int = 1
    _distribution_ducting: dict[tuple[int, str], hvac.PhxDuctElement] = field(default_factory=dict)

    supportive_devices: PhxSupportiveDeviceCollection = field(default_factory=PhxSupportiveDeviceCollection)
    renewable_devices: PhxRenewableDeviceCollection = field(default_factory=PhxRenewableDeviceCollection)

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.MECHANICAL_SYSTEMS, self.__class__)

    # -------------------------------------------------------------------------
    #  -- Mechanical Devices

    @property
    def devices(self) -> list[AnyMechDevice]:
        """Returns a list of the 'devices' in the collection."""
        return sorted(self._devices.values(), key=lambda d: d.display_name)

    @property
    def ventilation_devices(self) -> list[hvac.AnyPhxVentilation]:
        """Returns a list of the 'Ventilation' devices in the collection."""
        return sorted(self.iter_ventilation_devices(), key=lambda device: device.display_name)

    def iter_ventilation_devices(self) -> Iterator[hvac.AnyPhxVentilation]:
        """Yield ventilation devices without allocating the presentation-order list."""
        for device in self._devices.values():
            if isinstance(device, hvac.PhxDeviceVentilation):
                yield device

    def ventilation_device_id_counts(self) -> dict[int, int]:
        """Return occurrence counts for ventilation-device IDs in this collection."""
        counts: dict[int, int] = {}
        for device in self.iter_ventilation_devices():
            counts[device.id_num] = counts.get(device.id_num, 0) + 1
        return counts

    def ventilation_assignment_issues(self) -> list[str]:
        """Return unresolved or ambiguous duct references owned by this collection."""
        device_counts = self.ventilation_device_id_counts()
        issues: list[str] = []
        for duct in self.vent_ducting:
            label = f"Ventilation duct '{duct.display_name}'"
            for vent_unit_id in duct.assigned_vent_unit_ids:
                match_count = device_counts.get(vent_unit_id, 0)
                if match_count == 0:
                    issues.append(f"{label} references missing ventilation device ID {vent_unit_id}.")
                elif match_count > 1:
                    issues.append(f"{label} ID {vent_unit_id} matches {match_count} ventilation devices.")
        return issues

    @property
    def space_heating_devices(self) -> list[hvac.AnyPhxHeater]:
        """Returns a list of the 'Space Heating' devices in the collection."""
        return [_ for _ in self.devices if isinstance(_, hvac.PhxHeatingDevice)]

    @property
    def heat_pump_devices(self) -> list[hvac.PhxHeatPumpDevice]:
        """Returns a list of all the Heat-Pump devices in the collection."""
        return [d for d in self.devices if isinstance(d, hvac.PhxHeatPumpDevice)]

    @property
    def cooling_devices(self) -> list[hvac.PhxHeatPumpDevice]:
        """Returns a list of all the Cooling devices (heat pumps) in the collection."""
        return [d for d in self.heat_pump_devices if d.usage_profile.cooling]

    @property
    def combined_cooling_params(self) -> PhxCoolingParams:
        """The cooling parameters of all the cooling devices together, as WUFI-Passive and METr store them."""
        return PhxCoolingParams.combined(
            (d.params_cooling, d.usage_profile.cooling_percent) for d in self.cooling_devices
        )

    def device_in_collection(self, _device_key) -> bool:
        """Return True if the a Mech device with the matching key is already in the collection."""
        return _device_key in self._devices

    def get_mech_device_by_key(self, _key: str) -> hvac.PhxMechanicalDevice | None:
        """Returns the mechanical device with the matching key, or None if not found.

        Arguments:
        ----------
            * _key (str): The key to search the collection for.

        Returns:
        --------
            * (Optional[hvac.PhxMechanicalDevice]) The Mechanical device with
                the matching key, or None if not found.
        """
        return self._devices.get(_key, None)

    def get_mech_device_by_id(self, _id_num: int) -> hvac.PhxMechanicalDevice:
        """Returns a Mechanical Device from the collection which has a matching id-num.

        Arguments:
        ----------
            * _id_num (int): The Mechanical Device id-number to search for.

        Returns:
        --------
            * (hvac.PhxMechanicalDevice): The Mechanical Device found with the
                matching ID-Number. Or Error if not found.
        """
        for device in self._devices.values():
            if device.id_num == _id_num:
                return device

        raise NoDeviceFoundError(_id_num)

    def add_new_mech_device(self, _key: str, _d: AnyMechDevice) -> None:
        """Adds a new PHX Mechanical device to the collection.

        Arguments:
        ----------
            * _key (str): The key to use when storing the new mechanical device
            * _device (_base.PhxMechanicalDevice): The new PHX mechanical device to
                add to the collection.

        Returns:
        --------
            * None

        Raises:
        -------
            * ValueError: If a different device already uses the key. HVAC systems of every
                category share this namespace, so one must never silently replace another.
        """
        existing = self._devices.get(_key)
        if existing is not None and existing is not _d:
            raise ModelRefusedError(
                f"Two mechanical devices share the key '{_key}': a {type(existing).__name__} "
                f"('{existing.display_name}') and a {type(_d).__name__} ('{_d.display_name}'). Each "
                "Honeybee-PH HVAC system needs its own identifier."
            )
        self._devices[_key] = _d

    def ventilator_id_nums_by_key(self) -> dict[str, int]:
        """Return the ID-Number of each ventilation device, by the key of its source system."""
        return {k: d.id_num for k, d in self._devices.items() if isinstance(d, hvac.PhxDeviceVentilator)}

    # -------------------------------------------------------------------------
    #  -- Distribution Piping

    def add_distribution_piping(self, _p: hvac.PhxPipeTrunk) -> None:
        """Add a DHW trunk pipe to the system. All piping must follow Trunk > Branch > Fixture hierarchy."""
        self._distribution_piping_trunks[_p.identifier] = _p

    def add_recirc_piping(self, _p: hvac.PhxPipeElement) -> None:
        """Add a new DHW Recirc-Pipe to the System."""
        self._distribution_piping_recirc[_p.identifier] = _p

    @property
    def dhw_heating_devices(self) -> list[hvac.AnyPhxHeater]:
        """Returns a list of only the 'DHW Heating' devices (no tanks) in the collection."""
        return [
            _
            for _ in self.devices
            if isinstance(_, hvac.PhxHeatingDevice)
            and _.usage_profile.dhw_heating
            and _.device_type != DeviceType.WATER_STORAGE
        ]

    @property
    def dhw_tank_devices(self) -> list[hvac.AnyWaterTank]:
        """Returns a list of only the 'DHW Storage Tank' devices (no heaters) in the collection."""
        return [
            _
            for _ in self.devices
            if isinstance(_, hvac.PhxHotWaterTank)
            and _.usage_profile.dhw_heating
            and _.device_type == DeviceType.WATER_STORAGE
        ]

    @property
    def dhw_distribution_trunks(self) -> list[hvac.PhxPipeTrunk]:
        """All DHW trunk pipes, sorted by display name."""
        return sorted(self._distribution_piping_trunks.values(), key=lambda p: p.display_name)

    @property
    def dhw_distribution_piping(self) -> list[hvac.PhxPipeElement]:
        """Returns a list of ALL the DHW Piping from ALL Trunks, Branches, Twigs in the collection."""
        piping: list[hvac.PhxPipeElement] = []

        for trunk in self._distribution_piping_trunks.values():
            piping.append(trunk.pipe_element)
            for branch in trunk.branches:
                piping.append(branch.pipe_element)
                for fixture in branch.fixtures:
                    piping.append(fixture)

        return piping

    @property
    def dhw_distribution_piping_segments(self) -> list[hvac.PhxPipeSegment]:
        """Returns a list of ALL the DHW Piping Segments from ALL Trunks, Branches, Twigs in the collection."""
        pipe_segments: list[hvac.PhxPipeSegment] = []

        for trunk in self._distribution_piping_trunks.values():
            pipe_segments.extend(trunk.pipe_element.segments)
            for branch in trunk.branches:
                pipe_segments.extend(branch.pipe_element.segments)
                for fixture in branch.fixtures:
                    pipe_segments.extend(fixture.segments)

        return pipe_segments

    @property
    def dhw_distribution_piping_segments_by_diam(self) -> list[list[hvac.PhxPipeSegment]]:
        """Returns a list of the DHW branch-piping segments, grouped by diameter."""
        # -- Group piping segments by diameter
        d: dict[float, list[hvac.PhxPipeSegment]] = defaultdict(list)
        for pipe_segment in self.dhw_distribution_piping_segments:
            d[pipe_segment.diameter_m].append(pipe_segment)

        return list(d.values())

    @property
    def dhw_recirc_piping(self) -> list[hvac.PhxPipeElement]:
        """Returns a list of all the DHW recirculation-piping in the collection."""
        return list(self._distribution_piping_recirc.values())

    @property
    def dhw_recirc_piping_segments_by_diam(self) -> list[list[hvac.PhxPipeSegment]]:
        """Returns a list of the DHW recirculation-piping segments, grouped by diameter."""
        # -- Group piping segments by diameter
        d: dict[float, list[hvac.PhxPipeSegment]] = defaultdict(list)
        for pipe in self.dhw_recirc_piping:
            for segment in pipe.segments:
                d[segment.diameter_m].append(segment)

        return list(d.values())

    @property
    def dhw_recirc_total_length_m(self) -> float:
        """Total length of all DHW recirculation piping (m)."""
        return sum(_.length_m for _ in self.dhw_recirc_piping)

    @property
    def dhw_recirc_weighted_heat_loss_coeff(self) -> float | None:
        """Return a length-weighted average pipe heat-loss coefficient."""
        if not self.dhw_recirc_total_length_m:
            return None

        weighted_total = 0.0
        for phx_pipe_element in self.dhw_recirc_piping:
            weighted_total += phx_pipe_element.weighted_pipe_heat_loss_coefficient * phx_pipe_element.length_m
        return weighted_total / self.dhw_recirc_total_length_m

    @property
    def dhw_distribution_total_length_m(self) -> float:
        """Total length of all DHW distribution piping segments (m)."""
        return sum(_.length_m for _ in self.dhw_distribution_piping_segments)

    @property
    def dhw_distribution_weighted_diameter_mm(self) -> float | None:
        """Return a length-weighted average diameter for the trunk/branch/twig piping."""
        if not self.dhw_distribution_total_length_m:
            return None

        weighted_total = 0.0
        for phx_pipe_element in self.dhw_distribution_piping:
            weighted_total += phx_pipe_element.weighted_diameter_mm * phx_pipe_element.length_m
        return weighted_total / self.dhw_distribution_total_length_m

    @property
    def dhw_distribution_source_to_tap_length_m(self) -> float:
        """The Phius source-to-tap length (m): one run from each Trunk's start to each tap.

        Each twig adds its Trunk + Branch + twig length; a Branch with no twigs, or a Trunk
        with no Branches, counts as one tap at its end. Each Trunk's sum is multiplied by
        its `multiplier`.
        """
        total = 0.0
        for trunk in self._distribution_piping_trunks.values():
            trunk_length = trunk.pipe_element.length_m
            trunk_total = 0.0 if trunk.branches else trunk_length
            for branch in trunk.branches:
                to_branch_end = trunk_length + branch.pipe_element.length_m
                if not branch.fixtures:
                    trunk_total += to_branch_end
                for twig in branch.fixtures:
                    trunk_total += to_branch_end + twig.length_m
            total += trunk_total * trunk.multiplier
        return total

    @property
    def dhw_individual_pipes_length_m(self) -> float:
        """The individual pipes length (m) written to WUFI and METr.

        Under Simplified Individual Pipes (method 1): the explicit length, else the
        source-to-tap length. Any other method: the total drawn distribution length.
        """
        params = self._distribution_hw_recirculation_params
        if params.calc_method != PhxHotWaterPipingCalcMethod.SIMPLIFIED_INDIVIDUAL_PIPES:
            return self.dhw_distribution_total_length_m
        if params.individual_pipes_length_m is not None:
            return params.individual_pipes_length_m
        return self.dhw_distribution_source_to_tap_length_m

    @property
    def dhw_individual_pipes_diameter_mm(self) -> float | None:
        """The individual pipes diameter (mm) written to WUFI and METr.

        Under Simplified Individual Pipes (method 1): the exterior diameter, the nominal
        size (explicit, else the length-weighted drawn diameter) plus 1/8 in. Any other
        method: the length-weighted drawn diameter. None when there is nothing to size from.
        """
        params = self._distribution_hw_recirculation_params
        if params.calc_method != PhxHotWaterPipingCalcMethod.SIMPLIFIED_INDIVIDUAL_PIPES:
            return self.dhw_distribution_weighted_diameter_mm
        nominal_mm = params.individual_pipes_diameter_mm
        if nominal_mm is None:
            nominal_mm = self.dhw_distribution_weighted_diameter_mm
        if nominal_mm is None:
            return None
        return nominal_mm + NOMINAL_TO_EXTERIOR_PIPE_DIAMETER_MM

    # -------------------------------------------------------------------------
    #  -- Distribution Ducting

    def add_vent_ducting(self, _d: hvac.PhxDuctElement) -> None:
        """Add a ventilation duct element to the system.

        A duct is keyed by its (first) ventilation unit and its identifier: two units may each
        own a copy of one source duct (a duct reused on two systems). Raises ValueError if a
        different duct already uses the identifier on any of the same units, rather than
        silently replacing it.
        """
        for existing in self._distribution_ducting.values():
            if existing is _d or existing.identifier != _d.identifier:
                continue
            for vent_unit_id in _d.assigned_vent_unit_ids:
                if vent_unit_id in existing.assigned_vent_unit_ids:
                    raise ModelRefusedError(
                        f"Two ventilation ducts on ventilation unit {vent_unit_id} share the identifier "
                        f"'{_d.identifier}' ('{existing.display_name}' and '{_d.display_name}'). Give each Duct "
                        "Element its own identifier."
                    )
        self._distribution_ducting[(_d.vent_unit_id, _d.identifier)] = _d

    @property
    def vent_ducting(self) -> list[hvac.PhxDuctElement]:
        """Returns a list of all the Vent. Ducting in the collection."""
        return list(self._distribution_ducting.values())
