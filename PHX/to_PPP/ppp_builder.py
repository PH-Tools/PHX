# -*- Python Version: 3.10 -*-

"""Orchestrator: builds a complete PppFile from a PhxProject."""

from __future__ import annotations

import logging

from PHX.model.project import PhxProject, PhxVariant
from PHX.model.shades import shades_in_use
from PHX.to_PPP.ppp_schemas import (
    ASSEMBLY_ID_OFFSET,
    MAX_SURFACES,
    MAX_THERMAL_BRIDGES,
    MAX_USER_ASSEMBLIES,
    MAX_USER_FRAMES,
    MAX_USER_GLAZING,
    MAX_WINDOWS,
    AssemblyMap,
    FrameMap,
    GlazingMap,
    SurfaceIndexMap,
    _frame_dedup_key,
    _glazing_dedup_key,
    assembly_key,
    ebf_sections,
    exported_surface_components,
    exported_thermal_bridges,
    exported_window_elements,
    meta_sections,
    overbuilt_sections,
    shading_sections,
    surface_sections,
    thermal_bridge_sections,
    u_value_sections,
    user_component_sections,
    ventilation_sections,
    window_sections,
)
from PHX.to_PPP.ppp_sections import PppFile

logger = logging.getLogger(__name__)


class PppCapacityError(Exception):
    """Raised when a model has more items than the tables of a PPP file can hold."""

    def __init__(self, _too_long: list[tuple[str, int, int]]) -> None:
        """Takes the (name, count, limit) of each table that does not fit."""
        tables = ", ".join(f"{count} {name} (limit {limit})" for name, count, limit in _too_long)
        super().__init__(
            f"The model does not fit in a PPP file: {tables}. No PPP file was written. "
            "Please combine or remove items in the model, then export again."
        )


class PppSeveralVariantsError(Exception):
    """Raised when a project has more than one Variant: a PPP file describes one building."""

    def __init__(self, _variant_names: list[str]) -> None:
        listed = "; ".join(f"Variant {i} '{name}'" for i, name in enumerate(_variant_names, start=1))
        super().__init__(
            f"A PPP file describes one building, but this project has {len(_variant_names)} Variants, one for each "
            f"certified Building Segment: {listed}. No PPP file was written. Please set 'is_certified' to False on "
            "every Building Segment except one (input 'is_certified_' in Grasshopper), or put all HB Rooms in one "
            "Building Segment, then export again."
        )


def _build_assembly_map(project: PhxProject) -> AssemblyMap:
    """Build {assembly_key(): (ppp_id, "NNud-Name")} for all project assemblies."""
    result: AssemblyMap = {}
    for asm in project.assembly_types.values():
        if assembly_key(asm) not in result:
            ppp_id = ASSEMBLY_ID_OFFSET + len(result)
            result[assembly_key(asm)] = (ppp_id, f"{ppp_id:02d}ud-{asm.display_name}")
    return result


def _build_glazing_map(project: PhxProject) -> GlazingMap:
    """Build {dedup_key: (idx, "NNud-GlazingName")} for unique glazing types."""
    result: GlazingMap = {}
    idx = 1
    for wt in project.window_types.values():
        key = _glazing_dedup_key(wt)
        if key not in result:
            ref = f"{idx:02d}ud-{wt.glazing_type_display_name}"
            result[key] = (idx, ref)
            idx += 1
    return result


def _build_frame_map(project: PhxProject) -> FrameMap:
    """Build {dedup_key: (idx, "NNud-FrameName")} for unique frame types."""
    result: FrameMap = {}
    idx = 1
    for wt in project.window_types.values():
        key = _frame_dedup_key(wt)
        if key not in result:
            ref = f"{idx:02d}ud-{wt.frame_type_display_name}"
            result[key] = (idx, ref)
            idx += 1
    return result


def _build_surface_index_map(variant) -> SurfaceIndexMap:
    """Build {id(component): (1-based row_num, display_name)} for exported opaque components."""
    result: SurfaceIndexMap = {}
    for i, comp in enumerate(exported_surface_components(variant)):
        result[id(comp)] = (i + 1, comp.display_name)
    return result


def _check_capacity(
    _variant: PhxVariant, _assembly_map: AssemblyMap, _glazing_map: GlazingMap, _frame_map: FrameMap
) -> None:
    """Raise a PppCapacityError that names every table with too few rows for the model."""
    # -- The end marker takes the last name of the first three tables.
    tables = [
        ("surfaces", len(exported_surface_components(_variant)), MAX_SURFACES - 1),
        ("Thermal Bridges", len(exported_thermal_bridges(_variant)), MAX_THERMAL_BRIDGES - 1),
        ("windows", len(exported_window_elements(_variant)), MAX_WINDOWS - 1),
        ("Assemblies", len(_assembly_map), MAX_USER_ASSEMBLIES),
        ("glazing types", len(_glazing_map), MAX_USER_GLAZING),
        ("frame types", len(_frame_map), MAX_USER_FRAMES),
    ]
    if too_long := [table for table in tables if table[1] > table[2]]:
        raise PppCapacityError(too_long)


def _warn_window_shades(_project: PhxProject, _variant: PhxVariant) -> None:
    """Warn if a window has a movable shade, which is not written to the PPP file."""
    id_nums = [element.host.shade_type_id_num for element, _ in exported_window_elements(_variant)]
    if in_use := shades_in_use(_project.shade_types.values(), id_nums):
        logger.warning(
            "The window shades of the model are not written to the PPP file: %s. Please enter the temporary sun "
            "protection of these windows by hand, on worksheet 'Shading' of the PHPP.",
            # -- Not 'repr': a name that the output of a Windows subprocess cannot hold makes 'PHX.run' report a failure.
            ", ".join(ascii(shade.display_name) for shade in in_use),
        )


def build_ppp_file(project: PhxProject) -> PppFile:
    """Build a complete PppFile from a PhxProject.

    Raises PppSeveralVariantsError if the project has more than one Variant, and PppCapacityError if the
    model has more items than a PPP table can hold.
    """
    if len(project.variants) > 1:
        raise PppSeveralVariantsError([variant.name for variant in project.variants])
    variant = project.variants[0]
    variant.assert_ventilation_assignments_ready()

    # Build cross-reference maps
    assembly_map = _build_assembly_map(project)
    glazing_map = _build_glazing_map(project)
    frame_map = _build_frame_map(project)
    surface_index_map = _build_surface_index_map(variant)
    _check_capacity(variant, assembly_map, glazing_map, frame_map)
    _warn_window_shades(project, variant)

    sections = []
    sections += meta_sections(project, variant)
    sections += ebf_sections(variant)
    sections += surface_sections(variant, assembly_map)
    sections += thermal_bridge_sections(variant)
    sections += window_sections(variant, surface_index_map, glazing_map, frame_map)
    sections += shading_sections(variant)
    sections += ventilation_sections(variant)
    sections += u_value_sections(project, assembly_map)
    sections += user_component_sections(project, glazing_map, frame_map, assembly_map)
    sections += overbuilt_sections()

    return PppFile(sections=sections)
