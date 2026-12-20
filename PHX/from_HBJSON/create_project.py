# -*- Python Version: 3.10 -*-

"""Functions used to convert a standard HBJSON Model over to WUFI Objects"""

import logging
from collections import defaultdict

from honeybee import model
from honeybee.aperture import Aperture
from honeybee.room import Room
from honeybee_ph.properties.room import RoomPhProperties
from honeybee_ph.team import ProjectTeamMember

from PHX.from_HBJSON import cleanup, create_assemblies, create_schedules, create_shades, create_variant
from PHX.from_HBJSON._dwelling_occupancy import DwellingOccupancyIndex
from PHX.model.identity import build_project_with_identities, identity_owner_scope
from PHX.model.project import PhxProject, PhxProjectData, ProjectData_Agent

logger = logging.getLogger()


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


def _segment_is_certified(_hb_room: Room) -> bool:
    """Return the Building Segment's certification scope flag, defaulting missing/None to True."""
    room_ph = getattr(_hb_room.properties, "ph", None)
    if room_ph is None:
        return True
    bldg_seg = getattr(room_ph, "ph_bldg_segment", None)
    if bldg_seg is None:
        return True
    val = getattr(bldg_seg, "is_certified", True)
    return True if val is None else bool(val)


def _resolve_room_certification_map(_hb_rooms: tuple[Room, ...]) -> dict[str, bool]:
    """Resolve Building Segment certification scope once per Segment identifier.

    Missing or ``None`` flags normalize to ``True`` (certified). Raises ValueError if
    Rooms sharing the same Building Segment identifier disagree after normalization.
    """
    flags_by_segment: dict[str, set[bool]] = defaultdict(set)
    segment_by_room: dict[str, str | None] = {}
    for rm in _hb_rooms:
        room_ph = getattr(rm.properties, "ph", None)
        bldg_seg = getattr(room_ph, "ph_bldg_segment", None) if room_ph is not None else None
        seg_id = getattr(bldg_seg, "identifier", None) if bldg_seg is not None else None
        segment_by_room[rm.identifier] = seg_id
        if seg_id is not None:
            flags_by_segment[seg_id].add(_segment_is_certified(rm))
    resolved: dict[str, bool] = {}
    for seg_id, flags in flags_by_segment.items():
        if len(flags) > 1:
            raise ValueError(f"Conflicting is_certified flags {sorted(flags, key=str)} on Building Segment '{seg_id}'")
        resolved[seg_id] = next(iter(flags))
    return {
        rm.identifier: (
            resolved[seg_id] if (seg_id := segment_by_room[rm.identifier]) is not None else _segment_is_certified(rm)
        )
        for rm in _hb_rooms
    }


def sort_hb_rooms_by_bldg_segment(_hb_rooms: tuple[Room]) -> list[list[Room]]:
    """Returns Groups of Honeybee-Rooms broken up by properties.ph.ph_bldg_segment.identifier.

    Arguments:
    ----------
        * _hb_rooms (List[room.Room]): The list of Honeybee Rooms to sort into bins.

    Returns:
    --------
        * (List[List[room.Room]]): A list of the groups of Honeybee Rooms.
    """

    rooms_by_segment = defaultdict(list)
    for room in _hb_rooms:
        hb_room_prop_ph: RoomPhProperties = room.properties.ph
        rooms_by_segment[hb_room_prop_ph.ph_bldg_segment.identifier].append(room)
    return list(rooms_by_segment.values())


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


def get_hb_apertures(_hb_model: model.Model) -> list[Aperture]:
    """Return a flat list of all HB Apertures from every room/face in the Model.

    Arguments:
    ----------
        * _hb_model (model.Model): The Honeybee Model to extract apertures from.

    Returns:
    --------
        * (list[Aperture]): All apertures found across all rooms and faces.
    """
    return [aperture for room in _hb_model.rooms for face in room.faces for aperture in face.apertures]


def convert_hb_model_to_PhxProject(
    _hb_model: model.Model,
    _group_components: bool = True,
    _merge_faces: bool | float = False,
    _merge_spaces_by_erv: bool = False,
    _merge_exhaust_vent_devices: bool = False,
) -> PhxProject:
    """Build one PHX project in an isolated identity-allocation scope."""
    return build_project_with_identities(
        lambda: _convert_hb_model_to_PhxProject(
            _hb_model=_hb_model,
            _group_components=_group_components,
            _merge_faces=_merge_faces,
            _merge_spaces_by_erv=_merge_spaces_by_erv,
            _merge_exhaust_vent_devices=_merge_exhaust_vent_devices,
        )
    )


def _convert_hb_model_to_PhxProject(
    _hb_model: model.Model,
    _group_components: bool,
    _merge_faces: bool | float,
    _merge_spaces_by_erv: bool,
    _merge_exhaust_vent_devices: bool,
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
            merge all the exhaust ventilation devices in the room into a single device in the output zone.

    Returns:
    --------
        * (PhxProject): The new WUFI Project object.
    """

    phx_project = PhxProject()
    phx_project.project_data = get_project_data_from_hb_model(_hb_model)
    create_assemblies.build_opaque_assemblies_from_HB_model(phx_project, _hb_model)
    create_assemblies.build_transparent_assembly_types_from_HB_Model(phx_project, get_hb_apertures(_hb_model))
    create_schedules.add_all_HB_schedules_to_PHX_Project(phx_project, _hb_model)
    hb_rooms = _hb_model.rooms
    dwelling_occupancy = DwellingOccupancyIndex.from_hb_rooms(hb_rooms)
    room_certification_map = _resolve_room_certification_map(hb_rooms)

    # -- TODO: Make all these operations if..else... with flags in the func arguments.

    # -- Merge the rooms together by their Building Segment, Add to the Project
    # -- then create a new variant from the merged room.
    # -- try and weld the vertices too in order to reduce load-time.
    room_groups = sort_hb_rooms_by_bldg_segment(hb_rooms)
    certified_room_groups = [
        (group_idx, room_group)
        for group_idx, room_group in enumerate(room_groups)
        if room_certification_map[room_group[0].identifier]
    ]
    if hb_rooms and not certified_room_groups:
        raise ValueError(
            "HBJSON model has no certified Building Segments; at least one Segment with "
            "is_certified=True is required to create a Variant."
        )

    for variant_index, (group_idx, room_group) in enumerate(certified_room_groups, start=1):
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
            _room_certification_map=room_certification_map,
        )

        with identity_owner_scope(variant_index):
            new_variant = create_variant.from_hb_room(
                _hb_room=merged_hb_room,
                _assembly_dict=phx_project.assembly_types,
                _window_type_dict=phx_project.window_types,
                _vent_sched_collection=phx_project.utilization_patterns_ventilation,
                _occ_sched_collection=phx_project.utilization_patterns_occupancy,
                _lighting_sched_collection=phx_project.utilization_patterns_lighting,
                _dwelling_occupancy=dwelling_occupancy,
                _group_components=_group_components,
                _merge_spaces_by_erv=_merge_spaces_by_erv,
                _merge_exhaust_vent_devices=_merge_exhaust_vent_devices,
                _tolerance=_hb_model.tolerance,
                _source_hb_rooms=room_group,
                _room_certification_map=room_certification_map,
            )

            if len(room_groups) > 1:
                other_room_groups = [
                    other_group for other_idx, other_group in enumerate(room_groups) if other_idx != group_idx
                ]
                create_shades.add_other_segment_shades_to_variant(
                    new_variant,
                    other_room_groups,
                    _merge_faces=merge_faces,
                    _tolerance=merge_face_tolerance,
                    _angle_tolerance_degrees=_hb_model.angle_tolerance,
                )

            new_variant = cleanup.weld_vertices(new_variant)

            create_shades.add_hb_model_shades_to_variant(
                new_variant,
                _hb_model,
                _merge_faces=merge_faces,
                _tolerance=_hb_model.tolerance,
                _angle_tolerance_degrees=_hb_model.angle_tolerance,
            )

        phx_project.add_new_variant(new_variant)

    return phx_project
