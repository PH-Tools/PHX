# -*- Python Version: 3.10 -*-

"""Exhaust devices (kitchen hoods, dryers, user-defined) as PHPP ventilation units.

PHPP has no input for an exhaust device. PHI enters a kitchen hood as a ventilation unit with 0 % heat
recovery (PHPP 10 manual, section 21.1.6 and table 14), and PHX does so for every exhaust device.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from functools import partial

from PHX.model import hvac
from PHX.model.enums.hvac import PhxExhaustVentType
from PHX.PHPP.phpp_localization import shape_model
from PHX.xl import xl_data

# -- Wh/m3. PHI's value for a standard hood. The energy use of a dryer already includes its fan.
ASSUMED_FAN_EFFICIENCY = {
    PhxExhaustVentType.KITCHEN_HOOD: 0.30,
    PhxExhaustVentType.USER_DEFINED: 0.30,
    PhxExhaustVentType.DRYER: 0.0,
}

# -- Minutes per year of one device with no run time in the model: PHI's 0.5 h/day for a hood. The others have no such value.
ASSUMED_RUN_TIME = {PhxExhaustVentType.KITCHEN_HOOD: 0.5 * 60 * 365}

_NAME_OF_AN_UNNAMED_DEVICE = {
    PhxExhaustVentType.KITCHEN_HOOD: "Kitchen hood",
    PhxExhaustVentType.USER_DEFINED: "Exhaust fan",
    PhxExhaustVentType.DRYER: "Dryer",
}

# -- PHPP leaves out the heat recovery of the whole building if a unit has fewer duct rows than this.
DUCT_ROWS_PER_UNIT = 2

# -- 'Addl vent' has columns to assign a duct to this many units, also if the user adds unit rows.
MAX_UNITS_WITH_DUCTS = 10

# -- Every blank PHPP has this many duct rows. Users can only add rows.
MIN_DUCT_ROWS = 20


@dataclass(frozen=True)
class ExhaustVentUnit:
    """One or more identical exhaust devices, as one PHPP ventilation unit.

    Attributes:
        display_name (str): The name of the unit.
        quantity (int): The number of devices.
        flow_m3h (float): The airflow of one device while it runs.
        hours_per_day (float): The run time of one device, on average over the year.
        params (hvac.PhxDeviceVentilatorParams): The performance values PHPP needs for the unit.
        names_with_assumed_run_time (tuple[str, ...]): The devices of the unit with no run time in the model.
    """

    display_name: str
    quantity: int
    flow_m3h: float
    hours_per_day: float
    params: hvac.PhxDeviceVentilatorParams
    names_with_assumed_run_time: tuple[str, ...] = ()

    def __str__(self) -> str:
        return (
            f"{self.display_name} ({self.quantity} x {self.flow_m3h:.1f} m3/h, {self.hours_per_day:.2f} h/day, "
            f"{self.params.electric_efficiency:.2f} Wh/m3)"
        )


def device_name(_device: hvac.AnyPhxExhaustVent) -> str:
    """Return the name of a device, or its type if it has none. PHPP leaves out a row without a name."""
    name = str(_device.display_name or "").strip()
    if not name or name.startswith("_unnamed_"):
        return _NAME_OF_AN_UNNAMED_DEVICE[_device.params.exhaust_type]
    return name


def _flow_of_one_device(_device: hvac.AnyPhxExhaustVent) -> float:
    """Return the airflow (m3/h) of one device. A user-defined record has the airflow of all of its devices."""
    if _device.params.exhaust_type == PhxExhaustVentType.USER_DEFINED:
        return _device.params.exhaust_flow_rate_m3h / _device.quantity
    return _device.params.exhaust_flow_rate_m3h


def _gets_assumed_run_time(_device: hvac.AnyPhxExhaustVent) -> bool:
    """Return True if the model has no run time for the device (0), and PHX has a value for its type."""
    return _device.params.annual_runtime_minutes == 0 and _device.params.exhaust_type in ASSUMED_RUN_TIME


def _run_time(_device: hvac.AnyPhxExhaustVent) -> float:
    """Return the run time (minutes per year) of one device, or the assumed one."""
    if _gets_assumed_run_time(_device):
        return ASSUMED_RUN_TIME[_device.params.exhaust_type]
    return _device.params.annual_runtime_minutes


def moves_air(_device: hvac.AnyPhxExhaustVent) -> bool:
    """Return True if the device has an airflow and a run time, which can be an assumed one.

    A unit with a design airflow and no average airflow makes PHPP leave out the heat recovery of the whole building.
    """
    return _device.params.exhaust_flow_rate_m3h > 0 and _run_time(_device) > 0


def create_exhaust_units(_devices: Iterable[hvac.AnyPhxExhaustVent]) -> list[ExhaustVentUnit]:
    """Return one unit for each distinct device: devices of one type, airflow and run time are one unit."""
    groups: dict[tuple, list[hvac.AnyPhxExhaustVent]] = defaultdict(list)
    for device in _devices:
        flow, minutes = _flow_of_one_device(device), _run_time(device)
        groups[device.params.exhaust_type, round(flow, 3), round(minutes, 3)].append(device)

    units: list[ExhaustVentUnit] = []
    for (exhaust_type, _, _), devices in groups.items():
        first_name, *other_names = dict.fromkeys(device_name(device) for device in devices)
        params = hvac.PhxDeviceVentilatorParams()
        params.electric_efficiency = ASSUMED_FAN_EFFICIENCY[exhaust_type]
        params.frost_protection_reqd = False
        units.append(
            ExhaustVentUnit(
                display_name=f"{first_name} + {len(other_names)} more" if other_names else first_name,
                quantity=sum(device.quantity for device in devices),
                flow_m3h=_flow_of_one_device(devices[0]),
                hours_per_day=min(_run_time(devices[0]) / 60 / 365, 24.0),
                params=params,
                names_with_assumed_run_time=tuple(
                    dict.fromkeys(device_name(device) for device in devices if _gets_assumed_run_time(device))
                ),
            )
        )
    return units


@dataclass(slots=True)
class ExhaustDuctRow:
    """An 'Additional Vent' duct row with a quantity of 0 and no duct, only the marks of the exhaust units.

    PHPP does not calculate a unit with fewer than two duct rows. A row without a duct adds no heat loss.
    Every unit after the ventilators is marked, so an exhaust unit that an earlier, longer export left on the
    worksheet keeps its marks. A mark for a row with no unit does nothing. The row writes all of its inputs, so
    nothing of an earlier duct is left in it.
    """

    shape: shape_model.AddnlVent
    first_unit_number: int

    def create_xl_items(self, _sheet_name: str, _row_num: int) -> list[xl_data.XlItem]:
        """Build the Excel items for the row."""
        inputs = self.shape.ducts.inputs
        marked = {f"duct_assign_{number}" for number in range(self.first_unit_number, MAX_UNITS_WITH_DUCTS + 1)}
        XLItemDuct = partial(xl_data.XlItem, _sheet_name)
        return [
            XLItemDuct(
                f"{getattr(inputs, name).column}{_row_num}",
                0 if name == "quantity" else 1 if name in marked else None,
            )
            for name in type(inputs).model_fields
        ]
