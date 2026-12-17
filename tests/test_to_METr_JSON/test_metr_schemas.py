# -*- Python Version: 3.10 -*-

"""Focused tests for PHX.to_METr_JSON.metr_schemas."""

import logging
import math

import pytest

from PHX.model import building, certification, components, elec_equip, geometry, project, spaces
from PHX.model.constructions import (
    PhxConstructionOpaque,
    PhxConstructionWindow,
    PhxLayer,
    PhxMaterial,
    PhxWindowFrameElement,
)
from PHX.model.enums.building import ComponentExposureExterior, ComponentFaceType
from PHX.model.enums.hvac import PhxHotWaterPipingCalcMethod, PhxSummerBypassMode
from PHX.model.enums.phius_certification import PhiusCertificationProgram
from PHX.model.hvac import heat_pumps, heating, ventilation
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.identity import identity_scope
from PHX.model.loads.process import PhxProcessLoad
from PHX.model.phx_site import PhxSite
from PHX.model.project import PhxVariant
from PHX.model.schedules.occupancy import PhxScheduleOccupancy
from PHX.to_METr_JSON.metr_schemas import (
    NaN,
    _assembly_assignments,
    _build_default_distribution,
    _diameter_enum_value,
    _PhxComponentOpaque,
    _PhxConstructionOpaque,
    _PhxConstructionWindow,
    _PhxElectricalDevice,
    _PhxMechanicalDevice,
    _PhxMechanicalSystemCollection,
    _PhxPhiusCertification,
    _PhxProjectData,
    _PhxSite,
    _PhxVariant,
    _ProcessLoad,
    _UtilizationPattern,
    _zone_loads,
)


def test_window_frame_arrays_follow_metr_left_right_top_bottom_order(reset_class_counters):
    window = PhxConstructionWindow()
    window.frame_left = PhxWindowFrameElement(
        width=0.1,
        u_value=1.1,
        psi_glazing=0.01,
        psi_install=0.001,
    )
    window.frame_right = PhxWindowFrameElement(
        width=0.2,
        u_value=1.2,
        psi_glazing=0.02,
        psi_install=0.002,
    )
    window.frame_top = PhxWindowFrameElement(
        width=0.3,
        u_value=1.3,
        psi_glazing=0.03,
        psi_install=0.003,
    )
    window.frame_bottom = PhxWindowFrameElement(
        width=0.4,
        u_value=1.4,
        psi_glazing=0.04,
        psi_install=0.004,
    )

    result = _PhxConstructionWindow(window)

    assert result["lrtbFrW"] == [0.1, 0.2, 0.3, 0.4]
    assert result["lrtbFrU"] == [1.1, 1.2, 1.3, 1.4]
    assert result["lrtbGlPsi"] == [0.01, 0.02, 0.03, 0.04]
    assert result["lrtbFrPsi"] == [0.001, 0.002, 0.003, 0.004]


@pytest.mark.parametrize(
    "device_class",
    [elec_equip.PhxDeviceRefrigerator, elec_equip.PhxDeviceFreezer, elec_equip.PhxDeviceFridgeFreezer],
)
@pytest.mark.parametrize("wufi_norm, metr_ref_ed", [(1, 2), (2, 3)])  # WUFI Day/Year -> METr Day/Year
def test_fridge_type_ref_ed_follows_reference_energy_norm(reset_class_counters, device_class, wufi_norm, metr_ref_ed):
    device = device_class()
    device.reference_energy_norm = wufi_norm

    assert _PhxElectricalDevice(device)["refED"] == metr_ref_ed


@pytest.mark.parametrize(
    "dryer_type, metr_ref_ed, metr_r_damp",
    [(1, 3, 0.5), (2, 3, 0.5), (3, 3, 0.5), (4, 4, NaN), (5, 4, NaN), (6, 9, NaN), (7, 4, NaN)],
)
def test_dryer_type_sets_ref_ed_and_residual_dampness(reset_class_counters, dryer_type, metr_ref_ed, metr_r_damp):
    device = elec_equip.PhxDeviceClothesDryer()
    device.dryer_type = dryer_type

    result = _PhxElectricalDevice(device)

    assert (result["tDryer"], result["refED"], result["rDamp"]) == (dryer_type, metr_ref_ed, metr_r_damp)


@pytest.mark.parametrize("gas_consumption, metr_gas_con", [(0.0, 0.0), (250.0, 250.0), (None, NaN)])
def test_dryer_gas_consumption_zero_is_written_as_a_number(reset_class_counters, gas_consumption, metr_gas_con):
    """METr flags a gas dryer with GasCon NaN as 'No data or invalid format'; 0.0 is a valid input."""
    device = elec_equip.PhxDeviceClothesDryer()
    device.dryer_type = 6
    device.gas_consumption = gas_consumption

    assert _PhxElectricalDevice(device)["GasCon"] == metr_gas_con


def test_mixed_layer_writes_exchange_divisions_and_materials(reset_class_counters):
    insulation = PhxMaterial(display_name="insulation")
    stud = PhxMaterial(display_name="stud")
    layer = PhxLayer(thickness_m=0.18415)
    layer.set_material(insulation)
    layer.divisions.set_column_widths([0.18415, 0.0381, 0.3683, 0.0381, 0.18415])
    layer.divisions.add_new_row(1.0)
    layer.divisions.set_cell_material(1, 0, stud)
    layer.divisions.set_cell_material(3, 0, stud)
    assembly = PhxConstructionOpaque()
    assembly.layers = [layer]

    result = _PhxConstructionOpaque(assembly)["lLayer"][0]

    assert result["lExDivH"] == [0.18415, 0.0381, 0.3683, 0.0381, 0.18415]
    assert result["lExDivV"] == []  # -- a single row is omitted
    assert result["lExMat"] == [[1, 0, stud.id_num], [3, 0, stud.id_num]]


def test_opaque_component_writes_non_default_assembly_radiation_properties(reset_class_counters):
    component = components.PhxComponentOpaque()
    component.assembly.exterior_solar_absorptance = 0.7
    component.assembly.exterior_thermal_emissivity = 0.82

    result = _PhxComponentOpaque(component, 0)

    assert (result["tAbsC"], result["absEC"], result["emisEC"]) == (-2, 0.7, 0.82)


def test_opaque_component_keeps_metr_defaults_for_default_assembly(reset_class_counters):
    # -- Matches the WUFI writer, which omits the nodes at the PHPP defaults (0.6 / 0.9)
    result = _PhxComponentOpaque(components.PhxComponentOpaque(), 0)

    assert (result["tAbsC"], result["absEC"], result["emisEC"]) == (-2, 0.4, 0.9)


def test_annual_heat_pump_writes_the_cop_and_ratio_keys_metr_reads(reset_class_counters):
    heat_pump = heat_pumps.PhxHeatPumpAnnual()
    heat_pump.params.annual_COP = 2.5
    heat_pump.params.total_system_perf_ratio = 0.4

    result = _PhxMechanicalDevice(heat_pump)

    assert (result["tHP"], result["aCOPHP"], result["tSysPHP"]) == (3, 2.5, 0.4)


@pytest.mark.parametrize(
    "mode, expected_no_bypass",
    [
        (PhxSummerBypassMode.ALWAYS, True),
        (PhxSummerBypassMode.NONE, False),
        (PhxSummerBypassMode.TEMP_CONTROLLED, False),
        (PhxSummerBypassMode.ENTHALPY_CONTROLLED, False),
    ],
)
def test_ventilator_derives_no_summer_bypass_from_variant_mode(mode, expected_no_bypass):
    with identity_scope():
        variant = PhxVariant()
        variant.phius_cert.ph_building_data.summer_ventilation.summer_bypass_mode = mode
        vent = ventilation.PhxDeviceVentilator()
        heater = heating.PhxHeaterElectric()
        variant.default_mech_collection.add_new_mech_device(vent.identifier, vent)
        variant.default_mech_collection.add_new_mech_device(heater.identifier, heater)

    result = _PhxVariant(variant)
    devices = result["HVAC"]["lSystem"][0]["lDevice"]
    assert devices[0]["noSByP"] is expected_no_bypass
    assert devices[1]["noSByP"] is True
    assert _PhxMechanicalDevice(ventilation.PhxDeviceVentilator())["noSByP"] is True


def test_zone_coverage_writes_the_metr_key_in_device_order():
    """METr reads `lZoneCover[].cHWCVHD` (6 slots, DHW second); it never reads `czHCVHD`."""
    with identity_scope():
        collection = PhxMechanicalSystemCollection()
    zc = collection.zone_coverage
    zc.heating, zc.cooling, zc.ventilation, zc.humidification, zc.dehumidification = 0.1, 0.2, 0.3, 0.4, 0.5

    assert _PhxMechanicalSystemCollection(collection)["lZoneCover"] == [
        {"idZone": zc.zone_num, "cHWCVHD": [0.1, None, 0.2, 0.3, 0.4, 0.5]}
    ]


def test_utilization_pattern_writes_presence_as_relative_absence(reset_class_counters):
    """METr 'relAbs' is relative absence (DIN V 18599-10): the complement of PHX's utilization factor."""
    pattern = PhxScheduleOccupancy(relative_utilization_factor=0.7)

    assert _UtilizationPattern(pattern)["relAbs"] == pytest.approx(0.3)


def test_lighting_floor_fraction_is_the_space_share_of_the_zone(reset_class_counters):
    """Each lighting row covers only its own Space, so 'frFloorA' fractions sum to 1 across the zone."""
    zone = building.PhxZone()
    for area in (30.0, 10.0):
        space = spaces.PhxSpace()
        space.weighted_floor_area = area
        zone.spaces.append(space)

    result = _zone_loads(zone)

    assert [light["frFloorA"] for light in result["lLight"]] == pytest.approx([0.75, 0.25])


def test_process_load_writes_the_metr_process_row(reset_class_counters):
    """A PhxProcessLoad becomes one METr 'lProces' row with METr's own keys."""
    load = PhxProcessLoad(display_name="Lab: Kiln", annual_energy_kwh=4380.0, comment="from HB")

    assert _ProcessLoad(load) == {
        "n": "Lab: Kiln",
        "totEnUse": 4380.0,
        "quantity": 1,
        "inclSETot": True,
        "incrSEA": False,
        "inTEnv": True,
        "powROpt": 0.0,
        "aUHOpt": 0.0,
        "Com": "from HB",
    }


# -- Assembly Assignment (tAss), #189 ------------------------------------------


def _polygon(_area: float, _tilt_deg: float = 90.0, _normal: geometry.PhxVector | None = None) -> geometry.PhxPolygon:
    """A polygon of the given area whose normal is tilted _tilt_deg off vertical (0 = flat, facing up)."""
    normal = _normal or geometry.PhxVector(math.sin(math.radians(_tilt_deg)), 0.0, math.cos(math.radians(_tilt_deg)))
    origin = geometry.PhxVertix(0.0, 0.0, 0.0)
    plane = geometry.PhxPlane(normal, origin, geometry.PhxVector(0, 1, 0), geometry.PhxVector(1, 0, 0))
    return geometry.PhxPolygon("no_name", _area, origin, normal, plane)


def _component(
    _assembly: PhxConstructionOpaque,
    _face: ComponentFaceType,
    _exposure: ComponentExposureExterior,
    _area: float = 10.0,
    _tilt_deg: float = 90.0,
) -> components.PhxComponentOpaque:
    component = components.PhxComponentOpaque()
    component.set_assembly_type(_assembly)
    component.face_type = _face
    component.exposure_exterior = _exposure
    component.add_polygons(_polygon(_area, _tilt_deg))
    return component


def _project_with(*_components: components.PhxComponentOpaque) -> project.PhxProject:
    phx_project = project.PhxProject()
    variant = project.PhxVariant()
    variant.building.add_components(list(_components))
    phx_project.add_new_variant(variant)
    return phx_project


@pytest.mark.parametrize(
    "face, exposure, tilt_deg, t_ass",
    [
        (ComponentFaceType.WALL, ComponentExposureExterior.EXTERIOR, 90.0, 1),
        (ComponentFaceType.WALL, ComponentExposureExterior.GROUND, 90.0, 9),
        (ComponentFaceType.WALL, ComponentExposureExterior.SURFACE, 90.0, 5),
        (ComponentFaceType.WALL, ComponentExposureExterior(2), 90.0, 5),  # -- another zone
        (ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, 0.0, 2),
        (ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, 9.0, 2),  # -- under 2:12
        (ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, 10.0, 3),  # -- over 2:12
        (ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.SURFACE, 0.0, 7),
        (ComponentFaceType.FLOOR, ComponentExposureExterior.GROUND, 180.0, 8),
        (ComponentFaceType.FLOOR, ComponentExposureExterior.EXTERIOR, 180.0, 4),
        (ComponentFaceType.FLOOR, ComponentExposureExterior.SURFACE, 180.0, 6),
    ],
)
def test_assembly_assignment_follows_the_face_type_and_exposure_of_its_use(
    reset_class_counters, face, exposure, tilt_deg, t_ass
):
    assembly = PhxConstructionOpaque()

    result = _assembly_assignments(_project_with(_component(assembly, face, exposure, _tilt_deg=tilt_deg)))

    assert result == {assembly.id_num: t_ass}


def test_mixed_use_assembly_takes_the_assignment_with_the_most_area(reset_class_counters):
    assembly = PhxConstructionOpaque()
    outer_wall = _component(assembly, ComponentFaceType.WALL, ComponentExposureExterior.EXTERIOR, _area=10.0)
    inner_wall = _component(assembly, ComponentFaceType.WALL, ComponentExposureExterior.SURFACE, _area=6.0)
    ground_wall_1 = _component(assembly, ComponentFaceType.WALL, ComponentExposureExterior.GROUND, _area=6.0)
    ground_wall_2 = _component(assembly, ComponentFaceType.WALL, ComponentExposureExterior.GROUND, _area=6.0)

    phx_project = _project_with(outer_wall, inner_wall, ground_wall_1)
    second_variant = project.PhxVariant()
    second_variant.building.add_components([ground_wall_2])
    phx_project.add_new_variant(second_variant)

    assert _assembly_assignments(phx_project) == {
        assembly.id_num: 9  # -- 12 m2 against ground, across both variants, beats 10 m2 outdoors
    }


def test_mixed_use_tie_goes_to_the_lower_assignment(reset_class_counters):
    assembly = PhxConstructionOpaque()
    inner_wall = _component(assembly, ComponentFaceType.WALL, ComponentExposureExterior.SURFACE, _area=5.0)
    outer_wall = _component(assembly, ComponentFaceType.WALL, ComponentExposureExterior.EXTERIOR, _area=5.0)

    assert _assembly_assignments(_project_with(inner_wall, outer_wall)) == {assembly.id_num: 1}


def test_unused_assembly_is_written_as_outer_wall(reset_class_counters):
    assert _PhxConstructionOpaque(PhxConstructionOpaque())["tAss"] == 1


def test_shade_components_do_not_vote(reset_class_counters):
    assembly = PhxConstructionOpaque()
    roof = _component(assembly, ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, _tilt_deg=0.0)
    shade = _component(assembly, ComponentFaceType.WALL, ComponentExposureExterior.EXTERIOR, _area=50.0)
    shade.exposure_interior = -1

    assert _assembly_assignments(_project_with(roof, shade)) == {assembly.id_num: 2}


def test_roof_at_exactly_2_in_12_is_a_flat_roof(reset_class_counters):
    assembly = PhxConstructionOpaque()
    roof = _component(assembly, ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR)
    roof.polygons = [_polygon(10.0, _normal=geometry.PhxVector(5.0, 12.0, 78.0))]  # -- rise 13 : run 78

    assert _assembly_assignments(_project_with(roof)) == {assembly.id_num: 2}


def test_grouped_roof_classifies_each_polygon_by_its_own_tilt(reset_class_counters):
    assembly = PhxConstructionOpaque()
    roof = _component(assembly, ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, _tilt_deg=0.0)
    roof.add_polygons(_polygon(20.0, _tilt_deg=30.0))  # -- the larger, pitched part comes second

    assert _assembly_assignments(_project_with(roof)) == {assembly.id_num: 3}


def test_component_without_an_exported_assembly_reference_does_not_vote(reset_class_counters):
    assembly = PhxConstructionOpaque()
    wall = _component(assembly, ComponentFaceType.WALL, ComponentExposureExterior.EXTERIOR, _area=5.0)
    roof = _component(assembly, ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, _area=25.0)
    roof.assembly_type_id_num = -1  # -- exported as idAssC -1, though it still holds the Assembly object

    assert _assembly_assignments(_project_with(wall, roof)) == {assembly.id_num: 1}


def test_subdividing_an_area_does_not_shift_a_tie(reset_class_counters):
    assembly = PhxConstructionOpaque()
    flat_roof = _component(assembly, ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, _tilt_deg=0.0)
    flat_roof.polygons = [_polygon(1.1, _tilt_deg=0.0) for _ in range(10)]  # -- sums to 10.999999999999998
    pitched_roof = _component(
        assembly, ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, _area=11.0, _tilt_deg=30.0
    )

    assert _assembly_assignments(_project_with(flat_roof, pitched_roof)) == {assembly.id_num: 2}


@pytest.mark.parametrize(
    "calc_method, metr_cmp_w",
    [
        (PhxHotWaterPipingCalcMethod.SIMPLIFIED_INDIVIDUAL_PIPES, 1),
        (PhxHotWaterPipingCalcMethod.SIMPLIFIED_HOT_WATER_CALCULATOR, 3),
        (PhxHotWaterPipingCalcMethod.HOT_WATER_PIPING_UNIT_METHOD, 3),
        (PhxHotWaterPipingCalcMethod.HOT_WATER_PIPING_FLOOR_METHOD, 3),
    ],
)
def test_piping_calc_method_maps_to_a_method_metr_offers(calc_method, metr_cmp_w):
    collection = PhxMechanicalSystemCollection()
    collection._distribution_hw_recirculation_params.calc_method = calc_method

    distribution = _build_default_distribution(collection)

    assert distribution["cmpW"] == metr_cmp_w
    assert distribution["pdW"] == _diameter_enum_value(collection._distribution_hw_recirculation_params.pipe_diameter)


@pytest.mark.parametrize(
    "selection, user_number, metr_hwfe_w",
    [(1, 0.1234, 1.0), (2, 0.1234, 0.95), (3, 0.1234, 0.1234)],
)
def test_fixture_effectiveness_writes_the_selection_to_sfeW_and_the_number_to_hwfeW(
    selection, user_number, metr_hwfe_w
):
    collection = PhxMechanicalSystemCollection()
    collection._distribution_hw_recirculation_params.hot_water_fixtures = selection
    collection._distribution_hw_recirculation_params.hot_water_fixture_effectiveness = user_number

    distribution = _build_default_distribution(collection)

    assert distribution["sfeW"] == selection
    assert distribution["hwfeW"] == pytest.approx(metr_hwfe_w)


def test_simplified_hot_water_calculator_writes_the_unit_method_with_a_warning(caplog):
    collection = PhxMechanicalSystemCollection()
    collection._distribution_hw_recirculation_params.calc_method = (
        PhxHotWaterPipingCalcMethod.SIMPLIFIED_HOT_WATER_CALCULATOR
    )

    with caplog.at_level(logging.WARNING):
        distribution = _build_default_distribution(collection)

    assert distribution["cmpW"] == 3
    assert "method 2" in caplog.text


def test_individual_pipes_writes_the_explicit_length_and_exterior_diameter():
    collection = PhxMechanicalSystemCollection()
    params = collection._distribution_hw_recirculation_params
    params.calc_method = PhxHotWaterPipingCalcMethod.SIMPLIFIED_INDIVIDUAL_PIPES
    params.individual_pipes_length_m = 12.5
    params.individual_pipes_diameter_mm = 12.7

    distribution = _build_default_distribution(collection)

    assert distribution["lpW"][0] == 12.5
    assert distribution["dpW"][0] == pytest.approx(15.875)


@pytest.mark.parametrize(
    "program, metr_cert_cri",
    [
        (PhiusCertificationProgram.PHIUS_2021_CORE, 7),
        (PhiusCertificationProgram.PHIUS_2021_ZERO, 8),
        (PhiusCertificationProgram.PHIUS_2024_CORE, 9),
        (PhiusCertificationProgram.PHIUS_2024_ZERO, 10),
    ],
)
def test_certification_program_writes_the_metr_code(reset_class_counters, caplog, program, metr_cert_cri):
    cert = certification.PhxPhiusCertification()
    cert.phius_certification_settings.phius_building_certification_program = program

    with caplog.at_level(logging.WARNING):
        result = _PhxPhiusCertification(cert)

    assert result["certCri"] == metr_cert_cri
    assert [case["certCri"] for case in result["lCase"]] == [metr_cert_cri]
    assert not caplog.records


@pytest.mark.parametrize(
    ("climate_name", "metr_n", "metr_n_cli"),
    [
        ("Test Station", "Test Station", "Test Station"),
        ("", "User defined", "Not defined"),
        ("  ", "User defined", "Not defined"),
    ],
)
def test_climate_name_is_written_to_both_metr_name_fields(climate_name, metr_n, metr_n_cli):
    site = PhxSite()
    site.climate.display_name = climate_name

    cli_loc = _PhxSite(site)

    assert (cli_loc["n"], cli_loc["nCli"]) == (metr_n, metr_n_cli)


@pytest.mark.parametrize("selection, metr_sel", [(1, 1), (2, 2), (None, 2)])
def test_target_data_selection_is_written_to_metr(selection, metr_sel):
    criteria = certification.PhxPhiusCertificationCriteria(ph_selection_target_data=selection)

    assert _PhxSite(PhxSite(), criteria)["selSpCtD"] == metr_sel


def test_default_target_data_is_user_defined():
    assert _PhxSite(PhxSite(), certification.PhxPhiusCertificationCriteria())["selSpCtD"] == 2
    assert _PhxSite(PhxSite())["selSpCtD"] == 2


def test_user_defined_heater_writes_the_keys_metr_reads():
    heater = heating.PhxHeaterUserDefined()
    heater.usage_profile.dhw_heating_percent = 1.0
    heater.params.performance_ratio = 1.25
    heater.params.source_energy_factor = 0.0
    heater.params.co2e_factor = 680.0
    heater.params.in_conditioned_space = False

    device = _PhxMechanicalDevice(heater)

    keys = ("typeDev", "info", "selES", "selPdi", "perfHG", "pEF", "eCO2", "inTEnvUD")
    assert [device[k] for k in keys] == [7, "User defined", 6, 1, 1.25, 0.0, 680.0, False]
    assert device["cHWCVHD"][1] == 1.0


def test_user_defined_heater_with_no_values_writes_blanks():
    device = _PhxMechanicalDevice(heating.PhxHeaterUserDefined())

    assert [device[k] for k in ("perfHG", "pEF", "eCO2")] == [NaN, NaN, NaN]


def test_project_data_writes_the_project_name_year_owner_is_client_and_license():
    data = project.PhxProjectData(project_name="Example Project", owner_is_client=True, year_constructed=1931)
    data.designer.license_number = "12345"

    projD = _PhxProjectData(data)

    assert projD["pN"] == "Example Project"
    assert projD["bYCon"] == "1931"
    assert projD["oIsC"] is True
    assert projD["rLic"] == "12345"


def test_project_data_without_a_name_writes_no_pN():
    assert "pN" not in _PhxProjectData(project.PhxProjectData())
