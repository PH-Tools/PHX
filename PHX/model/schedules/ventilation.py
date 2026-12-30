# -*- Python Version: 3.10 -*-

"""PHX Fresh-Air Ventilation Utilization Schedule."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import ClassVar

from PHX.model.identity import IdentityNamespaces, allocate_identity

# -- Decimal places of the hours and speeds of a ventilation Utilization Pattern in WUFI XML and METr JSON.
VENT_PATTERN_DECIMALS = 2


@dataclass
class Vent_OperatingPeriod:
    """A single ventilation operating period with duration and fan speed.

    Represents one time block within a ventilation schedule at a specific
    fraction of peak design airflow.

    Attributes:
        period_operating_hours (float): Duration of this operating period in hours
            per day. Default: 0.0.
        period_operation_speed (float): Fan speed as a fraction of peak design
            airflow (0.0-1.0). Default: 0.0.
    """

    period_operating_hours: float = 0.0  # hours/period
    period_operation_speed: float = 0.0  # % of peak design airflow

    def __eq__(self, other: Vent_OperatingPeriod) -> bool:
        if abs(self.period_operating_hours - other.period_operating_hours) > 0.01:
            return False
        return not abs(self.period_operation_speed - other.period_operation_speed) > 0.01

    def __add__(self, other: Vent_OperatingPeriod) -> Vent_OperatingPeriod:
        new_period = Vent_OperatingPeriod()
        new_period.period_operating_hours = (self.period_operating_hours + other.period_operating_hours) / 2
        new_period.period_operation_speed = (self.period_operation_speed + other.period_operation_speed) / 2
        return new_period


@dataclass
class Vent_UtilPeriods:
    """Collection of four ventilation operating periods at descending speed levels.

    PH ventilation schedules subdivide each day into four speed tiers
    (high, standard, basic, minimum) whose operating hours should sum
    to the total daily ventilation hours.

    Attributes:
        high (Vent_OperatingPeriod): High-speed operating period.
            Default: empty Vent_OperatingPeriod.
        standard (Vent_OperatingPeriod): Standard-speed operating period.
            Default: empty Vent_OperatingPeriod.
        basic (Vent_OperatingPeriod): Basic (reduced) speed operating period.
            Default: empty Vent_OperatingPeriod.
        minimum (Vent_OperatingPeriod): Minimum-speed operating period.
            Default: empty Vent_OperatingPeriod.
    """

    high: Vent_OperatingPeriod = field(default_factory=Vent_OperatingPeriod)
    standard: Vent_OperatingPeriod = field(default_factory=Vent_OperatingPeriod)
    basic: Vent_OperatingPeriod = field(default_factory=Vent_OperatingPeriod)
    minimum: Vent_OperatingPeriod = field(default_factory=Vent_OperatingPeriod)

    def __eq__(self, other: Vent_UtilPeriods) -> bool:
        if self.high != other.high:
            return False
        if self.standard != other.standard:
            return False
        if self.basic != other.basic:
            return False
        return self.minimum == other.minimum

    @property
    def values(self) -> tuple[float, ...]:
        """The speeds and then the hours of the four periods, from high to minimum."""
        periods = (self.high, self.standard, self.basic, self.minimum)
        return tuple(p.period_operation_speed for p in periods) + tuple(p.period_operating_hours for p in periods)

    @property
    def exported_values(self) -> tuple[float, ...]:
        """The speeds and the hours as WUFI XML and METr JSON write them."""
        return tuple(round(float(value), VENT_PATTERN_DECIMALS) for value in self.values)

    def __add__(self, other: Vent_UtilPeriods) -> Vent_UtilPeriods:
        new_periods = Vent_UtilPeriods()
        new_periods.high = self.high + other.high
        new_periods.standard = self.standard + other.standard
        new_periods.basic = self.basic + other.basic
        new_periods.minimum = self.minimum + other.minimum
        return new_periods

    def force_max_hours(self, _max_hours: float = 24.0, _tol: int = 2) -> None:
        """Round the periods and give high speed the rest, so that together they are the maximum hours.

        The exporters write each period with this precision, so the rounded hours are stored. If the
        rounded lower periods are one step (0.01 h) over the maximum, which rounding alone can cause,
        the longest of them gives up that step and high speed gets 0.

        Lower periods that are further over the maximum are wrong input, and give high speed a negative
        number of hours. The HBJSON conversion refuses them first ('check_ph_style_ventilation_hours').

        Arguments:
        ----------
            * _max_hours (float): Total daily hours of the four periods. Default: 24.0.
            * _tol (int): Rounding precision (decimal places). Default: 2.
        """
        lower_periods = (self.standard, self.basic, self.minimum)
        for period in lower_periods:
            period.period_operating_hours = round(period.period_operating_hours, _tol)

        remainder = round(_max_hours - sum(p.period_operating_hours for p in lower_periods), _tol)
        if -(10**-_tol) <= remainder <= 0:  # -- Three roundings add 0.015 at most, which is one step of 0.01
            longest = max(lower_periods, key=lambda p: p.period_operating_hours)
            longest.period_operating_hours = round(longest.period_operating_hours + remainder, _tol)
            remainder = 0.0
        self.high.period_operating_hours = remainder


@dataclass
class PhxScheduleVentilation:
    """Fresh-air ventilation utilization schedule with multi-speed operating periods.

    Defines the weekly and annual operating pattern for mechanical ventilation,
    including four speed-tier operating periods (high/standard/basic/minimum)
    and a holiday adjustment.

    Attributes:
        id_num (int): Auto-incremented instance counter, assigned in __post_init__.
        name (str): Human-readable schedule name. Default: "__unnamed_vent_schedule__".
        identifier (uuid.UUID | str): Unique identifier. Default: auto-generated UUID4.
        operating_hours (float): Daily ventilation operating hours. Default: 24.0.
        operating_days (float): Ventilation operating days per week. Default: 7.0.
        operating_weeks (float): Ventilation operating weeks per year. Default: 52.0.
        operating_periods (Vent_UtilPeriods): The four speed-tier operating periods.
            Default: empty Vent_UtilPeriods.
        holiday_days (float): Number of non-operating holiday days per year. Default: 0.0.
    """

    _count: ClassVar[int] = 0

    id_num: int = field(init=False, default=0)
    name: str = "__unnamed_vent_schedule__"
    identifier: uuid.UUID | str = field(default_factory=uuid.uuid4)
    operating_hours: float = 24.0
    operating_days: float = 7.0
    operating_weeks: float = 52.0
    operating_periods: Vent_UtilPeriods = field(default_factory=Vent_UtilPeriods)
    holiday_days: float = 0.0

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.VENTILATION_PATTERNS, self.__class__)

    @property
    def exported_values(self) -> tuple[float, ...]:
        """The operating days, weeks, speeds and hours as WUFI XML and METr JSON write them."""
        return (float(self.operating_days), float(self.operating_weeks), *self.operating_periods.exported_values)

    def force_max_utilization_hours(self, _max_hours: float = 24.0, _tol: int = 2) -> None:
        """Round the periods and give high speed the rest. See 'Vent_UtilPeriods.force_max_hours'."""
        self.operating_periods.force_max_hours(_max_hours, _tol)

    def __hash__(self):
        return hash(self.identifier)
