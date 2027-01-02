# -*- Python Version: 3.10 -*-

"""Controller for managing the PHPP Connection."""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Sequence
from itertools import islice
from typing import NamedTuple

from PHX.model import building, certification, components, constructions, geometry, ground, hvac, phx_site, project
from PHX.model.enums.building import ComponentExposureExterior, ComponentFaceType, WindExposureType, ZoneType
from PHX.model.enums.hvac import PhxHotWaterTankType
from PHX.model.shades import shades_in_use
from PHX.PHPP import phpp_localization, sheet_io
from PHX.PHPP.phpp_localization.shape_model import PhppShape
from PHX.PHPP.phpp_model import (
    areas_custom_groups,
    areas_data,
    areas_surface,
    areas_thermal_bridges,
    climate_entry,
    component_frame,
    component_glazing,
    component_vent,
    electricity_item,
    exhaust_vent,
    ground_data,
    hot_water_piping,
    hot_water_tank,
    shading_rows,
    summ_vent_data,
    uvalues_constructor,
    vent_ducts,
    vent_space,
    vent_units,
    ventilation_data,
    verification_data,
    version,
    windows_rows,
)
from PHX.PHPP.sheet_io import io_components, io_windows
from PHX.PHPP.sheet_io.io_exceptions import (
    ExhaustUnitCapacityException,
    SeveralVariantsException,
    SurfaceAssemblyException,
    VentilatorCapacityException,
    WindowTypeCapacityException,
)
from PHX.PHPP.sheet_io.io_hot_water import PIPE_COLUMN_COUNT
from PHX.xl import xl_app
from PHX.xl.xl_data import xl_writable
from PHX.xl.xl_typing import xl_Sheet_Protocol


def get_ap_element_from_dict(
    _window_name: str, _dict: dict[str, components.PhxApertureElement]
) -> components.PhxApertureElement:
    """Return the PhxApertureElement with the specified name from the dict.

    When reading from excel, the name MIGHT come in as a float. This means
    that any windows with a numerical name (ie: '106', '205', etc.) will get
    converted to a float in excel (ie: '106' -> 106.0) and get read back in
    that way. To support names 106, 106.0, '106' and '106.0' properly, try them
    with a fallback sequence.
    """

    try:
        # If its a normal string name...
        return _dict[_window_name]
    except KeyError:
        pass

    try:
        # If it is a 'float' name (ie: 106.0)
        return _dict[str(float(_window_name))]
    except (KeyError, ValueError):
        pass

    try:
        # If it is an 'int' name (ie: 106)
        return _dict[str(int(float(_window_name)))]
    except (KeyError, ValueError):
        pass

    raise KeyError(
        f"Error: The window '{_window_name}' read back from the PHPP 'Windows' worksheet "
        f"was not found in the PHX-Model? Valid PHX window names include: {sorted(_dict.keys())[:25]}"
    )


# -- Every blank PHPP has at least this many ventilator rows, on 'Addl vent' (10) and on 'Components' (95 or 96).
# -- Users can only add rows, so a project with no more ventilators than this needs no check of the workbook.
_MIN_VENTILATOR_ROWS = 10

# -- The same for window types, on 'Components': 50 frame rows, and 89 or 91 glazing rows.
_MIN_WINDOW_TYPE_ROWS = 50

# -- A model can hold hundreds of shading objects.
_MAX_NAMES_IN_WARNING = 5

# -- The tank columns that PHX fills on 'DHW+Distribution'.
_MAX_HOT_WATER_TANKS = 2


def _frame_entry(_window_type: constructions.PhxConstructionWindow) -> tuple:
    """Return the name and values that make two window types the same entry in the PHPP frame list."""
    return (
        _window_type.frame_type_display_name,
        *((frame.width, frame.u_value, frame.psi_glazing, frame.psi_install) for frame in _window_type.frames),
    )


def _glazing_entry(_window_type: constructions.PhxConstructionWindow) -> tuple:
    """Return the name and values that make two window types the same entry in the PHPP glazing list."""
    return _window_type.glazing_type_display_name, _window_type.glass_g_value, _window_type.u_value_glass


def _find_entry_rows(_entries: list[tuple], _row_count: int) -> list[int | None]:
    """Return the index of the PHPP row each entry uses, when only the first '_row_count' entries are written.

    An entry past the last row uses the row of an identical entry. It is None if there is none.
    """
    first_row: dict[tuple, int] = {}
    for i, entry in enumerate(_entries[:_row_count]):
        first_row.setdefault(entry, i)
    return [i if i < _row_count else first_row.get(entry) for i, entry in enumerate(_entries)]


def _worksheet_order(_display_name: str) -> str:
    """Sort key for the rows of the 'Areas', 'Windows' and 'Shading' worksheets."""
    return _display_name.lower()


def _with_length(
    _pipe_groups: list[list[hvac.PhxPipeSegment]],
) -> list[list[hvac.PhxPipeSegment]]:
    """Return the pipe groups that have a length, so that an empty one takes no column on 'DHW+Distribution'."""
    return [group for group in _pipe_groups if sum(segment.length_m for segment in group) > 0]


def _select_hot_water_tanks(
    _tanks: list[hvac.PhxHotWaterTank],
) -> tuple[list[hvac.PhxHotWaterTank], list[hvac.PhxHotWaterTank]]:
    """Return the tanks that get a column in PHPP, in their order, and the tanks with storage that do not.

    A tank of the type 'no storage' has no heat losses, so it gives up its column first.
    """

    def has_storage(_tank: hvac.PhxHotWaterTank) -> bool:
        return _tank.params.tank_type != PhxHotWaterTankType.NONE

    by_need = sorted(range(len(_tanks)), key=lambda i: not has_storage(_tanks[i]))
    selected = sorted(by_need[:_MAX_HOT_WATER_TANKS])
    left_out = [_tanks[i] for i in by_need[_MAX_HOT_WATER_TANKS:] if has_storage(_tanks[i])]
    return [_tanks[i] for i in selected], left_out


def _describe_pipe_group(_segments: list[hvac.PhxPipeSegment]) -> str:
    """Return the diameter and length of a group of pipes that share one diameter."""
    length = sum(segment.length_m for segment in _segments)
    return f"{_segments[0].diameter_mm:g} mm ({length:.1f} m long)"


class _HostedWindow(NamedTuple):
    """One window of the model, with the surface that hosts it, or None if it is in no surface."""

    aperture: components.PhxComponentAperture
    element: components.PhxApertureElement
    polygon: geometry.PhxPolygon
    host_surface: geometry.PhxPolygon | None


def _find_host_surface(
    _component: components.PhxComponentOpaque, _window: geometry.PhxPolygon
) -> geometry.PhxPolygon | None:
    """Return the surface of a Component that a window is in, or None.

    A WUFI file can leave a window out of the child polygons of every surface. PHPP takes the orientation of a
    window from its surface, so the window then gets the surface in its own plane that it fits best, or the nearest.
    """
    for surface in _component.polygons:
        if _window.id_num in surface.child_polygon_ids or _window.id_num in surface.gap_openings:
            return surface
    fits = [(surface.fit_of_opening(_window), surface) for surface in _component.polygons]
    in_plane = [(fit, surface) for fit, surface in fits if fit is not None]
    return min(in_plane, key=lambda fit_and_surface: fit_and_surface[0], default=(None, None))[1]


class PHPPConnection:
    """Interface for a PHPP Excel Document."""

    # -- The windows on 'Windows' before 'write_project_window_surfaces' wrote it, until 'Shading' is written too.
    _earlier_windows: list[io_windows.WindowInRow | None] | None = None

    def __init__(self, _xl: xl_app.XLConnection):
        # -- Setup the Excel connection and facade object.
        self.xl = _xl

        # -- Get the localized (units, language) PHPP Shape with worksheet names and column locations
        self.version = self.get_phpp_version()
        self.shape: PhppShape = phpp_localization.get_phpp_shape(self.xl, self.version)
        self.easyPh = self.is_easyPh()

        # -- Setup all the individual worksheet Classes.
        self.verification = sheet_io.Verification(self.xl, self.shape.VERIFICATION)
        self.climate = sheet_io.Climate(self.xl, self.shape.CLIMATE)
        self.u_values = sheet_io.UValues(self.xl, self.shape.UVALUES)
        self.components = sheet_io.Components(self.xl, self.shape.COMPONENTS)
        self.areas = sheet_io.Areas(self.xl, self.shape.AREAS)
        self.ground = sheet_io.Ground(self.xl, self.shape.GROUND)
        self.windows = sheet_io.Windows(self.xl, self.shape.WINDOWS)
        self.shading = sheet_io.Shading(self.xl, self.shape.SHADING)
        self.addnl_vent = sheet_io.AddnlVent(self.xl, self.shape.ADDNL_VENT)
        self.heating = sheet_io.HeatingDemand(self.xl, self.shape.HEATING_DEMAND)
        self.heating_load = sheet_io.HeatingPeakLoad(self.xl, self.shape.HEATING_PEAK_LOAD)
        self.cooling = sheet_io.CoolingDemand(self.xl, self.shape.COOLING_DEMAND)
        self.cooling_load = sheet_io.CoolingPeakLoad(self.xl, self.shape.COOLING_PEAK_LOAD)
        self.ventilation = sheet_io.Ventilation(self.xl, self.shape.VENTILATION)
        self.summ_vent = sheet_io.SummVent(self.xl, self.shape.SUMM_VENT)
        self.hot_water = sheet_io.HotWater(self.xl, self.shape.DHW)
        self.electricity = sheet_io.Electricity(self.xl, self.shape.ELECTRICITY)
        self.variants = sheet_io.Variants(self.xl, self.shape.VARIANTS)
        self.per = sheet_io.PER(self.xl, self.shape.PER)
        self.overview = sheet_io.Overview(self.xl, self.shape.OVERVIEW)
        self.use_non_res = sheet_io.UseNonRes(self.xl, self.shape.USE_NON_RES)
        self.elec_non_res = sheet_io.ElecNonRes(self.xl, self.shape.ELEC_NON_RES)
        self.ihg_non_res = sheet_io.IhgNonRes(self.xl, self.shape.IHG_NON_RES)
        self.cooling_units = sheet_io.CoolingUnits(self.xl, self.shape.COOLING_UNITS)
        self.solar_dhw = sheet_io.SolarDHW(self.xl, self.shape.SOLAR_DHW)
        self.solar_pv = sheet_io.SolarPV(self.xl, self.shape.SOLAR_PV)

    def get_data_worksheet(self) -> xl_Sheet_Protocol:
        """Return the 'Data' worksheet from the active PHPP file, support English, German, Spanish."""
        valid_data_worksheet_names = ["DATA", "DATEN", "DATOS"]
        worksheet_names = self.xl.worksheet_names
        for worksheet_name in valid_data_worksheet_names:
            if worksheet_name in worksheet_names:
                return self.xl.get_sheet_by_name(worksheet_name)

        raise Exception(
            f"Error: Cannot find a '{valid_data_worksheet_names}' worksheet in the Excel file: {self.xl.wb.name}?"
        )

    def get_phpp_version(
        self,
        _search_col: str = "A",
        _row_start: int = 1,
        _row_end: int = 10,
    ) -> version.PHPPVersion:
        """Find the PHPP Version and Language of the active xl-file.

        Arguments:
        ----------
            * _xl (xl_app.XLConnection):
            * _search_col (str)
            * _row_start (int) default=1
            * _row_end (int) default=10

        Returns:
        --------
            * PHPPVersion: The PHPPVersion with a number and Language for the Active PHPP.
        """

        # ---------------------------------------------------------------------
        # -- Find the right 'Data' worksheet
        data_worksheet: xl_Sheet_Protocol = self.get_data_worksheet()

        # ---------------------------------------------------------------------
        # -- Pull the search Column data from the Active XL Instance
        data = self.xl.get_single_column_data(
            _sheet_name=data_worksheet.name,
            _col=_search_col,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        for i, xl_rang_data in enumerate(data, start=_row_start):
            if str(xl_rang_data).upper().strip().replace(" ", "").startswith("PHPP"):
                data_row = i
                break
        else:
            raise Exception(
                f"Error: Cannot determine the PHPP Version? Expected 'PHPP' in"
                f"col: {_search_col} of the {data_worksheet.name} worksheet?"
            )

        # ---------------------------------------------------------------------
        # -- Pull the search row data from the Active XL Instance
        data = self.xl.get_single_row_data(data_worksheet.name, data_row)
        data = [_ for _ in data if _ is not None and _ != ""]  # Filter out all the blanks

        # ---------------------------------------------------------------------
        # -- Find the right Version number
        raw_version_id: str = str(data[1])  # Use the second value in the row - data (will this always work?)
        ver_major, ver_minor = raw_version_id.split(".")

        # ---------------------------------------------------------------------
        # - Figure out the PHPP language
        # - In <v10 the actual language is not noted in the 'Data' worksheet, so
        # - use the PE factor name as a proxy
        language_search_data = {
            "1-PE-FAKTOREN": "DE",
            "1-FACTORES EP": "ES",
            "1-PE-FACTORS": "EN",
        }
        language = None
        for search_string in language_search_data:
            if search_string in str(data[-1]).upper().strip():
                language = language_search_data[search_string]
                language = language.strip().replace(" ", "_").replace(".", "_")
                break
        if not language:
            raise Exception(
                "Error: Cannot determine the PHPP language? Only English, German and Spanish are supported."
            )

        # ---------------------------------------------------------------------
        # -- Build the new PHPPVersion object
        return version.PHPPVersion(ver_major, ver_minor, language)

    def is_easyPh(self) -> bool:
        """Return True if the active PHPP file is an 'easyPH' file."""
        name = self.shape.EASY_PH.name.upper()
        return name in self.xl.worksheet_names

    def phpp_version_equals_phx_phi_cert_version(self, _phx_variant: project.PhxVariant) -> bool:
        """Return True if the PHX PHI Certification Version and the PHPP Version match."""
        return int(_phx_variant.phi_certification_major_version) == int(self.version.number_major)

    def _write_phi_certification_selections(self, _phx_variant: project.PhxVariant) -> None:
        """Write version-specific PHI certification selections for one Variant."""
        # --- Building Type / Use
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_building_category_type",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_building_category_type,
            )
        )
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_building_use_type",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_building_use_type,
            )
        )
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_building_ihg_type",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_building_ihg_type,
            )
        )
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_building_occupancy_type",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_building_occupancy_type,
            )
        )

        # --- Certification Config
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_certification_type",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_certification_type,
            )
        )
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_certification_class",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_certification_class,
            )
        )
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_pe_type",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_pe_type,
            )
        )
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_enerphit_type",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_enerphit_type,
            )
        )
        self.verification.write_item(
            verification_data.VerificationInput.enum(
                shape=self.shape.VERIFICATION,
                input_type="phi_retrofit_type",
                input_enum_value=_phx_variant.phi_cert.phi_certification_settings.phi_retrofit_type,
            )
        )

    def check_project_variants(self, phx_project: project.PhxProject) -> None:
        """Refuse, before anything is written, a project with more than one Variant.

        A PHPP describes one building. The lists would take the rows of every Variant, and a single cell, such
        as the treated floor area, only the last Variant's value. PHX cannot add the Variants together, because
        they may be versions of one building and not parts of it. Raises SeveralVariantsException.
        """
        if len(phx_project.variants) > 1:
            raise SeveralVariantsException([variant.name for variant in phx_project.variants])
        return None

    def write_certification_config(self, phx_project: project.PhxProject) -> None:
        if self.easyPh:
            return None

        version_warning_emitted = False
        for phx_variant in phx_project.variants:
            if not self.phpp_version_equals_phx_phi_cert_version(phx_variant):
                if not version_warning_emitted:
                    msg = (
                        f"\nPHPPVersionWarning: the HBJSON PHI Certification version "
                        f"(V={phx_variant.phi_certification_major_version}) does not match the PHPP Version "
                        f"(V={self.version.number_major}). Skipping PHI certification selections on the "
                        f"'{self.shape.VERIFICATION.name}' worksheet; dwelling units, setpoints, and mechanical "
                        f"cooling will still be written.\n"
                    )
                    self.xl.warn(msg)
                    version_warning_emitted = True
            else:
                self._write_phi_certification_selections(phx_variant)

            # ---- Model Parameters
            if not phx_variant.phius_cert.ph_building_data:
                continue
            self.verification.write_item(
                verification_data.VerificationInput.item(
                    shape=self.shape.VERIFICATION,
                    input_type="num_of_units",
                    input_data=phx_variant.phius_cert.ph_building_data.num_of_units,
                )
            )
            self.verification.write_item(
                verification_data.VerificationInput.item(
                    shape=self.shape.VERIFICATION,
                    input_type="setpoint_winter",
                    input_data=phx_variant.phius_cert.ph_building_data.setpoints.winter,
                    input_unit="C",
                    target_unit=self.shape.VERIFICATION.setpoint_winter.unit,
                )
            )
            self.verification.write_item(
                verification_data.VerificationInput.item(
                    shape=self.shape.VERIFICATION,
                    input_type="setpoint_summer",
                    input_data=phx_variant.phius_cert.ph_building_data.setpoints.summer,
                    input_unit="C",
                    target_unit=self.shape.VERIFICATION.setpoint_summer.unit,
                )
            )
            self.verification.write_item(
                verification_data.VerificationInput.item(
                    shape=self.shape.VERIFICATION,
                    input_type="mechanical_cooling",
                    input_data="x" if phx_variant.phius_cert.ph_building_data.setpoints.mechanical_cooling else "",
                )
            )

        return None

    def write_climate_data(self, phx_project: project.PhxProject) -> None:
        """Select the variant's climate on the PHPP 'Climate' worksheet.

        That is the PHPP library climate its codes name. If they are blank or not found, it is the model's own
        climate, in the user-defined block. If the model has none, the workbook keeps the climate it has.
        """
        if self.easyPh:
            return None

        for phx_variant in phx_project.variants:
            site = phx_variant.site
            active_climate_data = climate_entry.ClimateSettings(shape=self.shape.CLIMATE, phx_site=site)
            library_codes_valid = (
                False if site.phpp_codes.is_blank else self.climate.try_library_codes(active_climate_data)
            )
            if library_codes_valid:
                continue

            has_own_climate = site.climate.has_monthly_data
            if has_own_climate:
                self.climate.write_climate_block(climate_entry.ClimateDataBlock(self.shape.CLIMATE, site))

            if library_codes_valid is None:  # -- This shape has no lists to check the codes against.
                self.climate.write_active_climate(active_climate_data)
                continue

            self._warn_climate_not_in_library(site)
            if has_own_climate:
                self.climate.write_user_defined_active_climate(active_climate_data)
            else:
                self.climate.write_site_elevation(active_climate_data)
        return None

    def _warn_climate_not_in_library(self, _site: phx_site.PhxSite) -> None:
        """Say which climate the PHPP uses, when the codes are not found or there is no climate at all."""
        codes = _site.phpp_codes
        has_own_climate = _site.climate.has_monthly_data
        if codes.is_blank and has_own_climate:
            return None  # -- The model's own climate is the one that was asked for.

        if codes.is_blank:
            reason = "the model has no climate library codes"
        else:
            reason = (
                f"the climate library codes '{codes.country_code}', '{codes.region_code}', '{codes.dataset_name}' "
                f"are not in the lists of worksheet '{self.shape.CLIMATE.name}'"
            )
        if has_own_climate:
            result = f". The model's own climate '{_site.climate_name}' is used in their place."
        else:
            result = (
                " and the model has no monthly climate data. The climate selected in the PHPP was not changed: "
                "select the right one there, or correct the model."
            )
        self.xl.warn(f"\nPHPPClimateWarning: {reason}{result}\n")
        return None

    @staticmethod
    def _rank_assembly_exposures(
        phx_project: project.PhxProject,
    ) -> dict[int, list[tuple[ComponentFaceType, ComponentExposureExterior]]]:
        """Return {assembly id_num: its (face-type, exterior-exposure) pairs, most-used first}.

        WHY: PHPP resolves an assembly's surface resistances from two selector cells on the
        assembly block itself, so it allows exactly one exposure per assembly. PHX allows a
        single Assembly to be used at any number of exposures, so the pairs are ranked by
        total component area and the caller takes the first. Ties break on the enum values
        so that the same model always writes the same PHPP.
        """
        areas_by_exposure: dict[int, dict[tuple[ComponentFaceType, ComponentExposureExterior], float]] = {}
        for phx_variant in phx_project.variants:
            for opaque_component in phx_variant.building.opaque_components:
                if opaque_component.is_inner_partition:
                    continue
                exposures = areas_by_exposure.setdefault(opaque_component.assembly.id_num, {})
                key = (opaque_component.face_type, opaque_component.exposure_exterior)
                exposures[key] = exposures.get(key, 0.0) + opaque_component.get_total_gross_component_area()

        return {
            id_num: [
                pair for pair, _ in sorted(exposures.items(), key=lambda kv: (-kv[1], kv[0][0].value, kv[0][1].value))
            ]
            for id_num, exposures in areas_by_exposure.items()
        }

    def check_project_constructions(self, phx_project: project.PhxProject) -> None:
        """Refuse, before anything is written, a project in which a surface would get no U-value.

        Raises UValuesCapacityException for more Assemblies than the 'U-Values' worksheet holds: they are not
        cut off at the last block. Raises SurfaceAssemblyException for a surface whose Assembly is not in the project.
        """
        self.u_values.check_constructor_capacity(len(phx_project.assembly_types))

        # -- An Assembly made for another project can have the same 'id_num', so compare the identifier too.
        assemblies = {(assembly.id_num, assembly.identifier) for assembly in phx_project.assembly_types.values()}
        without_assembly = [
            polygon.display_name
            for phx_variant in phx_project.variants
            for component in phx_variant.building.opaque_components
            if not component.is_inner_partition
            and (component.assembly.id_num, component.assembly.identifier) not in assemblies
            for polygon in component.polygons
        ]
        if without_assembly:
            raise SurfaceAssemblyException(without_assembly)

    def write_project_constructions(self, phx_project: project.PhxProject) -> None:
        """Write all of the opaque constructions to the PHPP 'U-Values' worksheet."""

        exposures_by_assembly = self._rank_assembly_exposures(phx_project)

        construction_blocks: list[uvalues_constructor.ConstructorBlock] = []
        for phx_construction in phx_project.assembly_types.values():
            # -- An Assembly which no Component references keeps the ConstructorBlock defaults.
            exposures = exposures_by_assembly.get(phx_construction.id_num) or [
                (ComponentFaceType.WALL, ComponentExposureExterior.EXTERIOR)
            ]
            face_type, exposure_exterior = exposures[0]

            if len(exposures) > 1:
                found = ", ".join(f"{face.name}/{exposure.name}" for face, exposure in exposures)
                self.xl.warn(
                    f"Warning: the Assembly '{phx_construction.display_name}' is used at more than one "
                    f"exposure ({found}). PHPP allows only one surface-resistance selector per assembly, "
                    f"so the largest area ({face_type.name}/{exposure_exterior.name}) is used for all of them."
                )

            construction_blocks.append(
                uvalues_constructor.ConstructorBlock(
                    shape=self.shape.UVALUES,
                    phx_construction=phx_construction,
                    face_type=face_type,
                    exposure_exterior=exposure_exterior,
                )
            )

        if combined := [block for block in construction_blocks if block.combines_materials]:
            names = ", ".join(f"'{block.phx_construction.display_name}'" for block in combined)
            self.xl.warn(
                f"\nPHPPCombinedLayersWarning: in {len(combined)} Assemblies, each layer with framing or other mixed "
                f"materials is written to worksheet '{self.shape.UVALUES.name}' as one material with an equivalent "
                f"conductivity: {names}. PHPP has one percentage per section for a whole Assembly, and room for "
                f"{uvalues_constructor.MAX_SECTIONS} materials in a layer. The layers of these Assemblies need more, or "
                "there are too many of them. "
                "The U-value follows EN ISO 6946, with the framing of different layers taken as staggered. An Assembly "
                f"that is linked to worksheet '{self.shape.VARIANTS.name}' uses the values typed there instead.\n"
            )

        if too_long := [block for block in construction_blocks if block.combines_layers]:
            names = ", ".join(f"'{block.phx_construction.display_name}'" for block in too_long)
            self.xl.warn(
                f"\nPHPPLayerCountWarning: {len(too_long)} Assemblies have more than {too_long[0].max_layers} layers, "
                f"which is all that worksheet '{self.shape.UVALUES.name}' has room for: {names}. PHX combined layers "
                "next to each other, with their names joined by ' + '. A combined layer has their total thickness and "
                "resistance, so the U-value is the same. An Assembly that is linked to worksheet "
                f"'{self.shape.VARIANTS.name}' uses the values typed there instead.\n"
            )

        self.u_values.write_constructor_blocks(construction_blocks)
        return None

    @staticmethod
    def _collect_window_psi_lengths(phx_project: project.PhxProject) -> dict[str, dict[str, float]]:
        """Collect installed glazing and frame-edge lengths by window construction.

        PHPP 10 has a single psi-g input per frame type, while PHX can carry one
        value per side. Weight the collapsed value by the glazing-edge lengths
        used by ISO 10077-1: left/right use clear glazing height; top/bottom use
        clear glazing width. Weight psi-install by the full frame-to-wall edge
        lengths: left/right use element height; top/bottom use element width.
        """
        empty_weights = {
            "psi_g_left": 0.0,
            "psi_g_right": 0.0,
            "psi_g_bottom": 0.0,
            "psi_g_top": 0.0,
            "psi_i_left": 0.0,
            "psi_i_right": 0.0,
            "psi_i_bottom": 0.0,
            "psi_i_top": 0.0,
        }
        lengths_by_construction = {wt.identifier: empty_weights.copy() for wt in phx_project.window_types.values()}

        for phx_variant in phx_project.variants:
            seen_aperture_ids: set[int] = set()
            for phx_component in phx_variant.building.opaque_components:
                if phx_component.is_inner_partition:
                    continue
                for aperture in phx_component.apertures:
                    if id(aperture) in seen_aperture_ids:
                        continue
                    seen_aperture_ids.add(id(aperture))
                    window_type = aperture.window_type
                    if window_type.identifier not in lengths_by_construction:
                        lengths_by_construction[window_type.identifier] = empty_weights.copy()
                    weights = lengths_by_construction[window_type.identifier]

                    for element in aperture.elements:
                        if not element.polygon:
                            continue

                        element_width = element.width
                        element_height = element.height
                        horizontal_glazing_edge = max(
                            0.0,
                            element_width - window_type.frame_left.width - window_type.frame_right.width,
                        )
                        vertical_glazing_edge = max(
                            0.0,
                            element_height - window_type.frame_top.width - window_type.frame_bottom.width,
                        )

                        weights["psi_g_left"] += vertical_glazing_edge
                        weights["psi_g_right"] += vertical_glazing_edge
                        weights["psi_g_bottom"] += horizontal_glazing_edge
                        weights["psi_g_top"] += horizontal_glazing_edge
                        weights["psi_i_left"] += element_height
                        weights["psi_i_right"] += element_height
                        weights["psi_i_bottom"] += element_width
                        weights["psi_i_top"] += element_width

        return lengths_by_construction

    def _psi_lengths_by_frame_row(
        self,
        _window_types: list[constructions.PhxConstructionWindow],
        _lengths_by_construction: dict[str, dict[str, float]],
    ) -> list[dict[str, float]]:
        """Return the edge lengths that weight the psi values of each window type's frame, in window type order.

        A type past the last frame row uses the row of an identical type, the same one that
        '_component_ids_by_window_type' finds, so its lengths are added to the lengths of that row.
        """
        rows = _find_entry_rows(
            [_frame_entry(window_type) for window_type in _window_types], self.components.frames.row_capacity
        )
        # -- By identifier, because the lengths of two types with the same one are already counted together.
        # -- A dict and not a set, to add them up in the same order every time.
        identifiers_by_row: defaultdict[int | None, dict[str, None]] = defaultdict(dict)
        for window_type, row in zip(_window_types, rows, strict=True):
            identifiers_by_row[row][window_type.identifier] = None
        return [
            {
                field_name: sum(
                    _lengths_by_construction[identifier][field_name] for identifier in identifiers_by_row[i]
                )
                for field_name in _lengths_by_construction[window_type.identifier]
            }
            for i, window_type in enumerate(_window_types)
        ]

    def check_project_window_types(self, phx_project: project.PhxProject) -> None:
        """Refuse, before anything is written, a project with windows that would get no frame or glazing.

        Raises WindowTypeCapacityException. Each window type takes a frame row and a glazing row on 'Components'.
        A type past the last row is allowed if it can use the row of an identical one, or if no window uses it.
        """
        window_types = list(phx_project.window_types.values())
        if len(window_types) <= _MIN_WINDOW_TYPE_ROWS:
            return None

        used_type_ids = {
            aperture.window_type.id_num
            for phx_variant in phx_project.variants
            for phx_component in phx_variant.building.opaque_components
            if not phx_component.is_inner_partition
            for aperture in phx_component.apertures
            if any(element.polygon is not None for element in aperture.elements)
        }
        for list_name, block, entry_of in (
            ("frame", self.components.frames, _frame_entry),
            ("glazing", self.components.glazings, _glazing_entry),
        ):
            available = block.measure_row_capacity()
            rows = _find_entry_rows([entry_of(window_type) for window_type in window_types], available)
            without_row = sum(
                1
                for window_type, row in zip(window_types, rows, strict=True)
                if row is None and window_type.id_num in used_type_ids
            )
            if without_row:
                raise WindowTypeCapacityException(
                    self.shape.COMPONENTS.name, list_name, len(window_types), available, without_row
                )
        return None

    def write_project_window_components(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write all of the frame and glass constructions from a PhxProject to the PHPP 'Components' worksheet.

        Raises WindowTypeCapacityException (see check_project_window_types).
        """

        if getattr(phx_project, "_window_type_psi_variants_synthesized", False):
            raise ValueError(
                "This PhxProject has had WUFI/METr psi-install window-type variants "
                "synthesized (a prior to_WUFI_XML / to_METr_JSON export mutated it). "
                "PHPP writes per-window psi-install natively and must see only the base "
                "window types - re-build the PhxProject from the HBJSON for the PHPP export."
            )

        self.check_project_window_types(phx_project)
        psi_lengths_by_construction = self._collect_window_psi_lengths(phx_project)
        window_types = list(phx_project.window_types.values())
        choices = self.variants.read_window_component_choices() if window_types or clear_stale else set()
        selected_before = self.components.selected_window_entries(choices)
        glazing_component_rows = [
            component_glazing.GlazingRow(shape=self.shape.COMPONENTS, phx_construction=phx_construction)
            for phx_construction in window_types
        ]
        self.components.write_glazings(glazing_component_rows, clear_stale=clear_stale)

        frame_component_rows = [
            component_frame.FrameRow(
                shape=self.shape.COMPONENTS, phx_construction=phx_construction, psi_value_weights=psi_lengths
            )
            for phx_construction, psi_lengths in zip(
                window_types, self._psi_lengths_by_frame_row(window_types, psi_lengths_by_construction), strict=True
            )
        ]
        self.components.write_frames(frame_component_rows, clear_stale=clear_stale)
        if selected_before:
            selected_after = self.components.selected_window_entries({choice for _, choice in selected_before})
            if changed := sorted(key for key, entry in selected_before.items() if selected_after.get(key) != entry):
                affected = ", ".join(f"{section} '{choice}'" for section, choice in changed)
                self.xl.warn(
                    f"\nPHPPVariantsComponentsWarning: the export changed the 'Components' entries for "
                    f"{affected}. Check the frame and glazing choices for window types on 'Variants'.\n"
                )
        return None

    def write_project_ventilation_components(
        self, phx_project: project.PhxProject, *, clear_stale: bool = False
    ) -> None:
        """Write the ventilators that serve a Space, and the exhaust units, to the PHPP 'Components' worksheet.

        A ventilator no Space references is left out here and from 'Additional Vent'. easyPH
        skips 'Additional Vent', so in easyPH the omission warning is raised here instead.
        """
        if self.easyPh:
            self._warn_ventilators_serving_no_space(phx_project)
        self._warn_exhaust_devices_left_out(phx_project)

        phpp_ventilator_rows: list[component_vent.VentilatorRow] = []
        for phx_ventilator in [*self._iter_project_ventilators(phx_project), *self._exhaust_units(phx_project)]:
            new_vent_row = component_vent.VentilatorRow(
                shape=self.shape.COMPONENTS,
                phx_vent_sys=phx_ventilator,
            )
            phpp_ventilator_rows.append(new_vent_row)
        self.components.write_ventilators(phpp_ventilator_rows, clear_stale=clear_stale)
        return None

    def write_project_tfa(self, phx_project: project.PhxProject) -> None:
        for phx_variant in phx_project.variants:
            self.areas.write_item(
                areas_data.AreasInput(
                    shape=self.shape.AREAS,
                    input_type="tfa_input",
                    input_data=phx_variant.building.tfa_override or phx_variant.building.weighted_net_floor_area,
                    input_unit="M2",
                    target_unit=self.shape.AREAS.tfa_input.unit,
                )
            )
        return None

    @property
    def _has_attached_zone_factors(self) -> bool:
        """Return True if the 'Areas' worksheet has reduction factors for attached Zones. PHPP 9 has none."""
        return self.shape.AREAS.summary_rows.temperature_factors is not None

    def _custom_groups_by_component(
        self, phx_project: project.PhxProject
    ) -> dict[int, areas_custom_groups.CustomAreaGroup]:
        """Return the custom area group of each opaque Component that needs one, by Component 'id()'."""
        groups: dict[int, areas_custom_groups.CustomAreaGroup] = {}
        for phx_variant in phx_project.variants:
            zones = phx_variant.building.zones if self._has_attached_zone_factors else []
            groups |= areas_custom_groups.assign_custom_groups(phx_variant.building.opaque_components, zones)
        return groups

    def check_project_custom_groups(self, phx_project: project.PhxProject) -> None:
        """Refuse, before anything is written, a project that needs more custom area groups than PHPP has.

        Raises ModelRefusedError (see areas_custom_groups.assign_custom_groups).
        """
        self._custom_groups_by_component(phx_project)

    def write_project_opaque_surfaces(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write all of the opaque surfaces from a PhxProject to the PHPP 'Areas' worksheet.

        Raises ModelRefusedError (see check_project_custom_groups).
        """

        custom_groups = self._custom_groups_by_component(phx_project)
        surfaces: list[areas_surface.SurfaceRow] = []
        for phx_variant in phx_project.variants:
            for opaque_component in phx_variant.building.opaque_components:
                if opaque_component.is_inner_partition:
                    continue
                custom_group = custom_groups.get(id(opaque_component))
                for phx_polygon in opaque_component.polygons:
                    surfaces.append(
                        areas_surface.SurfaceRow(
                            self.shape.AREAS,
                            phx_polygon,
                            opaque_component,
                            self.u_values.get_constructor_phpp_id(opaque_component.assembly),
                            self.version,
                            custom_group.number if custom_group else None,
                        )
                    )

        phpp_surfaces_rows_sorted = sorted(surfaces, key=lambda x: _worksheet_order(x.phx_polygon.display_name))
        self.areas.write_surfaces(phpp_surfaces_rows_sorted, clear_stale=clear_stale)
        self.areas.write_custom_group_summaries(sorted(set(custom_groups.values())), clear_stale=clear_stale)

        return None

    def _ground_foundations(
        self, phx_project: project.PhxProject
    ) -> list[tuple[project.PhxVariant, ground.PhxFoundation]]:
        """Return each Variant's Foundations, in order, as (Variant, Foundation) pairs."""
        return [
            (variant, foundation)
            for variant in phx_project.variants
            if variant.phius_cert.ph_building_data
            for foundation in variant.phius_cert.ph_building_data.foundations
        ]

    def check_project_ground(self, phx_project: project.PhxProject) -> None:
        """Refuse, before anything is written, a project whose Foundations the PHPP 'Ground' worksheet cannot take.

        PHX writes one Foundation, to building section 1: 'Ground!H18' reads the single
        'Areas' floor-slab total, so a second Foundation in section 2 would count its floor
        area twice, and a second Variant's Foundation would overwrite the first. Raise
        GroundExportError naming every Variant and Foundation identifier when the project
        has more than one Foundation, or for a single Foundation whose type or values PHPP
        cannot use (see GroundFoundationBlock.check). (easyPH and unmapped layouts write no Foundation.)
        """
        if self.easyPh or not self.shape.GROUND.input_block:
            return None
        pairs = self._ground_foundations(phx_project)
        if len(pairs) <= 1:
            for variant, foundation in pairs:
                self._ground_foundation_block(variant, foundation).check()
            return None
        variant_numbers = {id(v): i for i, v in enumerate(phx_project.variants, start=1)}
        listed = "; ".join(
            f"Variant {variant_numbers[id(v)]} '{v.name}': '{f.display_name}' ({f.identifier})" for v, f in pairs
        )
        raise ground_data.GroundExportError(
            f"The PHPP 'Ground' export writes one Foundation (building section 1), but this project has "
            f"{len(pairs)}: {listed}. Export one Variant with one Foundation, or enter "
            "the other ground interfaces in PHPP by hand."
        )

    def _ground_foundation_block(
        self, _variant: project.PhxVariant, _foundation: ground.PhxFoundation
    ) -> ground_data.GroundFoundationBlock:
        return ground_data.GroundFoundationBlock(self.shape.GROUND, _variant.site.ground, _foundation)

    def write_project_ground(self, phx_project: project.PhxProject) -> None:
        """Write the project's single Foundation to building section 1 of the PHPP 'Ground' worksheet.

        Raises GroundExportError (see check_project_ground).
        """
        if self.easyPh:
            return None
        if not (pairs := self._ground_foundations(phx_project)):
            return None
        if not self.shape.GROUND.input_block:
            self.xl.warn(
                f"\nPHPP Ground: the '{self.shape.GROUND.name}' worksheet layout is not mapped for "
                f"PHPP {self.version.number_major}.{self.version.number_minor} {self.version.language}. "
                f"{len(pairs)} foundation(s) not written.\n"
            )
            return None

        self.check_project_ground(phx_project)
        variant, foundation = pairs[0]
        self.ground.write_foundation(self._ground_foundation_block(variant, foundation))
        return None

    def write_project_thermal_bridges(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write all of the thermal-bridge elements of a PhxProject to the PHPP 'Areas' worksheet."""

        thermal_bridges: list[areas_thermal_bridges.ThermalBridgeRow] = []
        for variant in phx_project.variants:
            for zone in variant.zones:
                for phx_tb in zone.thermal_bridges:
                    thermal_bridges.append(areas_thermal_bridges.ThermalBridgeRow(self.shape.AREAS, phx_tb))

        self.areas.write_thermal_bridges(thermal_bridges, clear_stale=clear_stale)
        return None

    def _surfaces_left_out(self, phx_project: project.PhxProject) -> set[int]:
        """Return the 'id()' of each surface polygon that does not fit on the PHPP 'Areas' worksheet.

        By identity, not by name: PHX allows two surfaces with the same name.
        """
        polygons = self._surfaces_in_worksheet_order(phx_project)
        return {id(polygon) for polygon in polygons[self.areas.surfaces.row_capacity :]}

    def _phpp_ids_by_surface(self, phx_project: project.PhxProject) -> dict[int, str]:
        """Return the PHPP ID of each surface polygon on the 'Areas' worksheet, by polygon 'id()'."""
        polygons = self._surfaces_in_worksheet_order(phx_project)
        phpp_ids = self.areas.surfaces.get_phpp_ids_in_row_order([polygon.display_name for polygon in polygons])
        ids_by_surface: dict[int, str] = {}
        # -- 'phpp_ids' is shorter if some did not fit
        for polygon, phpp_id in zip(polygons, phpp_ids, strict=False):
            ids_by_surface.setdefault(id(polygon), phpp_id)  # -- The first row, if two Components share a polygon
        return ids_by_surface

    @staticmethod
    def _surfaces_in_worksheet_order(phx_project: project.PhxProject) -> list[geometry.PhxPolygon]:
        """Return the surface polygons in the order of their rows on the PHPP 'Areas' worksheet."""
        return sorted(
            (
                phx_polygon
                for phx_variant in phx_project.variants
                for opaque_component in phx_variant.building.opaque_components
                if not opaque_component.is_inner_partition
                for phx_polygon in opaque_component.polygons
            ),
            key=lambda polygon: _worksheet_order(polygon.display_name),
        )

    def _windows_in_worksheet_order(
        self, phx_project: project.PhxProject
    ) -> tuple[list[_HostedWindow], list[_HostedWindow]]:
        """Return the project's windows in the order of their rows on the PHPP 'Windows' worksheet.

        'Windows' and 'Shading' both follow this list, so a window and its shading stay on matching rows.
        The second list holds the windows with no host surface, or with one that did not fit on 'Areas'.
        """
        windows = [
            _HostedWindow(
                ap_element.host,
                ap_element,
                ap_element.polygon,
                _find_host_surface(phx_component, ap_element.polygon),
            )
            for phx_variant in phx_project.variants
            for phx_component in phx_variant.building.opaque_components
            if not phx_component.is_inner_partition
            for ap_element in phx_component.hosted_aperture_elements
            if ap_element.polygon is not None
        ]
        if not windows:
            return [], []

        windows.sort(key=lambda window: _worksheet_order(window.polygon.display_name))
        left_out = self._surfaces_left_out(phx_project)
        with_host, without_host = [], []
        for window in windows:
            has_host = window.host_surface is not None and id(window.host_surface) not in left_out
            (with_host if has_host else without_host).append(window)
        return with_host, without_host

    def _windows_that_fit(self, _windows: list[_HostedWindow]) -> list[_HostedWindow]:
        """Return the windows that get a row on the PHPP 'Windows' worksheet."""
        return _windows[: self.windows.row_capacity] if _windows else []

    def _component_ids_by_window_type(
        self,
        phx_project: project.PhxProject,
        _block: io_components.Frames | io_components.Glazings,
        _entry: Callable[[constructions.PhxConstructionWindow], tuple],
    ) -> dict[int, str | None]:
        """Return the PHPP ID of the frame, or of the glazing, of each window type, by window type 'id_num'.

        'write_project_window_components' writes one row for each window type, in this order. Two types can
        share a name and have different values, so an ID comes from the row and not from the name. A type past
        the last row uses the row of a type with the same name and values. Its ID is None if there is none, which
        'check_project_window_types' allows only for a type that no window uses.
        """
        window_types = phx_project.window_types.values()
        entries = [_entry(window_type) for window_type in window_types]
        phpp_ids = self.components.get_phpp_ids_in_row_order(_block, [name for name, *_ in entries])
        rows = _find_entry_rows(entries, len(phpp_ids))  # -- 'phpp_ids' is shorter if some did not fit
        return {
            window_type.id_num: None if row is None else phpp_ids[row]
            for window_type, row in zip(window_types, rows, strict=True)
        }

    def _warn_psi_install_unit(self) -> None:
        """Warn if the psi-install cells on 'Windows' are in W/(mK) in a workbook that shows IP units.

        Only PHPP 9.7 IP has this. Its psi-install cells on 'Components' are in the IP unit, as labelled.
        """
        inputs = self.shape.WINDOWS.window_rows.inputs
        if inputs.psi_i_left.unit == self.shape.COMPONENTS.frames.inputs.psi_i_left.unit:
            return None

        columns = (inputs.psi_i_left, inputs.psi_i_right, inputs.psi_i_bottom, inputs.psi_i_top)
        self.xl.warn(
            f"\nPHPPPsiInstallUnitWarning: columns {', '.join(str(item.column) for item in columns)} of worksheet "
            f"'{self.shape.WINDOWS.name}' hold W/(mK), although PHPP labels them BTU/hr.ft°F. This PHPP version "
            "calculates with these cells without converting them, so a value you type there must be in W/(mK) too.\n"
        )
        return None

    def write_project_window_surfaces(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write all of the window surfaces from a PhxProject to the PHPP 'Windows' worksheet.

        A window is left out, with a warning, when it has no host surface or that one did not fit on 'Areas'.
        Call 'write_project_opaque_surfaces' and 'write_project_window_components' first, with the same project:
        host surfaces, frames and glazings are found by row.
        """

        windows, windows_without_host = self._windows_in_worksheet_order(phx_project)

        # -- First, populate the Variant types, leaving out those only used by windows that get no row
        window_type_phpp_ids = self.variants.write_window_types(
            window.aperture.variant_type_name for window in self._windows_that_fit(windows)
        )

        # -- Write in the window-data
        in_no_surface = [window for window in windows_without_host if window.host_surface is None]
        if in_no_surface:
            names = ", ".join(f"'{window.polygon.display_name}'" for window in in_no_surface)
            self.xl.warn(
                f"\nPHPPWindowsHostWarning: {len(in_no_surface)} windows are not written, because no surface of "
                f"their Component lists them or is in their plane: {names}. Add them to PHPP by hand, or correct the model.\n"
            )
        if not_fitting := len(windows_without_host) - len(in_no_surface):
            self.xl.warn(
                f"\nPHPPWindowsCapacityWarning: {not_fitting} windows are not written, because their "
                f"host surfaces did not fit on worksheet '{self.shape.AREAS.name}'.\n"
            )

        frame_ids: dict[int, str | None] = {}
        glazing_ids: dict[int, str | None] = {}
        surface_ids: dict[int, str] = {}
        if windows:
            surface_ids = self._phpp_ids_by_surface(phx_project)
            frame_ids = self._component_ids_by_window_type(phx_project, self.components.frames, _frame_entry)
            glazing_ids = self._component_ids_by_window_type(phx_project, self.components.glazings, _glazing_entry)
        phpp_windows: list[windows_rows.WindowRow] = []
        for window in windows:
            # -- None if the Variants worksheet had no room for the type
            variant_type = window_type_phpp_ids.get(window.aperture.variant_type_name)
            window_type_id_num = window.aperture.window_type.id_num

            phpp_windows.append(
                windows_rows.WindowRow(
                    shape=self.shape.WINDOWS,
                    phx_polygon=window.polygon,
                    phx_aperture_element=window.element,
                    phpp_host_surface_id_name=surface_ids[id(window.host_surface)],
                    phpp_id_frame=frame_ids.get(window_type_id_num),
                    phpp_id_glazing=glazing_ids.get(window_type_id_num),
                    phpp_id_variant_type=variant_type.phpp_id if variant_type else None,
                )
            )

        # -- Too many types is refused before this. A type that is not in the project's 'window_types' is not.
        written = phpp_windows[: len(self._windows_that_fit(windows))]
        incomplete = [row for row in written if not (row.phpp_id_frame and row.phpp_id_glazing)]
        if incomplete:
            self.xl.warn(
                f"\nPHPPWindowsCapacityWarning: {len(incomplete)} windows are written without a frame or glazing, "
                f"because their type is not on worksheet '{self.shape.COMPONENTS.name}'.\n"
            )

        if written:
            self._warn_psi_install_unit()
            self._warn_windows_to_attached_zones(phx_project, windows[: len(written)])

        self._earlier_windows = self.windows.get_windows_in_rows() if written else None
        self.windows.write_windows(phpp_windows, clear_stale=clear_stale)
        return None

    def _rows_with_the_same_window(self, _window_count: int) -> list[bool]:
        """Return, for each window on the 'Windows' worksheet, whether its row held the same one before this export.

        Empty if 'write_project_window_surfaces' did not write it: the earlier windows are then not known.
        """
        earlier, self._earlier_windows = self._earlier_windows, None
        if earlier is None:
            return []
        windows = self.windows.get_windows_in_rows(_window_count)
        return [
            before is not None and now is not None and before.is_same_window(now)
            for before, now in zip(earlier, windows, strict=False)
        ]

    def _warn_shade_geometry(self, phx_project: project.PhxProject) -> None:
        """Warn if the model has shade geometry, which PHPP has no place for."""
        shades = [shade for variant in phx_project.variants for shade in variant.building.shading_components]
        if not shades:
            return None
        names = [f"'{shade.display_name}'" for shade in shades[:_MAX_NAMES_IN_WARNING]]
        if len(shades) > len(names):
            names.append(f"and {len(shades) - len(names)} more")
        self.xl.warn(
            f"\nPHPPShadeGeometryWarning: the geometry of {len(shades)} shading objects is not written to PHPP: "
            f"{', '.join(names)}. Please check that the values on worksheet '{self.shape.SHADING.name}' "
            "include their shading.\n"
        )

    def _warn_windows_to_attached_zones(self, phx_project: project.PhxProject, _windows: list[_HostedWindow]) -> None:
        """Warn if a window faces an attached Zone: PHPP counts every window towards outdoor air.

        A Honeybee Face with an Aperture is always 'Outdoors' or 'Surface', so these windows come from other sources.
        """
        if not self._has_attached_zone_factors:
            return None
        to_attached_zone = {
            id(element)
            for variant in phx_project.variants
            for component in variant.building.opaque_components
            for element in component.hosted_aperture_elements
            if areas_custom_groups.attached_zones_by_component((component, element.host), variant.building.zones)
        }
        names = [f"'{window.polygon.display_name}'" for window in _windows if id(window.element) in to_attached_zone]
        if not names:
            return None
        count = len(names)
        if count > _MAX_NAMES_IN_WARNING:
            names = [*names[:_MAX_NAMES_IN_WARNING], f"and {count - _MAX_NAMES_IN_WARNING} more"]
        self.xl.warn(
            f"\nPHPPAttachedZoneWindowWarning: {count} windows face an attached Zone: {', '.join(names)}. PHPP counts "
            "every window as a window to outdoor air, with solar gains and without the reduction factors of the Zone. "
            f"Please check them on worksheet '{self.shape.WINDOWS.name}'.\n"
        )

    def _warn_window_shades(self, phx_project: project.PhxProject, _windows: list[_HostedWindow]) -> None:
        """Warn if a window has a movable shade, which is not written to PHPP."""
        id_nums = [window.aperture.shade_type_id_num for window in _windows]
        if not (in_use := shades_in_use(phx_project.shade_types.values(), id_nums)):
            return None
        self.xl.warn(
            "\nPHPPWindowShadeWarning: the window shades of the model are not written to PHPP: "
            f"{', '.join(repr(shade.display_name) for shade in in_use)}. Please enter the temporary sun protection "
            f"of these windows by hand, in column {self.shape.SHADING.shading_rows.inputs.temp_z.column} of worksheet "
            f"'{self.shape.SHADING.name}'. PHPP calculates a window without it if the cell is empty.\n"
        )

    def write_project_window_shading(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write the shading data of each window on the PHPP 'Windows' worksheet to the 'Shading' worksheet.

        A value that the user typed on 'Shading' stays if its row still holds the same window. Call
        'write_project_window_surfaces' first, with the same connection: it records the windows it replaces.
        """
        windows = self._windows_that_fit(self._windows_in_worksheet_order(phx_project)[0])
        if windows:
            self._warn_shade_geometry(phx_project)
            self._warn_window_shades(phx_project, windows)

        self.shading.write_shading(
            [shading_rows.ShadingRow.from_aperture_element(self.shape.SHADING, window.element) for window in windows],
            clear_stale=clear_stale,
            same_window=self._rows_with_the_same_window(len(windows)),
        )
        return None

    def check_project_ventilators(self, phx_project: project.PhxProject) -> None:
        """Refuse, before anything is written, a project with more ventilators than PHPP has rows for.

        Raises VentilatorCapacityException. Ventilators are not cut off at the last row: PHPP counts the
        airflow of a Space only through its unit, so the ventilation heat loss would be too low.

        Raises ExhaustUnitCapacityException if the exhaust units do not fit after the ventilators.
        """
        required = sum(1 for _ in self._iter_project_ventilators(phx_project))
        if required > _MIN_VENTILATOR_ROWS:
            available = {self.shape.COMPONENTS.name: self.components.ventilators.measure_row_capacity()}
            if not self.easyPh:
                available[self.shape.ADDNL_VENT.name] = self.addnl_vent.vent_units.count_entry_rows()
            for sheet_name, rows in available.items():
                if required > rows:
                    raise VentilatorCapacityException(sheet_name, required, rows)

        if exhaust_units := self._exhaust_units(phx_project):
            self._check_exhaust_units(phx_project, required, len(exhaust_units))
        return None

    def _check_exhaust_units(self, phx_project: project.PhxProject, _ventilators: int, _exhaust_units: int) -> None:
        """Raise ExhaustUnitCapacityException if an exhaust unit would get no duct rows (see ExhaustDuctRow).

        Every blank PHPP has at least as many unit rows as units that can have ducts, so those rows need no check.
        """
        sheet_name = self.shape.ADDNL_VENT.name
        if _ventilators + _exhaust_units > exhaust_vent.MAX_UNITS_WITH_DUCTS:
            raise ExhaustUnitCapacityException(
                sheet_name,
                f"PHPP can assign ducts to {exhaust_vent.MAX_UNITS_WITH_DUCTS} units, and this project has "
                f"{_ventilators} ventilators that serve a Space and {_exhaust_units} different exhaust devices.",
            )
        ducts = len(self._vent_duct_rows(phx_project, _warn=lambda _message: None))
        required = ducts + exhaust_vent.DUCT_ROWS_PER_UNIT
        if required > exhaust_vent.MIN_DUCT_ROWS:
            available = self.addnl_vent.vent_ducts.count_entry_rows()
            if required > available:
                raise ExhaustUnitCapacityException(
                    sheet_name, f"The worksheet has {available} duct rows, and this project has {ducts} ducts already."
                )
        return None

    @staticmethod
    def _exhaust_devices_in_use(phx_project: project.PhxProject) -> list[hvac.AnyPhxExhaustVent]:
        """Return each exhaust device of the simulated Zones once.

        An attached Zone is outside the volume that PHPP calculates. The HBJSON conversion gives every simulated Zone of a variant a copy of the same device.
        """
        devices: dict[tuple[int, str], hvac.AnyPhxExhaustVent] = {}
        for phx_variant in phx_project.variants:
            for zone in phx_variant.building.zones:
                if zone.zone_type != ZoneType.SIMULATED:
                    continue
                for device in zone.exhaust_ventilator_collection.devices:
                    devices.setdefault((id(phx_variant), device.identifier), device)
        return list(devices.values())

    def _exhaust_units(self, phx_project: project.PhxProject) -> list[exhaust_vent.ExhaustVentUnit]:
        """Return the exhaust devices as PHPP ventilation units. PHPP 9 and easyPH get none.

        Their rows come after those of the ventilators, so a ventilator keeps its unit number.
        """
        devices = self._exhaust_devices_in_use(phx_project)
        if not devices or self.easyPh or self.version.number_major == "9":
            return []
        return exhaust_vent.create_exhaust_units(device for device in devices if exhaust_vent.moves_air(device))

    def _warn_exhaust_devices_left_out(self, phx_project: project.PhxProject) -> None:
        """Warn once about the exhaust devices that are not written, because their heat loss is missing in PHPP."""
        devices = self._exhaust_devices_in_use(phx_project)
        if not devices:
            return None

        if self.easyPh:
            reason = "PHX does not write them to easyPH. Please enter the kitchen hoods on worksheet 'easyPH'."
        elif self.version.number_major == "9":
            reason = "PHX writes them to PHPP 10 only."
        else:
            devices = [device for device in devices if not exhaust_vent.moves_air(device)]
            reason = (
                "They have no airflow or no yearly run time in the model. Please set both. Only a kitchen hood can go "
                "without a run time: PHX then assumes 0.5 h/day."
            )
        if devices:
            names = ", ".join(dict.fromkeys(exhaust_vent.device_name(device) for device in devices))
            self.xl.warn(
                "\nPHPPExhaustVentWarning: these exhaust devices are not written, so PHPP does not count their heat "
                f"loss: {names}. {reason}\n"
            )
        return None

    def _warn_exhaust_units_written(
        self, _units: list[exhaust_vent.ExhaustVentUnit], _rooms_written: int, _has_ventilators: bool
    ) -> None:
        """Tell the user what PHX assumed for the exhaust units, and which of them have no Room row."""
        addnl_vent = self.shape.ADDNL_VENT.name
        if left_out := _units[_rooms_written:]:
            self.xl.warn(
                f"\nPHPPExhaustVentWarning: worksheet '{addnl_vent}' has no Room row left for these exhaust devices, so "
                f"PHPP does not count their heat loss: {', '.join(unit.display_name for unit in left_out)}.\n"
            )
        if not (written := _units[:_rooms_written]):
            return None

        assumed = dict.fromkeys(name for unit in written for name in unit.names_with_assumed_run_time)
        run_time = (
            f"\n- The model has no run time for these hoods: {', '.join(assumed)}. PHX assumed 0.5 h/day, the value that "
            "PHI uses. Set a run time in the model if they run more or less."
            if assumed
            else ""
        )
        no_ventilator = (
            ""
            if _has_ventilators
            else "\n- No ventilator serves a Space, so PHPP calculates with the airflow of these devices only, and "
            "not with its default air change rate."
        )
        self.xl.warn(
            "\nPHPPExhaustVentWarning: PHPP has no input for exhaust devices. PHX wrote them as ventilation units with "
            f"0 % heat recovery, as PHI does for kitchen hoods: {'; '.join(str(unit) for unit in written)}. "
            f"Please check:{run_time}"
            "\n- The model has no fan efficiency for them. PHX assumed 0.30 Wh/m3 for hoods and user-defined devices, "
            "and 0 for dryers, whose own energy use includes the fan."
            "\n- Air leakage through the closed dampers is left out. This assumes that the airtightness test is run "
            "with working dampers installed."
            "\n- Their airflow is entered as extract air and as supply air, because outdoor air replaces it. The average "
            f"heat recovery on worksheet '{self.shape.VENTILATION.name}' is lower with them."
            f"\n- Their Room rows have an area of {vent_space.AREA_IN_PLACE_OF_ZERO} m2. Ignore the air change rates in "
            "these rows."
            f"\n- The last two duct rows on '{addnl_vent}' have no duct, only marks for these units. Keep them: without "
            "them PHPP leaves out the heat recovery of the whole building."
            f"\n- PHPP asks for the frost protection of these units. They need none.{no_ventilator}\n"
        )
        return None

    def write_project_ventilators(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write the used Ventilator Units and the exhaust units of a PhxProject to the 'Additional Vent' worksheet.

        Call 'write_project_ventilation_components' first, with the same project. Two ventilators can share a
        name and have different values, so a unit takes its component ID from the row and not from the name.

        Raises VentilatorCapacityException or ExhaustUnitCapacityException (see check_project_ventilators).
        """
        if self.easyPh:
            return None

        self.check_project_ventilators(phx_project)
        self._warn_ventilators_serving_no_space(phx_project)
        phx_ventilators = [*self._iter_project_ventilators(phx_project), *self._exhaust_units(phx_project)]
        phpp_ids = self.components.get_phpp_ids_in_row_order(
            self.components.ventilators, [phx_ventilator.display_name for phx_ventilator in phx_ventilators]
        )
        phpp_vent_unit_rows = [
            vent_units.VentUnitRow(
                shape=self.shape.ADDNL_VENT,
                phx_vent_sys=phx_ventilator,
                phpp_id_ventilator=phpp_id,
            )
            for phx_ventilator, phpp_id in zip(phx_ventilators, phpp_ids, strict=True)
        ]

        self.addnl_vent.write_vent_units(phpp_vent_unit_rows, clear_stale=clear_stale)
        return None

    @staticmethod
    def _iter_project_mech_collections(
        phx_project: project.PhxProject,
    ) -> Iterator[hvac.PhxMechanicalSystemCollection]:
        """Yield mechanical collections in their PHPP worksheet order."""
        for phx_variant in phx_project.variants:
            yield from phx_variant.mech_collections

    def _unit_numbers_by_ventilator(self, phx_project: project.PhxProject) -> dict[tuple[int, int], xl_writable]:
        """Return the 'Additional Vent' unit number of each ventilator, by variant 'id()' and ventilator 'id_num'.

        'write_project_ventilators' writes one unit row for each ventilator, in this order.
        """
        keys = [
            (id(phx_variant), ventilator.id_num)
            for phx_variant in phx_project.variants
            for _, ventilator in self._iter_variant_collection_ventilators(phx_variant)
        ]
        if not keys:
            return {}
        return dict(zip(keys, self.addnl_vent.vent_units.get_unit_numbers_in_row_order(len(keys)), strict=True))

    @staticmethod
    def _iter_variant_collection_ventilators(
        phx_variant: project.PhxVariant, *, serving_a_space: bool = True
    ) -> Iterator[tuple[hvac.PhxMechanicalSystemCollection, hvac.PhxDeviceVentilator]]:
        """Yield each ventilator with its collection, in PHPP worksheet order.

        PHPP writes only the ventilators that serve a Space. With `serving_a_space=False`,
        yield the ones it leaves out instead.
        """
        serving_ids = phx_variant.ventilation_device_ids_serving_spaces()
        for mech_collection in phx_variant.mech_collections:
            for ventilator in mech_collection.ventilation_devices:
                if (ventilator.id_num in serving_ids) == serving_a_space:
                    yield mech_collection, ventilator

    @classmethod
    def _iter_project_collection_ventilators(
        cls, phx_project: project.PhxProject, *, serving_a_space: bool = True
    ) -> Iterator[tuple[hvac.PhxMechanicalSystemCollection, hvac.PhxDeviceVentilator]]:
        """Yield the ventilators of each variant in turn (see _iter_variant_collection_ventilators)."""
        for phx_variant in phx_project.variants:
            yield from cls._iter_variant_collection_ventilators(phx_variant, serving_a_space=serving_a_space)

    def _warn_ventilators_serving_no_space(self, phx_project: project.PhxProject) -> None:
        """Warn once for each ventilator left out of PHPP because no Space references it."""
        for _, phx_ventilator in self._iter_project_collection_ventilators(phx_project, serving_a_space=False):
            self.xl.warn(
                f"\nPHPPVentUnitWarning: ventilator '{phx_ventilator.display_name}' serves no Space; "
                "it is not written to the Components or Additional Vent worksheets.\n"
            )

    @classmethod
    def _iter_project_ventilators(cls, phx_project: project.PhxProject) -> Iterator[hvac.PhxDeviceVentilator]:
        """Yield the project ventilators PHPP writes (those that serve a Space), in worksheet order."""
        for _, ventilator in cls._iter_project_collection_ventilators(phx_project):
            yield ventilator

    def write_project_vent_ducting(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write duct sections between ventilation units and the thermal envelope to PHPP.

        If there are exhaust units, the last two duct rows get their marks (see ExhaustDuctRow).

        Arguments:
        ----------
            * phx_project (project.PhxProject): Project containing the ventilation ducting.
            * clear_stale (bool): Clear the duct rows below the new ones, and every earlier mark in the new ones.
                Default=False.
        """
        if self.easyPh:
            return None

        duct_rows = self._vent_duct_rows(phx_project, _warn=self.xl.warn)
        rows: list[vent_ducts.VentDuctRow | exhaust_vent.ExhaustDuctRow] = [*duct_rows]
        ventilator_count = sum(1 for _ in self._iter_project_ventilators(phx_project))
        if exhaust_units := self._exhaust_units(phx_project):
            marks = exhaust_vent.ExhaustDuctRow(self.shape.ADDNL_VENT, ventilator_count + 1)
            rows += [marks] * exhaust_vent.DUCT_ROWS_PER_UNIT

        rows_written = 0
        if rows or clear_stale:
            rows_written = self.addnl_vent.write_vent_ducts(
                rows, clear_stale=clear_stale, unit_count=ventilator_count + len(exhaust_units)
            )
        self._warn_ventilators_with_too_few_ducts(phx_project, duct_rows[:rows_written])
        return None

    def _warn_ventilators_with_too_few_ducts(
        self, phx_project: project.PhxProject, _rows_written: Sequence[vent_ducts.VentDuctRow]
    ) -> None:
        """Warn once about the ventilators with too few duct rows: PHPP then ignores the heat recovery of all of them.

        PHPP shows an error too, but not which unit it is or that it has no ducts. PHX adds no rows for them, because
        the result of PHPP depends on the ducts. PHPP averages the first ten units only, so a later one has no such effect.
        """
        row_counts = Counter(number for row in _rows_written for number in row.phpp_vent_unit_numbers)
        ventilators = islice(self._iter_project_ventilators(phx_project), exhaust_vent.MAX_UNITS_WITH_DUCTS)
        too_few = [
            f"unit {number} '{ventilator.display_name}' ({row_counts[number]})"
            for number, ventilator in enumerate(ventilators, start=1)
            if row_counts[number] < exhaust_vent.DUCT_ROWS_PER_UNIT
        ]
        if not too_few:
            return None

        # -- PHPP calculates no heat recovery for the other types (extract air, windows), with or without ducts
        balanced = (self.shape.VENTILATION.vent_type.options or {})["1"]
        if self._ventilation_type_option(phx_project, _warn=lambda _message: None) != balanced:
            return None

        result = (
            "with a default heat recovery of 75 %, and not with the values of the ventilators"
            if self.version.number_major == "9"
            else "without any heat recovery, so the ventilation heat loss is far too high"
        )
        self.xl.warn(
            f"\nPHPPVentDuctWarning: PHPP needs at least {exhaust_vent.DUCT_ROWS_PER_UNIT} duct rows for each ventilator "
            f"on worksheet '{self.shape.ADDNL_VENT.name}'. The model has fewer for (number of rows): {', '.join(too_few)}. "
            f"Without them, PHPP calculates the whole building {result}. Please add the ducts between each ventilator and "
            "the thermal envelope to the model, or check that they are on the worksheet.\n"
        )
        return None

    def _vent_duct_rows(
        self, phx_project: project.PhxProject, *, _warn: Callable[[str], object]
    ) -> list[vent_ducts.VentDuctRow]:
        """Return a row for each duct of a ventilator that is written, and warn about the others.

        Ducts are assigned to ventilator columns by the same one-based project order used
        by :meth:`write_project_ventilators`. PHPP supports ten ventilator assignments.
        """
        unit_number_by_collection_and_id: dict[tuple[int, int], int | None] = {}
        for unit_number, (mech_collection, ventilator) in enumerate(
            self._iter_project_collection_ventilators(phx_project), start=1
        ):
            key = (id(mech_collection), ventilator.id_num)
            if mech_collection.ventilation_device_id_counts()[ventilator.id_num] > 1:
                if key not in unit_number_by_collection_and_id:
                    _warn(
                        f"\nPHPPVentDuctWarning: ventilator ID {ventilator.id_num} occurs more than once in one "
                        "mechanical collection; ducts using that ID will be skipped as ambiguous.\n"
                    )
                unit_number_by_collection_and_id[key] = None
            else:
                unit_number_by_collection_and_id[key] = unit_number

        unwritten_keys = {
            (id(mech_collection), ventilator.id_num)
            for mech_collection, ventilator in self._iter_project_collection_ventilators(
                phx_project, serving_a_space=False
            )
        }

        phpp_vent_duct_rows: list[vent_ducts.VentDuctRow] = []
        for mech_collection in self._iter_project_mech_collections(phx_project):
            for phx_duct in mech_collection.vent_ducting:
                unit_numbers: list[int] = []
                skipped = "assignment" if len(phx_duct.assigned_vent_unit_ids) > 1 else "duct"
                for vent_unit_id in phx_duct.assigned_vent_unit_ids:
                    key = (id(mech_collection), vent_unit_id)
                    if key in unwritten_keys:
                        _warn(
                            f"\nPHPPVentDuctWarning: duct '{phx_duct.display_name}' belongs to ventilator ID "
                            f"{vent_unit_id}, which serves no Space and is not written; skipping this {skipped}.\n"
                        )
                        continue
                    if key not in unit_number_by_collection_and_id:
                        _warn(
                            f"\nPHPPVentDuctWarning: duct '{phx_duct.display_name}' references unknown "
                            f"ventilator ID {vent_unit_id}; skipping this {skipped}.\n"
                        )
                        continue

                    unit_number = unit_number_by_collection_and_id[key]
                    if unit_number is None:
                        continue
                    if unit_number > 10:
                        _warn(
                            f"\nPHPPVentDuctWarning: duct '{phx_duct.display_name}' is assigned to PHPP "
                            f"ventilator {unit_number}, beyond the 10-unit duct limit; skipping this {skipped}.\n"
                        )
                        continue
                    unit_numbers.append(unit_number)

                if unit_numbers:
                    phpp_vent_duct_rows.append(
                        vent_ducts.VentDuctRow(
                            self.shape.ADDNL_VENT, phx_duct, unit_numbers[0], tuple(unit_numbers[1:])
                        )
                    )

        return phpp_vent_duct_rows

    def write_project_spaces(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write the PH-Spaces of a PhxProject, and a row for each exhaust unit, to the 'Additional Vent' worksheet.

        Call 'write_project_ventilators' first, with the same project: the unit of a Space is found by row.

        Raises VentilatorCapacityException or ExhaustUnitCapacityException (see check_project_ventilators).
        """
        if self.easyPh:
            return None

        self.check_project_ventilators(phx_project)
        unit_numbers = self._unit_numbers_by_ventilator(phx_project)
        phpp_vent_rooms: list[vent_space.VentSpaceRow] = []
        for phx_variant in phx_project.variants:
            ventilation_device_index = phx_variant.ventilation_device_index()
            for zone in phx_variant.building.zones:
                for room in zone.spaces:
                    # -- Find the right Ventilator assigned to the Space.
                    if room.vent_unit_id_num is None:
                        phpp_row_ventilator = None
                    else:
                        # -- Raises if the ID is unknown, or is not unique in the variant
                        phx_mech_ventilator = phx_variant.get_ventilation_device_by_id(
                            room.vent_unit_id_num, ventilation_device_index
                        )
                        phpp_row_ventilator = unit_numbers[id(phx_variant), phx_mech_ventilator.id_num]

                    phpp_rm = vent_space.VentSpaceRow(
                        shape=self.shape.ADDNL_VENT,
                        phx_room_vent=room,
                        phpp_row_ventilator=phpp_row_ventilator,
                        # -- Not from the project's collection: a WUFI Space with no airflow has a schedule of its own
                        phx_vent_pattern=room.ventilation.schedule,
                    )
                    phpp_vent_rooms.append(phpp_rm)

        exhaust_units = self._exhaust_units(phx_project)
        if not exhaust_units:
            self.addnl_vent.write_spaces(phpp_vent_rooms, clear_stale=clear_stale)
            return None

        # -- 'write_project_ventilators' writes the exhaust units after the ventilators
        exhaust_rows = [
            vent_space.ExhaustVentRow(self.shape.ADDNL_VENT, unit, number)
            for number, unit in enumerate(exhaust_units, start=len(unit_numbers) + 1)
        ]
        rows_written = self.addnl_vent.write_spaces([*phpp_vent_rooms, *exhaust_rows], clear_stale=clear_stale)
        self._warn_exhaust_units_written(
            exhaust_units, max(rows_written - len(phpp_vent_rooms), 0), _has_ventilators=bool(unit_numbers)
        )
        return None

    def write_project_ventilation_type(self, phx_project: project.PhxProject) -> None:
        """Write the ventilation type (balanced, extract air or window) to the PHPP 'Ventilation' worksheet."""
        if self.easyPh or not phx_project.variants:
            return None

        self.ventilation.write_ventilation_type(
            ventilation_data.VentilationInputItem.vent_type(
                self.shape.VENTILATION, self._ventilation_type_option(phx_project, _warn=self.xl.warn)
            )
        )
        self.ventilation.write_multi_vent_worksheet_on(
            ventilation_data.VentilationInputItem.multi_unit_on(self.shape.VENTILATION, "x")
        )
        return None

    def _ventilation_type_option(self, phx_project: project.PhxProject, *, _warn: Callable[[str], object]) -> str:
        """Return the PHPP option for the system type of the ventilators that serve a Space.

        PHPP has one ventilation type for the whole workbook. Returns the balanced option if no ventilator
        serves a Space. Warns, and also returns it, if they differ or PHPP has no option for their type.
        """
        options = self.shape.VENTILATION.vent_type.options or {}
        balanced = options["1"]

        names_by_type: dict[str, list[str]] = {}
        for _, ventilator in self._iter_project_collection_ventilators(phx_project):
            names_by_type.setdefault(str(ventilator.params.sys_type), []).append(ventilator.display_name)

        if not names_by_type:
            return balanced
        if len(names_by_type) == 1 and (option := options.get(next(iter(names_by_type)))):
            return option

        found = "; ".join(
            f"{options.get(key, f'unknown type {key}')}: {', '.join(names_by_type[key])}" for key in names_by_type
        )
        _warn(
            f"\nPHPPVentilationTypeWarning: worksheet '{self.shape.VENTILATION.name}' has one ventilation type for "
            f"the whole building, but the model has {found}. '{balanced}' is written. Please check it. If Variants "
            f"are activated, the type selected on worksheet '{self.shape.VARIANTS.name}' is used instead.\n"
        )
        return balanced

    def write_project_summer_ventilation(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write each Variant's summer heat-recovery mode and window ventilation to the PHPP 'SummVent' worksheet.

        PHX writes window ventilation to PHPP 10 only.
        """
        if self.easyPh:
            return None

        for variant in phx_project.variants:
            if not variant.phius_cert.ph_building_data:
                continue

            if not self.shape.SUMM_VENT.columns.hrv_summer_mode:
                self.xl.warn(
                    f"\nPHPP SummVent: the '{self.shape.SUMM_VENT.name}' worksheet layout is not mapped for "
                    f"PHPP {self.version.number_major}.{self.version.number_minor} {self.version.language}. "
                    "Summer heat-recovery mode not written.\n"
                )
                return None

            summer_ventilation = variant.phius_cert.ph_building_data.summer_ventilation
            self.summ_vent.write_summer_hrv_mode(
                summ_vent_data.SummerHrvMode(self.shape.SUMM_VENT, summer_ventilation.summer_bypass_mode)
            )

            columns = self.shape.SUMM_VENT.columns
            for input_shape, ach in (
                (columns.window_ach_day, summer_ventilation.daytime_window_ach),
                (columns.window_ach_night, summer_ventilation.nighttime_window_ach),
            ):
                if input_shape:
                    self.summ_vent.write_window_air_change(
                        summ_vent_data.WindowAirChange(input_shape, ach), clear_stale=clear_stale
                    )
        return None

    def write_project_volume(self, phx_project: project.PhxProject) -> None:
        """Write the Vn50 and Vv to the PHPP 'Ventilation Worksheet."""
        if self.easyPh:
            return None

        for variant in phx_project.variants:
            if not variant.phius_cert.ph_building_data:
                continue
            bldg: building.PhxBuilding = variant.building

            self.ventilation.write_Vn50_volume(
                ventilation_data.VentilationInputItem.airtightness_Vn50(self.shape.VENTILATION, bldg.net_volume)
            )

    def write_project_airtightness(self, phx_project: project.PhxProject) -> None:
        """Write the Airtightness data to the PHPP 'Ventilation' worksheet."""
        if self.easyPh:
            return None

        wind_coeff_f_warning_emitted = False
        exposures_warned: set[WindExposureType] = set()
        for variant in phx_project.variants:
            if not variant.phius_cert.ph_building_data:
                continue
            ph_bldg: certification.PhxPhBuildingData = variant.phius_cert.ph_building_data

            if self.shape.VENTILATION.wind_protection_class:
                wind_class_item = ventilation_data.VentilationInputItem.wind_protection_class(
                    self.shape.VENTILATION, ph_bldg.wind_coefficient_e
                )
                self.ventilation.write_wind_protection_class(wind_class_item)
                class_written = wind_class_item.input_data
                if ph_bldg.wind_coefficient_f != 15 and not wind_coeff_f_warning_emitted:
                    self.xl.warn(
                        f"\nPHPPVentilationWarning: PHPP 10 fixes wind coefficient f at 15; "
                        f"the model value {ph_bldg.wind_coefficient_f:g} was not written."
                    )
                    wind_coeff_f_warning_emitted = True
            else:
                self.ventilation.write_wind_coeff_e(
                    ventilation_data.VentilationInputItem.wind_coeff_e(
                        self.shape.VENTILATION, ph_bldg.wind_coefficient_e
                    )
                )
                self.ventilation.write_wind_coeff_f(
                    ventilation_data.VentilationInputItem.wind_coeff_f(
                        self.shape.VENTILATION, ph_bldg.wind_coefficient_f
                    )
                )
                class_written = ph_bldg.wind_protection_class.name

            exposure = ph_bldg.building_exposure_type
            if exposure != ph_bldg.wind_protection_class and exposure not in exposures_warned:
                self.xl.warn(
                    f"\nPHPPWindExposureWarning: PHPP only has wind protection classes for 'several sides exposed'. "
                    f"The model has {exposure.name}, so '{class_written}' (e = {ph_bldg.wind_coefficient_e:g}) "
                    f"was written on worksheet '{self.shape.VENTILATION.name}'. Please check it.\n"
                )
                exposures_warned.add(exposure)
            self.ventilation.write_airtightness_n50(
                ventilation_data.VentilationInputItem.airtightness_n50(self.shape.VENTILATION, ph_bldg.airtightness_n50)
            )
        return None

    def write_project_hot_water(self, phx_project: project.PhxProject, *, clear_stale: bool = False) -> None:
        """Write the Hot Water data to the PHPP 'DHW+Distribution' worksheet."""
        if self.easyPh:
            return None

        for variant in phx_project.variants:
            mech_collection = variant.default_mech_collection

            # -- Tanks
            dhw_tanks, storage_tanks_left_out = _select_hot_water_tanks(mech_collection.dhw_tank_devices)
            self._warn_hot_water_capacity(
                f"{_MAX_HOT_WATER_TANKS} hot water tanks",
                [f"'{tank.display_name}'" for tank in storage_tanks_left_out],
            )

            tank_inputs = []
            for i, phx_dhw_tank in enumerate(dhw_tanks, start=1):
                tank_inputs.append(
                    hot_water_tank.TankInput(
                        self.shape.DHW,
                        phx_dhw_tank,  # type: water.PhxHotWaterTank
                        i,
                    )
                )
            self.hot_water.write_tanks(tank_inputs, clear_stale=clear_stale)

            # -- Branch Piping
            branch_piping_inputs = []
            branch_pipe_groups = _with_length(mech_collection.dhw_distribution_piping_segments_by_diam)
            self._warn_hot_water_capacity(
                f"{PIPE_COLUMN_COUNT} branch pipe diameters",
                [_describe_pipe_group(group) for group in branch_pipe_groups[PIPE_COLUMN_COUNT:]],
            )

            for i, phx_branch_piping in enumerate(branch_pipe_groups[:PIPE_COLUMN_COUNT]):
                branch_piping_inputs.append(
                    hot_water_piping.BranchPipingInput(
                        self.shape.DHW,
                        phx_branch_piping,  # type: piping.PhxPipeSegment
                        i,
                        mech_collection._distribution_num_hw_tap_points,
                    )
                )
            self.hot_water.write_branch_piping(branch_piping_inputs, clear_stale=clear_stale)

            # -- Recirculation Piping
            recirc_piping_inputs = []
            recirc_pipe_groups = _with_length(mech_collection.dhw_recirc_piping_segments_by_diam)
            self._warn_hot_water_capacity(
                f"{PIPE_COLUMN_COUNT} circulation pipe diameters",
                [_describe_pipe_group(group) for group in recirc_pipe_groups[PIPE_COLUMN_COUNT:]],
            )

            for i, phx_recirc_piping in enumerate(recirc_pipe_groups[:PIPE_COLUMN_COUNT]):
                recirc_piping_inputs.append(
                    hot_water_piping.RecircPipingInput(
                        self.shape.DHW,
                        phx_recirc_piping,  # type: piping.PhxPipeSegment
                        i,
                    )
                )
            self.hot_water.write_recirc_piping(recirc_piping_inputs, clear_stale=clear_stale)

        return None

    def _warn_hot_water_capacity(self, _capacity: str, _left_out: list[str]) -> None:
        """Warn about the tanks or pipes that have no column on the 'DHW+Distribution' worksheet."""
        if _left_out:
            self.xl.warn(
                f"\nPHPPHotWaterCapacityWarning: worksheet '{self.shape.DHW.name}' has room for {_capacity}. "
                f"Not written, so their heat losses are missing: {', '.join(_left_out)}.\n"
            )

    def write_project_res_elec_appliances(self, phx_project: project.PhxProject) -> None:
        """Write out all of the detailed residential appliances to the "Electricity" Worksheet."""
        if self.easyPh:
            return None

        equipment_inputs = []
        for phx_variant in phx_project.variants:
            for zone in phx_variant.building.zones:
                for phx_equip in zone.elec_equipment_collection:
                    equipment_inputs.append(electricity_item.ElectricityItemXLWriter(phx_equip))
            self.electricity.write_equipment(equipment_inputs)

        return None

    def write_non_res_utilization_profiles(self, phx_project: project.PhxProject) -> None:
        """Write out all of the Utilization patterns to the "Use non-res" Worksheet."""
        if self.easyPh:
            return None

        # TODO: build this....
        # for pattern in phx_project.utilization_patterns_occupancy:
        #     print(pattern)

    def write_non_res_space_lighting(self, phx_project: project.PhxProject) -> None:
        """Write out all of the Space Lighting values to the "Electricity non-res" Worksheet."""
        if self.easyPh:
            return None

        return

    def write_non_res_IHG(self, phx_project: project.PhxProject) -> None:
        """Write out all of the Occupancy patterns to the "IHG non-res" Worksheet."""
        if self.easyPh:
            return None

        return

    def activate_variant_assemblies(self) -> None:
        """Link the Assemblies to the Variants worksheet, in place of their own layers.

        An Assembly that is already on that worksheet keeps its slot, where the user typed its values. Warns
        if there are more Assemblies than free slots. Those with no slot keep their own layers.
        """
        if self.easyPh:
            return None

        assembly_phpp_ids = self.variants.write_assembly_layers(self.u_values.get_used_constructor_names())

        # -- Make all Variants--->U-Values links
        if not_linked := self.u_values.activate_variants(assembly_phpp_ids):
            self.xl.warn(
                f"\nPHPPVariantsCapacityWarning: {len(not_linked)} Assemblies are not linked to worksheet "
                f"'{self.shape.VARIANTS.name}', which has {self.variants.ASSEMBLY_LAYER_SLOTS} slots. They keep "
                f"their own layers on '{self.shape.UVALUES.name}': {', '.join(not_linked)}.\n"
            )

        return None

    def activate_variant_windows(self) -> None:
        """Set the Frame and Glass Components to link to the Variants worksheet for all windows."""
        if self.easyPh:
            return None

        self.windows.activate_variants()

        return None

    def activate_variant_ventilation(self) -> None:
        """Set the ACH, Ventilation type to link to the Variants worksheet."""
        if self.easyPh:
            return None

        self.ventilation.activate_variants()

        return None

    def activate_variant_additional_vent(self) -> None:
        """Link the ventilator of the 'Additional Vent' unit to the Variants worksheet, if there is only one unit."""
        if self.easyPh:
            return None

        # -- Find the locations of the Ventilation input items
        input_item_rows = self.variants.get_ventilation_input_item_rows()
        vent_unit_row = input_item_rows[self.shape.VARIANTS.ventilation.input_item_names.ventilator_unit]

        self.addnl_vent.activate_variants(
            variants_worksheet_name=self.shape.VARIANTS.name,
            vent_unit_range=f"{self.shape.VARIANTS.active_value_column}{vent_unit_row}",
        )

        return None

    def calculate(self) -> None:
        """Recalculate all the worksheets in the PHPP file."""
        self.xl.calculate()
        return None
