# -*- Python Version: 3.10 -*-

"""PHX Passive House Certification Classes"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import ClassVar

from PHX.model import ground
from PHX.model.enums import phi_certification_phpp_9, phius_certification
from PHX.model.enums.building import WindExposureType
from PHX.model.enums.hvac import PhxNighttimeVentilationControl, PhxSummerBypassMode
from PHX.model.identity import IdentityNamespaces, allocate_identity

logger = logging.getLogger(__name__)

# -- PHPP and PPP have only the three "several sides exposed" classes. The other exposures get the class
# -- with the same screening level, and a user-defined exposure, which has none, gets "no screening".
WIND_PROTECTION_CLASSES: dict[WindExposureType, WindExposureType] = {
    WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING: WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING,
    WindExposureType.SEVERAL_SIDES_EXPOSED_MODERATE_SCREENING: WindExposureType.SEVERAL_SIDES_EXPOSED_MODERATE_SCREENING,
    WindExposureType.SEVERAL_SIDES_EXPOSED_HIGH_SCREENING: WindExposureType.SEVERAL_SIDES_EXPOSED_HIGH_SCREENING,
    WindExposureType.ONE_SIDE_EXPOSED_NO_SCREENING: WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING,
    WindExposureType.ONE_SIDE_EXPOSED_MODERATE_SCREENING: WindExposureType.SEVERAL_SIDES_EXPOSED_MODERATE_SCREENING,
    WindExposureType.ONE_SIDE_EXPOSED_HIGH_SCREENING: WindExposureType.SEVERAL_SIDES_EXPOSED_HIGH_SCREENING,
    WindExposureType.USER_DEFINED: WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING,
}
WIND_COEFFICIENTS_E: dict[WindExposureType, float] = {
    WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING: 0.1,
    WindExposureType.SEVERAL_SIDES_EXPOSED_MODERATE_SCREENING: 0.07,
    WindExposureType.SEVERAL_SIDES_EXPOSED_HIGH_SCREENING: 0.04,
}


@dataclass
class PhxSetpoints:
    """Indoor temperature setpoints for heating and cooling seasons.

    Attributes:
        winter (float): Heating-season indoor air temperature setpoint in deg. C. Default: 20.0.
        summer (float): Cooling-season indoor air temperature setpoint in deg. C. Default: 25.0.
        mechanical_cooling (bool): Whether the building has mechanical cooling. Default: False.
    """

    winter: float = 20.0  # deg. C
    summer: float = 25.0  # deg. C
    mechanical_cooling: bool = False

    def __eq__(self, other: PhxSetpoints) -> bool:
        TOLERANCE = 0.001
        if abs(self.winter - other.winter) > TOLERANCE:
            return False
        if abs(self.summer - other.summer) > TOLERANCE:
            return False
        return self.mechanical_cooling == other.mechanical_cooling


@dataclass
class PhxSummerVentilation:
    """Summer ventilation strategy parameters for overheating prevention.

    Configures daytime and nighttime ventilation rates, fan power, and control
    modes used in the PH energy balance summer cooling calculation.

    Attributes:
        ventilation_system_ach (float | None): Mechanical ventilation air change rate in ACH. Default: None.
        summer_bypass_mode (PhxSummerBypassMode): Summer heat-recovery mode. This is WUFI-Passive's
            ``SummerHRVHumidityRecovery`` field (WUFI UI: "Summer HRV/ERV recovery mode") and METr's
            ``sumHRec`` field; its ordinal value maps to PHPP's ``SummVent`` "HRV/ERV in summer"
            checkboxes. ``ALWAYS`` means heat recovery is always on in summer. Default: ALWAYS.
        daytime_extract_system_ach (float): Daytime exhaust ventilation air change rate in ACH. Default: 0.0.
        daytime_extract_system_fan_power_wh_m3 (float): Daytime exhaust fan specific power in Wh/m3.
            Default: 0.0.
        daytime_window_ach (float): Daytime natural ventilation via windows in ACH. Default: 0.0.
        nighttime_extract_system_ach (float): Nighttime exhaust ventilation air change rate in ACH.
            Default: 0.0.
        nighttime_extract_system_fan_power_wh_m3 (float): Nighttime exhaust fan specific power in Wh/m3.
            Default: 0.0.
        nighttime_extract_system_heat_fraction (float): Fraction of nighttime exhaust heat recovered.
            Default: 0.0.
        nighttime_extract_system_control (PhxNighttimeVentilationControl): Nighttime ventilation control
            strategy. Default: TEMPERATURE_CONTROLLED.
        nighttime_window_ach (float): Nighttime natural ventilation via windows in ACH. Default: 0.0.
        nighttime_minimum_indoor_temp_C (float): Minimum indoor temperature threshold for nighttime
            ventilation in deg. C. Default: 0.0.
    """

    ventilation_system_ach: float | None = None
    summer_bypass_mode: PhxSummerBypassMode = PhxSummerBypassMode.ALWAYS
    daytime_extract_system_ach: float = 0.0
    daytime_extract_system_fan_power_wh_m3: float = 0.0
    daytime_window_ach: float = 0.0
    nighttime_extract_system_ach: float = 0.0
    nighttime_extract_system_fan_power_wh_m3: float = 0.0
    nighttime_extract_system_heat_fraction: float = 0.0
    nighttime_extract_system_control: PhxNighttimeVentilationControl = (
        PhxNighttimeVentilationControl.TEMPERATURE_CONTROLLED
    )
    nighttime_window_ach: float = 0.0
    nighttime_minimum_indoor_temp_C: float = 0.0

    def __eq__(self, other: PhxSummerVentilation) -> bool:
        TOLERANCE = 0.001
        if not isinstance(other, PhxSummerVentilation):
            return NotImplemented
        if self.ventilation_system_ach is None and other.ventilation_system_ach is None:
            pass
        elif (
            self.ventilation_system_ach is None
            or other.ventilation_system_ach is None
            or abs(self.ventilation_system_ach - other.ventilation_system_ach) > TOLERANCE
        ):
            return False
        if self.summer_bypass_mode != other.summer_bypass_mode:
            return False
        if abs(self.daytime_extract_system_ach - other.daytime_extract_system_ach) > TOLERANCE:
            return False
        if abs(self.daytime_extract_system_fan_power_wh_m3 - other.daytime_extract_system_fan_power_wh_m3) > TOLERANCE:
            return False
        if abs(self.daytime_window_ach - other.daytime_window_ach) > TOLERANCE:
            return False
        if abs(self.nighttime_extract_system_ach - other.nighttime_extract_system_ach) > TOLERANCE:
            return False
        if (
            abs(self.nighttime_extract_system_fan_power_wh_m3 - other.nighttime_extract_system_fan_power_wh_m3)
            > TOLERANCE
        ):
            return False
        if abs(self.nighttime_extract_system_heat_fraction - other.nighttime_extract_system_heat_fraction) > TOLERANCE:
            return False
        if self.nighttime_extract_system_control != other.nighttime_extract_system_control:
            return False
        if abs(self.nighttime_window_ach - other.nighttime_window_ach) > TOLERANCE:
            return False
        return not abs(self.nighttime_minimum_indoor_temp_C - other.nighttime_minimum_indoor_temp_C) > TOLERANCE


@dataclass
class PhxPhBuildingData:
    """General building-level data used by both PHI and Phius certification paths.

    Stores airtightness metrics, occupancy parameters, setpoints, mechanical room
    conditions, foundation elements, wind exposure, and summer ventilation strategy.

    Attributes:
        id_num (int): Auto-incrementing instance identifier (set in __post_init__).
        num_of_units (int | None): Number of dwelling units in the building. Default: 1.
        num_of_floors (int | None): Total full-height floors. Default: 1.
        occupancy_setting_method (int): Occupancy calculation method (1=Standard, 2=Design). Default: 2.
        airtightness_q50 (float): Envelope airtightness at 50 Pa in m3/(hr-m2). Default: 1.0.
        airtightness_n50 (float): Volume-based airtightness at 50 Pa in ACH. Default: 1.0.
        wind_coefficient_f (float): Wind shielding coefficient f for infiltration calculation. Default: 15.
        setpoints (PhxSetpoints): Indoor temperature setpoints for heating and cooling. Default: PhxSetpoints().
        mech_room_temp (float): Mechanical room temperature in deg. C. Default: 20.0.
        non_combustible_materials (bool): Whether the building uses only non-combustible materials.
            Default: False.
        foundations (list[PhxFoundation]): Collection of foundation elements for ground heat loss.
            Default: [].
        building_exposure_type (WindExposureType): Wind exposure classification for infiltration.
            Default: SEVERAL_SIDES_EXPOSED_NO_SCREENING.
        summer_ventilation (PhxSummerVentilation): Summer ventilation strategy configuration.
            Default: PhxSummerVentilation().
    """

    _count: ClassVar[int] = 0
    id_num: int = field(init=False, default=0)

    num_of_units: int | None = 1
    num_of_floors: int | None = 1
    occupancy_setting_method: int = 2  # Design
    airtightness_q50: float = 1.0  # m3/hr-m2-envelope
    airtightness_n50: float = 1.0  # ach
    wind_coefficient_f: float = 15
    setpoints: PhxSetpoints = field(default_factory=PhxSetpoints)
    mech_room_temp: float = 20.0
    non_combustible_materials: bool = False
    foundations: list[ground.PhxFoundation] = field(default_factory=list)
    building_exposure_type: WindExposureType = WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING
    summer_ventilation: PhxSummerVentilation = field(default_factory=PhxSummerVentilation)

    def __post_init__(self) -> None:
        self.id_num = allocate_identity(IdentityNamespaces.PH_BUILDING_DATA, self.__class__)

    def add_foundation(self, _input: ground.PhxFoundation | None) -> None:
        """Append a foundation element to this building's foundation collection.

        Arguments:
        ----------
            * _input (PhxFoundation | None): The foundation to add. None values are ignored.

        Returns:
        --------
            * None
        """
        if not _input:
            return
        self.foundations.append(_input)

    def __eq__(self, other: PhxPhBuildingData) -> bool:
        TOLERANCE = 0.001
        if self.num_of_units != other.num_of_units:
            return False
        if self.num_of_floors != other.num_of_floors:
            return False
        if self.occupancy_setting_method != other.occupancy_setting_method:
            return False
        if abs(self.airtightness_q50 - other.airtightness_q50) > TOLERANCE:
            return False
        if abs(self.airtightness_n50 - other.airtightness_n50) > TOLERANCE:
            return False
        if abs(self.wind_coefficient_e - other.wind_coefficient_e) > TOLERANCE:
            return False
        if abs(self.wind_coefficient_f - other.wind_coefficient_f) > TOLERANCE:
            return False
        if self.setpoints != other.setpoints:
            return False
        if abs(self.mech_room_temp - other.mech_room_temp) > TOLERANCE:
            return False
        if self.non_combustible_materials != other.non_combustible_materials:
            return False
        if self.foundations != other.foundations:
            return False
        return self.summer_ventilation == other.summer_ventilation

    @property
    def wind_protection_class(self) -> WindExposureType:
        """The "several sides exposed" type that PHPP and PPP are given for this building's exposure.

        It differs from 'building_exposure_type' where those formats have no class for the exposure.
        """
        return WIND_PROTECTION_CLASSES[self.building_exposure_type]

    @property
    def wind_coefficient_e(self) -> float:
        """Wind pressure coefficient E of the wind protection class, used for infiltration due to wind pressure."""
        return WIND_COEFFICIENTS_E[self.wind_protection_class]


# -----------------------------------------------------------------------------
@dataclass
class PhxPhiusCertificationCriteria:
    """Phius certification performance target thresholds.

    Stores the annual demand and peak load limits that the building must
    meet for Phius certification.

    Attributes:
        ph_selection_target_data (int): Target data selection mode. 1 = METr's "Calculate from climate
            data", 2 = user defined (the limits below). Default: 2.
        phius_annual_heating_demand (float): Annual heating demand limit in kWh/(m2a). Default: 15.0.
        phius_annual_cooling_demand (float): Annual cooling demand limit in kWh/(m2a). Default: 15.0.
        phius_peak_heating_load (float): Peak heating load limit in W/m2. Default: 10.0.
        phius_peak_cooling_load (float): Peak cooling load limit in W/m2. Default: 10.0.
    """

    ph_selection_target_data: int = 2

    phius_annual_heating_demand: float = 15.0
    phius_annual_cooling_demand: float = 15.0
    phius_peak_heating_load: float = 10.0
    phius_peak_cooling_load: float = 10.0

    def __eq__(self, other: PhxPhiusCertificationCriteria) -> bool:
        TOLERANCE = 0.001
        if abs(self.phius_annual_heating_demand - other.phius_annual_heating_demand) > TOLERANCE:
            return False
        if abs(self.phius_annual_cooling_demand - other.phius_annual_cooling_demand) > TOLERANCE:
            return False
        if abs(self.phius_peak_heating_load - other.phius_peak_heating_load) > TOLERANCE:
            return False
        return not abs(self.phius_peak_cooling_load - other.phius_peak_cooling_load) > TOLERANCE


@dataclass
class PhxPhiusCertificationSettings:
    """Phius certification program and building classification settings.

    Attributes:
        phius_building_certification_program (PhiusCertificationProgram): Phius program version
            (e.g. CORE, ZERO). Default: PHIUS_2021_CORE.
        phius_building_category_type (PhiusCertificationBuildingCategoryType): Residential vs.
            non-residential classification. Default: RESIDENTIAL_BUILDING.
        phius_building_use_type (PhiusCertificationBuildingUseType): Building use type.
            Default: RESIDENTIAL.
        phius_building_status (PhiusCertificationBuildingStatus): Project phase status.
            Default: IN_PLANNING.
        phius_building_type (PhiusCertificationBuildingType): New construction vs. retrofit.
            Default: NEW_CONSTRUCTION.
    """

    phius_building_certification_program = phius_certification.PhiusCertificationProgram.PHIUS_2021_CORE
    phius_building_category_type = phius_certification.PhiusCertificationBuildingCategoryType.RESIDENTIAL_BUILDING
    phius_building_use_type = phius_certification.PhiusCertificationBuildingUseType.RESIDENTIAL
    phius_building_status = phius_certification.PhiusCertificationBuildingStatus.IN_PLANNING
    phius_building_type = phius_certification.PhiusCertificationBuildingType.NEW_CONSTRUCTION

    @property
    def wufi_certification_program(self) -> phius_certification.PhiusCertificationProgram:
        """The certification program for WUFI-Passive, whose list stops at Phius 2021.

        Phius 2024 CORE and ZERO fall back to the 2021 program of the same level, with a
        warning, as the Phius 2024 Certification Guidebook directs (Table 1.4.4.1.0).
        Every other program passes through.
        """
        programs = phius_certification.PhiusCertificationProgram
        wufi_program = {
            programs.PHIUS_2024_CORE: programs.PHIUS_2021_CORE,
            programs.PHIUS_2024_ZERO: programs.PHIUS_2021_ZERO,
        }.get(self.phius_building_certification_program)
        if wufi_program is None:
            return self.phius_building_certification_program

        logger.warning(
            "Certification program %s is not available in WUFI-Passive, which receives %s (%s) instead. "
            "WUFI-Passive's source energy target will not be the Phius 2024 limit.",
            self.phius_building_certification_program.name,
            wufi_program.name,
            wufi_program.value,
        )
        return wufi_program

    def __eq__(self, other: PhxPhiusCertificationSettings) -> bool:
        if self.phius_building_certification_program != other.phius_building_certification_program:
            return False
        if self.phius_building_category_type != other.phius_building_category_type:
            return False
        if self.phius_building_use_type != other.phius_building_use_type:
            return False
        if self.phius_building_status != other.phius_building_status:
            return False
        return self.phius_building_type == other.phius_building_type


@dataclass
class PhxPhiusCertification:
    """Top-level container for all Phius certification data.

    Groups the performance criteria, program settings, building-level PH data,
    and shading configuration for a Phius-certified project.

    Attributes:
        phius_certification_criteria (PhxPhiusCertificationCriteria): Performance target thresholds.
            Default: PhxPhiusCertificationCriteria().
        phius_certification_settings (PhxPhiusCertificationSettings): Program and building classification.
            Default: PhxPhiusCertificationSettings().
        ph_building_data (PhxPhBuildingData): General building data (airtightness, foundations, etc.).
            Default: PhxPhBuildingData().
        use_monthly_shading (bool): Whether to use monthly shading factors instead of annual.
            Default: True.
    """

    phius_certification_criteria: PhxPhiusCertificationCriteria = field(default_factory=PhxPhiusCertificationCriteria)
    phius_certification_settings: PhxPhiusCertificationSettings = field(default_factory=PhxPhiusCertificationSettings)

    # TODO: Refactor this out to someplace more general than inside Phius....
    ph_building_data: PhxPhBuildingData = field(default_factory=PhxPhBuildingData)
    use_monthly_shading: bool = True

    def __eq__(self, other: PhxPhiusCertification) -> bool:
        if self.phius_certification_criteria != other.phius_certification_criteria:
            return False
        if self.phius_certification_settings != other.phius_certification_settings:
            return False
        if self.ph_building_data != other.ph_building_data:
            return False
        return self.use_monthly_shading == other.use_monthly_shading


# -----------------------------------------------------------------------------
@dataclass
class PhxPhiCertificationSettings:
    """PHI (Passive House Institute) certification program settings for PHPP 9+.

    Configures the building category, use type, internal heat gains profile,
    certification class, primary energy type, and EnerPHit/retrofit settings.

    Attributes:
        phi_building_category_type (Enum): Residential vs. non-residential classification.
            Default: RESIDENTIAL_BUILDING.
        phi_building_use_type (Enum): Building use type (dwelling, office, etc.).
            Default: DWELLING.
        phi_building_ihg_type (Enum): Internal heat gains profile type. Default: STANDARD.
        phi_building_occupancy_type (Enum): Occupancy density profile. Default: STANDARD.
        phi_certification_type (Enum): Certification target (Passive House, EnerPHit, etc.).
            Default: PASSIVE_HOUSE.
        phi_certification_class (Enum): Certification class (Classic, Plus, Premium).
            Default: CLASSIC.
        phi_pe_type (Enum): Primary energy evaluation type (PER or PE). Default: PER.
        phi_enerphit_type (Enum): EnerPHit compliance method (by demand or by component).
            Default: BY_DEMAND.
        phi_retrofit_type (Enum): Retrofit classification (new building, retrofit, step-by-step).
            Default: NEW_BUILDING.
    """

    phi_building_category_type: Enum = phi_certification_phpp_9.PhiCertBuildingCategoryType.RESIDENTIAL_BUILDING
    phi_building_use_type: Enum = phi_certification_phpp_9.PhiCertBuildingUseType.DWELLING
    phi_building_ihg_type: Enum = phi_certification_phpp_9.PhiCertIHGType.STANDARD
    phi_building_occupancy_type: Enum = phi_certification_phpp_9.PhiCertOccupancyType.STANDARD

    phi_certification_type: Enum = phi_certification_phpp_9.PhiCertType.PASSIVE_HOUSE
    phi_certification_class: Enum = phi_certification_phpp_9.PhiCertClass.CLASSIC
    phi_pe_type: Enum = phi_certification_phpp_9.PhiCertificationPEType.PER
    phi_enerphit_type: Enum = phi_certification_phpp_9.PhiCertEnerPHitType.BY_DEMAND
    phi_retrofit_type: Enum = phi_certification_phpp_9.PhiCertRetrofitType.NEW_BUILDING

    def __eq__(self, other: PhxPhiCertificationSettings) -> bool:
        if self.phi_building_category_type != other.phi_building_category_type:
            return False
        if self.phi_building_use_type != other.phi_building_use_type:
            return False
        if self.phi_building_ihg_type != other.phi_building_ihg_type:
            return False
        if self.phi_building_occupancy_type != other.phi_building_occupancy_type:
            return False
        if self.phi_certification_type != other.phi_certification_type:
            return False
        if self.phi_certification_class != other.phi_certification_class:
            return False
        if self.phi_pe_type != other.phi_pe_type:
            return False
        if self.phi_enerphit_type != other.phi_enerphit_type:
            return False
        return self.phi_retrofit_type == other.phi_retrofit_type


@dataclass
class PhxPhiCertification:
    """Top-level container for PHI (Passive House Institute) certification data.

    Attributes:
        phi_certification_settings (PhxPhiCertificationSettings): PHI program and building settings.
            Default: PhxPhiCertificationSettings().
        version (int): PHPP version number (e.g. 9, 10). Default: 9.
    """

    phi_certification_settings: PhxPhiCertificationSettings = field(default_factory=PhxPhiCertificationSettings)
    version: int = 9

    def __eq__(self, other: PhxPhiCertification) -> bool:
        if self.phi_certification_settings != other.phi_certification_settings:
            return False
        return self.version == other.version
