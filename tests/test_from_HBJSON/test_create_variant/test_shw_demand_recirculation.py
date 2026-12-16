# -*- Python Version: 3.10 -*-

"""Tests that the distribution's demand recirculation follows the trunks from HBJSON (PHX#225)."""

import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_phhvac.hot_water_piping import PhHvacPipeSegment, PhHvacPipeTrunk
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from ladybug_geometry.geometry3d import LineSegment3D, Point3D, Vector3D

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _system(_trunk_flags: list[bool]) -> PhHotWaterSystem:
    """A Hot Water System with one 5 m trunk for each demand recirculation flag."""
    system = PhHotWaterSystem()
    for flag in _trunk_flags:
        trunk = PhHvacPipeTrunk()
        trunk.pipe_element.add_segment(PhHvacPipeSegment(LineSegment3D(Point3D(0, 0, 0), Vector3D(5, 0, 0))))
        trunk.demand_recirculation = flag
        system.add_distribution_piping(trunk)
    return system


def _convert(*_systems: PhHotWaterSystem) -> PhxProject:
    """Convert one Room per system, all in one Building Segment, through a serialized HBJSON round trip."""
    segment = BldgSegment()
    rooms = []
    for i, system in enumerate(_systems):
        room = Room.from_box(f"Room_{i}", 4, 4, 3, origin=Point3D(i * 10, 0, 0))
        room.properties.ph.ph_bldg_segment = segment
        room.properties.ph_hvac.set_hot_water_system(system)
        rooms.append(room)
    return convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(Model("house", rooms=rooms).to_dict()))


@pytest.mark.parametrize(
    "systems_trunk_flags, expected",
    [
        ([[]], False),
        ([[False]], False),
        ([[False, True]], True),
        ([[True], [False]], True),
    ],
    ids=["no trunk", "trunk off", "one of two trunks on", "one of two systems on"],
)
def test_distribution_demand_recirculation_follows_the_trunks(systems_trunk_flags, expected):
    project = _convert(*(_system(flags) for flags in systems_trunk_flags))

    # -- The distribution's own value, not the one each trunk writes under the same name
    metr_distribution = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"][0]["distrib"]
    wufi_distribution = ET.fromstring(generate_WUFI_XML_from_object(project)).find(".//{*}DistributionDHW")
    assert wufi_distribution is not None

    assert metr_distribution["drecW"] is expected
    assert wufi_distribution.findtext("{*}DemandRecirculation") == str(expected).lower()

    all_flags = sorted(flag for flags in systems_trunk_flags for flag in flags)
    assert sorted(t["drecW"] for t in metr_distribution["lTruncW"]) == all_flags
