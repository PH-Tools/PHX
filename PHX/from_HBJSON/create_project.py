# -*- Python Version: 3.10 -*-

"""Functions used to convert a standard HBJSON Model over to WUFI Objects"""

import logging
from collections.abc import Iterable

from honeybee import model
from honeybee.aperture import Aperture
from honeybee.room import Room
from honeybee_ph.team import ProjectTeamMember

from PHX.from_HBJSON import (
    cleanup,
    create_assemblies,
    create_building,
    create_hvac,
    create_schedules,
    create_shades,
    create_shw_devices,
    create_variant,
)
from PHX.from_HBJSON._certification_scope import (
    CertificationScope,
    resolve_room_certification_map,
    room_segment_is_certified,
    sort_hb_rooms_by_bldg_segment,
)
from PHX.from_HBJSON._dwelling_occupancy import DwellingOccupancyIndex
from PHX.from_HBJSON._honeybee_ph_refusals import honeybee_ph_refusals
from PHX.from_HBJSON._items_in_several_variants import warn_of_items_in_several_variants, warn_of_repeated_spaces
from PHX.model.identity import build_project_with_identities, identity_owner_scope
from PHX.model.project import PhxProject, PhxProjectData, ProjectData_Agent

logger = logging.getLogger()

_segment_is_certified = room_segment_is_certified
_resolve_room_certification_map = resolve_room_certification_map


class MissingPropertiesError(Exception):
    """Raised when a Ladybug Tools object is missing its .properties attribute.

    Attributes:
        message (str): Description of the error including the object reference.
    """

    def __init__(self, _lbt_obj):
        self.message = (
            f'Error: LBT Object "{_lbt_obj}" does not have a .properties attribute?\n'
            "Can not add the .ph to missing .properties attribute."
        )
        super().__init__(self.message)


def hb_team_member_to_phx_agent(
    _hb_team_member: ProjectTeamMember,
) -> ProjectData_Agent:
    """Return a new PHX ProjectData_Agent with data based on a HB ProjectTeamMember.

    Arguments:
    ----------
        * _hb_team_member (ProjectTeamMember): The Honeybee-PH team member to convert.

    Returns:
    --------
        * (ProjectData_Agent): A new PHX agent with contact info from the HB team member.
    """
    return ProjectData_Agent(
        _hb_team_member.name,
        _hb_team_member.street,
        _hb_team_member.city,
        _hb_team_member.post_code,
        _hb_team_member.telephone,
        _hb_team_member.email,
        _hb_team_member.license_number,
    )


def get_project_data_from_hb_model(_hb_model: model.Model) -> PhxProjectData:
    """Return a new PhxProjectData with the project name, year, owner-is-client and team members of an HB Model."""
    hb_proj_team = _hb_model.properties.ph.team  # type: ProjectTeam # type: ignore
    new_project_data = PhxProjectData()
    new_project_data.project_name = hb_proj_team.project_name
    new_project_data.year_constructed = hb_proj_team.year_constructed
    new_project_data.owner_is_client = hb_proj_team.owner_is_client
    new_project_data.customer = hb_team_member_to_phx_agent(hb_proj_team.customer)
    new_project_data.owner = hb_team_member_to_phx_agent(hb_proj_team.owner)
    new_project_data.building = hb_team_member_to_phx_agent(hb_proj_team.building)
    new_project_data.designer = hb_team_member_to_phx_agent(hb_proj_team.designer)
    return new_project_data


def get_hb_apertures_from_rooms(_hb_rooms: Iterable[Room]) -> list[Aperture]:
    """Return a flat list of all HB Apertures from every room/face in the given Rooms."""
    return [aperture for room in _hb_rooms for face in room.faces for aperture in face.apertures]


def get_hb_apertures(_hb_model: model.Model) -> list[Aperture]:
    """Return a flat list of all HB Apertures from every room/face in the Model.

    Arguments:
    ----------
        * _hb_model (model.Model): The Honeybee Model to extract apertures from.

    Returns:
    --------
        * (list[Aperture]): All apertures found across all rooms and faces.
    """
    return get_hb_apertures_from_rooms(_hb_model.rooms)


def convert_hb_model_to_PhxProject(
    _hb_model: model.Model,
    _group_components: bool = True,
    _merge_faces: bool | float = False,
    _merge_spaces_by_erv: bool = False,
    _merge_exhaust_vent_devices: bool = False,
    _shade_between_segments: bool = False,
) -> PhxProject:
    """Build one PHX project in an isolated identity-allocation scope."""
    return build_project_with_identities(
        lambda: _convert_hb_model_to_PhxProject(
            _hb_model=_hb_model,
            _group_components=_group_components,
            _merge_faces=_merge_faces,
            _merge_spaces_by_erv=_merge_spaces_by_erv,
            _merge_exhaust_vent_devices=_merge_exhaust_vent_devices,
            _shade_between_segments=_shade_between_segments,
        )
    )


def _convert_hb_model_to_PhxProject(
    _hb_model: model.Model,
    _group_components: bool,
    _merge_faces: bool | float,
    _merge_spaces_by_erv: bool,
    _merge_exhaust_vent_devices: bool,
    _shade_between_segments: bool,
) -> PhxProject:
    """Return a complete WUFI Project object with values based on the HB Model

    Arguments:
    ----------
        * _hb_model (model.Model): The Honeybee Model to base the WUFI Project on

        * _group_components (bool): default=True. Set to true to have the converter
            group the components by assembly-type.

        * _merge_faces (bool | float): default=False. Set to true to have the converter try and
            group together co-planar faces in the output room using the HB model tolerance.
            If a number is given, it will be used as the tolerance for merging faces.

        * _merge_spaces_by_erv (bool): default=False. Set to true to have the converter
            merge all the spaces by ERV zones. This is sometimes required by Phius for
            large buildings with multiple ERV zones.

        * _merge_exhaust_vent_devices (bool): default=False. Set to true to have the converter
            merge the user-defined exhaust devices into a single device in the output zone, too. The
            WUFI and METr writers always write range hoods and dryers as one line per type.

        * _shade_between_segments (bool): default=False. Set to true to add the exterior faces of every
            other Building Segment, certified or not, to each Variant as shading. Only right when the
            segments are parts of one site, and not alternative versions of one building.

    Returns:
    --------
        * (PhxProject): The new WUFI Project object.
    """

    scope = CertificationScope.from_hb_rooms(_hb_model.rooms)
    certified_groups = [group for _, group in scope.certified_room_groups]

    # -- Before anything is built: every run, Foundation, Ventilation, Hot Water, Heating and Heat
    # -- Pump System, PV array, Supportive Device, Exhaust Ventilator and attached Zone on every HB Room,
    # -- certified or not, must be one consistent definition, as in HBJSON. Each certified Variant
    # -- counts each of them once.
    with honeybee_ph_refusals():
        _hb_model.properties.ph.thermal_bridges
        _hb_model.properties.ph.foundations
        _hb_model.properties.ph_hvac.ventilation_systems
        _hb_model.properties.ph_hvac.hot_water_systems
        _hb_model.properties.ph_hvac.renewable_devices
        _hb_model.properties.ph_hvac.supportive_devices
        _hb_model.properties.ph_hvac.exhaust_vent_devices
        _hb_model.properties.ph_hvac.heating_systems
        _hb_model.properties.ph_hvac.heat_pump_systems
    create_building.check_attached_zone_identifiers(_hb_model.rooms)
    create_schedules.check_ph_style_ventilation_hours(scope.certified_rooms)
    for room_group in certified_groups:
        create_hvac.check_mechanical_device_keys(room_group)
        create_hvac.check_conditioning_coverage(room_group)
        create_shw_devices.check_hot_water_children(room_group)
    warn_of_items_in_several_variants(certified_groups, _hb_model.rooms)
    warn_of_repeated_spaces(certified_groups)

    phx_project = PhxProject()
    phx_project.project_data = get_project_data_from_hb_model(_hb_model)
    create_assemblies.build_opaque_assemblies_from_HB_rooms(phx_project, scope.certified_rooms)
    create_assemblies.build_transparent_assembly_types_from_HB_Model(
        phx_project, get_hb_apertures_from_rooms(scope.certified_rooms)
    )
    vent_pattern_ids = create_schedules.add_all_HB_schedules_to_PHX_Project(
        phx_project, _hb_model, _hb_rooms=scope.certified_rooms
    )

    # -- TODO: Make all these operations if..else... with flags in the func arguments.

    # -- Merge the rooms together by their Building Segment, Add to the Project
    # -- then create a new variant from the merged room.
    # -- try and weld the vertices too in order to reduce load-time.
    for variant_index, (group_idx, room_group) in enumerate(scope.certified_room_groups, start=1):
        # -- Configure the merge_faces and merge_face_tolerance
        if isinstance(_merge_faces, bool):
            merge_faces: bool = _merge_faces
            merge_face_tolerance: float = _hb_model.tolerance
        else:
            merge_faces: bool = True
            merge_face_tolerance: float = _merge_faces

        merged_hb_room = cleanup.merge_rooms(
            room_group,
            merge_face_tolerance,
            _hb_model.angle_tolerance,
            merge_faces,
            _room_certification_map=scope.room_certification_map,
        )

        with identity_owner_scope(variant_index):
            new_variant = create_variant.from_hb_room(
                _hb_room=merged_hb_room,
                _assembly_dict=phx_project.assembly_types,
                _window_type_dict=phx_project.window_types,
                _vent_sched_collection=phx_project.utilization_patterns_ventilation,
                _occ_sched_collection=phx_project.utilization_patterns_occupancy,
                _lighting_sched_collection=phx_project.utilization_patterns_lighting,
                _dwelling_occupancy=DwellingOccupancyIndex.from_hb_rooms(room_group),
                _group_components=_group_components,
                _merge_spaces_by_erv=_merge_spaces_by_erv,
                _merge_exhaust_vent_devices=_merge_exhaust_vent_devices,
                _tolerance=_hb_model.tolerance,
                _source_hb_rooms=room_group,
                _room_certification_map=scope.room_certification_map,
                _shade_type_dict=phx_project.shade_types,
                _vent_pattern_ids=vent_pattern_ids,
            )

            if _shade_between_segments:
                other_room_groups = [
                    other_group for other_idx, other_group in enumerate(scope.all_room_groups) if other_idx != group_idx
                ]
                create_shades.add_other_segment_shades_to_variant(
                    new_variant,
                    other_room_groups,
                    _merge_faces=merge_faces,
                    _tolerance=merge_face_tolerance,
                    _angle_tolerance_degrees=_hb_model.angle_tolerance,
                )

            create_schedules.add_merged_ventilation_patterns(phx_project, new_variant)
            new_variant = cleanup.weld_vertices(new_variant)

            create_shades.add_hb_model_shades_to_variant(
                new_variant,
                _hb_model,
                _merge_faces=merge_faces,
                _tolerance=merge_face_tolerance,
                _angle_tolerance_degrees=_hb_model.angle_tolerance,
            )

        phx_project.add_new_variant(new_variant)

    return phx_project
