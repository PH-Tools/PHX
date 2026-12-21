# -*- Python Version: 3.10 -*-

"""Conversion Schemas for how to write PH/HB objects to WUFI XML"""

import logging
import sys
from dataclasses import dataclass
from functools import reduce
from typing import TypeVar

from ph_units.converter import convert

from PHX.model import (
    building,
    certification,
    components,
    constructions,
    elec_equip,
    geometry,
    ground,
    hvac,
    phx_site,
    project,
    shades,
    spaces,
)
from PHX.model.enums.foundations import FoundationType
from PHX.model.enums.hvac import PhxHotWaterPipingInchDiameterType, PhxSummerBypassMode
from PHX.model.hvac import _base, renewable_devices
from PHX.model.loads.process import PhxProcessLoad
from PHX.model.schedules import occupancy, ventilation
from PHX.model.ventilation_rooms import VentilationRoom, ventilation_rooms
from PHX.to_WUFI_XML.xml_writables import XML_List, XML_Node, XML_Object, xml_writable

logger = logging.getLogger(__name__)

TOL_LEV1 = 2  # Value tolerance for rounding. ie; 9.843181919194 -> 9.84
TOL_LEV2 = 10  # Value tolerance for rounding. ie; 9.843181919194 -> 9.8431819192


# -- PROJECT ------------------------------------------------------------------


def _PhxProject(_wufi_project: project.PhxProject) -> list[xml_writable]:
    return [
        XML_Node("DataVersion", _wufi_project.data_version),
        XML_Node("UnitSystem", _wufi_project.unit_system),
        XML_Node("ProgramVersion", _wufi_project.program_version),
        XML_Node("Scope", _wufi_project.scope),
        XML_Node("DimensionsVisualizedGeometry", _wufi_project.visualized_geometry),
        XML_Object("ProjectData", _wufi_project.project_data),
        XML_List(
            "UtilisationPatternsVentilation",
            [
                XML_Object(
                    _node_name="UtilizationPatternVent",
                    _node_object=vent_pat,
                    _attr_name="index",
                    _attr_value=i,
                    _schema_name="_UtilizationPatternVent",
                )
                for i, vent_pat in enumerate(_wufi_project.utilization_patterns_ventilation)
            ],
        ),
        XML_List(
            "UtilizationPatternsPH",
            [
                XML_Object(
                    _node_name="UtilizationPattern",
                    _node_object=util_pat,
                    _attr_name="index",
                    _attr_value=i,
                    _schema_name="_UtilizationPattern",
                )
                for i, util_pat in enumerate(_wufi_project.utilization_patterns_occupancy)
            ],
        ),
        XML_List(
            "Variants",
            [XML_Object("Variant", var, "index", i) for i, var in enumerate(_wufi_project.variants)],
        ),
        XML_List(
            "Assemblies",
            [
                XML_Object("Assembly", at_id, "index", i)
                for i, at_id in enumerate(_wufi_project.assembly_types.values())
            ],
        ),
        XML_List(
            "WindowTypes",
            [
                XML_Object("WindowType", wt_id, "index", i)
                for i, wt_id in enumerate(_wufi_project.window_types.values())
            ],
        ),
        XML_List(
            "SolarProtectionTypes",
            [
                XML_Object(
                    "SolarProtectionType",
                    type_id,
                    "index",
                    i,
                    _schema_name="_PhxWindowShade",
                )
                for i, type_id in enumerate(_wufi_project.shade_types.values())
            ],
        ),
    ]


@dataclass(frozen=True)
class _VariantSystemsContext:
    collections: list[hvac.PhxMechanicalSystemCollection]
    no_summer_bypass: bool = True


@dataclass(frozen=True)
class _SystemCollectionContext:
    collection: hvac.PhxMechanicalSystemCollection
    no_summer_bypass: bool = True


@dataclass(frozen=True)
class _VentilatorExportContext:
    device: hvac.PhxDeviceVentilator
    no_summer_bypass: bool = True


@dataclass(frozen=True)
class _VentilatorParamsExportContext:
    params: hvac.PhxDeviceVentilatorParams
    no_summer_bypass: bool = True


def _PhxVariant(_variant: project.PhxVariant) -> list[xml_writable]:
    no_summer_bypass = (
        _variant.phius_cert.ph_building_data.summer_ventilation.summer_bypass_mode == PhxSummerBypassMode.ALWAYS
    )
    return [
        XML_Node("IdentNr", _variant.id_num),
        XML_Node("Name", _variant.name),
        XML_Node("Remarks", _variant.remarks),
        # XML_Node("PlugIn", _variant.plugin),
        XML_Object("Graphics_3D", _variant.graphics3D),
        XML_Object("Building", _variant.building),
        XML_Object("ClimateLocation", _variant.site),
        XML_Object("PassivehouseData", _variant.phius_cert),
        XML_Object(
            "HVAC",
            _VariantSystemsContext(_variant._mech_collections, no_summer_bypass=no_summer_bypass),
            _schema_name="_Systems",
        ),
    ]


def _Systems(
    _systems_data: list[hvac.PhxMechanicalSystemCollection] | _VariantSystemsContext,
) -> list[xml_writable]:
    if isinstance(_systems_data, _VariantSystemsContext):
        _collections = _systems_data.collections
        no_summer_bypass = _systems_data.no_summer_bypass
    else:
        _collections = _systems_data
        no_summer_bypass = True
    return [
        XML_List(
            "Systems",
            [
                XML_Object(
                    "System",
                    _SystemCollectionContext(collection, no_summer_bypass=no_summer_bypass),
                    "index",
                    i,
                    _schema_name="_PhxMechanicalSystemCollection",
                )
                for i, collection in enumerate(_collections)
            ],
        )
    ]


def _PhxDateProject(_project_data: project.PhxProjectDate) -> list[xml_writable]:
    return [
        XML_Node("Year", _project_data.year),
        XML_Node("Month", _project_data.month),
        XML_Node("Day", _project_data.day),
        XML_Node("Hour", _project_data.hour),
        XML_Node("Minutes", _project_data.minutes),
    ]


def _PhxProjectData(_project_data: project.PhxProjectData) -> list[xml_writable]:
    return [
        XML_Node("Year_Construction", _project_data.year_constructed),
        XML_Node("OwnerIsClient", _project_data.owner_is_client),
        XML_Object("Date_Project", _project_data.project_date, _schema_name="_PhxDateProject"),
        XML_Node("WhiteBackgroundPictureBuilding", _project_data.image),
        XML_Node("Customer_Name", _project_data.customer.name),
        XML_Node("Customer_Street", _project_data.customer.street),
        XML_Node("Customer_Locality", _project_data.customer.city),
        XML_Node("Customer_PostalCode", _project_data.customer.post_code),
        XML_Node("Customer_Tel", _project_data.customer.telephone),
        XML_Node("Customer_Email", _project_data.customer.email),
        XML_Node("Building_Name", _project_data.building.name),
        XML_Node("Building_Street", _project_data.building.street),
        XML_Node("Building_Locality", _project_data.building.city),
        XML_Node("Building_PostalCode", _project_data.building.post_code),
        XML_Node("Owner_Name", _project_data.owner.name),
        XML_Node("Owner_Street", _project_data.owner.street),
        XML_Node("Owner_Locality", _project_data.owner.city),
        XML_Node("Owner_PostalCode", _project_data.owner.post_code),
        XML_Node("Responsible_Name", _project_data.designer.name),
        XML_Node("Responsible_Street", _project_data.designer.street),
        XML_Node("Responsible_Locality", _project_data.designer.city),
        XML_Node("Responsible_PostalCode", _project_data.designer.post_code),
        XML_Node("Responsible_Tel", _project_data.designer.telephone),
        XML_Node("Responsible_LicenseNr", _project_data.designer.license_number),
        XML_Node("Responsible_Email", _project_data.designer.email),
    ]


# -- BUILDING -----------------------------------------------------------------


def _PhxBuilding(_b: building.PhxBuilding) -> list[xml_writable]:
    return [
        XML_List(
            "Components",
            [XML_Object("Component", c, "index", i) for i, c in enumerate(_b.all_components)],
        ),
        XML_List("Zones", [XML_Object("Zone", z, "index", i) for i, z in enumerate(_b.zones)]),
    ]


def _PhxZone(_z: building.PhxZone) -> list[xml_writable]:
    home_devices = list(_z.elec_equipment_collection.devices)
    logger.debug(
        "Serializing WUFI HomeDevice list for zone='%s': count=%s devices=%s",
        _z.display_name,
        len(home_devices),
        [f"{d.__class__.__name__}:{getattr(d, 'identifier', None)}" for d in home_devices],
    )

    return [
        XML_Node("Name", _z.display_name),
        XML_Node("KindZone", _z.zone_type.value),
        XML_Node("KindAttachedZone", _z.attached_zone_type.value),
        XML_Node("TemperatureReductionFactorUserDefined", _z.attached_zone_reduction_factor),
        XML_Node("IdentNr", _z.id_num),
        XML_List(
            "RoomsVentilation",
            [
                XML_Object("Room", room, "index", i, _schema_name="_VentilationRoom")
                for i, room in enumerate(ventilation_rooms(_z))
            ],
        ),
        XML_List(
            "LoadsPersonsPH",
            [XML_Object("LoadPerson", sp, "index", i, _schema_name="_LoadPerson") for i, sp in enumerate(_z.spaces)],
        ),
        XML_List(
            "LoadsLightingsPH",
            [
                XML_Object("LoadsLighting", sp, "index", i, _schema_name="_LoadsLighting")
                for i, sp in enumerate(_z.spaces)
            ],
        ),
        XML_List(
            "ProcessLoadsPH",
            [
                XML_Object("ProcessLoads", p, "index", i, _schema_name="_PhxProcessLoad")
                for i, p in enumerate(_z.process_loads)
            ],
        ),
        XML_Node("GrossVolume_Selection", _z.volume_gross_mode.value),
        XML_Node("GrossVolume", _z.volume_gross),
        XML_Node("NetVolume_Selection", _z.volume_net_mode.value),
        XML_Node("NetVolume", _z.volume_net),
        XML_Node("FloorArea_Selection", _z.weighted_floor_area_mode.value),
        XML_Node("FloorArea", _z.icfa_override or _z.weighted_net_floor_area),
        XML_Node("ClearanceHeight_Selection", 1),
        XML_Node("ClearanceHeight", _z.clearance_height),
        XML_Node("SpecificHeatCapacity_Selection", _z.specific_heat_capacity.value),
        XML_Node("SpecificHeatCapacity", _z.specific_heat_capacity_wh_m2k),
        XML_Node("IdentNrPH_Building", 1),
        XML_Node("OccupantQuantityUserDef", _z.occupant_quantity, "unit", "-"),
        XML_Node("NumberBedrooms", int(_z.res_number_bedrooms), "unit", "-"),
        XML_List(
            "HomeDevice",
            [
                XML_Object("Device", d, "index", i, _schema_name="_PhxElectricalDevice")
                for i, d in enumerate(home_devices)
            ],
        ),
        XML_List(
            "ExhaustVents",
            [
                XML_Object("ExhaustVent", v, "index", i, _schema_name="_PhxExhaustVentilator")
                for i, v in enumerate(_z.exhaust_ventilator_collection.devices)
            ],
        ),
        XML_List(
            "ThermalBridges",
            [
                XML_Object("ThermalBridge", tb, "index", i, _schema_name="_PhxThermalBridge")
                for i, tb in enumerate(_z.thermal_bridges)
            ],
        ),
        XML_Node("SummerNaturalVentilationDay", 0, "unit", "1/hr"),
        XML_Node("SummerNaturalVentilationNight", 0, "unit", "1/hr"),
    ]


def _PhxThermalBridge(_tb: components.PhxComponentThermalBridge) -> list[xml_writable]:
    xml_items: list[xml_writable] = [
        XML_Node("Name", _tb.display_name),
        XML_Node("Type", _tb.group_number * -1),
        XML_Node("Length", _tb.total_length),
        XML_Node("PsiValue", _tb.psi_value),
        XML_Node("IdentNrOptionalClimate", -1),
    ]
    # -- PHX-specific extension node (WUFI-Passive has no native equivalent). Only
    # -- written when flagged, so default models stay byte-identical.
    if _tb.is_interior_pipe:
        xml_items.append(XML_Node("IsInteriorPipe", _tb.is_interior_pipe))
    return xml_items


def _PhxComponentOpaque(_c: components.PhxComponentOpaque) -> list[xml_writable]:
    xml_items: list[xml_writable] = [
        XML_Node("IdentNr", _c.id_num),
        XML_Node("Name", _c.display_name),
        XML_Node("Visual", True),
        XML_Node("Type", _c.face_opacity.value),
        XML_Node("IdentNrColorI", _c.color_interior.value),
        XML_Node("IdentNrColorE", _c.color_exterior.value),
        XML_Node("InnerAttachment", _c.exposure_interior),
        XML_Node("OuterAttachment", _c.exposure_exterior.value),
        XML_Node("IdentNr_ComponentInnerSurface", _c.interior_attachment_id),
        XML_Node("IdentNrAssembly", _c.assembly_type_id_num),
        XML_Node("IdentNrWindowType", -1),
        XML_List(
            "IdentNrPolygons",
            [XML_Node("IdentNr", n, "index", i) for i, n in enumerate(_c.polygon_ids)],
        ),
    ]
    if _c.assembly.exterior_thermal_emissivity != constructions.PHPP_DEFAULT_EXTERIOR_THERMAL_EMISSIVITY:
        xml_items.append(XML_Node("EmissionExtern", _c.assembly.exterior_thermal_emissivity, "unit", "-"))
    if _c.assembly.exterior_solar_absorptance != constructions.PHPP_DEFAULT_EXTERIOR_SOLAR_ABSORPTANCE:
        xml_items.append(XML_Node("KindAbsorption", -2, "choice", "User defined"))
        xml_items.append(XML_Node("Absorption", _c.assembly.exterior_solar_absorptance, "unit", "-"))
    return xml_items


def _PhxComponentAperture(_c: components.PhxComponentAperture) -> list[xml_writable]:
    # Use the shading, if set, otherwise use the Top-Frame width
    shading_reveal_distance = _c.average_shading_d_reveal or _c.window_type.frame_top.width

    return [
        XML_Node("IdentNr", _c.id_num),
        XML_Node("Name", _c.display_name),
        XML_Node("Visual", True),
        XML_Node("Type", _c.face_opacity.value),  # <--- WUFI uses this instead of FaceType
        XML_Node("IdentNrColorI", _c.color_interior.value),
        XML_Node("IdentNrColorE", _c.color_exterior.value),
        XML_Node("InnerAttachment", _c.exposure_interior),
        XML_Node("OuterAttachment", _c.exposure_exterior.value),
        XML_Node("IdentNr_ComponentInnerSurface", _c.interior_attachment_id),
        XML_Node("IdentNrAssembly", -1),
        XML_Node("IdentNrWindowType", _c.window_type_id_num),
        XML_List(
            "IdentNrPolygons",
            [XML_Node("IdentNr", n, "index", i) for i, n in enumerate(_c.polygon_ids)],
        ),
        XML_Node("DepthWindowReveal", _c._install_depth, "unit", "m"),
        XML_Node("DistanceDaylightOpeningToReveal", shading_reveal_distance, "unit", "m"),
        XML_Node("IdentNrSolarProtection", _c.shade_type_id_num),
        XML_Node("IdentNrOverhang", -1),
        XML_Node("DefaultCorrectionShadingMonth", _c.default_monthly_shading_correction_factor),
        # XML_Node("OtherShading", _c.elements.winter_shading_factor, "unit", "-"), # TODO: Custom Shading
        # XML_Node("OtherShadingSummer", _c.elements.summer_shading_factor, "unit", "-"),
    ]


# -- CERTIFICATION ------------------------------------------------------------


def _PhxPhBuildingData(
    _phius_cert: certification.PhxPhiusCertification,
) -> list[xml_writable]:
    # alias --
    bd = _phius_cert.ph_building_data
    cert = _phius_cert.phius_certification_settings

    return [
        XML_Node("IdentNr", bd.id_num),
        XML_Node("BuildingCategory", cert.phius_building_category_type.value),
        XML_Node("OccupancyTypeResidential", cert.phius_building_use_type.value),
        XML_Node("BuildingStatus", cert.phius_building_status.value),
        XML_Node("BuildingType", cert.phius_building_type.value),
        XML_Node("OccupancySettingMethod", bd.occupancy_setting_method),
        XML_Node("NumberUnits", bd.num_of_units),
        XML_Node("CountStories", bd.num_of_floors),
        XML_Node("EnvelopeAirtightnessCoefficient", bd.airtightness_q50),
        XML_Node("SummerHRVHumidityRecovery", bd.summer_ventilation.summer_bypass_mode.value),
        XML_Node("BuildingWindExposure", bd.building_exposure_type.value),
        XML_List(
            "FoundationInterfaces",
            [
                XML_Object("FoundationInterface", f, "index", i, _schema_name="_PhxFoundation")
                for i, f in enumerate(bd.foundations)
            ],
        ),
        XML_Object(
            "InternalGainsAdditionalData",
            None,
            _schema_name="_InternalGainsAdditionalData",
        ),
        XML_Node("MechanicalRoomTemperature", bd.mech_room_temp),
        XML_Node("IndoorTemperature", bd.setpoints.winter),
        XML_Node("OverheatingTemperatureThreshold", bd.setpoints.summer),
        XML_Node("NonCombustibleMaterials", bd.non_combustible_materials),
    ]


def _InternalGainsAdditionalData(*args, **kwargs) -> list[xml_writable]:
    return [
        XML_Node("EvaporationHeatPerPerson", 15, "unit", "W"),
        XML_Node("HeatLossFluschingWC", True),
        XML_Node("QuantityWCs", 1),
        XML_Node("RoomCategory", 1),
        XML_Node("UseDefaultValuesSchool", False),
        XML_Node("MarginalPerformanceRatioDHW", None),
    ]


def _PhxPhiusCertification(
    _phius_cert: certification.PhxPhiusCertification,
) -> list[xml_writable]:
    # No idea why this is a list in Wufi? When would there ever be more than 1? whatever...
    _temp_bldg_data_list = [_phius_cert]

    return [
        XML_Node(
            "PH_CertificateCriteria",
            _phius_cert.phius_certification_settings.wufi_certification_program.value,
        ),
        XML_Node(
            "PH_SelectionTargetData",
            _phius_cert.phius_certification_criteria.ph_selection_target_data,
        ),
        XML_Node(
            "AnnualHeatingDemand",
            _phius_cert.phius_certification_criteria.phius_annual_heating_demand,
        ),
        XML_Node(
            "AnnualCoolingDemand",
            _phius_cert.phius_certification_criteria.phius_annual_cooling_demand,
        ),
        XML_Node(
            "PeakHeatingLoad",
            _phius_cert.phius_certification_criteria.phius_peak_heating_load,
        ),
        XML_Node(
            "PeakCoolingLoad",
            _phius_cert.phius_certification_criteria.phius_peak_cooling_load,
        ),
        XML_List(
            "PH_Buildings",
            [
                XML_Object("PH_Building", obj, "index", i, _schema_name="_PhxPhBuildingData")
                for i, obj in enumerate(_temp_bldg_data_list)
            ],
        ),
        XML_Node("UseWUFIMeanMonthShading", _phius_cert.use_monthly_shading),
    ]


# -- FOUNDATIONS --------------------------------------------------------------


def _PhxHeatedBasement(_f: ground.PhxHeatedBasement):
    return [
        XML_Node("FloorSlabArea_Selection", 6),  # 6=User defined
        XML_Node("FloorSlabArea", _f.floor_slab_area_m2),
        XML_Node("FloorSlabPerimeter_Selection", 6),  # 6=User defined
        XML_Node("FloorSlabPerimeter", _f.floor_slab_exposed_perimeter_m),
        XML_Node("U_ValueBasementSlab_Selection", 6),  # 6=User defined
        XML_Node("U_ValueBasementSlab", _f.floor_slab_u_value),
        XML_Node("DepthBasementBelowGroundSurface_Selection", 6),  # 6=user-defined
        XML_Node("DepthBasementBelowGroundSurface", _f.slab_depth_below_grade_m),
        # XML_Node("HeightBasementWallAboveGrade_Selection", 6), #6=user-defined
        # XML_Node("HeightBasementWallAboveGrade", _f.ab),
        XML_Node("U_ValueBasementWall_Selection", 6),  # 6=user-defined
        XML_Node("U_ValueBasementWall", _f.basement_wall_u_value),
    ]


def _PhxUnHeatedBasement(_f: ground.PhxUnHeatedBasement):
    return [
        XML_Node("DepthBasementBelowGroundSurface_Selection", 6),  # 6=User defined
        XML_Node("DepthBasementBelowGroundSurface", _f.slab_depth_below_grade_m),
        XML_Node("HeightBasementWallAboveGrade_Selection", 6),  # 6=User defined
        XML_Node("HeightBasementWallAboveGrade", _f.basement_wall_height_above_grade_m),
        XML_Node("FloorSlabArea_Selection", 6),  # 6=User defined
        XML_Node("FloorSlabArea", _f.floor_ceiling_area_m2),
        XML_Node("U_ValueBasementSlab_Selection", 6),  # 6=User defined
        XML_Node("U_ValueBasementSlab", _f.floor_slab_u_value),
        XML_Node("FloorCeilingArea_Selection", 6),  # 6=User defined
        XML_Node("FloorCeilingArea", _f.floor_ceiling_area_m2),
        XML_Node("U_ValueCeilingToUnheatedCellar_Selection", 6),  # 6=User defined
        XML_Node("U_ValueCeilingToUnheatedCellar", _f.ceiling_u_value),
        XML_Node("U_ValueBasementWall_Selection", 6),  # 6=User defined
        XML_Node("U_ValueBasementWall", _f.basement_wall_uValue_below_grade),
        XML_Node("U_ValueWallAboveGround_Selection", 6),  # 6=User defined
        XML_Node("U_ValueWallAboveGround", _f.basement_wall_uValue_above_grade),
        XML_Node("FloorSlabPerimeter_Selection", 6),  # 6=User defined
        XML_Node("FloorSlabPerimeter", _f.floor_slab_exposed_perimeter_m),
        XML_Node("BasementVolume_Selection", 6),  # 6=User defined
        XML_Node("BasementVolume", _f.basement_volume_m3),
    ]


def _PhxSlabOnGrade(_f: ground.PhxSlabOnGrade):
    # -- If the user didn't set a value, use Detect Automatically
    if _f.floor_slab_u_value is None:
        selection_type = 2  # 2=Detect Automatically
    else:
        selection_type = 6  # 6=User defined

    return [
        XML_Node("FloorSlabArea_Selection", 6),  # 6=User defined
        XML_Node("FloorSlabArea", _f.floor_slab_area_m2),
        XML_Node("U_ValueBasementSlab_Selection", selection_type),
        XML_Node("U_ValueBasementSlab", _f.floor_slab_u_value),
        XML_Node("FloorSlabPerimeter_Selection", 6),  # 6=User defined
        XML_Node("FloorSlabPerimeter", _f.floor_slab_exposed_perimeter_m),
        XML_Node("PositionPerimeterInsulation", _f._perim_insulation_position.value),
        XML_Node("PerimeterInsulationWidthDepth", _f.perim_insulation_width_or_depth_m),
        XML_Node("ConductivityPerimeterInsulation", _f.perim_insulation_conductivity),
        XML_Node("ThicknessPerimeterInsulation", _f.perim_insulation_thickness_m),
    ]


def _PhxVentedCrawlspace(_f: ground.PhxVentedCrawlspace):
    return [
        XML_Node("FloorCeilingArea_Selection", 6),  # 6=user-defined
        XML_Node("FloorCeilingArea", _f.crawlspace_floor_slab_area_m2),
        XML_Node("U_ValueCeilingToUnheatedCellar_Selection", 6),  # 6=User defined
        XML_Node("U_ValueCeilingToUnheatedCellar", _f.ceiling_above_crawlspace_u_value),
        XML_Node("FloorSlabPerimeter_Selection", 6),  # 6=User defined
        XML_Node("FloorSlabPerimeter", _f.crawlspace_floor_exposed_perimeter_m),
        XML_Node("HeightBasementWallAboveGrade_Selection", 6),  # 6=User defined
        XML_Node("HeightBasementWallAboveGrade", _f.crawlspace_wall_height_above_grade_m),
        XML_Node("U_ValueCrawlspaceFloor_Selection", 6),  # 6=user-defined
        XML_Node("U_ValueCrawlspaceFloor", _f.crawlspace_floor_u_value),
        XML_Node("CrawlspaceVentOpenings_Selection", 6),  # 6=user-defined
        XML_Node("CrawlspaceVentOpenings", _f.crawlspace_vent_opening_are_m2),
        XML_Node("U_ValueWallAboveGround_Selection", 6),  # 6=user-defined
        XML_Node("U_ValueWallAboveGround", _f.crawlspace_wall_u_value),
    ]


def _PhxFoundation(_f: ground.PhxFoundation) -> list[xml_writable]:
    common_attributes = [
        XML_Node("Name", _f.display_name),
        XML_Node("SettingFloorSlabType", _f.foundation_setting_num.value),
        XML_Node("FloorSlabType", _f.foundation_type_num.value),
    ]

    if _f.foundation_type_num == FoundationType.NONE:
        foundation_specific_attributes: list[xml_writable] = []
    else:
        foundation_schema = getattr(sys.modules[__name__], f"_{_f.__class__.__name__}")
        foundation_specific_attributes = foundation_schema(_f)

    return common_attributes + foundation_specific_attributes


# -- CLIMATE ------------------------------------------------------------------


def _PH_ClimateLocation(_phx_site: phx_site.PhxSite) -> list[xml_writable]:
    def _in_wufi_order(_factor_dict: dict) -> list[phx_site.PhxEnergyFactorAlias]:
        """Returns the PE /CO2 conversion factors in WUFI-specific order."""
        fuel_order = [
            "OIL",
            "NATURAL_GAS",
            "LPG",
            "HARD_COAL",
            "WOOD",
            "ELECTRICITY_MIX",
            "ELECTRICITY_PV",
            "HARD_COAL_CGS_70_CHP",
            "HARD_COAL_CGS_35_CHP",
            "HARD_COAL_CGS_0_CHP",
            "GAS_CGS_70_CHP",
            "GAS_CGS_35_CHP",
            "GAS_CGS_0_CHP",
            "OIL_CGS_70_CHP",
            "OIL_CGS_35_CHP",
            "OIL_CGS_0_CHP",
        ]
        return [_factor_dict[fuel_name] for fuel_name in fuel_order]

    return [
        XML_Node("Selection", _phx_site.climate.selection.value),
        XML_Node("DailyTemperatureSwingSummer", _phx_site.climate.daily_temp_swing),
        XML_Node("AverageWindSpeed", _phx_site.climate.avg_wind_speed),
        # -- Location
        XML_Node("Latitude", _phx_site.location.latitude),
        XML_Node("Longitude", _phx_site.location.longitude),
        XML_Node("HeightNNWeatherStation", _phx_site.climate.station_elevation),
        XML_Node("dUTC", _phx_site.location.hours_from_UTC),
        XML_Node("HeightNNBuilding", _phx_site.location.site_elevation),
        XML_Node("ClimateZone", _phx_site.location.climate_zone),
        # -- Ground
        XML_Node("GroundThermalConductivity", _phx_site.ground.ground_thermal_conductivity),
        XML_Node("GroundHeatCapacitiy", _phx_site.ground.ground_heat_capacity),
        XML_Node("GroundDensity", _phx_site.ground.ground_density),
        XML_Node("DepthGroundwater", _phx_site.ground.depth_groundwater),
        XML_Node("FlowRateGroundwater", _phx_site.ground.flow_rate_groundwater),
        # -- Monthly
        XML_List(
            "TemperatureMonthly",
            [XML_Node("Item", val, "index", i) for i, val in enumerate(_phx_site.climate.temperature_air)],
        ),
        XML_List(
            "DewPointTemperatureMonthly",
            [XML_Node("Item", val, "index", i) for i, val in enumerate(_phx_site.climate.temperature_dewpoint)],
        ),
        XML_List(
            "SkyTemperatureMonthly",
            [XML_Node("Item", val, "index", i) for i, val in enumerate(_phx_site.climate.temperature_sky)],
        ),
        XML_List(
            "NorthSolarRadiationMonthly",
            [XML_Node("Item", val, "index", i) for i, val in enumerate(_phx_site.climate.radiation_north)],
        ),
        XML_List(
            "EastSolarRadiationMonthly",
            [XML_Node("Item", val, "index", i) for i, val in enumerate(_phx_site.climate.radiation_east)],
        ),
        XML_List(
            "SouthSolarRadiationMonthly",
            [XML_Node("Item", val, "index", i) for i, val in enumerate(_phx_site.climate.radiation_south)],
        ),
        XML_List(
            "WestSolarRadiationMonthly",
            [XML_Node("Item", val, "index", i) for i, val in enumerate(_phx_site.climate.radiation_west)],
        ),
        XML_List(
            "GlobalSolarRadiationMonthly",
            [XML_Node("Item", val, "index", i) for i, val in enumerate(_phx_site.climate.radiation_global)],
        ),
        # -- Peak Load Values
        XML_Node("TemperatureHeating1", _phx_site.climate.peak_heating_1.temperature_air),
        XML_Node(
            "NorthSolarRadiationHeating1",
            _phx_site.climate.peak_heating_1.radiation_north,
        ),
        XML_Node("EastSolarRadiationHeating1", _phx_site.climate.peak_heating_1.radiation_east),
        XML_Node(
            "SouthSolarRadiationHeating1",
            _phx_site.climate.peak_heating_1.radiation_south,
        ),
        XML_Node("WestSolarRadiationHeating1", _phx_site.climate.peak_heating_1.radiation_west),
        XML_Node(
            "GlobalSolarRadiationHeating1",
            _phx_site.climate.peak_heating_1.radiation_global,
        ),
        XML_Node("TemperatureHeating2", _phx_site.climate.peak_heating_2.temperature_air),
        XML_Node(
            "NorthSolarRadiationHeating2",
            _phx_site.climate.peak_heating_2.radiation_north,
        ),
        XML_Node("EastSolarRadiationHeating2", _phx_site.climate.peak_heating_2.radiation_east),
        XML_Node(
            "SouthSolarRadiationHeating2",
            _phx_site.climate.peak_heating_2.radiation_south,
        ),
        XML_Node("WestSolarRadiationHeating2", _phx_site.climate.peak_heating_2.radiation_west),
        XML_Node(
            "GlobalSolarRadiationHeating2",
            _phx_site.climate.peak_heating_2.radiation_global,
        ),
        XML_Node("TemperatureCooling", _phx_site.climate.peak_cooling_1.temperature_air),
        XML_Node("NorthSolarRadiationCooling", _phx_site.climate.peak_cooling_1.radiation_north),
        XML_Node("EastSolarRadiationCooling", _phx_site.climate.peak_cooling_1.radiation_east),
        XML_Node("SouthSolarRadiationCooling", _phx_site.climate.peak_cooling_1.radiation_south),
        XML_Node("WestSolarRadiationCooling", _phx_site.climate.peak_cooling_1.radiation_west),
        XML_Node(
            "GlobalSolarRadiationCooling",
            _phx_site.climate.peak_cooling_1.radiation_global,
        ),
        XML_Node("TemperatureCooling2", _phx_site.climate.peak_cooling_2.temperature_air),
        XML_Node(
            "NorthSolarRadiationCooling2",
            _phx_site.climate.peak_cooling_2.radiation_north,
        ),
        XML_Node("EastSolarRadiationCooling2", _phx_site.climate.peak_cooling_2.radiation_east),
        XML_Node(
            "SouthSolarRadiationCooling2",
            _phx_site.climate.peak_cooling_2.radiation_south,
        ),
        XML_Node("WestSolarRadiationCooling2", _phx_site.climate.peak_cooling_2.radiation_west),
        XML_Node(
            "GlobalSolarRadiationCooling2",
            _phx_site.climate.peak_cooling_2.radiation_global,
        ),
        XML_Node("SelectionPECO2Factor", _phx_site.energy_factors.selection_pe_co2_factor.value),
        XML_List(
            "PEFactorsUserDef",
            [
                XML_Node(f"PEF{i}", factor.value, "unit", factor.unit)
                for i, factor in enumerate(_in_wufi_order(_phx_site.energy_factors.pe_factors))
            ],
        ),
        XML_List(
            "CO2FactorsUserDef",
            [
                XML_Node(f"CO2F{i}", factor.value, "unit", factor.unit)
                for i, factor in enumerate(_in_wufi_order(_phx_site.energy_factors.co2_factors))
            ],
        ),
    ]


def _PhxSite(_phx_site: phx_site.PhxSite) -> list[xml_writable]:
    return [
        XML_Node("Selection", _phx_site.selection.value),
        # XML_Node('IDNr_DB', _climate.),
        # XML_Node('Name_DB', _climate.),
        # XML_Node('Comment_DB', _climate.),
        XML_Node("Latitude_DB", _phx_site.location.latitude, "unit", "°"),
        XML_Node("Longitude_DB", _phx_site.location.longitude, "unit", "°"),
        XML_Node("HeightNN_DB", _phx_site.location.site_elevation, "unit", "m"),
        XML_Node("dUTC_DB", _phx_site.location.hours_from_UTC),
        # XML_Node('FileName_DB', _climate.),
        # XML_Node('Type_DB', _climate.),
        # XML_Node('CatalogueNr_DB', _climate.),
        # XML_Node('MapNr_DB', _climate.),
        XML_Node("Albedo", -2, "choice", "User defined"),
        XML_Node("GroundReflShort", 0.2, "unit", "-"),
        XML_Node("GroundReflLong", 0.1, "unit", "-"),
        XML_Node("GroundEmission", 0.9, "unit", "-"),
        XML_Node("CloudIndex", 0.66, "unit", "-"),
        XML_Node("CO2concenration", 350, "unit", "mg/m³"),
        XML_Node("Unit_CO2concentration", 48, "choice", "ppmv"),
        XML_Object("PH_ClimateLocation", _phx_site, _schema_name="_PH_ClimateLocation"),
    ]


# -- GEOMETRY -----------------------------------------------------------------


def _PhxGraphics3D(_graphics3D: geometry.PhxGraphics3D) -> list[xml_writable]:
    return [
        XML_List(
            "Vertices",
            [XML_Object("Vertix", var, "index", i) for i, var in enumerate(_graphics3D.vertices)],
        ),
        XML_List(
            "Polygons",
            [
                XML_Object("Polygon", var, "index", i, _schema_name="_PhxPolygon")
                for i, var in enumerate(_graphics3D.polygons)
            ],
        ),
    ]


def _PhxPolygon(_p: geometry.PhxPolygon) -> list[xml_writable]:
    return [
        XML_Node("IdentNr", _p.id_num),
        XML_Node("NormalVectorX", round(_p.normal_vector.x, TOL_LEV2)),
        XML_Node("NormalVectorY", round(_p.normal_vector.y, TOL_LEV2)),
        XML_Node("NormalVectorZ", round(_p.normal_vector.z, TOL_LEV2)),
        XML_List(
            "IdentNrPoints",
            [XML_Node("IdentNr", v_id, "index", i) for i, v_id in enumerate(_p.vertices_id_numbers)],
        ),
        XML_List(
            "IdentNrPolygonsInside",
            [XML_Node("IdentNr", v_id, "index", i) for i, v_id in enumerate(_p.child_polygon_ids)],
        ),
    ]


def _PhxVertix(_v: geometry.PhxVertix) -> list[xml_writable]:
    return [
        XML_Node("IdentNr", _v.id_num),
        XML_Node("X", round(_v.x, TOL_LEV2)),
        XML_Node("Y", round(_v.y, TOL_LEV2)),
        XML_Node("Z", round(_v.z, TOL_LEV2)),
    ]


# -- CONSTRUCTIONS ------------------------------------------------------------


def _PhxConstructionOpaque(_a: constructions.PhxConstructionOpaque) -> list[xml_writable]:
    return [
        XML_Node("IdentNr", _a.id_num),
        XML_Node("Name", _a.display_name),
        XML_Node("Order_Layers", _a.layer_order),
        XML_Node("Grid_Kind", _a.grid_kind),
        XML_List(
            "Layers",
            [XML_Object("Layer", n, "index", i) for i, n in enumerate(_a.layers)],
        ),
        XML_List(
            "ExchangeMaterials",
            [
                XML_Object("ExchangeMaterial", n, "index", i, _schema_name="_PhxExchangeMaterial")
                for i, n in enumerate(_a.exchange_materials)
            ],
        ),
    ]


def _PhxLayer(_l: constructions.PhxLayer) -> list[xml_writable]:
    # If there is only one row, ignore it
    row_heights = [] if len(_l.divisions.row_heights) == 1 else _l.divisions.row_heights

    # if there is only one column, ignore it
    column_widths = [] if len(_l.divisions.column_widths) == 1 else _l.divisions.column_widths

    return [
        XML_Node("Thickness", _l.thickness_m),
        XML_Object("Material", _l.material),
        XML_List(
            "ExchangeDivisionHorizontal",
            [
                XML_Object("DivisionH", n, "index", i, _schema_name="_PhxLayerDivision")
                for i, n in enumerate(column_widths)
            ],
        ),
        XML_List(
            "ExchangeDivisionVertical",
            [
                XML_Object("DivisionV", n, "index", i, _schema_name="_PhxLayerDivision")
                for i, n in enumerate(row_heights)
            ],
        ),
        XML_List(
            "ExchangeMaterialIdentNrs",
            [
                XML_Object("MaterialIDNr", m, "index", i, _schema_name="_MaterialIDNr")
                for i, m in enumerate(_l.division_material_id_numbers)
            ],
        ),
    ]


def _PhxLayerDivision(_d: float) -> list[xml_writable]:
    return [
        XML_Node("Distance", _d),
        XML_Node("ExpandingContracting", 2),
    ]


def _MaterialIDNr(_id_num: int) -> list[xml_writable]:
    return [
        XML_Node("Type", 1),
        XML_Node("IdentNr_Object", _id_num),
    ]


def _PhxMaterial(_m: constructions.PhxMaterial) -> list[xml_writable]:
    return [
        XML_Node("Name", _m.display_name),
        XML_Node("ThermalConductivity", _m.conductivity),
        XML_Node("BulkDensity", _m.density),
        XML_Node("Porosity", _m.porosity),
        XML_Node("HeatCapacity", _m.heat_capacity),
        XML_Node("WaterVaporResistance", _m.water_vapor_resistance),
        XML_Node("ReferenceWaterContent", _m.reference_water),
        XML_Object("Color", _m.argb_color, _schema_name="_PhxColor"),
    ]


def _PhxColor(_c: constructions.PhxColor) -> list[xml_writable]:
    return [
        XML_Node("Alpha", _c.alpha),
        XML_Node("Red", _c.red),
        XML_Node("Green", _c.green),
        XML_Node("Blue", _c.blue),
    ]


def _PhxExchangeMaterial(_m: constructions.PhxMaterial) -> list[xml_writable]:
    return [
        XML_Node("IdentNr", _m.id_num),
        XML_Node("Name", _m.display_name),
        XML_Node("ThermalConductivity", _m.conductivity),
        XML_Node("BulkDensity", _m.density),
        XML_Node("HeatCapacity", _m.heat_capacity),
        XML_Object("Color", _m.argb_color, _schema_name="_PhxColor"),
    ]


def _PhxConstructionWindow(
    _wt: constructions.PhxConstructionWindow,
) -> list[xml_writable]:
    return [
        XML_Node("IdentNr", _wt.id_num),
        XML_Node("Name", _wt.display_name),
        XML_Node("Uw_Detailed", _wt.use_detailed_uw),
        XML_Node("GlazingFrameDetailed", _wt.use_detailed_frame),
        XML_Node("FrameFactor", _wt.frame_factor),
        XML_Node("U_Value", _wt.u_value_window),
        XML_Node("U_Value_Glazing", _wt.u_value_glass),
        XML_Node("MeanEmissivity", _wt.glass_mean_emissivity),
        XML_Node("g_Value", _wt.glass_g_value),
        XML_Node("SHGC_Hemispherical", _wt.glass_g_value),
        # --
        XML_Node("U_Value_Frame", _wt.u_value_frame),
        # --
        XML_Node("Frame_Width_Left", _wt.frame_left.width),
        XML_Node("Frame_Psi_Left", _wt.frame_left.psi_install),
        XML_Node("Frame_U_Left", _wt.frame_left.u_value),
        XML_Node("Glazing_Psi_Left", _wt.frame_left.psi_glazing),
        # --
        XML_Node("Frame_Width_Right", _wt.frame_right.width),
        XML_Node("Frame_Psi_Right", _wt.frame_right.psi_install),
        XML_Node("Frame_U_Right", _wt.frame_right.u_value),
        XML_Node("Glazing_Psi_Right", _wt.frame_right.psi_glazing),
        # --
        XML_Node("Frame_Width_Top", _wt.frame_top.width),
        XML_Node("Frame_Psi_Top", _wt.frame_top.psi_install),
        XML_Node("Frame_U_Top", _wt.frame_top.u_value),
        XML_Node("Glazing_Psi_Top", _wt.frame_top.psi_glazing),
        # --
        XML_Node("Frame_Width_Bottom", _wt.frame_bottom.width),
        XML_Node("Frame_Psi_Bottom", _wt.frame_bottom.psi_install),
        XML_Node("Frame_U_Bottom", _wt.frame_bottom.u_value),
        XML_Node("Glazing_Psi_Bottom", _wt.frame_bottom.psi_glazing),
    ]


def _PhxWindowShade(_s: shades.PhxWindowShade) -> list[xml_writable]:
    return [
        XML_Node("IdentNr", _s.id_num),
        XML_Node("Name", _s.display_name),
        XML_Node("OperationMode", _s.operation_mode),
        XML_Node("MaxRedFactorRadiation", _s.reduction_factor),
        XML_Node("ExternalEmissivity", _s.external_emissivity),
        XML_Node("EquivalentAbsorptivity", _s.absorptivity),
        XML_Node("ThermalResistanceSupplement", _s.thermal_resistance_supplement),
        XML_Node("ThermalResistanceCavity", _s.thermal_resistance_cavity),
        XML_Node("RadiationLimitValue", _s.radiation_limit),
        XML_Node("ExcludeWeekends", _s.exclude_weekends),
    ]


# -- VENTILATION --------------------------------------------------------------


def _PhxSpace(_r: spaces.PhxSpace) -> list[xml_writable]:
    return [
        XML_Node("Name", _r.display_name),
        XML_Node("Type", _r.wufi_type),
        XML_Node("IdentNrUtilizationPatternVent", _r.ventilation.schedule.id_num),
        XML_Node("IdentNrVentilationUnit", _r.vent_unit_id_num or 0),
        XML_Node("Quantity", _r.quantity),
        XML_Node("AreaRoom", _r.weighted_floor_area, "unit", "m²"),
        XML_Node("ClearRoomHeight", _r.clear_height, "unit", "m"),
        XML_Node(
            "DesignVolumeFlowRateSupply",
            round(_r.ventilation.load.flow_supply, TOL_LEV1),
            "unit",
            "m³/h",
        ),
        XML_Node(
            "DesignVolumeFlowRateExhaust",
            round(_r.ventilation.load.flow_extract, TOL_LEV1),
            "unit",
            "m³/h",
        ),
        # XML_Node('SupplyFlowRateUserDef', 'Test', "unit", "m³/h"),
        # XML_Node('ExhaustFlowRateUserDef', 'Test', "unit", "m³/h"),
        # XML_Node('DesignFlowInterzonalUserDef', 'Test', "unit", "m³/h"),
    ]


def _VentilationRoom(_room: VentilationRoom) -> list[xml_writable]:
    return [
        XML_Node("Name", _room.display_name),
        XML_Node("Type", _room.wufi_type),
        XML_Node("IdentNrUtilizationPatternVent", _room.ventilation_pattern_id_num),
        XML_Node("IdentNrVentilationUnit", _room.ventilator_id_num or 0),
        XML_Node("Quantity", _room.quantity),
        XML_Node("AreaRoom", _room.weighted_floor_area, "unit", "m²"),
        XML_Node("ClearRoomHeight", _room.clear_height, "unit", "m"),
        XML_Node("DesignVolumeFlowRateSupply", round(_room.flow_supply, TOL_LEV1), "unit", "m³/h"),
        XML_Node("DesignVolumeFlowRateExhaust", round(_room.flow_extract, TOL_LEV1), "unit", "m³/h"),
    ]


def _UtilizationPatternVent(
    _vent_sched: ventilation.PhxScheduleVentilation,
) -> list[xml_writable]:
    op_periods = _vent_sched.operating_periods
    return [
        XML_Node("Name", _vent_sched.name),
        XML_Node("IdentNr", _vent_sched.id_num),
        XML_Node("OperatingDays", _vent_sched.operating_days),
        XML_Node("OperatingWeeks", _vent_sched.operating_weeks),
        XML_Node("Maximum_DOS", round(op_periods.high.period_operating_hours, TOL_LEV1)),
        XML_Node("Maximum_PDF", round(op_periods.high.period_operation_speed, TOL_LEV1)),
        XML_Node("Standard_DOS", round(op_periods.standard.period_operating_hours, TOL_LEV1)),
        XML_Node("Standard_PDF", round(op_periods.standard.period_operation_speed, TOL_LEV1)),
        XML_Node("Basic_DOS", round(op_periods.basic.period_operating_hours, TOL_LEV1)),
        XML_Node("Basic_PDF", round(op_periods.basic.period_operation_speed, TOL_LEV1)),
        XML_Node("Minimum_DOS", round(op_periods.minimum.period_operating_hours, TOL_LEV1)),
        XML_Node("Minimum_PDF", round(op_periods.minimum.period_operation_speed, TOL_LEV1)),
    ]


# -- MECHANICAL DEVICES -------------------------------------------------------


def _PhxDeviceVentilator(_d_or_ctx: hvac.PhxDeviceVentilator | _VentilatorExportContext) -> list[xml_writable]:
    if isinstance(_d_or_ctx, _VentilatorExportContext):
        _d = _d_or_ctx.device
        no_summer_bypass = _d_or_ctx.no_summer_bypass
    else:
        _d = _d_or_ctx
        no_summer_bypass = True
    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("SystemType", _d.system_type.value),
        XML_Node("TypeDevice", _d.device_type.value),
        XML_Node("UsedFor_Heating", _d.usage_profile.space_heating),
        XML_Node("UsedFor_DHW", _d.usage_profile.dhw_heating),
        XML_Node("UsedFor_Cooling", _d.usage_profile.cooling),
        XML_Node("UsedFor_Ventilation", _d.usage_profile.ventilation),
        XML_Node("UsedFor_Humidification", _d.usage_profile.humidification),
        XML_Node("UsedFor_Dehumidification", _d.usage_profile.dehumidification),
        XML_Node("UseOptionalClimate", False),
        XML_Node("IdentNr_OptionalClimate", -1),
        XML_Node("HeatRecovery", _d.params.sensible_heat_recovery),
        XML_Node("MoistureRecovery ", _d.params.latent_heat_recovery),
        XML_Object(
            "PH_Parameters",
            _VentilatorParamsExportContext(_d.params, no_summer_bypass=no_summer_bypass),
            _schema_name="_DeviceVentilatorPhParams",
        ),
    ]


def _DeviceVentilatorPhParams(
    _p_or_ctx: hvac.PhxDeviceVentilatorParams | _VentilatorParamsExportContext,
) -> list[xml_writable]:
    if isinstance(_p_or_ctx, _VentilatorParamsExportContext):
        _p = _p_or_ctx.params
        no_summer_bypass = _p_or_ctx.no_summer_bypass
    else:
        _p = _p_or_ctx
        no_summer_bypass = True
    xml_items: list[xml_writable] = [
        XML_Node("Quantity", _p.quantity),
        XML_Node("HumidityRecoveryEfficiency", _p.latent_heat_recovery),
        XML_Node("ElectricEfficiency", _p.electric_efficiency),
        XML_Node("DefrostRequired", _p.frost_protection_reqd),
        XML_Node("FrostProtection", _p.frost_protection_reqd),
        XML_Node("TemperatureBelowDefrostUsed", int(_p.temperature_below_defrost_used)),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
        XML_Node("NoSummerBypass", no_summer_bypass),
        # XML_Node("VolumeFlowRateFrom", "unit","m³/h", _p.),
        # XML_Node("VolumeFlowRateTo", "unit","m³/h", _p.),
        # XML_Node("Maximum_VOS", _p.),
        # XML_Node("Maximum_PP", _p.),
        # XML_Node("Standard_VOS", _p.),
        # XML_Node("Standard_PP", _p.),
        # XML_Node("Basic_VOS", _p.),
        # XML_Node("Basic_PP", _p.),
        # XML_Node("Minimum_VOS", _p.),
        # XML_Node("Minimum_PP", _p.),
        # XML_Node("AuxiliaryEnergy", _p.),
        # XML_Node("AuxiliaryEnergyDHW", _p.),
    ]
    if _p.subsoil_heat_exchange_efficiency is not None:
        xml_items.append(XML_Node("SubsoilHeatExchangeEfficiency", _p.subsoil_heat_exchange_efficiency, "unit", "-"))
    if _p.preheated_intake_temperature_c is not None:
        xml_items.append(XML_Node("PreheatedIntakeTemperature", _p.preheated_intake_temperature_c, "unit", "C"))
    # -- PHX-extension node for the PHPP K12 fresh-air type. Omitted for the default
    # -- (1 = balanced) so existing WUFI models are unaffected.
    if _p.sys_type != 1:
        xml_items.append(XML_Node("SystemTypeVentilation", _p.sys_type))
    return xml_items


def _PhxExhaustVentilator(_v: hvac.AnyPhxExhaustVent) -> list[xml_writable]:
    return [
        XML_Node("Name", _v.display_name),
        XML_Node("Type", _v.params.exhaust_type.value),
        XML_Node("ExhaustVolumeFlowRate", _v.params.exhaust_flow_rate_m3h, "unit", "m³/h"),
        XML_Node("RunTimePerYear", _v.params.annual_runtime_minutes),
    ]


def _PhxSupportiveDevice(d: hvac.PhxSupportiveDevice) -> list[xml_writable]:
    return [
        XML_Node("Name", d.display_name),
        XML_Node("Type", d.device_type.value),
        XML_Node("Quantity", d.quantity),
        XML_Node("InConditionedSpace", d.params.in_conditioned_space),
        XML_Node("NormEnergyDemand", d.params.norm_energy_demand_W),
        XML_Node("PeriodOperation", d.params.annual_period_operation_khrs),
    ]


# -- Elec Heating--------------------------------------------------------------


def _PhxDeviceHeaterElec(_d: hvac.PhxHeaterElectric) -> list[xml_writable]:
    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("SystemType", _d.system_type.value),
        XML_Node("TypeDevice", _d.device_type.value),
        XML_Node("UsedFor_Heating", _d.usage_profile.space_heating),
        XML_Node("UsedFor_DHW", _d.usage_profile.dhw_heating),
        XML_Node("UsedFor_Cooling", _d.usage_profile.cooling),
        XML_Node("UsedFor_Ventilation", _d.usage_profile.ventilation),
        XML_Node("UsedFor_Humidification", _d.usage_profile.humidification),
        XML_Node("UsedFor_Dehumidification", _d.usage_profile.dehumidification),
        XML_Object("PH_Parameters", _d.params, _schema_name="_DeviceHeaterElecPhParams"),
        XML_Object("DHW_Parameters", _d, _schema_name="_DeviceHeaterElecDeviceParams"),
        XML_Object("Heating_Parameters", _d, _schema_name="_DeviceHeaterHeatingDeviceParams"),
    ]


def _DeviceHeaterElecPhParams(_p: hvac.PhxMechanicalDeviceParams) -> list[xml_writable]:
    return [
        XML_Node("AuxiliaryEnergy", _p.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.aux_energy_dhw),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
    ]


def _DeviceHeaterElecDeviceParams(_d: hvac.PhxHeaterElectric) -> list[xml_writable]:
    _d.usage_profile.space_heating_percent
    return [
        XML_Node("CoverageWithinSystem", _d.usage_profile.dhw_heating_percent),
        XML_Node("Unit", _d.unit),
        XML_Node("Selection", 1),
    ]


def _DeviceHeaterHeatingDeviceParams(_d: hvac.PhxHeaterElectric) -> list[xml_writable]:
    _d.usage_profile.space_heating_percent
    return [
        XML_Node("CoverageWithinSystem", _d.usage_profile.space_heating_percent),
        XML_Node("Unit", _d.unit),
        XML_Node("Selection", 1),
    ]


# -- Boilers ------------------------------------------------------------------


def _PhxDeviceHeaterBoiler(_d: hvac.AnyPhxHeaterBoiler) -> list[xml_writable]:
    ph_params = {
        "NATURAL_GAS": "_DeviceHeaterBoilerFossilPhParams",
        "OIL": "_DeviceHeaterBoilerFossilPhParams",
        "WOOD_LOG": "_DeviceHeaterBoilerWoodPhParams",
        "WOOD_PELLET": "_DeviceHeaterBoilerWoodPhParams",
    }
    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("SystemType", _d.system_type.value),
        XML_Node("TypeDevice", _d.device_type.value),
        XML_Node("UsedFor_Heating", _d.usage_profile.space_heating),
        XML_Node("UsedFor_DHW", _d.usage_profile.dhw_heating),
        XML_Node("UsedFor_Cooling", _d.usage_profile.cooling),
        XML_Node("UsedFor_Ventilation", _d.usage_profile.ventilation),
        XML_Node("UsedFor_Humidification", _d.usage_profile.humidification),
        XML_Node("UsedFor_Dehumidification", _d.usage_profile.dehumidification),
        XML_Object("PH_Parameters", _d.params, _schema_name=ph_params[_d.params.fuel.name]),
        XML_Object("DHW_Parameters", _d, _schema_name="_DeviceHeaterBoilerDHWParams"),
        XML_Object("Heating_Parameters", _d, _schema_name="_DeviceHeaterBoilerHeatingParams"),
    ]


def _DeviceHeaterBoilerWoodPhParams(
    _p: hvac.PhxHeaterBoilerWoodParams,
) -> list[xml_writable]:
    return [
        XML_Node("EnergySourceBoilerType", _p.fuel.value),
        XML_Node("MaximalBoilerPower", _p.rated_capacity),
        XML_Node("SolarFractionBoilerSpaceHeating", _p.solar_fraction),
        XML_Node("EfficiencyHeatGeneratorBasicCycle", _p.effic_in_basic_cycle),
        XML_Node("EfficiencyHeatGeneratorConstantOperation", _p.effic_in_const_operation),
        XML_Node("AverageFractionHeatOutputReleasedHeatingCircuit", _p.avg_frac_heat_output),
        XML_Node("TemperatureDifferencePowerOnPowerOff", _p.temp_diff_on_off),
        XML_Node("UsefulHeatOutputBasicCycl", _p.rated_capacity),
        XML_Node("AveragePowerOutputHeatGenerator", _p.rated_capacity),
        XML_Node("DemandBasicCycle", _p.demand_basic_cycle),
        XML_Node("PowerConsumptionStationarRun", _p.power_standard_run),
        XML_Node("NoTransportPellets", _p.no_transport_pellets),
        XML_Node("OnlyControl", _p.only_control),
        XML_Node("AreaMechanicalRoom", _p.area_mech_room),
        XML_Node("AuxiliaryEnergy", _p.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.aux_energy_dhw),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
    ]


def _DeviceHeaterBoilerFossilPhParams(
    _p: hvac.PhxHeaterBoilerFossilParams,
) -> list[xml_writable]:
    return [
        XML_Node("EnergySourceBoilerType", _p.fuel.value),
        XML_Node("CondensingBoiler", _p.condensing),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
        XML_Node("MaximalBoilerPower", _p.rated_capacity),
        XML_Node("BoilerEfficiency30", _p.effic_at_30_percent_load),
        XML_Node("BoilerEfficiencyNominalOutput", _p.effic_at_nominal_load),
        XML_Node("AverageReturnTemperatureMeasured30Load", _p.avg_rtrn_temp_at_30_percent_load),
        XML_Node("AverageBoilerTemperatureDesign70_55", _p.avg_temp_at_70C_55C),
        XML_Node("AverageBoilerTemperatureDesign55_45", _p.avg_temp_at_55C_45C),
        XML_Node("AverageBoilerTemperatureDesign35_28", _p.avg_temp_at_32C_28C),
        XML_Node("StandbyHeatLossBoiler70", _p.standby_loss_at_70C),
        XML_Node("SolarFractionBoilerSpaceHeating", _p.aux_energy),
        XML_Node("AuxiliaryEnergy", _p.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.aux_energy_dhw),
    ]


def _DeviceHeaterBoilerDHWParams(_d: hvac.AnyPhxHeaterBoiler) -> list[xml_writable]:
    return [
        XML_Node("CoverageWithinSystem", _d.usage_profile.dhw_heating_percent),
        XML_Node("Unit", _d.unit),
        XML_Node("Selection", 1),
    ]


def _DeviceHeaterBoilerHeatingParams(_d: hvac.AnyPhxHeaterBoiler) -> list[xml_writable]:
    return [
        XML_Node("CoverageWithinSystem", _d.usage_profile.space_heating_percent),
        XML_Node("Unit", _d.unit),
        XML_Node("Selection", 1),
    ]


# -- District Heat ------------------------------------------------------------


def _PhxDeviceHeaterDistrict(_d: hvac.PhxHeaterDistrictHeat) -> list[xml_writable]:
    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("SystemType", _d.system_type.value),
        XML_Node("TypeDevice", _d.device_type.value),
        XML_Node("UsedFor_Heating", _d.usage_profile.space_heating),
        XML_Node("UsedFor_DHW", _d.usage_profile.dhw_heating),
        XML_Node("UsedFor_Cooling", _d.usage_profile.cooling),
        XML_Node("UsedFor_Ventilation", _d.usage_profile.ventilation),
        XML_Node("UsedFor_Humidification", _d.usage_profile.humidification),
        XML_Node("UsedFor_Dehumidification", _d.usage_profile.dehumidification),
        XML_Object("DHW_Parameters", _d, _schema_name="_DeviceHeaterDistrictDeviceParams"),
        XML_Object("Heating_Parameters", _d, _schema_name="_DeviceHeaterDistrictDeviceParams"),
    ]


def _DeviceHeaterDistrictDeviceParams(
    _d: hvac.PhxHeaterDistrictHeat,
) -> list[xml_writable]:
    return [
        XML_Node("CoverageWithinSystem", _d.percent_coverage),
        XML_Node("Unit", _d.unit),
        XML_Node("Selection", 1),
    ]


# -- User Defined Heater ------------------------------------------------------


def _PhxDeviceHeaterUserDefined(_d: hvac.PhxHeaterUserDefined) -> list[xml_writable]:
    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("SystemType", _d.system_type.value),
        XML_Node("TypeDevice", _d.device_type.value),
        XML_Node("UsedFor_Heating", _d.usage_profile.space_heating),
        XML_Node("UsedFor_DHW", _d.usage_profile.dhw_heating),
        XML_Node("UsedFor_Cooling", _d.usage_profile.cooling),
        XML_Node("UsedFor_Ventilation", _d.usage_profile.ventilation),
        XML_Node("UsedFor_Humidification", _d.usage_profile.humidification),
        XML_Node("UsedFor_Dehumidification", _d.usage_profile.dehumidification),
        XML_Object("PH_Parameters", _d.params, _schema_name="_DeviceHeaterUserDefinedPhParams"),
        XML_Object("DHW_Parameters", _d, _schema_name="_DeviceHeaterElecDeviceParams"),
        XML_Object("Heating_Parameters", _d, _schema_name="_DeviceHeaterHeatingDeviceParams"),
    ]


def _DeviceHeaterUserDefinedPhParams(_p: hvac.PhxHeaterUserDefinedParams) -> list[xml_writable]:
    return [
        XML_Node("PerformanceRatioHeatGenerator", _p.performance_ratio),
        XML_Node("PrimaryEnergyFactor", _p.source_energy_factor),
        XML_Node("CO2EmissionFactor", _p.co2e_factor),
        XML_Node("AuxiliaryEnergy", _p.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.aux_energy_dhw),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
    ]


# -- Heat Pumps ---------------------------------------------------------------


def _PhxDeviceHeaterHeatPump(_d: hvac.PhxHeatPumpDevice) -> list[xml_writable]:
    param_schemas: dict[hvac.HeatPumpType, str] = {
        hvac.PhxHeatPumpAnnualParams.hp_type: "_DeviceHeaterHeatPumpPhParamsAnnual",
        hvac.PhxHeatPumpMonthlyParams.hp_type: "_DeviceHeaterHeatPumpPhParamsMonthly",
        hvac.PhxHeatPumpHotWaterParams.hp_type: "_DeviceHeaterHeatPumpPhParamsHotWater",
        hvac.PhxHeatPumpCombinedParams.hp_type: "_DeviceHeaterHeatPumpPhParamsCombined",
    }

    hp_type: hvac.HeatPumpType | None = getattr(_d.params, "hp_type", None)
    if not hp_type:
        return []

    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("SystemType", _d.system_type.value),
        XML_Node("TypeDevice", _d.device_type.value),
        XML_Node("UsedFor_Heating", _d.usage_profile.space_heating),
        XML_Node("UsedFor_DHW", _d.usage_profile.dhw_heating),
        XML_Node("UsedFor_Cooling", _d.usage_profile.cooling),
        XML_Node("UsedFor_Ventilation", _d.usage_profile.ventilation),
        XML_Node("UsedFor_Humidification", _d.usage_profile.humidification),
        XML_Node("UsedFor_Dehumidification", _d.usage_profile.dehumidification),
        XML_Object("PH_Parameters", _d.params, _schema_name=param_schemas[hp_type]),
        XML_Object("DHW_Parameters", _d, _schema_name="_DeviceHotWaterHeatPumpDeviceParams"),
        XML_Object("Heating_Parameters", _d, _schema_name="_DeviceHeaterHeatPumpDeviceParams"),
        XML_Object("Cooling_Parameters", _d, _schema_name="_DeviceCoolingHeatPumpDeviceParams"),
    ]


def _DeviceHeaterHeatPumpPhParamsAnnual(
    _p: hvac.PhxHeatPumpAnnualParams,
) -> list[xml_writable]:
    return [
        XML_Node("AuxiliaryEnergy", _p.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.aux_energy_dhw),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
        XML_Node("AnnualCOP", _p.annual_COP),
        XML_Node("TotalSystemPerformanceRatioHeatGenerator", _p.total_system_perf_ratio),
        XML_Node("HPType", _p.hp_type.value),
    ]


def _DeviceHeaterHeatPumpPhParamsMonthly(
    _p: hvac.PhxHeatPumpMonthlyParams,
) -> list[xml_writable]:
    return [
        XML_Node("AuxiliaryEnergy", _p.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.aux_energy_dhw),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
        XML_Node("RatedCOP1", _p.COP_1),
        XML_Node("RatedCOP2", _p.COP_2),
        XML_Node("AmbientTemperature1", _p.ambient_temp_1),
        XML_Node("AmbientTemperature2", _p.ambient_temp_2),
        XML_Node("HPType", _p.hp_type.value),
    ]


def _DeviceHeaterHeatPumpPhParamsHotWater(
    _p: hvac.PhxHeatPumpHotWaterParams,
) -> list[xml_writable]:
    return [
        XML_Node("AuxiliaryEnergy", _p.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.aux_energy_dhw),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
        XML_Node("AnnualCOP", _p.annual_COP),
        XML_Node("TotalSystemPerformanceRatioHeatGenerator", _p.total_system_perf_ratio),
        XML_Node("HPWH_EF", _p.annual_energy_factor),
        XML_Node("HPType", _p.hp_type.value),
    ]


def _DeviceHeaterHeatPumpPhParamsCombined(
    _p: hvac.PhxHeatPumpCombinedParams,
) -> list[xml_writable]:
    return [
        XML_Node("AuxiliaryEnergy", _p.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.aux_energy_dhw),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
        XML_Node("HPType", _p.hp_type.value),
    ]


def _DeviceHotWaterHeatPumpDeviceParams(_d: hvac.PhxHeatPumpDevice) -> list[xml_writable]:
    return [
        XML_Node("CoverageWithinSystem", _d.usage_profile.dhw_heating_percent),
        XML_Node("Unit", _d.unit),
        XML_Node("Selection", 1),
    ]


def _DeviceHeaterHeatPumpDeviceParams(_d: hvac.PhxHeatPumpDevice) -> list[xml_writable]:
    return [
        XML_Node("CoverageWithinSystem", _d.usage_profile.space_heating_percent),
        XML_Node("Unit", _d.unit),
        XML_Node("Selection", 1),
    ]


def _DeviceCoolingHeatPumpDeviceParams(_d: hvac.PhxHeatPumpDevice) -> list[xml_writable]:
    return [
        XML_Node("CoverageWithinSystem", _d.usage_profile.cooling_percent),
        XML_Node("Unit", _d.unit),
        XML_Node("Selection", 1),
    ]


def _PhxDeviceWaterStorage(_d: hvac.PhxHotWaterTank) -> list[xml_writable]:
    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("SystemType", _d.system_type.value),
        XML_Node("TypeDevice", _d.device_type.value),
        XML_Node("UsedFor_Heating", _d.usage_profile.space_heating),
        XML_Node("UsedFor_DHW", _d.usage_profile.dhw_heating),
        XML_Node("UsedFor_Cooling", _d.usage_profile.cooling),
        XML_Node("UsedFor_Ventilation", _d.usage_profile.ventilation),
        XML_Node("UsedFor_Humidification", _d.usage_profile.humidification),
        XML_Node("UsedFor_Dehumidification", _d.usage_profile.dehumidification),
        XML_Object("PH_Parameters", _d, _schema_name="_DeviceWaterStoragePhParams"),
    ]


def _DeviceWaterStoragePhParams(_t: hvac.PhxHotWaterTank) -> list[xml_writable]:
    return [
        XML_Node("SolarThermalStorageCapacity", _t.params.storage_capacity),
        XML_Node("StorageLossesStandby", _t.params.standby_losses),
        XML_Node("TotalSolarThermalStorageLosses", _t.params.standby_losses),
        XML_Node("InputOption", _t.params.input_option.value),
        XML_Node("AverageHeatReleaseStorage", _t.params.storage_loss_rate),
        XML_Node("TankRoomTemp ", _t.params.room_temp),
        XML_Node("TypicalStorageWaterTemperature", _t.params.water_temp),
        XML_Node("QauntityWS", _t.quantity),
        XML_Node("AuxiliaryEnergy", _t.params.aux_energy),
        XML_Node("AuxiliaryEnergyDHW", _t.params.aux_energy_dhw),
        XML_Node("InConditionedSpace", _t.params.in_conditioned_space),
    ]


# -- MECHANICAL SYSTEMS / DISTRIBUTION ----------------------------------------


def _DistributionDHWTwig(_twg: hvac.PhxPipeElement) -> list[xml_writable]:
    diameter_inches = convert(_twg.weighted_diameter_mm, "MM", "IN") or 0.0
    diameter_type = PhxHotWaterPipingInchDiameterType.nearest_key(diameter_inches)
    return [
        XML_Node("Name", _twg.display_name),
        XML_Node("IdentNr", _twg.id_num),
        XML_Node("PipingLength", _twg.length_m),
        XML_Node("PipeMaterial", _twg.material.value),
        XML_Node("PipingDiameter", diameter_type.value),
    ]


def _DistributionDHWBranch(_br: hvac.PhxPipeBranch) -> list[xml_writable]:
    diameter_inches = convert(_br.pipe_element.weighted_diameter_mm, "MM", "IN") or 0.0
    diameter_type = PhxHotWaterPipingInchDiameterType.nearest_key(diameter_inches)
    return [
        XML_Node("Name", _br.display_name),
        XML_Node("IdentNr", _br.id_num),
        XML_Node("PipingLength", _br.pipe_element.length_m),
        XML_Node("PipeMaterial", _br.pipe_element.material.value),
        XML_Node("PipingDiameter", diameter_type.value),
        XML_List(
            "Twigs",
            [
                XML_Object("Twig", br, "index", i, _schema_name="_DistributionDHWTwig")
                for i, br in enumerate(_br.fixtures)
            ],
        ),
    ]


def _DistributionDHWTrunc(_t: hvac.PhxPipeTrunk) -> list[xml_writable]:
    diameter_inches = convert(_t.pipe_element.weighted_diameter_mm, "MM", "IN") or 0.0
    diameter_type = PhxHotWaterPipingInchDiameterType.nearest_key(diameter_inches)
    return [
        XML_Node("Name", _t.display_name),
        XML_Node("IdentNr", _t.id_num),
        XML_Node("PipingLength", _t.pipe_element.length_m),
        XML_Node("PipeMaterial", _t.pipe_element.material.value),
        XML_Node("PipingDiameter", diameter_type.value),
        XML_Node("CountUnitsOrFloors", _t.multiplier),
        XML_Node("DemandRecirculation", _t.demand_recirculation),
        XML_List(
            "Branches",
            [
                XML_Object("Branch", br, "index", i, _schema_name="_DistributionDHWBranch")
                for i, br in enumerate(_t.branches)
            ],
        ),
    ]


def _DistributionDHW(_c: hvac.PhxMechanicalSystemCollection):
    # -- alias
    p = _c._distribution_hw_recirculation_params
    # -- WUFI stores the simplified-method pipe diameter as its pipe size index, not mm.
    pipe_diameter_inches = convert(p.pipe_diameter, "MM", "IN") or 0.0
    pipe_diameter_type = PhxHotWaterPipingInchDiameterType.nearest_key(pipe_diameter_inches)
    return [
        # -- Settings
        XML_Node("CalculationMethodIndividualPipes", p.calc_method.value),
        XML_Node("DemandRecirculation", p.demand_recirc),
        XML_Node("SelectionhotWaterFixtureEff", p.hot_water_fixtures),
        XML_Node("HotWaterFixtureEffectiveness", p.fixture_effectiveness),
        XML_Node("NumberOfBathrooms", p.num_bathrooms),
        XML_Node("AllPipesAreInsulated", p.all_pipes_insulated),
        XML_Node("SelectionUnitsOrFloors", p.units_or_floors.value),
        XML_Node("PipeMaterialSimplifiedMethod", p.pipe_material.value),
        XML_Node("PipeDiameterSimplifiedMethod", pipe_diameter_type.value),
        # -- Simplified Method
        XML_Node("TemperatureRoom_WR", p.air_temp),
        XML_Node("DesignFlowTemperature_WR", p.water_temp),
        XML_Node("DailyRunningHoursCirculation_WR", p.daily_recirc_hours),
        XML_Node("LengthCirculationPipes_WR", _c.dhw_recirc_total_length_m),
        XML_Node(
            "HeatLossCoefficient_WR",
            _c.dhw_recirc_weighted_heat_loss_coeff,
        ),
        XML_Node("LengthIndividualPipes_WR", _c.dhw_individual_pipes_length_m),
        XML_Node(
            "ExteriorPipeDiameter_WR",
            _c.dhw_individual_pipes_diameter_mm,
        ),
        # -- Detailed Trunk, Branch, Fixture (Twig) piping
        XML_List(
            "Truncs",
            [
                XML_Object("Trunc", trunc, "index", i, _schema_name="_DistributionDHWTrunc")
                for i, trunc in enumerate(_c.dhw_distribution_trunks)
            ],
        ),
    ]


class DistributionHeating:
    def __init__(self) -> None:
        raise NotImplementedError


def _DistributionHeating(_d):
    raise NotImplementedError
    # return [
    #     XML_Node("LengthPipes_WR", _d.),
    #     XML_Node("LengthPipes_CR1", _d.),
    #     XML_Node("LengthPipes_CR2", _d.),
    #     XML_Node("HeatLossCoefficient_WR", _d.),
    #     XML_Node("HeatLossCoefficient_CR1", _d.),
    #     XML_Node("HeatLossCoefficient_CR2", _d.),
    #     XML_Node("TemperatureRoom_WR", _d.),
    #     XML_Node("TemperatureRoom_CR1", _d.),
    #     XML_Node("TemperatureRoom_CR2", _d.),
    #     XML_Node("DesignFlowTemperature_WR", _d.),
    #     XML_Node("DesignFlowTemperature_CR1", _d.),
    #     XML_Node("DesignFlowTemperature_CR2", _d.),
    #     XML_Node("DesignSystemHeatingLoad_WR", _d.),
    #     XML_Node("DesignSystemHeatingLoad_CR1", _d.),
    #     XML_Node("DesignSystemHeatingLoad_CR2", _d.),
    #     XML_Node("FlowTControl_WR", _d.),
    #     XML_Node("FlowTControl_CR1", _d.),
    #     XML_Node("FlowTControl_CR2", _d.),
    # ]


def _PhxDuctElement(_d: hvac.PhxDuctElement) -> list[xml_writable]:
    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("DuctDiameter", _d.diameter_mm, "unit", "mm"),
        XML_Node("DuctShapeHeight", _d.height_mm, "unit", "mm"),
        XML_Node("DuctShapeWidth", _d.width_mm, "unit", "mm"),
        XML_Node("DuctLength", _d.length_m, "unit", "m"),
        XML_Node("InsulationThickness", _d.insulation_thickness_mm, "unit", "mm"),
        XML_Node("ThermalConductivity", _d.insulation_conductivity_wmk, "unit", "W/mK"),
        XML_Node("Quantity", _d.quantity, "unit", "-"),
        XML_Node("DuctType", _d.duct_type.value),
        XML_Node("DuctShape", _d.duct_shape),
        XML_Node("IsReflective", _d.is_reflective),
        XML_List(
            "AssignedVentUnits",
            [XML_Node("IdentNrVentUnit", id, "index", i) for i, id in enumerate(_d.assigned_vent_unit_ids)],
        ),
    ]


# -- MECHANICAL SYSTEMS / COOLING-DISTRIBUTION --------------------------------
# -- DEV-NOTE: I don't want to have the Cooling 'distribution' as part of the PHX model
# -- separate from the actual mechanical devices. It is stupid that things like COP are
# -- stored in there. So use a temp class to unwrap all the relevant data from the devices.


T = TypeVar("T", bound=hvac.AnyPhxCoolingParamsType)


class TempDistributionCooling:
    """Temporary wrapper class for WUFI format Cooling Distribution data."""

    def __init__(self, _devices: list[hvac.PhxHeatPumpDevice]) -> None:
        # -- If there are no heat-pump systems, the input list will be empty.
        # -- Have to combine the heat-pump parameters all together for each type.
        self.ventilation_params = self.sum_params([d.params_cooling.ventilation for d in _devices])
        self.recirculation_params = self.sum_params([d.params_cooling.recirculation for d in _devices])
        self.dehumidification_params = self.sum_params([d.params_cooling.dehumidification for d in _devices])
        self.panel_params = self.sum_params([d.params_cooling.panel for d in _devices])

    def sum_params(self, _cooling_params: list[T]) -> T | None:
        """Returns a single HVAC Cooling Params, made from a list of input devices, or None if no devices input."""
        if not _cooling_params:
            return None

        return reduce(lambda a, b: a + b, _cooling_params, _cooling_params[0])

    def __bool__(self) -> bool:
        return all(
            [
                self.ventilation_params is not None,
                self.recirculation_params is not None,
                self.dehumidification_params is not None,
                self.panel_params is not None,
            ]
        )


def _DistributionCooling(_clg_distr: TempDistributionCooling) -> list[xml_writable]:
    base = []

    # -- If its a heating system, will not have any cooling params.
    if not _clg_distr:
        return base

    if _clg_distr.ventilation_params and _clg_distr.ventilation_params.used:
        vent_params: hvac.PhxCoolingVentilationParams = _clg_distr.ventilation_params
        base += [
            XML_Node("CoolingViaVentilationAir", True),
            XML_Node("SupplyAirCoolingOnOff", vent_params.single_speed),
            XML_Node("MaxSupplyAirCoolingPower", vent_params.capacity),
            XML_Node("MinTemperatureCoolingCoilSupplyAir", vent_params.min_coil_temp),
            XML_Node("SupplyAirCoolinCOP", vent_params.annual_COP),
        ]
    if _clg_distr.recirculation_params and _clg_distr.recirculation_params.used:
        recirc_params: hvac.PhxCoolingRecirculationParams = _clg_distr.recirculation_params
        base += [
            XML_Node("CoolingViaRecirculation", True),
            XML_Node("RecirculatingAirOnOff", recirc_params.single_speed),
            XML_Node("MaxRecirculationAirCoolingPower", recirc_params.capacity),
            XML_Node("MinTempCoolingCoilRecirculatingAir", recirc_params.min_coil_temp),
            XML_Node("RecirculationCoolingCOP", recirc_params.annual_COP),
            XML_Node("RecirculationAirVolume", recirc_params.flow_rate_m3_hr),
            XML_Node("ControlledRecirculationVolumeFlow", recirc_params.flow_rate_variable),
        ]
    if _clg_distr.dehumidification_params and _clg_distr.dehumidification_params.used:
        dehumid_params: hvac.PhxCoolingDehumidificationParams = _clg_distr.dehumidification_params
        base += [
            XML_Node("Dehumidification", True),
            XML_Node("UsefullDehumidificationHeatLoss", dehumid_params.useful_heat_loss),
            XML_Node("DehumdificationCOP", dehumid_params.annual_COP),
            XML_Node("SEER", None),
            XML_Node("EER", None),
            XML_Node("DehumidificationElEnergy", None),
        ]
    if _clg_distr.panel_params and _clg_distr.panel_params.used:
        panel_params: hvac.PhxCoolingPanelParams = _clg_distr.panel_params
        base += [
            XML_Node("PanelCooling", True),
            XML_Node("DehumdificationCOP", panel_params.annual_COP),
        ]

    return base


def _PHDistribution(_c: hvac.PhxMechanicalSystemCollection):
    return [
        XML_Object("DistributionDHW", _c, _schema_name="_DistributionDHW"),
        # XML_Object('DistributionHeating', DistributionHeating()),
        XML_Object(
            "DistributionCooling",
            TempDistributionCooling([d for d in _c.heat_pump_devices if d.usage_profile.cooling]),
            _schema_name="_DistributionCooling",
        ),
        XML_List(
            "DistributionVentilation",
            [XML_Object("Duct", d, "index", i) for i, d in enumerate(_c.vent_ducting)],
        ),
        XML_Node("UseDefaultValues", False),
        XML_Node("DeviceInConditionedSpace", True),
        XML_List(
            "SupportiveDevices",
            [XML_Object("SupportiveDevice", d, "index", i) for i, d in enumerate(_c.supportive_devices)],
        ),
    ]


# -- MECHANICAL SYSTEMS / COLLECTIONS -----------------------------------------


def _PhxZoneCoverage(_zc: hvac.PhxZoneCoverage) -> list[xml_writable]:
    return [
        XML_Node("IdentNrZone", int(_zc.zone_num)),
        XML_Node("CoverageHeating", _zc.heating),
        XML_Node("CoverageCooling", _zc.cooling),
        XML_Node("CoverageVentilation", _zc.ventilation),
        XML_Node("CoverageHumidification", _zc.humidification),
        XML_Node("CoverageDehumidification", _zc.dehumidification),
    ]


def _PhxMechanicalSystemCollection(
    _collection_or_ctx: hvac.PhxMechanicalSystemCollection | _SystemCollectionContext,
) -> list[xml_writable]:
    if isinstance(_collection_or_ctx, _SystemCollectionContext):
        _hvac_collection = _collection_or_ctx.collection
        no_summer_bypass = _collection_or_ctx.no_summer_bypass
    else:
        _hvac_collection = _collection_or_ctx
        no_summer_bypass = True
    devices = {
        hvac.DeviceType.VENTILATION: "_PhxDeviceVentilator",
        hvac.DeviceType.ELECTRIC: "_PhxDeviceHeaterElec",
        hvac.DeviceType.BOILER: "_PhxDeviceHeaterBoiler",
        hvac.DeviceType.DISTRICT_HEAT: "_PhxDeviceHeaterDistrict",
        hvac.DeviceType.HEAT_PUMP: "_PhxDeviceHeaterHeatPump",
        hvac.DeviceType.USER_DEFINED: "_PhxDeviceHeaterUserDefined",
        hvac.DeviceType.WATER_STORAGE: "_PhxDeviceWaterStorage",
        hvac.DeviceType.PHOTOVOLTAIC: "_PhxDevicePhotovoltaic",
    }

    wufi_devices: list[hvac.AnyMechDevice] = []
    wufi_devices.extend(_hvac_collection.devices)
    wufi_devices.extend(_hvac_collection.renewable_devices)
    return [
        XML_Node("Name", _hvac_collection.display_name),
        XML_Node("Type", _hvac_collection.sys_type_num, "choice", _hvac_collection.sys_type_str),
        XML_Node("IdentNr", _hvac_collection.id_num),
        XML_List(
            "ZonesCoverage",
            [XML_Object("ZoneCoverage", n, "index", i) for i, n in enumerate([_hvac_collection.zone_coverage])],
        ),
        XML_List(
            "Devices",
            [
                XML_Object(
                    "Device",
                    (
                        _VentilatorExportContext(d, no_summer_bypass=no_summer_bypass)
                        if isinstance(d, hvac.PhxDeviceVentilator)
                        else d
                    ),
                    "index",
                    i,
                    _schema_name=devices[d.device_type],
                )
                for i, d in enumerate(wufi_devices)
            ],
        ),
        XML_Object("PHDistribution", _hvac_collection, _schema_name="_PHDistribution"),
    ]


# -- ELEC. EQUIPMENT DEVICES --------------------------------------------------


def _PhxDeviceDishwasher(_d: elec_equip.PhxDeviceDishwasher) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
        XML_Node("Connection", _d.water_connection),
        XML_Node("DishwasherCapacityPreselection", _d.capacity_type),
        XML_Node("DishwasherCapacityInPlace", _d.capacity),
    ]


def _PhxDeviceClothesWasher(_d: elec_equip.PhxDeviceClothesWasher) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
        XML_Node("Connection", _d.water_connection),
        XML_Node("UtilizationFactor", _d.utilization_factor),
        XML_Node("CapacityClothesWasher", _d.capacity),
        XML_Node("MEF_ModifiedEnergyFactor", _d.modified_energy_factor),
    ]


def _PhxDeviceClothesDryer(_d: elec_equip.PhxDeviceClothesDryer) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
        XML_Node("Dryer_Choice", _d.wufi_phpp_dryer_type),
        XML_Node("GasConsumption", _d.gas_consumption),
        XML_Node("EfficiencyFactorGas", _d.gas_efficiency_factor),
        XML_Node("FieldUtilizationFactorPreselection", _d.field_utilization_factor_type),
        XML_Node("FieldUtilizationFactor", _d.field_utilization_factor),
    ]


def _PhxDeviceRefrigerator(_d: elec_equip.PhxDeviceRefrigerator) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxDeviceFreezer(_d: elec_equip.PhxDeviceFreezer) -> list[xml_writable]:
    return [
        XML_Node("Type", 5),
    ]


def _PhxDeviceFridgeFreezer(_d: elec_equip.PhxDeviceFridgeFreezer) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxDeviceCooktop(_d: elec_equip.PhxDeviceCooktop) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
        XML_Node("CookingWith", _d.cooktop_type),
    ]


def _PhxDeviceMEL(_d: elec_equip.PhxDeviceMEL) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxDeviceLightingInterior(
    _d: elec_equip.PhxDeviceLightingInterior,
) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
        XML_Node("FractionHightEfficiency", _d.frac_high_efficiency),
    ]


def _PhxDeviceLightingExterior(
    _d: elec_equip.PhxDeviceLightingExterior,
) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
        XML_Node("FractionHightEfficiency", _d.frac_high_efficiency),
    ]


def _PhxDeviceLightingGarage(
    _d: elec_equip.PhxDeviceLightingGarage,
) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
        XML_Node("FractionHightEfficiency", _d.frac_high_efficiency),
    ]


def _PhxDeviceCustomElec(_d: elec_equip.PhxDeviceCustomElec) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxDeviceCustomLighting(
    _d: elec_equip.PhxDeviceCustomLighting,
) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxDeviceCustomMEL(_d: elec_equip.PhxDeviceCustomMEL) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxElevatorHydraulic(_d: elec_equip.PhxElevatorHydraulic) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxElevatorGearedTraction(
    _d: elec_equip.PhxElevatorGearedTraction,
) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxElevatorGearlessTraction(
    _d: elec_equip.PhxElevatorGearlessTraction,
) -> list[xml_writable]:
    return [
        XML_Node("Type", _d.device_type.value),
    ]


def _PhxElectricalDevice(_d: elec_equip.PhxElectricalDevice) -> list[xml_writable]:
    common_attributes = [
        XML_Node("Comment", _d.comment),
        XML_Node("ReferenceQuantity", _d.reference_quantity),
        XML_Node("Quantity", _d.get_quantity()),
        XML_Node("InConditionedSpace", _d.in_conditioned_space),
        XML_Node("ReferenceEnergyDemandNorm", _d.reference_energy_norm),
        XML_Node("EnergyDemandNorm", _d.get_energy_demand()),
        XML_Node("EnergyDemandNormUse", _d.energy_demand_per_use),
        XML_Node("CEF_CombinedEnergyFactor", _d.combined_energy_factor),
        XML_Node("IHG_UtilizationFactor", _d.ihg_utilization_factor),
    ]

    device_schema_name = f"_{_d.__class__.__name__}"
    logger.debug(
        "Serializing WUFI HomeDevice item: class=%s identifier=%s quantity=%s energy_demand=%s schema=%s",
        _d.__class__.__name__,
        getattr(_d, "identifier", None),
        _d.get_quantity(),
        _d.get_energy_demand(),
        device_schema_name,
    )

    device_schema = getattr(sys.modules[__name__], device_schema_name)
    appliance_specific_attributes = device_schema(_d)
    return common_attributes + appliance_specific_attributes


# -- NON-RES PROGRAM DATA -----------------------------------------------------


def _UtilizationPattern(_p: occupancy.PhxScheduleOccupancy) -> list[xml_writable]:
    return [
        XML_Node("IdentNr", _p.id_num),
        XML_Node("Name", _p.display_name),
        XML_Node("HeightUtilizationLevel", 0.5),
        XML_Node("BeginUtilization", _p.start_hour),
        XML_Node("EndUtilization", _p.end_hour),
        XML_Node("AnnualUtilizationDays", round(_p.annual_utilization_days, TOL_LEV1)),
        XML_Node("IlluminationLevel", 300, "unit", "lux"),
        # -- WUFI 'RelativeAbsenteeism' is ABSENCE (DIN V 18599-10: 0 = permanently occupied);
        # -- PHX stores the utilization (presence) factor, so write its complement.
        XML_Node("RelativeAbsenteeism", 1.0 - _p.relative_utilization_factor, "unit", "-"),
        XML_Node("PartUseFactorPeriodForLighting", 1, "unit", "-"),
        # XML_Node("AverageOccupancy", "", "unit", "m²/Person"),
        # XML_Node("RoomSetpointTemperature", "", "unit", "°C"),
        # XML_Node("HeatingTemperatureReduction", "", "unit", "°C"),
        # XML_Node("DailyUtilizationHours", "", "unit", "hrs/d"),
        # XML_Node("AnnualUtilizationHours", "", "unit", "hrs/yr"),
        # XML_Node("AnnualUtilizationHoursDaytime", "", "unit", "hrs/yr"),
        # XML_Node("AnnualUtilizationHoursNighttime", "", "unit", "hrs/yr"),
        # XML_Node("DailyHeatingOperationHours", "", "unit", "hrs/d"),
        # XML_Node("DailyVentilationOperatingHours", "", "unit", "hrs/d"),
        # XML_Node("NumberOfMaxTabsPerDay", "", "unit", "-"),
    ]


def _LoadPerson(_sp: spaces.PhxSpace) -> list[xml_writable]:
    return [
        XML_Node("Name", _sp.display_name),
        # XML_Node("IdentNrUtilizationPattern", 1), #<---- changed
        XML_Node("IdentNrUtilizationPattern", _sp.occupancy.schedule.id_num),  # <---- changed
        XML_Node("ChoiceActivityPersons", 3),
        XML_Node("NumberOccupants", _sp.peak_occupancy),
        XML_Node("FloorAreaUtilizationZone", _sp.floor_area, "unit", "m²"),
    ]


def _PhxProcessLoad(_p: PhxProcessLoad) -> list[xml_writable]:
    return [
        XML_Node("Name", _p.display_name),
        XML_Node("TotalEnergyUse", _p.annual_energy_kwh, "unit", "kWh/a"),
        XML_Node("Quantity", _p.quantity),
        XML_Node("IncludeInSourceEnergyTotal", _p.include_in_source_energy),
        XML_Node("IncreaseSourceEnergyAllowance", _p.increase_source_energy_allowance),
        XML_Node("InsideThermalEnvelope", _p.inside_thermal_envelope),
        XML_Node("PowerRatingOpt", _p.power_rating_w, "unit", "W"),
        XML_Node("AnnualUseHoursOpt", _p.annual_use_hours, "unit", "h"),
        XML_Node("Comment", _p.comment),
    ]


def _LoadsLighting(_sp: spaces.PhxSpace) -> list[xml_writable]:
    return [
        XML_Node("Name", _sp.display_name),
        # -- NOTE: As per discussions with Phius we use the
        # -- occupancy pattern, and then just set the full-load hours directly
        XML_Node("RoomCategory", _sp.occupancy.schedule.id_num),
        XML_Node("ChoiceLightTransmissionGlazing", 1),
        XML_Node("LightingControl", 1),
        XML_Node("WithinThermalEnvelope", True),
        XML_Node("MotionDetector", False),
        XML_Node("FacadeIncludingWindows", False),
        XML_Node("FractionTreatedFloorArea", 1),
        XML_Node("DeviationFromNorth", 0),
        XML_Node("RoomDepth", 1),
        XML_Node("RoomWidth", 1),
        XML_Node("RoomHeight", 1),
        XML_Node("LintelHeight", 1),
        XML_Node("WindowWidth", 1),
        XML_Node("InstalledLightingPower", _sp.lighting.load.installed_w_per_m2),
        XML_Node(
            "LightingFullLoadHours",
            round(_sp.lighting.schedule.full_load_lighting_hours, 1),
        ),
    ]


# -- PV System ----------------------------------------------------------------


def _PhxDevicePhotovoltaicParams(
    _p: renewable_devices.PhxDevicePhotovoltaicParams,
) -> list[xml_writable]:
    # -- An unset choice keeps what PHX has always written. The METr writer has its own fallbacks.
    return [
        XML_Node("SelectionLocation", 1 if _p.location_type is None else _p.location_type),
        XML_Node("SelectionOnSiteUtilization", 2 if _p.onsite_utilization_type is None else _p.onsite_utilization_type),
        XML_Node("SelectionUtilization", 1 if _p.utilization_type is None else _p.utilization_type),
        XML_Node("ArraySizePV", _p.array_size),
        XML_Node("PhotovoltaicRenewableEnergy", _p.photovoltaic_renewable_energy),
        XML_Node("OnsiteUtilization", _p.onsite_utilization_factor),
        XML_Node("AuxiliaryEnergy", _p.auxiliary_energy),
        XML_Node("AuxiliaryEnergyDHW", _p.auxiliary_energy_DHW),
        XML_Node("InConditionedSpace", _p.in_conditioned_space),
    ]


def _PhxDevicePhotovoltaic(
    _d: renewable_devices.PhxDevicePhotovoltaic,
) -> list[xml_writable]:
    use: _base.PhxUsageProfile = _d.usage_profile
    return [
        XML_Node("Name", _d.display_name),
        XML_Node("IdentNr", _d.id_num),
        XML_Node("SystemType", _d.system_type.value),
        XML_Node("TypeDevice", _d.device_type.value),
        XML_Node("UsedFor_Heating", use.space_heating),
        XML_Node("UsedFor_DHW", use.dhw_heating),
        XML_Node("UsedFor_Cooling", use.cooling),
        XML_Node("UsedFor_Ventilation", use.ventilation),
        XML_Node("UsedFor_Humidification", use.humidification),
        XML_Node("UsedFor_Dehumidification", use.dehumidification),
        XML_Object(
            "PH_Parameters",
            _d.params,
            _schema_name="_PhxDevicePhotovoltaicParams",
        ),
    ]
