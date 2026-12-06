# -*- Python Version: 3.10 -*-

"""Tests that the Hot Water System of a Honeybee Room with no PH-Spaces reaches the PHX model (PHX#203, #141)."""

import json
import logging

from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from honeybee_phhvac import hot_water_piping_method as hwpm
from honeybee_phhvac.hot_water_devices import PhHvacHotWaterHeaterElectric, PhHvacHotWaterTank
from honeybee_phhvac.hot_water_piping import PhHvacPipeElement, PhHvacPipeSegment, PhHvacPipeTrunk
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from ladybug_geometry.geometry3d import Face3D, LineSegment3D, Point3D, Vector3D

from PHX.from_HBJSON import create_variant
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.enums.hvac import PhxHotWaterPipingCalcMethod
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.heating import PhxHeaterElectric
from PHX.model.hvac.water import PhxHotWaterTank
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _tank_and_heater_system(_name: str = "Tank only", _tank_liters: float = 200.0) -> PhHotWaterSystem:
    system = PhHotWaterSystem()
    system.display_name = _name
    system.tank_1 = PhHvacHotWaterTank()
    system.tank_1.storage_capacity = _tank_liters
    system.add_heater(PhHvacHotWaterHeaterElectric())
    return system


def _pipe(_length: float, _temp_c: float = 60.0, _hours: float = 24) -> PhHvacPipeElement:
    pipe = PhHvacPipeElement()
    line = LineSegment3D(Point3D(0, 0, 0), Vector3D(_length, 0, 0))
    pipe.add_segment(PhHvacPipeSegment(line, _daily_period=_hours, _water_temp_c=_temp_c))
    return pipe


def _piping_system(_tap_points: int = 7) -> PhHotWaterSystem:
    """Distribution piping with 7 tap points, and a recirculation loop at 48 C for 8 h/day."""
    system = PhHotWaterSystem()
    system.display_name = "Piping"
    system.add_distribution_piping(_pipe(5.0))
    system.number_tap_points = _tap_points
    system.add_recirc_piping(_pipe(10.0, _temp_c=48.0, _hours=8))
    return system


def _room(_name: str, _x: float, _segment: BldgSegment, _system: PhHotWaterSystem, _with_space: bool) -> Room:
    room = Room.from_box(_name, 4, 4, 3, origin=Point3D(_x, 0, 0))
    room.display_name = _name
    room.properties.ph.ph_bldg_segment = _segment
    room.properties.ph_hvac.set_hot_water_system(_system)
    if _with_space:
        floor_segment = SpaceFloorSegment()
        floor_segment.geometry = Face3D(
            [Point3D(_x, 0, 0), Point3D(_x + 4, 0, 0), Point3D(_x + 4, 4, 0), Point3D(_x, 4, 0)]
        )
        volume = SpaceVolume()
        volume.floor = SpaceFloor()
        volume.floor.add_floor_segment(floor_segment)
        volume.avg_ceiling_height = 3.0
        space = Space(room)
        space.add_new_volumes(volume)
        room.properties.ph.add_new_space(space)
    return room


def _convert(*_rooms: Room) -> PhxProject:
    """Convert through a serialized HBJSON round trip, as the CLI and Grasshopper do."""
    hb_model = convert_hbjson_dict_to_hb_model(Model("house", rooms=list(_rooms)).to_dict())
    return convert_hb_model_to_PhxProject(hb_model)


def _collection(_project: PhxProject) -> PhxMechanicalSystemCollection:
    assert len(_project.variants) == 1  # -- every Room is in the one Building Segment
    return _project.variants[0].default_mech_collection


def _count(_project: PhxProject, _type: type) -> int:
    return sum(isinstance(d, _type) for d in _collection(_project).devices)


def test_spaceless_room_tank_and_heater_reach_the_phx_model():
    segment = BldgSegment()
    project = _convert(_room("House", 0, segment, _tank_and_heater_system(), _with_space=False))

    assert _count(project, PhxHotWaterTank) == 1
    assert _count(project, PhxHeaterElectric) == 1


def test_system_shared_by_two_spaceless_rooms_is_added_once():
    segment, system = BldgSegment(), _tank_and_heater_system()
    project = _convert(
        _room("House_A", 0, segment, system, _with_space=False),
        _room("House_B", 10, segment, system, _with_space=False),
    )

    assert _count(project, PhxHotWaterTank) == 1
    assert _count(project, PhxHeaterElectric) == 1


def test_spaceless_room_piping_reaches_the_phx_model():
    segment = BldgSegment()
    project = _convert(_room("House", 0, segment, _piping_system(), _with_space=False))
    collection = _collection(project)

    assert len(collection._distribution_piping_trunks) == 1
    assert len(collection._distribution_piping_recirc) == 1
    assert collection._distribution_num_hw_tap_points == 7


def test_tank_only_system_keeps_the_piping_systems_settings():
    segment = BldgSegment()
    project = _convert(
        _room("Apartment", 0, segment, _piping_system(), _with_space=True),
        _room("Mechanical", 10, segment, _tank_and_heater_system(), _with_space=False),
    )
    collection = _collection(project)
    params = collection._distribution_hw_recirculation_params

    assert _count(project, PhxHotWaterTank) == 1
    assert collection._distribution_num_hw_tap_points == 7
    assert params.water_temp == 48.0
    assert params.daily_recirc_hours == 8


def test_spaceless_room_piping_method_applies():
    system = _tank_and_heater_system()
    system.piping_method = hwpm.PhHwPipingMethodIndividualPipes(12.5)
    project = _convert(_room("House", 0, BldgSegment(), system, _with_space=False))
    params = _collection(project)._distribution_hw_recirculation_params

    assert params.calc_method == PhxHotWaterPipingCalcMethod.SIMPLIFIED_INDIVIDUAL_PIPES
    assert params.individual_pipes_length_m == 12.5


def test_spaceless_room_piping_method_disagreeing_with_a_space_room_warns(caplog):
    segment = BldgSegment()
    space_system = _piping_system()
    space_system.piping_method = hwpm.PhHwPipingMethodCalculator("unit")
    spaceless_system = _tank_and_heater_system()
    spaceless_system.piping_method = hwpm.PhHwPipingMethodIndividualPipes(12.5)

    with caplog.at_level(logging.WARNING):
        project = _convert(
            _room("Apartment", 0, segment, space_system, _with_space=True),
            _room("Mechanical", 10, segment, spaceless_system, _with_space=False),
        )
    params = _collection(project)._distribution_hw_recirculation_params

    assert params.calc_method == PhxHotWaterPipingCalcMethod.HOT_WATER_PIPING_FLOOR_METHOD
    assert "'Piping'" in caplog.text and "'Tank only'" in caplog.text


def test_tank_order_follows_the_first_occurrence_of_each_system():
    segment = BldgSegment()
    system_a = _tank_and_heater_system("A", _tank_liters=200.0)
    system_b = _tank_and_heater_system("B", _tank_liters=500.0)
    project = _convert(
        _room("Room_1", 0, segment, system_a, _with_space=True),
        _room("Room_2", 10, segment, system_b, _with_space=True),
        _room("Room_3", 20, segment, system_a, _with_space=True),
    )
    tanks = [d for d in _collection(project).devices if isinstance(d, PhxHotWaterTank)]

    assert [t.params.storage_capacity for t in tanks] == [200.0, 500.0]


def test_spaceless_room_sharing_a_system_does_not_change_tap_point_precedence():
    segment, system_a = BldgSegment(), _piping_system(_tap_points=7)
    project = _convert(
        _room("Room_A", 0, segment, system_a, _with_space=True),
        _room("Room_B", 10, segment, _piping_system(_tap_points=4), _with_space=True),
        _room("Mechanical", 20, segment, system_a, _with_space=False),
    )

    assert _collection(project)._distribution_num_hw_tap_points == 4


def test_system_with_distribution_piping_and_no_tap_points_keeps_its_zero():
    segment = BldgSegment()
    trunk_only = PhHotWaterSystem()
    trunk_only.add_distribution_piping(PhHvacPipeTrunk())
    project = _convert(
        _room("Room_A", 0, segment, _piping_system(_tap_points=7), _with_space=True),
        _room("Room_B", 10, segment, trunk_only, _with_space=True),
    )

    assert _collection(project)._distribution_num_hw_tap_points == 0


def test_empty_recirculation_element_does_not_override_the_modeled_loop():
    segment = BldgSegment()
    empty_recirc = _tank_and_heater_system()
    empty_recirc.add_recirc_piping(PhHvacPipeElement())
    project = _convert(
        _room("Apartment", 0, segment, _piping_system(), _with_space=True),
        _room("Mechanical", 10, segment, empty_recirc, _with_space=False),
    )
    params = _collection(project)._distribution_hw_recirculation_params

    assert params.water_temp == 48.0
    assert params.daily_recirc_hours == 8


def test_spaceless_room_hot_water_reaches_wufi_and_metr():
    system = _piping_system()
    system.tank_1 = PhHvacHotWaterTank()
    system.tank_1.storage_capacity = 300.0
    system.add_heater(PhHvacHotWaterHeaterElectric())
    system.piping_method = hwpm.PhHwPipingMethodIndividualPipes(12.5)
    project = _convert(_room("House", 0, BldgSegment(), system, _with_space=False))
    wufi_xml = generate_WUFI_XML_from_object(project)
    metr_json = json.dumps(generate_metr_json_dict(project))

    assert "<SolarThermalStorageCapacity>300.0</SolarThermalStorageCapacity>" in wufi_xml
    assert "<SystemType>2</SystemType>" in wufi_xml  # -- the electric heater
    assert "<CalculationMethodIndividualPipes>1</CalculationMethodIndividualPipes>" in wufi_xml
    assert "<LengthIndividualPipes_WR>12.5</LengthIndividualPipes_WR>" in wufi_xml
    assert "<LengthCirculationPipes_WR>10.0</LengthCirculationPipes_WR>" in wufi_xml
    assert "<DesignFlowTemperature_WR>48.0</DesignFlowTemperature_WR>" in wufi_xml
    assert "<DailyRunningHoursCirculation_WR>8</DailyRunningHoursCirculation_WR>" in wufi_xml
    assert '"volWS": 300.0' in metr_json
    assert '"info": "Electric"' in metr_json
    assert '"cmpW": 1' in metr_json
    assert '"lpW": [12.5' in metr_json
    assert '"lcpW": [10.0' in metr_json
    assert '"lTruncW": [{' in metr_json
    assert '"dftW": [48.0' in metr_json
    assert '"dhcW": [8' in metr_json


def test_repeated_reference_on_spaceless_rooms_does_not_change_tap_point_precedence():
    segment, system_a = BldgSegment(), _piping_system(_tap_points=7)
    project = _convert(
        _room("Room_1", 0, segment, system_a, _with_space=False),
        _room("Room_2", 10, segment, _piping_system(_tap_points=4), _with_space=False),
        _room("Room_3", 20, segment, system_a, _with_space=False),
    )

    assert _collection(project)._distribution_num_hw_tap_points == 4


def test_shared_system_piping_is_built_once(monkeypatch):
    calls: list[str] = []
    for name in ("build_phx_trunk_pipe", "build_phx_pipe_element"):
        original = getattr(create_variant, name)
        monkeypatch.setattr(create_variant, name, lambda _p, _f=original, _n=name: calls.append(_n) or _f(_p))
    segment, system = BldgSegment(), _piping_system()
    _convert(
        _room("Room_A", 0, segment, system, _with_space=True),
        _room("Room_B", 10, segment, system, _with_space=True),
        _room("Mechanical", 20, segment, system, _with_space=False),
    )

    assert sorted(calls) == ["build_phx_pipe_element", "build_phx_trunk_pipe"]
