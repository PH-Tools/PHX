# -*- Python Version: 3.10 -*-

"""Functions used to create Project elements from the Honeybee-Model"""

import logging
import math
from collections.abc import Iterable

from honeybee import model
from honeybee.aperture import Aperture
from honeybee.door import Door
from honeybee.face import Face
from honeybee.room import Room
from honeybee_energy.construction import window, windowshade
from honeybee_energy.construction.air import AirBoundaryConstruction
from honeybee_energy.construction.opaque import OpaqueConstruction
from honeybee_energy.construction.window import WindowConstruction
from honeybee_energy.construction.windowshade import WindowConstructionShade
from honeybee_energy.material.opaque import EnergyMaterial, EnergyMaterialNoMass
from honeybee_energy_ph.construction.window import PhWindowFrame, PhWindowGlazing
from honeybee_energy_ph.properties.construction.window import WindowConstructionPhProperties
from honeybee_energy_ph.properties.materials.opaque import EnergyMaterialPhProperties, PhDivisionGrid
from honeybee_ph_utils import color, iso_10077_1

from PHX.from_HBJSON._type_utils import (
    MissingEnergyPropertiesError,
    get_aperture_energy_properties,
    get_face_energy_properties,
)
from PHX.model import constructions, project, shades

logger = logging.getLogger(__name__)

# -- A 'Declared-U Assembly' states a U-Value and a thickness without real layers. Upstream
# -- tools represent one as a sandwich: a thin, highly-conductive shell on each side of a
# -- single EnergyMaterialNoMass whose R-Value is the declared U with the surface films
# -- stripped out. PH-Navigator marks the no-mass Material with the declared thickness so
# -- the Assembly can be rebuilt as the single Layer it really is.
DECLARED_U_MARKER_KEY = "phn_declared_u"
DECLARED_U_SHELL_THICKNESS_M = 0.01
DECLARED_U_SHELL_CONDUCTIVITY_W_MK = 100.0


def _get_declared_u_marker(_hb_material) -> dict | None:
    """Return the Declared-U marker from a Honeybee-Material's PH user-data, or None if absent or malformed."""
    ph_props = getattr(_hb_material.properties, "ph", None)
    user_data = getattr(ph_props, "user_data", None)
    if not isinstance(user_data, dict):
        return None

    marker = user_data.get(DECLARED_U_MARKER_KEY)
    return marker if isinstance(marker, dict) else None


def _get_declared_thickness_m(_hb_material) -> float | None:
    """Return the declared layer thickness (M) from a Declared-U marker, or None.

    Note that the marker is read for the thickness only. The layer's R-Value always comes
    from the Honeybee-Material itself, so the Assembly's U-Value is unaffected.

    Arguments:
    ----------
        * _hb_material: The Honeybee Material to check.

    Returns:
    --------
        * (float | None): The declared thickness in meters, or None if the marker is absent
            or carries no usable thickness.
    """
    if (marker := _get_declared_u_marker(_hb_material)) is None:
        return None

    try:
        thickness_mm = float(marker["thickness_mm"])
    except (KeyError, TypeError, ValueError):
        thickness_mm = None

    if thickness_mm is None or thickness_mm <= 0:
        logger.warning(
            "Declared-U Material '%s' has an unusable 'thickness_mm' (%r). Using the default no-mass thickness.",
            _hb_material.display_name,
            marker.get("thickness_mm"),
        )
        return None

    return thickness_mm / 1000


def _is_declared_u_shell(_hb_material) -> bool:
    """Return True if the Honeybee-Material is one of a Declared-U sandwich's shells."""
    return (
        isinstance(_hb_material, EnergyMaterial)
        and math.isclose(_hb_material.thickness, DECLARED_U_SHELL_THICKNESS_M, rel_tol=1e-9)
        and math.isclose(_hb_material.conductivity, DECLARED_U_SHELL_CONDUCTIVITY_W_MK, rel_tol=1e-9)
    )


def _collapse_declared_u_sandwich(
    _hb_materials: list[EnergyMaterial | EnergyMaterialNoMass],
) -> list[EnergyMaterial | EnergyMaterialNoMass]:
    """Reduce a marked Declared-U sandwich to the single no-mass Material it stands for.

    The shells add about 0.0002 M2K/W, so dropping them leaves the Assembly's U-Value intact
    while the Assembly shows the one row the modeler actually declared. Any Material list
    that is not an exact marked sandwich is returned unchanged.

    Arguments:
    ----------
        * _hb_materials (list[EnergyMaterial | EnergyMaterialNoMass]): The Honeybee-Construction's Materials.

    Returns:
    --------
        * (list[EnergyMaterial | EnergyMaterialNoMass]): The collapsed Material list, or the input unchanged.
    """
    if len(_hb_materials) != 3:
        return _hb_materials

    outer, core, inner = _hb_materials
    if (
        _get_declared_u_marker(core) is None
        or not _is_declared_u_shell(outer)
        or not _is_declared_u_shell(inner)
        or outer.identifier != inner.identifier
    ):
        return _hb_materials

    return [core]


def _get_material_attr_or_default(_hb_material, _attr_name: str, _default: float) -> float:
    """Return a Honeybee material attribute value, falling back only when the attribute is absent."""
    if hasattr(_hb_material, _attr_name):
        return getattr(_hb_material, _attr_name)
    return _default


def _set_opaque_assembly_exterior_radiation_properties(
    _phx_assembly: constructions.PhxConstructionOpaque,
    _hb_materials: list[EnergyMaterial | EnergyMaterialNoMass],
) -> None:
    """Set PHPP exterior radiation properties from the outermost Honeybee material layer."""
    if not _hb_materials:
        return None

    exterior_material = _hb_materials[0]
    _phx_assembly.exterior_solar_absorptance = _get_material_attr_or_default(
        exterior_material,
        "solar_absorptance",
        constructions.PHPP_DEFAULT_EXTERIOR_SOLAR_ABSORPTANCE,
    )
    _phx_assembly.exterior_thermal_emissivity = _get_material_attr_or_default(
        exterior_material,
        "thermal_absorptance",
        constructions.PHPP_DEFAULT_EXTERIOR_THERMAL_EMISSIVITY,
    )
    return None


def _conductivity_from_r_value(_r_value: float, _thickness: float) -> float:
    """Returns a material conductivity value (W/mk), given a known r-value (M2K/W) and thickness (M).

    Arguments:
    ----------
        * _r_value (float): The total R-Value of the layer.
        * _thickness (float): The total thickness of the layer.

    Returns:
    --------
        * float: The Conductivity value of the layer.
    """
    conductivity = _thickness / _r_value
    return conductivity


def create_phx_color_from_hbph_color(
    _hbph_color: color.PhColor | None,
) -> constructions.PhxColor:
    """Create a new PHX-Color from a Honeybee-PH-Utils PhColor.

    Arguments:
    ----------
        * _hbph_color (Optional[color.PhColor]): The Honeybee-PH-Utils Color to use as the source.

    Returns:
    --------
        * (constructions.PhxColor): The new PHX-Color object.
    """
    new_color = constructions.PhxColor()
    if _hbph_color:
        new_color.alpha = int(_hbph_color.a)
        new_color.red = int(_hbph_color.r)
        new_color.green = int(_hbph_color.g)
        new_color.blue = int(_hbph_color.b)
    return new_color


def build_phx_material_from_hb_EnergyMaterial(
    _hb_material: EnergyMaterial,
) -> constructions.PhxMaterial:
    """Returns a new PhxMaterial, with attributes based on a Honeybee-Energy EnergyMaterial.

    Arguments:
    ----------
        * _hb_material (EnergyMaterialNoMass): The Honeybee-Energy EnergyMaterialNoMass
        * _thickness (float): The thickness of the material layer.

    Returns:
    --------
        * (constructions.PhxMaterial): The new PhxMaterial with attributes based on the
            Honeybee-Energy EnergyMaterial.
    """
    new_mat = constructions.PhxMaterial()
    new_mat.display_name = _hb_material.display_name
    new_mat.conductivity = _hb_material.conductivity
    new_mat.density = _hb_material.density
    new_mat.heat_capacity = _hb_material.specific_heat

    _prop_ph: EnergyMaterialPhProperties = _hb_material.properties.ph

    try:
        hbph_color = _prop_ph.ph_color
    except AttributeError:
        hbph_color = None
    new_mat.argb_color = create_phx_color_from_hbph_color(hbph_color)

    # -- Defaults
    new_mat.porosity = 0.95
    new_mat.water_vapor_resistance = 1.0
    new_mat.reference_water = 0.0

    return new_mat


def build_phx_material_from_hb_EnergyMaterialNoMass(
    _hb_material: EnergyMaterialNoMass, _thickness: float
) -> constructions.PhxMaterial:
    """Returns a new PhxMaterial, with attributes based on a Honeybee-Energy EnergyMaterialNoMass.
    Note that a thickness is required in order to determine the material conductivity.

    Arguments:
    ----------
        * _hb_material (EnergyMaterialNoMass): The Honeybee-Energy EnergyMaterialNoMass
        * _thickness (float): The thickness of the material layer.

    Returns:
    --------
        * (constructions.PhxMaterial): The new PhxMaterial with attributes based on the
            Honeybee-Energy EnergyMaterialNoMass.
    """
    new_mat = constructions.PhxMaterial()
    new_mat.display_name = _hb_material.display_name
    new_mat.conductivity = _conductivity_from_r_value(_hb_material.r_value, _thickness)
    new_mat.density = _hb_material.mass_area_density
    new_mat.heat_capacity = _hb_material.area_heat_capacity

    _prop_ph: EnergyMaterialPhProperties = _hb_material.properties.ph
    try:
        hbph_color = _prop_ph.ph_color
    except AttributeError:
        hbph_color = None
    new_mat.argb_color = create_phx_color_from_hbph_color(hbph_color)

    # -- Defaults
    new_mat.water_vapor_resistance = 1.0
    new_mat.porosity = 0.95
    new_mat.reference_water = 0.0

    return new_mat


def build_phx_division_grid_from_hb_division_grid(
    _hb_div_grid: PhDivisionGrid | None,
) -> constructions.PhxLayerDivisionGrid:
    """Create a new PHX-DivisionGrid with attributes based on a Honeybee-PH-Utils PhDivisionGrid.

    Arguments:
    ----------
        * _hb_div_grid (PhDivisionGrid  | None): The Honeybee-PH-Utils PhDivisionGrid to use as the source.

    Returns:
    --------
        * (constructions.PhxLayerDivisionGrid): The new PHX-DivisionGrid object.
    """
    new_div_grid = constructions.PhxLayerDivisionGrid()

    if _hb_div_grid is None:
        return new_div_grid

    if _hb_div_grid.cell_count == 0:
        return new_div_grid

    # -- A steel-stud Material's conductivity already includes the studs. Its grid holds only the
    # -- cavity insulation, so keeping the cells would replace the whole Layer with insulation.
    new_div_grid.is_a_steel_stud_cavity = _hb_div_grid.is_a_steel_stud_cavity
    if new_div_grid.is_a_steel_stud_cavity:
        return new_div_grid

    # -- Setup the grid
    new_div_grid.set_column_widths(_hb_div_grid.column_widths)
    new_div_grid.set_row_heights(_hb_div_grid.row_heights)

    # -- Collect all the Materials first, otherwise they get duplicated for each cell
    materials: dict[str, constructions.PhxMaterial] = {}
    for cell in _hb_div_grid.cells:
        new_phx_material = build_phx_material_from_hb_EnergyMaterial(cell.material)
        key = f"{new_phx_material.display_name}-{new_phx_material.conductivity}"
        materials[key] = new_phx_material

    # -- Set all the cell materials
    for cell in _hb_div_grid.cells:
        new_phx_material = build_phx_material_from_hb_EnergyMaterial(cell.material)
        key = f"{new_phx_material.display_name}-{new_phx_material.conductivity}"
        new_phx_material = materials[key]
        new_div_grid.set_cell_material(cell.column, cell.row, new_phx_material)

    return new_div_grid


def build_layer_from_hb_material(
    _hb_material: EnergyMaterial | EnergyMaterialNoMass, _no_mass_thickness_m: float = 0.1
) -> constructions.PhxLayer:
    """Returns a new PHX-Layer with attributes based on a Honeybee-Material.

    Arguments:
    ----------
        * _hb_material (EnergyMaterial | EnergyMaterialNoMass): The Honeybee Material.
        * _no_mass_thickness_m (float): Default=0.1m (4in) The thickness to use for EnergyMaterialNoMass.

    Returns:
    --------
        * (PhxLayer): The new PHX-Layer object.
    """
    new_layer = constructions.PhxLayer()

    # -- Build the division grid first, so we can check for the 'base' material
    hbph_props: EnergyMaterialPhProperties = _hb_material.properties.ph
    div_grid = build_phx_division_grid_from_hb_division_grid(hbph_props.divisions)
    source_material = div_grid.get_base_material() or _hb_material

    # -- Set the new PhxLayer attributes
    if isinstance(source_material, EnergyMaterial):
        new_layer.thickness_m = source_material.thickness
        new_phx_material = build_phx_material_from_hb_EnergyMaterial(source_material)
        new_layer.set_material(new_phx_material)
        new_layer.divisions = div_grid

    elif isinstance(source_material, EnergyMaterialNoMass):
        declared_thickness_m = _get_declared_thickness_m(source_material)
        new_layer.thickness_m = _no_mass_thickness_m if declared_thickness_m is None else declared_thickness_m
        new_layer.set_material(build_phx_material_from_hb_EnergyMaterialNoMass(source_material, new_layer.thickness_m))

    elif isinstance(source_material, constructions.PhxMaterial):
        new_layer.thickness_m = _hb_material.thickness
        new_layer.set_material(source_material)
        new_layer.divisions = div_grid

    else:
        raise TypeError(f"Error: PHX does not support the Material type: '{type(source_material)}'.")

    return new_layer


def _get_opaque_surfaces(_hb_room: Room) -> list[Face | Door]:
    """Return a Room's Faces, each followed by its opaque Doors."""
    surfaces: list[Face | Door] = []
    for face in _hb_room.faces:
        surfaces.append(face)
        surfaces.extend(door for door in face.doors if not door.is_glass)
    return surfaces


def build_opaque_assemblies_from_HB_rooms(_project: project.PhxProject, _hb_rooms: Iterable[Room]) -> None:
    """Build Opaque Assemblies from Honeybee Rooms' Faces and add them to the PHX-Project.

    Includes the opaque Doors in each Face. Will also align the id_nums of each Face's Construction with the Assembly in the Project dict.

    Arguments:
    ----------
        * _project (project.PhxProject): The PHX-Project to store the new Assemblies on.
        * _hb_rooms (Iterable[Room]): The Honeybee Rooms to extract opaque constructions from.

    Returns:
    --------
        * None
    """
    DEFAULT_MATERIALS = [
        EnergyMaterial(identifier="Air", thickness=0.1, conductivity=1.0, density=100, specific_heat=100)
    ]

    for room in _hb_rooms:
        for face in _get_opaque_surfaces(room):
            try:
                face_energy_props = get_face_energy_properties(face)
                hb_const: OpaqueConstruction | AirBoundaryConstruction = face_energy_props.construction
            except MissingEnergyPropertiesError:
                # Face has no energy properties, skip it
                continue

            # -- If is an AirBoundary, use the default material
            materials: list[EnergyMaterial | EnergyMaterialNoMass] = getattr(hb_const, "materials", DEFAULT_MATERIALS)

            if hb_const.identifier not in _project.assembly_types:
                # -- Collapse before building the layers, so the radiation properties below
                # -- read the outermost surviving material rather than a removed shell.
                materials = _collapse_declared_u_sandwich(materials)

                # -- Create a new Assembly with Layers from the Honeybee-Construction
                new_assembly = constructions.PhxConstructionOpaque()
                new_assembly.display_name = hb_const.display_name
                new_assembly.layers = [build_layer_from_hb_material(mat) for mat in materials]
                _set_opaque_assembly_exterior_radiation_properties(new_assembly, materials)
                # -- Add the assembly to the Project
                _project.add_assembly_type(new_assembly, hb_const.identifier)

            # -- Keep the ID numbers in sync
            _phx_assembly = _project.assembly_types[hb_const.identifier]
            hb_const.properties.ph.id_num = _phx_assembly.id_num  # type: ignore

    return None


def build_opaque_assemblies_from_HB_model(_project: project.PhxProject, _hb_model: model.Model) -> None:
    """Build Opaque Constructions from Honeybee Faces and add to the PHX-Project.

    Will also align the id_nums of the face's Construction with the Assembly in the Project dict.

    Arguments:
    ----------
        * _hb_model (model.Model): The Honeybee Model to use as the source.

    Returns:
    --------
        * None
    """
    build_opaque_assemblies_from_HB_rooms(_project, _hb_model.rooms)
    return None


def _set_phx_window_type_glazing(
    _phx_window_type: constructions.PhxConstructionWindow,
    _hbph_glazing: PhWindowGlazing | None,
) -> constructions.PhxConstructionWindow:
    if _hbph_glazing:
        # -- Use Detailed PH-Params
        _phx_window_type.glazing_type_display_name = _hbph_glazing.display_name
        _phx_window_type.u_value_glass = _hbph_glazing.u_factor
        _phx_window_type.glass_g_value = _hbph_glazing.g_value
    return _phx_window_type


def _set_phx_window_type_frames(
    _phx_window_type: constructions.PhxConstructionWindow,
    _hbph_frame: PhWindowFrame | None,
) -> constructions.PhxConstructionWindow:
    """Sets the Frame properties of a PhxConstructionWindow based on a Honeybee-Ph WindowFrame."""
    if _hbph_frame:
        # -- Use Detailed PH-Params
        _phx_window_type.frame_type_display_name = _hbph_frame.display_name
        _phx_window_type.frame_top.u_value = _hbph_frame.top.u_factor
        _phx_window_type.frame_top.width = _hbph_frame.top.width
        _phx_window_type.frame_top.psi_glazing = _hbph_frame.top.psi_glazing
        _phx_window_type.frame_top.psi_install = _hbph_frame.top.psi_install
        _phx_window_type.frame_top.solar_absorptance = _hbph_frame.top.solar_absorptance
        _phx_window_type.frame_top.thermal_emissivity = _hbph_frame.top.thermal_emissivity

        _phx_window_type.frame_right.u_value = _hbph_frame.right.u_factor
        _phx_window_type.frame_right.width = _hbph_frame.right.width
        _phx_window_type.frame_right.psi_glazing = _hbph_frame.right.psi_glazing
        _phx_window_type.frame_right.psi_install = _hbph_frame.right.psi_install
        _phx_window_type.frame_right.solar_absorptance = _hbph_frame.right.solar_absorptance
        _phx_window_type.frame_right.thermal_emissivity = _hbph_frame.right.thermal_emissivity

        _phx_window_type.frame_bottom.u_value = _hbph_frame.bottom.u_factor
        _phx_window_type.frame_bottom.width = _hbph_frame.bottom.width
        _phx_window_type.frame_bottom.psi_glazing = _hbph_frame.bottom.psi_glazing
        _phx_window_type.frame_bottom.psi_install = _hbph_frame.bottom.psi_install
        _phx_window_type.frame_bottom.solar_absorptance = _hbph_frame.bottom.solar_absorptance
        _phx_window_type.frame_bottom.thermal_emissivity = _hbph_frame.bottom.thermal_emissivity

        _phx_window_type.frame_left.u_value = _hbph_frame.left.u_factor
        _phx_window_type.frame_left.width = _hbph_frame.left.width
        _phx_window_type.frame_left.psi_glazing = _hbph_frame.left.psi_glazing
        _phx_window_type.frame_left.psi_install = _hbph_frame.left.psi_install
        _phx_window_type.frame_left.solar_absorptance = _hbph_frame.left.solar_absorptance
        _phx_window_type.frame_left.thermal_emissivity = _hbph_frame.left.thermal_emissivity
    return _phx_window_type


def _set_phx_window_type_u_w_value(
    _phx_window_type: constructions.PhxConstructionWindow,
    _hbph_frame: PhWindowFrame | None,
    _hbph_glazing: PhWindowGlazing | None,
) -> constructions.PhxConstructionWindow:
    """Set the U-Value and Frame-Factor of a PhxConstructionWindow based on the given HBPH-Params."""
    if _hbph_frame and _hbph_glazing:
        _phx_window_type.frame_factor = iso_10077_1.calculate_window_frame_factor(_hbph_frame, _hbph_glazing)
        _phx_window_type.u_value_window = iso_10077_1.calculate_standard_window_uw(_hbph_frame, _hbph_glazing)
    return _phx_window_type


def build_phx_window_type_from_HB_WindowConstruction(
    _project: project.PhxProject,
    _hb_win_const: window.WindowConstruction,
    _shade_const: windowshade.WindowConstructionShade | None,
) -> constructions.PhxConstructionWindow:
    """Create a new PhxConstructionWindow based on a HBPH-WindowConstruction.

    If any detailed PH-Params exist for the frame or glass on the HB-Window-Construction's
    .properties.ph.* then those will be used. Otherwise, the basic HB-Window-Construction
    attributes will be used.

    Arguments:
    ----------
        * _hb_win_const (window.WindowConstruction): The Honeybee Window Construction to
            base the new PHX-WindowType on.

    Returns:
    --------
        * (constructions.WindowType): The new PHX-WindowType.
    """
    phx_window_type = constructions.PhxConstructionWindow()
    phx_window_type.display_name = _hb_win_const.display_name
    phx_window_type.identifier = _hb_win_const.identifier

    ph_params: WindowConstructionPhProperties = _hb_win_const.properties.ph  # type: ignore

    # -------------------------------------------------------------------------
    # -- Set the basic data first ---------------------------------------------
    # -- Glass ----------------------------------------------------------------
    phx_window_type.u_value_glass = _hb_win_const.u_factor
    phx_window_type.glass_g_value = _hb_win_const.shgc
    phx_window_type.u_value_window = _hb_win_const.u_factor
    phx_window_type.frame_factor = 0.75

    # -- Frames ---------------------------------------------------------------
    phx_window_type.set_all_frames_u_value(_hb_win_const.u_factor)
    phx_window_type.set_all_frames_width(0.1)
    phx_window_type.set_all_frames_psi_glazing(0.0)
    phx_window_type.set_all_frames_psi_install(0.0)

    # -------------------------------------------------------------------------
    # -- Then set detailed PH data, if any  -----------------------------------
    ph_frame = ph_params.ph_frame
    ph_glazing = ph_params.ph_glazing
    phx_window_type = _set_phx_window_type_glazing(phx_window_type, ph_glazing)
    phx_window_type = _set_phx_window_type_frames(phx_window_type, ph_frame)

    # -- Window Params as per ISO-10077-1 -------------------------------------
    phx_window_type = _set_phx_window_type_u_w_value(phx_window_type, ph_frame, ph_glazing)

    # -- Set the overall frame U-value to match the window U-value.
    # -- For the grouped-window approach (frF≈1.0), Ufr ≈ Uw.
    phx_window_type.u_value_frame = phx_window_type.u_value_window

    # -- Add Shading to the Window, if any -------------------------------------
    if _shade_const:
        phx_shade = _project.shade_types[_shade_const.shade_material.identifier]
        phx_window_type._id_num_shade = phx_shade.id_num

    return phx_window_type


def build_phx_shade_type_from_HB_WindowConstructionShade(
    _hb_const: windowshade.WindowConstructionShade,
) -> shades.PhxWindowShade:
    """Create a new PhxWindowShade object with attributes based on an HBE-WindowConstructionShade.

    Arguments:
    ----------
        * _hb_const: (windowshade.WindowConstructionShade) The source HBE-WindowConstructionShade.

    Returns:
    --------
        * (shades.PhxWindowShade): The new PHX Window Shade type.
    """
    _hb_shade_material = _hb_const.shade_material

    phx_shade = shades.PhxWindowShade()
    phx_shade.display_name = _hb_shade_material.display_name
    phx_shade.identifier = _hb_shade_material.identifier
    # TODO: Phius Shade Method?
    phx_shade.reduction_factor = _hb_shade_material.solar_transmittance

    # -- Keep the IDs aligned
    _hb_const.properties.ph.id_num = phx_shade.id_num  # type: ignore

    return phx_shade


def _get_hbph_window_constructions(
    _ap_ep_const,
) -> tuple[WindowConstruction, WindowConstructionShade | None]:
    """Get the WindowConstruction and WindowConstructionShade from an HB-Aperture Construction."""
    try:
        # -- It is a WindowConstructionShade if it has a 'window_construction' attribute
        hb_win_const = _ap_ep_const.window_construction
        hb_shade_const = _ap_ep_const
    except AttributeError:
        # -- otherwise, its a normal window construction
        hb_win_const = _ap_ep_const
        hb_shade_const = None

    return hb_win_const, hb_shade_const


def _new_shade_type(_project: project.PhxProject, hb_shade_const: WindowConstructionShade) -> bool:
    """Check if a new shade type needs to be created for the given HB-WindowConstructionShade."""
    return hb_shade_const.shade_material.identifier not in _project.shade_types


def build_transparent_assembly_types_from_HB_Model(_project: project.PhxProject, _hb_apertures: list[Aperture]) -> None:
    """Create PHX-WindowTypes (constructions) from an HB Model and add to the PHX-Project

    Will also align the id_nums of the Aperture Construction's with the WindowType in the Project dict.

    Arguments:
    ----------
        * _project (_project: project.PhxProject): The PhxProject to store the new window-type on.
        * _hb_apertures (List[Aperture]): The Honeybee Apertures to use as the source

    Returns:
    --------
        * None
    """

    for aperture in _hb_apertures:
        # ---------------------------------------------------------------------
        try:
            ap_energy_props = get_aperture_energy_properties(aperture)
            ap_ep_const = ap_energy_props.construction
        except MissingEnergyPropertiesError:
            # Aperture has no energy properties, skip it
            continue
        hb_win_const, hb_shade_const = _get_hbph_window_constructions(ap_ep_const)

        # ---------------------------------------------------------------------
        # --- Build all the PHX Shades first since the window needs to know their ID num
        if hb_shade_const and _new_shade_type(_project, hb_shade_const):
            phx_shade_type = build_phx_shade_type_from_HB_WindowConstructionShade(hb_shade_const)
            _project.add_new_shade_type(phx_shade_type)

        # ---------------------------------------------------------------------
        # --- Build the PHX Windows
        if hb_win_const.identifier not in _project.window_types:
            phx_aperture_constr = build_phx_window_type_from_HB_WindowConstruction(
                _project, hb_win_const, hb_shade_const
            )
            _project.add_new_window_type(phx_aperture_constr)

        # ---------------------------------------------------------------------
        # -- Keep all the IDs aligned
        phx_win_type = _project.window_types[hb_win_const.identifier]
        hb_win_const.properties.ph.id_num = phx_win_type.id_num  # type: ignore

    return None
