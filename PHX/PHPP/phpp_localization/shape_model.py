# -*- Python Version: 3.10 -*-

"""Data model of the PHPP 'Shape' (worksheet names and input column names)."""

from typing import Literal

from pydantic import BaseModel

# -----------------------------------------------------------------------------


class InputItem(BaseModel):
    column: str | None = None
    row: int | None = None
    unit: str | None = None

    @property
    def xl_range(self) -> str:
        return f"{self.column}{self.row}"


# -----------------------------------------------------------------------------


class VerificationInputItem(BaseModel):
    locator_col: str
    locator_string: str
    input_column: str
    input_row_offset: int
    options: dict | None = None
    unit: str | None = None


class Verification(BaseModel):
    name: str
    phi_building_category_type: VerificationInputItem
    phi_building_use_type: VerificationInputItem
    phi_building_ihg_type: VerificationInputItem
    phi_building_occupancy_type: VerificationInputItem

    phi_certification_type: VerificationInputItem
    phi_certification_class: VerificationInputItem
    phi_pe_type: VerificationInputItem
    phi_enerphit_type: VerificationInputItem
    phi_retrofit_type: VerificationInputItem

    num_of_units: VerificationInputItem
    setpoint_winter: VerificationInputItem
    setpoint_summer: VerificationInputItem
    mechanical_cooling: VerificationInputItem


# -----------------------------------------------------------------------------


class VariantWindows(BaseModel):
    locator_col_header: str
    locator_string_header: str
    input_col: str


class VariantAssemblies(BaseModel):
    locator_col_header: str
    locator_string_header: str
    input_col: str


class VariantVentilationInputItemNames(BaseModel):
    vent_type: str
    air_change_rate: str
    design_flow_rate: str
    install_location: str
    ventilator_unit: str


class VariantVentilation(BaseModel):
    locator_col_header: str
    locator_string_header: str
    input_col: str
    input_item_names: VariantVentilationInputItemNames


class VariantInputHeader(BaseModel):
    locator_col_header: str
    locator_string_header: str


class VariantResultsHeader(BaseModel):
    locator_col_header: str
    locator_string_header: str


class Variants(BaseModel):
    name: str
    active_value_column: str
    results_header: VariantResultsHeader
    input_header: VariantInputHeader
    assemblies: VariantAssemblies
    radiation_balance: None
    thermal_bridges: None
    windows: VariantWindows
    ventilation: VariantVentilation
    summer_ventilation: None
    heating: None
    cooling: None
    user_defined: None


# -----------------------------------------------------------------------------


class ClimateNamedRanges(BaseModel):
    country: str
    region: str
    data_set: str
    ud_block_name: str | None = None
    ud_block_comment: str | None = None


class ClimateDefinedRanges(BaseModel):
    climate_zone: str
    weather_station_altitude: str
    site_altitude: str
    latitude: str
    longitude: str


class ClimateValidationRange(BaseModel):
    column: str
    start_row: int
    end_row: int


class ClimateLibraryValidationRanges(BaseModel):
    country: ClimateValidationRange
    region: ClimateValidationRange
    data_set: ClimateValidationRange


class ClimateUserDefinedSelectors(BaseModel):
    country: str
    region: str


class ClimateActiveDatasetCol(BaseModel):
    country: str
    region: str
    dataset: str
    elevation_override: str


class ClimateActiveDataset(BaseModel):
    locator_col_header: str
    locator_string_header: str
    input_columns: ClimateActiveDatasetCol


class ClimateUDBlockCol(BaseModel):
    jan: str
    feb: str
    mar: str
    apr: str
    may: str
    jun: str
    jul: str
    aug: str
    sep: str
    oct: str
    nov: str
    dec: str
    peak_heating_1: str
    peak_heating_2: str
    peak_cooling_1: str
    peak_cooling_2: str
    PER: str
    latitude: str
    longitude: str
    elevation: str
    elevation_unit: str
    name: str
    comment: str
    display_name: str
    summer_delta_t: str
    summer_delta_t_unit: str
    source: str


class ClimateUDBlockRows(BaseModel):
    temperature_air: InputItem
    radiation_north: InputItem
    radiation_east: InputItem
    radiation_south: InputItem
    radiation_west: InputItem
    radiation_global: InputItem
    temperature_dewpoint: InputItem
    temperature_sky: InputItem


class ClimateUDBlock(BaseModel):
    start_row: int
    locator_col_header: str
    locator_string_header: str
    input_columns: ClimateUDBlockCol
    input_rows: ClimateUDBlockRows


class ClimateActiveBlock(BaseModel):
    start_row: int
    end_row: int
    start_col: str
    end_col: str


class Climate(BaseModel):
    name: str
    active_dataset: ClimateActiveDataset
    active_block: ClimateActiveBlock
    ud_block: ClimateUDBlock
    named_ranges: ClimateNamedRanges
    defined_ranges: ClimateDefinedRanges
    library_validation_ranges: ClimateLibraryValidationRanges | None = None
    user_defined_selectors: ClimateUserDefinedSelectors | None = None


# -----------------------------------------------------------------------------


class UValuesRsiSelectors(BaseModel):
    """The PHPP 'U-values' orientation selector strings which drive the interior surface resistance (Rsi)."""

    wall: str
    roof: str
    floor: str


class UValuesRseSelectors(BaseModel):
    """The PHPP 'U-values' adjacency selector strings which drive the exterior surface resistance (Rse)."""

    exterior: str
    ground: str
    ventilated: str


class UValuesConstructorInputs(BaseModel):
    display_name: InputItem
    r_si: InputItem
    r_se: InputItem
    r_si_selectors: UValuesRsiSelectors
    r_se_selectors: UValuesRseSelectors
    interior_insulation: InputItem
    sec_1_description: InputItem
    sec_1_conductivity: InputItem
    sec_2_description: InputItem
    sec_2_conductivity: InputItem
    sec_3_description: InputItem
    sec_3_conductivity: InputItem
    thickness: InputItem
    u_val_supplement: InputItem
    variants_layer_name: str
    variants_conductivity: str
    variants_thickness: str
    sec_2_percentage: InputItem
    sec_3_percentage: InputItem
    phpp_id_num_col_offset: int
    name_row_offset: int
    rse_row_offset: int
    rsi_row_offset: int
    first_layer_row_offset: int
    last_layer_row_offset: int
    result_val_col: str
    result_val_row_offset: int
    result_val_unit: str


class UValuesConstructor(BaseModel):
    locator_col_header: str
    locator_string_header: str
    inputs: UValuesConstructorInputs


class UValues(BaseModel):
    name: str
    constructor: UValuesConstructor


# -----------------------------------------------------------------------------


class AreasDataInput(BaseModel):
    locator_col: str
    locator_string: str
    input_column: str
    input_row_offset: int
    unit: str


class AreasSurfaceInputs(BaseModel):
    description: InputItem
    group_number: InputItem
    quantity: InputItem
    area: InputItem
    assembly_id: InputItem
    orientation: InputItem
    angle: InputItem
    shading: InputItem
    absorptivity: InputItem
    emissivity: InputItem


class AreasThermalBridgeInputs(BaseModel):
    description: InputItem
    group_number: InputItem
    quantity: InputItem
    length: InputItem
    psi_value: InputItem
    fRsi_value: InputItem


class AreasThermalBridgeRows(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    inputs: AreasThermalBridgeInputs


class AreasTemperatureFactors(BaseModel):
    """The columns of the user-defined temperature reduction factors. PHPP 9 has one factor, and no such block."""

    heating_demand: str
    heating_load: str
    cooling_demand: str
    cooling_load: str
    passive_cooling: str


class AreasSummaryRows(BaseModel):
    temp_zones: str
    area_type: str
    group_number: str
    area: str
    average_u_value: str
    temperature_factors: AreasTemperatureFactors | None = None


class AreasSurfaceRows(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    inputs: AreasSurfaceInputs


class AreasDefinedRanges(BaseModel):
    treated_floor_area: InputItem
    window_area_north: InputItem
    window_area_east: InputItem
    window_area_south: InputItem
    window_area_west: InputItem
    window_area_horizontal: InputItem
    door_area: InputItem
    exposed_wall_area: InputItem
    ground_wall_area: InputItem
    roof_ceiling_area: InputItem
    floor_area: InputItem


class Areas(BaseModel):
    name: str
    summary_rows: AreasSummaryRows
    surface_rows: AreasSurfaceRows
    tfa_input: AreasDataInput
    thermal_bridge_rows: AreasThermalBridgeRows
    defined_ranges: AreasDefinedRanges


# -----------------------------------------------------------------------------


class GroundSection(BaseModel):
    """The column letters of one of the three side-by-side 'Ground' building sections."""

    selector: str
    left: str
    right: str


class GroundInput(BaseModel):
    """One 'Ground' input: its column role within a section, and its row offset from the located header.

    'unit' is the unit PHPP calculates with. The IP editions take R-values where the names below say U-value or
    conductivity. 'label_unit' is the unit PHPP shows beside the cell, if that is another one. PHPP 10.4 IP has
    four of these: its hidden 'Ground SI' worksheet converts them from other units.
    """

    column: Literal["selector", "left", "right"]
    row_offset: int
    unit: str | None = None
    label_unit: str | None = None


class GroundInputs(BaseModel):
    soil_conductivity: GroundInput
    soil_heat_capacity: GroundInput
    perimeter: GroundInput
    groundwater_depth: GroundInput
    groundwater_flow_rate: GroundInput

    slab_on_grade: GroundInput
    slab_perim_insulation_width: GroundInput
    slab_perim_insulation_thickness: GroundInput
    slab_perim_insulation_conductivity: GroundInput
    slab_perim_insulation_horizontal: GroundInput
    slab_interior_wall_area: GroundInput
    slab_interior_wall_u_value: GroundInput

    heated_basement: GroundInput
    heated_basement_wall_below_area: GroundInput
    heated_basement_wall_below_u_value: GroundInput

    unheated_basement: GroundInput
    unheated_basement_wall_above_area: GroundInput
    unheated_basement_wall_above_u_value: GroundInput
    unheated_basement_wall_below_area: GroundInput
    unheated_basement_wall_below_u_value: GroundInput
    unheated_basement_interior_wall_area: GroundInput
    unheated_basement_interior_wall_u_value: GroundInput
    unheated_basement_air_change_rate: GroundInput
    unheated_basement_floor_u_value: GroundInput
    unheated_basement_volume: GroundInput

    crawlspace: GroundInput
    crawlspace_floor_u_value: GroundInput
    crawlspace_vent_opening_area: GroundInput
    crawlspace_wall_height: GroundInput
    crawlspace_wind_velocity: GroundInput
    crawlspace_wall_u_value: GroundInput
    crawlspace_wind_shield_factor: GroundInput
    crawlspace_interior_wall_area: GroundInput
    crawlspace_interior_wall_u_value: GroundInput


class GroundInputBlock(BaseModel):
    locator_col_header: str
    locator_string_header: str
    sections: list[GroundSection]
    inputs: GroundInputs


class Ground(BaseModel):
    name: str
    #: None where the worksheet layout is not mapped (PHPP 9.x). The writer skips those.
    input_block: GroundInputBlock | None = None


# -----------------------------------------------------------------------------


class ComponentsGlazingsInputs(BaseModel):
    id: InputItem
    description: InputItem
    g_value: InputItem
    u_value: InputItem


class ComponentsFramesInputs(BaseModel):
    id: InputItem
    description: InputItem
    u_value_left: InputItem
    u_value_right: InputItem
    u_value_bottom: InputItem
    u_value_top: InputItem
    width_left: InputItem
    width_right: InputItem
    width_bottom: InputItem
    width_top: InputItem
    psi_g_left: InputItem
    psi_g_right: InputItem
    psi_g_bottom: InputItem
    psi_g_top: InputItem
    psi_i_left: InputItem
    psi_i_right: InputItem
    psi_i_bottom: InputItem
    psi_i_top: InputItem


class ComponentsVentilatorsInputs(BaseModel):
    id: InputItem
    display_name: InputItem
    sensible_heat_recovery: InputItem
    latent_heat_recovery: InputItem
    electric_efficiency: InputItem
    min_m3h: InputItem
    max_m3h: InputItem
    pa_per_section: InputItem
    pa_per_fittings: InputItem
    frost_protection_reqd: InputItem
    noise_35DBA: InputItem
    noise_supply_air: InputItem
    noise_extract_air: InputItem
    additional_info: InputItem


class ComponentsGlazings(BaseModel):
    """
    Note: this is done differently for glazing than everywhere else because
    in PHPP10, there is a potential Excel formula error in cell IH9 where it
    references the climate data. If the climate is NOT already set, this will
    Error. Then because of a bug in MacOS AppleScript:
    (https://github.com/xlwings/xlwings/issues/1924) XL-Wings will silently pass
    by this cell, which then throws off the row count. Therefor to avoid,
    just hard-coding the start row in this case.
    """

    entry_column: str
    entry_start_row: int
    header_start_row: int
    # -- PHPP's own entries, in the last rows of the user-defined block. PHX neither overwrites nor clears them.
    supplied_rows: int
    inputs: ComponentsGlazingsInputs


class ComponentsFrames(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    supplied_rows: int  # -- see ComponentsGlazings
    inputs: ComponentsFramesInputs


class ComponentsVentilators(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    supplied_rows: int  # -- see ComponentsGlazings
    inputs: ComponentsVentilatorsInputs


class Components(BaseModel):
    name: str
    glazings: ComponentsGlazings
    frames: ComponentsFrames
    ventilators: ComponentsVentilators


# -----------------------------------------------------------------------------


class WindowWindowRowsColumns(BaseModel):
    quantity: InputItem
    description: InputItem
    orientation_angle: InputItem
    vertical_angle: InputItem
    orientation_label: InputItem
    width: InputItem
    height: InputItem
    host: InputItem
    glazing_id: InputItem
    frame_id: InputItem
    psi_i_left: InputItem
    psi_i_right: InputItem
    psi_i_bottom: InputItem
    psi_i_top: InputItem
    window_area: InputItem
    glazing_area: InputItem
    glazing_fraction: InputItem
    u_w: InputItem
    u_w_installed: InputItem
    comfort_exempt: InputItem
    comfort_temp: InputItem
    variant_input: InputItem


class WindowWindowRows(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    # -- What the four psi-install cells of an empty row hold: 1 ("use the value from Components"), or None.
    empty_row_psi_install: int | None
    inputs: WindowWindowRowsColumns


class WindowWindowRowsEnd(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str


class Windows(BaseModel):
    name: str
    window_rows: WindowWindowRows
    window_rows_end: WindowWindowRowsEnd


# -----------------------------------------------------------------------------


class ShadingRowInputs(BaseModel):
    h_hori: InputItem
    d_hori: InputItem
    o_reveal: InputItem
    d_reveal: InputItem
    o_over: InputItem
    d_over: InputItem
    r_other_winter: InputItem
    r_other_summer: InputItem
    temp_z: InputItem
    regulated: InputItem


class ShadingRows(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    inputs: ShadingRowInputs


class ShadingRowsEnd(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str


class Shading(BaseModel):
    name: str
    shading_rows: ShadingRows
    shading_rows_end: ShadingRowsEnd


# -----------------------------------------------------------------------------


class VentilationInputItem(BaseModel):
    locator_col: str
    locator_string: str
    input_column: str
    unit: str | None = None
    options: dict | None = None


class Ventilation(BaseModel):
    name: str
    vent_type: VentilationInputItem
    wind_protection_class: VentilationInputItem | None = None
    wind_coeff_e: VentilationInputItem | None = None
    wind_coeff_f: VentilationInputItem | None = None
    airtightness_n50: VentilationInputItem
    airtightness_Vn50: VentilationInputItem
    multi_unit_on: VentilationInputItem
    variants_col: str


# -----------------------------------------------------------------------------


class AddnlVentInputsRooms(BaseModel):
    quantity: InputItem
    display_name: InputItem
    vent_unit_assigned: InputItem
    weighted_floor_area: InputItem
    clear_height: InputItem
    V_sup: InputItem
    V_eta: InputItem
    V_trans: InputItem
    operating_hours: InputItem
    operating_days: InputItem
    holiday_days: InputItem
    period_high_speed: InputItem
    period_high_time: InputItem
    period_standard_speed: InputItem
    period_standard_time: InputItem
    period_minimum_speed: InputItem
    period_minimum_time: InputItem


class AddnlVentInputsUnits(BaseModel):
    quantity: InputItem
    display_name: InputItem
    unit_selected: InputItem
    oda_sup_pa: InputItem
    eta_eha_pa: InputItem
    addnl_pa: InputItem
    ext_location: InputItem
    subsoil_hr: InputItem
    frost_protection_type: InputItem
    temperature_below_defrost_used: InputItem


class AddnlVentInputsDucts(BaseModel):
    quantity: InputItem
    diameter: InputItem
    width: InputItem
    height: InputItem
    insul_thickness: InputItem
    insul_conductivity: InputItem
    insul_reflective: InputItem
    duct_length: InputItem
    is_supply_flag: InputItem
    is_exhaust_flag: InputItem
    duct_assign_1: InputItem
    duct_assign_2: InputItem
    duct_assign_3: InputItem
    duct_assign_4: InputItem
    duct_assign_5: InputItem
    duct_assign_6: InputItem
    duct_assign_7: InputItem
    duct_assign_8: InputItem
    duct_assign_9: InputItem
    duct_assign_10: InputItem


class AddnlVentRoomsInputBlockRooms(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    last_col: str
    locator_string_entry: str
    inputs: AddnlVentInputsRooms


class AddnlVentRoomsInputBlockUnits(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    inputs: AddnlVentInputsUnits


class AddnlVentRoomsInputBlockDucts(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    locator_string_end: str
    first_entry_row_offset: int
    inputs: AddnlVentInputsDucts


class AddnlVent(BaseModel):
    name: str
    rooms: AddnlVentRoomsInputBlockRooms
    units: AddnlVentRoomsInputBlockUnits
    ducts: AddnlVentRoomsInputBlockDucts


# -----------------------------------------------------------------------------


class HeatingDemand(BaseModel):
    name: str
    unit: str
    col_kWh_year: str
    col_kWh_m2_year: str
    row_total_losses_transmission: int
    row_total_losses_ventilation: int
    row_total_losses: int
    row_total_gains_solar: int
    row_total_gains_internal: int
    row_utilization_factor: int
    row_useful_gains: int
    row_annual_demand: int


class HeatingPeakLoad(BaseModel):
    name: str
    unit: str
    col_weather_1: str
    col_weather_2: str
    row_total_losses_transmission: int
    row_total_losses_ventilation: int
    row_total_losses: int
    row_total_gains_solar: int
    row_total_gains_internal: int
    row_total_gains: int
    row_total_load: int


# -----------------------------------------------------------------------------


class CoolingDemand(BaseModel):
    name: str
    unit: str
    col_kWh_year: str
    col_kWh_m2_year: str
    row_total_losses_transmission: int
    row_total_losses_ventilation: int
    row_total_losses: int
    row_utilization_factor: int
    row_useful_losses: int
    row_total_gains_solar: int
    row_total_gains_internal: int
    row_total_gains: int
    row_annual_sensible_demand: int
    row_annual_latent_demand: int
    address_specific_latent_cooling_demand: str
    address_tfa: str


class CoolingPeakLoad(BaseModel):
    name: str
    unit: str
    col_weather_1: str
    col_weather_2: str
    row_total_losses_transmission: int
    row_total_losses_ventilation: int
    row_total_gains_solar: int
    row_total_gains_internal: int
    row_total_sensible_load: int
    row_total_latent_load: int


# -----------------------------------------------------------------------------


class SummVentInputItem(BaseModel):
    locator_col: str
    locator_string: str
    input_column: str
    option_row_offsets: list[int]
    options: dict[str, int]


class SummVentPhppResult(BaseModel):
    """The cell with PHPP's own result, in 'column' of the row that has the label."""

    locator_col: str
    locator_string: str
    column: str


class SummVentWindowInputItem(BaseModel):
    """A window air change rate. An empty PHPP links the input to 'phpp_result', or holds 0 if there is none."""

    locator_col: str
    locator_string: str
    input_column: str
    phpp_result: SummVentPhppResult | None = None


class ColSummVent(BaseModel):
    hrv_summer_mode: SummVentInputItem | None = None
    window_ach_day: SummVentWindowInputItem | None = None
    window_ach_night: SummVentWindowInputItem | None = None


class SummVent(BaseModel):
    name: str
    columns: ColSummVent


# -----------------------------------------------------------------------------


class SupplyAirCoolingUnits(BaseModel):
    used: str
    num_units: str
    device_type_name: str
    SEER: str


class RecirculationAirCoolingUnits(BaseModel):
    used: str
    num_units: str
    device_type_name: str
    SEER: str


class DehumidificationCoolingUnits(BaseModel):
    used: str
    waste_heat_to_room: str
    SEER: str


class PanelCoolingUnits(BaseModel):
    used: str
    device_type_name: str
    SEER: str


class CoolingUnits(BaseModel):
    name: str
    SEER_unit: str
    supply_air: SupplyAirCoolingUnits
    recirculation_air: RecirculationAirCoolingUnits
    dehumidification: DehumidificationCoolingUnits
    panel: PanelCoolingUnits


# -----------------------------------------------------------------------------


class DhwRecircPipingInputRows(BaseModel):
    total_length: InputItem
    diameter: InputItem
    insul_thickness: InputItem
    insul_reflective: InputItem
    insul_conductivity: InputItem
    daily_period: InputItem
    water_temp: InputItem


class DhwRecircPiping(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    input_rows_offset: DhwRecircPipingInputRows
    input_col_start: str


class DhwBranchPipingInputRows(BaseModel):
    water_temp: InputItem
    diameter: InputItem
    total_length: InputItem
    num_taps: int


class DhwBranchPiping(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    input_rows_offset: DhwBranchPipingInputRows
    input_col_start: str


class DhwTankInputOptions(BaseModel):
    options: dict


class DhwTankInputColumns(BaseModel):
    tank_1: str
    tank_2: str
    tank_buffer: str


class DhwTankInputRows(BaseModel):
    tank_type: InputItem
    standby_losses: InputItem
    storage_capacity: InputItem
    standby_fraction: InputItem
    tank_location: InputItem
    water_temp: InputItem


class DhwTanks(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    entry_row_start: int
    input_columns: DhwTankInputColumns
    tank_type: DhwTankInputOptions
    tank_location: DhwTankInputOptions
    input_rows: DhwTankInputRows


class Dhw(BaseModel):
    name: str
    recirc_piping: DhwRecircPiping
    branch_piping: DhwBranchPiping
    tanks: DhwTanks


# -----------------------------------------------------------------------------


class RangesSolarDhw(BaseModel):
    footprint: str
    annual_dhw_contribution: str
    annual_dhw_energy: str
    annual_heating_contribution: str
    annual_heating_energy: str


class SolarDhw(BaseModel):
    name: str
    footprint_unit: str
    energy_unit: str
    ranges: RangesSolarDhw


# -----------------------------------------------------------------------------


class ColsSolarPV(BaseModel):
    systems_start: str
    systems_end: str


class RowsSolarPV(BaseModel):
    systems_start: int
    current: int
    voltage: int
    num_panels: int
    name: int
    footprint: int
    annual_energy: int
    systems_end: int


class SolarPv(BaseModel):
    name: str
    footprint_unit: str
    energy_unit: str
    columns: ColsSolarPV
    rows: RowsSolarPV


# -----------------------------------------------------------------------------


class ElectricityInputColumns(BaseModel):
    selection: str
    used: str
    in_conditioned_space: str
    energy_demand_per_use: str
    utilization_factor: str
    frequency: str
    reference_quantity: str
    annual_energy_demand: str


class ElectricityInputRow(BaseModel):
    data: int
    selection: int
    selection_options: dict


class ElectricityDryerInputRow(ElectricityInputRow):
    """The clothes dryer rows. A gas dryer enters its gas use on a row of its own."""

    gas_data: int


class ElectricityInputRows(BaseModel):
    dishwasher: ElectricityInputRow
    clothes_washing: ElectricityInputRow
    clothes_drying: ElectricityDryerInputRow
    refrigerator: ElectricityInputRow
    freezer: ElectricityInputRow
    fridge_freezer: ElectricityInputRow
    cooking: ElectricityInputRow
    lighting: ElectricityInputRow
    lighting_interior: ElectricityInputRow
    lighting_exterior: ElectricityInputRow
    consumer_elec: ElectricityInputRow
    small_appliances: ElectricityInputRow


class ElectricityRowSpan(BaseModel):
    first: int
    last: int

    @property
    def rows(self) -> range:
        """Every worksheet row in the span, inclusive of both ends."""
        return range(self.first, self.last + 1)


class ElectricityOtherDevices(BaseModel):
    """PHPP's 'Other devices' block.

    ``standard_rows`` are the prefilled PHI standard devices (batteries, router,
    TV ... in PHPP 10; consumer electronics and small appliances in PHPP 9).
    ``annual_rows`` are the blank rows where the result is quantity x energy, with
    the energy in kWh/a. They are the only residential input that takes a device's
    annual energy. The unit is kWh in the IP editions too.
    """

    description_column: str
    standard_rows: ElectricityRowSpan
    annual_rows: ElectricityRowSpan


class ElectricitySIInputs(BaseModel):
    """Inputs that an IP edition calculates from its SI worksheet and not from the visible one.

    Most visible IP inputs feed the SI worksheet. These do not: PHPP 10 shows the SI input
    through a formula on the visible worksheet, and PHPP 9 has an unconnected input on both.
    """

    sheet_name: str
    cells: list[str]
    write_visible_cell: bool


class Electricity(BaseModel):
    name: str
    input_columns: ElectricityInputColumns
    input_rows: ElectricityInputRows
    other_devices: ElectricityOtherDevices
    si_inputs: ElectricitySIInputs | None = None


# -----------------------------------------------------------------------------


class ColUseNonRes(BaseModel): ...


class UseNonRes(BaseModel):
    name: str
    columns: ColUseNonRes


# -----------------------------------------------------------------------------


class InputsLightingRowsElecNonRes(BaseModel):
    room_zone_name: str
    net_floor_area: str
    utilization_profile: str
    room_has_window: str
    room_angle_from_north: str
    room_orientation: str
    factor: str
    glazing_light_transmission: str
    room_depth: str
    room_width: str
    room_height: str
    lintel_height: str
    window_width: str
    daily_utilization: str
    nominal_illumination: str
    installed_power: InputItem
    lighting_control: str
    motion_detector_used: str
    utilization_hours_year: str
    ud_annual_full_load_hours: str
    annual_full_load_hours: str
    daily_full_load_hours: str
    annual_energy_demand: str


class LightingRowsElecNonRes(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    locator_string_exit: str
    inputs: InputsLightingRowsElecNonRes


class ElecNonRes(BaseModel):
    name: str
    lighting_rows: LightingRowsElecNonRes


# -----------------------------------------------------------------------------


class ColIhgNonRes(BaseModel): ...


class IhgNonRes(BaseModel):
    name: str
    columns: ColIhgNonRes


# -----------------------------------------------------------------------------


class ColAuxElec(BaseModel): ...


class AuxElec(BaseModel):
    name: str
    columns: ColAuxElec


# -----------------------------------------------------------------------------


class PerColumns(BaseModel):
    calculated_efficiency: str
    user_determined_efficiency: str
    final_energy: str
    per_energy: str
    pe_energy: str
    co2_emissions: str


class PerAddresses(BaseModel):
    tfa: str
    footprint: str


class PerDataBlock(BaseModel):
    locator_string_heading: str
    locator_string_start: str
    locator_string_end: str | None = None


class PerNamedRanges(BaseModel):
    heating_type_1: str
    heating_type_2: str


class PerHeatingTypesBlock(BaseModel):
    range_start: str
    range_end: str


class Per(BaseModel):
    name: str
    locator_col: str
    unit: str
    named_ranges: PerNamedRanges
    columns: PerColumns
    addresses: PerAddresses
    heating_types: PerHeatingTypesBlock
    heating: PerDataBlock
    cooling: PerDataBlock
    dhw: PerDataBlock
    household_electric: PerDataBlock
    additional_gas: PerDataBlock
    energy_generation: PerDataBlock


# -----------------------------------------------------------------------------


class ColHp(BaseModel): ...


class Hp(BaseModel):
    name: str
    columns: ColHp


class ColBoiler(BaseModel): ...


class Boiler(BaseModel):
    name: str
    columns: ColBoiler


class DataVersion(BaseModel):
    locator_col_header: str
    locator_string_header: str
    locator_col_entry: str
    locator_string_entry: str
    input_column: dict


class Data(BaseModel):
    name: str
    version: DataVersion


# -----------------------------------------------------------------------------


class OverviewBasicData(BaseModel):
    address_number_dwellings_res: str
    address_number_dwellings_nonres: str
    address_number_occupants_res: str
    address_number_occupants_nonres: str
    address_project_name: str


class OverviewBuildingEnvelope(BaseModel):
    address_area_envelope: InputItem
    address_area_tfa: InputItem


class OverviewVentilation(BaseModel):
    vn50: InputItem


class Overview(BaseModel):
    name: str
    basic_data: OverviewBasicData
    building_envelope: OverviewBuildingEnvelope
    ventilation: OverviewVentilation


class EasyPh(BaseModel):
    name: str


# -----------------------------------------------------------------------------


class PhppShape(BaseModel):
    VERIFICATION: Verification
    VARIANTS: Variants
    CLIMATE: Climate
    UVALUES: UValues
    AREAS: Areas
    GROUND: Ground
    COMPONENTS: Components
    WINDOWS: Windows
    SHADING: Shading
    VENTILATION: Ventilation
    ADDNL_VENT: AddnlVent
    HEATING_DEMAND: HeatingDemand
    HEATING_PEAK_LOAD: HeatingPeakLoad
    COOLING_DEMAND: CoolingDemand
    COOLING_PEAK_LOAD: CoolingPeakLoad
    SUMM_VENT: SummVent
    COOLING_UNITS: CoolingUnits
    DHW: Dhw
    SOLAR_DHW: SolarDhw
    SOLAR_PV: SolarPv
    ELECTRICITY: Electricity
    USE_NON_RES: UseNonRes
    ELEC_NON_RES: ElecNonRes
    AUX_ELEC: AuxElec
    IHG_NON_RES: IhgNonRes
    PER: Per
    HP: Hp
    BOILER: Boiler
    DATA: Data
    OVERVIEW: Overview
    EASY_PH: EasyPh
