# -*- Python Version: 3.10 -*-

"""Shared collections v2 phase 05: a shared Hot Water System in PHX.

Each distinct system is counted once per Variant, conflicting systems, tanks, heaters and
pipes are refused before anything is built, and PHX never writes to the source.
https://github.com/PH-Tools/honeybee_ph/issues/213
"""

import json
import logging

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from honeybee_phhvac.hot_water_devices import PhHvacHotWaterHeaterElectric, PhHvacHotWaterTank
from honeybee_phhvac.hot_water_piping import PhHvacPipeBranch, PhHvacPipeElement, PhHvacPipeSegment, PhHvacPipeTrunk
from honeybee_phhvac.hot_water_piping_method import PhHwPipingMethodCalculator, PhHwPipingMethodSimplifiedCalculator
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice
from ladybug_geometry.geometry3d import Face3D, LineSegment3D, Point3D, Vector3D

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.project import PhxProject
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _segment(name: str, is_certified: bool | None = True) -> BldgSegment:
    segment = BldgSegment()
    segment.display_name = name
    segment.identifier = name
    segment.is_certified = is_certified
    return segment


def _room(name: str, x: float, segment: BldgSegment, with_space: bool = True) -> Room:
    room = Room.from_box(name, 4, 4, 3, origin=Point3D(x, 0, 0))
    room.display_name = name
    room.properties.ph.ph_bldg_segment = segment
    if with_space:
        floor_segment = SpaceFloorSegment()
        floor_segment.geometry = Face3D(
            [Point3D(x, 0, 0), Point3D(x + 4, 0, 0), Point3D(x + 4, 4, 0), Point3D(x, 4, 0)]
        )
        volume = SpaceVolume()
        volume.floor = SpaceFloor()
        volume.floor.add_floor_segment(floor_segment)
        volume.avg_ceiling_height = 3.0
        space = Space(room)
        space.name = name
        space.add_new_volumes(volume)
        room.properties.ph.add_new_space(space)
    return room


def _pipe(length: float = 3.0) -> PhHvacPipeElement:
    element = PhHvacPipeElement()
    element.add_segment(PhHvacPipeSegment(LineSegment3D(Point3D(0, 0, 0), Vector3D(length, 0, 0))))
    return element


def _system(name: str = "DHW", n_taps: int = 4, recirc_length: float = 0.0) -> PhHotWaterSystem:
    """A system with one Trunk, one Branch, n_taps fixture pipes, a tank and a heater."""
    branch = PhHvacPipeBranch()
    branch.pipe_element = _pipe()
    for _ in range(n_taps):
        branch.add_fixture(_pipe(1.0))
    trunk = PhHvacPipeTrunk()
    trunk.pipe_element = _pipe()
    trunk.add_branch(branch)
    system = PhHotWaterSystem()
    system.display_name = name
    system.tank_1 = PhHvacHotWaterTank()
    system.tank_1.display_name = name + " tank"
    system.add_heater(PhHvacHotWaterHeaterElectric())
    system.add_distribution_piping(trunk)
    if recirc_length:
        system.add_recirc_piping(_pipe(recirc_length))
    return system


def _rooms(system: PhHotWaterSystem | None, names: str = "ABC", with_space: str = "ABC") -> list[Room]:
    segment = _segment("Building")
    rooms = [_room(n, 6 * i, segment, with_space=n in with_space) for i, n in enumerate(names)]
    if system is not None:
        shared = system.as_read_only()
        for room in rooms:
            room.properties.ph_hvac.set_hot_water_system(shared)
    return rooms


def _from_file(model: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))


def _collection(project: PhxProject) -> PhxMechanicalSystemCollection:
    return project.variants[0].default_mech_collection


def _taps(model: Model) -> int:
    return _collection(convert_hb_model_to_PhxProject(model))._distribution_num_hw_tap_points


# -----------------------------------------------------------------------------
# -- One system, every copy path


@pytest.mark.parametrize("names", ["A", "AB", "ABC"])
def test_one_four_tap_system_is_four_taps_through_every_copy_path(names):
    model = Model("m", _rooms(_system(), names))
    pv = PhPhotovoltaicDevice()

    def with_pv(m: Model) -> Model:  # -- The Add Renewable path: copies each HB Room
        rooms = [r.duplicate() for r in m.rooms]
        rooms[0].properties.ph_hvac.add_renewable_device(pv)
        return Model("pv", rooms)

    paths = [
        model,
        model.duplicate(),
        Model("copies", [r.duplicate() for r in model.rooms]),
        with_pv(model),
        _from_file(model),
        _from_file(model.duplicate()),
    ]
    moved = model.duplicate()
    moved.move(Vector3D(5, 0, 0))
    paths.append(_from_file(moved))
    assert [_taps(m) for m in paths] == [4] * len(paths)

    collection = _collection(convert_hb_model_to_PhxProject(model))
    assert len(collection.dhw_tank_devices) == 1 and len(collection.dhw_heating_devices) == 1
    assert len(collection.dhw_distribution_trunks) == 1


def test_a_distinct_installation_with_equal_settings_adds_its_own_four_taps():
    rooms = _rooms(_system(), "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(_system())

    assert _taps(Model("m", rooms)) == 8
    assert _taps(_from_file(Model("m", rooms))) == 8


def test_removing_one_link_keeps_service_on_the_other_hb_room():
    rooms = _rooms(_system(), "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(None)

    collection = _collection(convert_hb_model_to_PhxProject(Model("m", rooms)))

    assert collection._distribution_num_hw_tap_points == 4
    assert len(collection.dhw_tank_devices) == 1


def test_a_tank_on_an_hb_room_without_ph_spaces_reaches_the_variant():
    rooms = _rooms(None, "AB")
    tank_only = _rooms(_system("Tank room"), "C", with_space="")[0]
    tank_only.properties.ph.ph_bldg_segment = rooms[0].properties.ph.ph_bldg_segment

    collection = _collection(convert_hb_model_to_PhxProject(Model("m", rooms + [tank_only])))

    assert [t.display_name for t in collection.dhw_tank_devices] == ["Tank room tank"]
    assert collection._distribution_num_hw_tap_points == 4


def test_a_v1_file_with_system_copies_under_new_identifiers_counts_four_taps():
    # -- v1 gave copied HB Rooms new system identifiers with the same pipes: one installation.
    data = json.loads(json.dumps(Model("m", _rooms(_system(), "AB")).to_dict()))
    hvac = data["properties"]["ph_hvac"]
    hvac.pop("registry_version")
    hvac.pop("ventilation_systems")
    hvac.pop("renewable_devices")
    hvac.pop("supportive_devices")
    hvac.pop("exhaust_vent_devices")
    hvac.pop("heating_systems")
    hvac.pop("heat_pump_systems")
    (definition,) = hvac.pop("hot_water_systems")
    for i, rm in enumerate(data["rooms"]):
        rm_hvac = rm["properties"]["ph_hvac"]
        rm_hvac.pop("ventilation_system_id")
        rm_hvac.pop("hot_water_system_id")
        rm_hvac["renewable_devices"] = rm_hvac.pop("renewable_device_ids")  # -- None here
        rm_hvac["supportive_devices"] = rm_hvac.pop("supportive_device_ids")  # -- None here
        rm_hvac["exhaust_vent_devices"] = rm_hvac.pop("exhaust_vent_device_ids")  # -- None here
        rm_hvac["heating_systems"] = rm_hvac.pop("heating_system_ids")  # -- None here
        rm_hvac["heat_pump_systems"] = rm_hvac.pop("heat_pump_system_ids")  # -- None here
        rm_hvac["hot_water_system"] = dict(definition, identifier=f"minted-{i}")

    collection = _collection(convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(data)))

    assert collection._distribution_num_hw_tap_points == 4
    assert len(collection.dhw_distribution_trunks) == 1


# -----------------------------------------------------------------------------
# -- Source unchanged


def test_conversion_never_changes_the_source_and_twice_gives_the_same_result():
    model = Model("m", _rooms(_system(), "AB"))
    before = model.to_dict()

    results = []
    for _ in range(2):
        collection = _collection(convert_hb_model_to_PhxProject(model))
        results.append(
            (
                collection._distribution_num_hw_tap_points,
                [(d.display_name, d.id_num) for d in collection.dhw_tank_devices + collection.dhw_heating_devices],
            )
        )

    assert results[0] == results[1]
    assert model.to_dict() == before
    held = model.rooms[0].properties.ph_hvac.hot_water_system
    assert held.id_num == 0


# -----------------------------------------------------------------------------
# -- Conflicts, refused before anything is built


def test_two_different_systems_under_one_identifier_are_refused():
    rooms = _rooms(_system(), "AB")
    other = rooms[0].properties.ph_hvac.hot_water_system.duplicate()
    other.number_tap_points = 2
    rooms[1].properties.ph_hvac.set_hot_water_system(other)
    model = Model("m", rooms)
    before = [r.to_dict() for r in model.rooms]

    with pytest.raises(ValueError, match="Two different Hot Water Systems.*number_tap_points"):
        convert_hb_model_to_PhxProject(model)
    assert [r.to_dict() for r in model.rooms] == before


@pytest.mark.parametrize("child", ["tank", "heater", "trunk"])
def test_two_different_children_under_one_identifier_in_one_variant_are_refused(child):
    first, second = _system("One"), _system("Two")
    if child == "tank":
        second.tank_1.identifier = first.tank_1.identifier
    elif child == "heater":
        (heater,) = second.heaters
        second.clear_heaters()
        heater.identifier = list(first.heaters)[0].identifier
        heater.percent_coverage = 0.5
        second.add_heater(heater)
    else:
        (trunk,) = second.distribution_piping
        second.clear_distribution_piping()
        trunk.identifier = list(first.distribution_piping)[0].identifier
        trunk.multiplier = 3
        second.add_distribution_piping(trunk)
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    with pytest.raises(ValueError, match="Hot Water System 'One'.*Hot Water System 'Two'.*differ"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


def test_a_heater_shared_by_two_systems_is_one_device():
    first, second = _system("One"), _system("Two")
    second.clear_heaters()
    second.add_heater(list(first.heaters)[0].duplicate())
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    collection = _collection(convert_hb_model_to_PhxProject(Model("m", rooms)))

    assert len(collection.dhw_heating_devices) == 1
    assert len(collection.dhw_tank_devices) == 2
    assert collection._distribution_num_hw_tap_points == 8


def test_a_tank_and_another_systems_heater_under_one_identifier_are_refused():
    first, second = _system("One"), _system("Two")
    second.tank_1.identifier = list(first.heaters)[0].identifier
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    with pytest.raises(ValueError, match="share the identifier"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


# -----------------------------------------------------------------------------
# -- One setting per Variant


def test_systems_disagreeing_on_recirculation_are_named(caplog):
    first = _system("One", recirc_length=2.0)
    second = _system("Two", recirc_length=2.0)
    (pipe,) = second.recirc_piping
    for segment in pipe.segments:
        segment.water_temp_c = 50.0
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    with caplog.at_level(logging.WARNING):
        collection = _collection(convert_hb_model_to_PhxProject(Model("m", rooms)))

    assert collection._distribution_hw_recirculation_params.water_temp == 60.0
    assert "disagree on the recirculation temp" in caplog.text and "'One' (60.0 C)" in caplog.text
    assert "'Two' (50.0 C)" in caplog.text


def test_systems_disagreeing_on_the_piping_method_are_named(caplog):
    first, second = _system("One"), _system("Two")
    first.piping_method = PhHwPipingMethodCalculator()
    second.piping_method = PhHwPipingMethodSimplifiedCalculator()
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    with caplog.at_level(logging.WARNING):
        convert_hb_model_to_PhxProject(Model("m", rooms))

    assert "disagree on the piping calculation method" in caplog.text and "'Two'" in caplog.text


def test_an_explicit_zero_tap_count_reaches_the_variant():
    system = _system()
    system.number_tap_points = 0

    assert _taps(Model("m", _rooms(system, "A"))) == 0


def test_a_piping_method_reaches_wufi():
    system = _system()
    system.piping_method = PhHwPipingMethodSimplifiedCalculator()
    project = convert_hb_model_to_PhxProject(_from_file(Model("m", _rooms(system, "AB"))))

    assert _collection(project)._distribution_hw_recirculation_params.calc_method.value == 2
    xml = generate_WUFI_XML_from_object(project)
    assert "<CalculationMethodIndividualPipes>2</CalculationMethodIndividualPipes>" in xml


# -----------------------------------------------------------------------------
# -- Two certified Building Segments


def _two_buildings(system: PhHotWaterSystem, second_certified: bool | None = True) -> list[Room]:
    shared = system.as_read_only()
    rooms = [_room("A", 0, _segment("SegA")), _room("B", 10, _segment("SegB", second_certified))]
    for room in rooms:
        room.properties.ph_hvac.set_hot_water_system(shared)
    return rooms


def test_a_system_with_piping_in_two_certified_segments_is_refused():
    model = Model("two", _two_buildings(_system("Central")))
    before = model.to_dict()

    with pytest.raises(ValueError, match="'Central'.*'SegA'.*'SegB'.*counted in both"):
        convert_hb_model_to_PhxProject(model)
    assert model.to_dict() == before


def test_a_plant_only_system_serves_each_certified_segment():
    plant = _system("Plant", n_taps=0)
    plant.clear_distribution_piping()

    project = convert_hb_model_to_PhxProject(Model("two", _two_buildings(plant)))

    assert len(project.variants) == 2
    for variant in project.variants:
        assert len(variant.default_mech_collection.dhw_tank_devices) == 1


def test_a_non_certified_neighbor_may_share_a_system_with_piping():
    project = convert_hb_model_to_PhxProject(Model("two", _two_buildings(_system(), second_certified=False)))

    assert len(project.variants) == 1
    assert _collection(project)._distribution_num_hw_tap_points == 4


# -----------------------------------------------------------------------------
# -- Review round 1


def test_a_trunk_listed_by_two_systems_is_refused():
    first, second = _system("One"), _system("Two")
    second.clear_distribution_piping()
    second.add_distribution_piping(list(first.distribution_piping)[0].duplicate())
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    with pytest.raises(ValueError, match="listed by Hot Water Systems 'One' and 'Two'"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


@pytest.mark.parametrize("only", ["taps", "recirculation"])
def test_tap_only_or_recirculation_only_systems_in_two_certified_segments_are_refused(only):
    system = _system("Central", n_taps=0, recirc_length=2.0 if only == "recirculation" else 0.0)
    system.clear_distribution_piping()
    if only == "taps":
        system.number_tap_points = 4

    with pytest.raises(ValueError, match="'Central'.*counted in both"):
        convert_hb_model_to_PhxProject(Model("two", _two_buildings(system)))


def test_equal_recirculation_temperatures_from_different_lengths_agree(caplog):
    systems = []
    for name, lengths in (("One", (1.1, 2.3)), ("Two", (0.7,))):
        system = _system(name)
        for length in lengths:
            pipe = _pipe(length)
            pipe.segments[0].water_temp_c = 55.1
            system.add_recirc_piping(pipe)
        systems.append(system)
    rooms = _rooms(systems[0], "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(systems[1])

    with caplog.at_level(logging.WARNING):
        collection = _collection(convert_hb_model_to_PhxProject(Model("m", rooms)))

    assert collection._distribution_hw_recirculation_params.water_temp == pytest.approx(55.1)
    assert "disagree on the recirculation" not in caplog.text


def test_tanks_and_heaters_keep_their_source_identifiers():
    system = _system()
    collection = _collection(convert_hb_model_to_PhxProject(Model("m", _rooms(system, "A"))))

    assert [t.identifier for t in collection.dhw_tank_devices] == [system.tank_1.identifier]
    assert [h.identifier for h in collection.dhw_heating_devices] == [list(system.heaters)[0].identifier]


# -----------------------------------------------------------------------------
# -- Review round 2


def test_an_explicit_individual_pipes_length_in_two_certified_segments_is_refused():
    from honeybee_phhvac.hot_water_piping_method import PhHwPipingMethodIndividualPipes

    system = _system("Central", n_taps=0)
    system.clear_distribution_piping()
    system.piping_method = PhHwPipingMethodIndividualPipes(_length_m=12.0)

    with pytest.raises(ValueError, match="'Central'.*counted in both"):
        convert_hb_model_to_PhxProject(Model("two", _two_buildings(system)))


def test_one_pipe_listed_by_two_systems_in_two_certified_segments_is_refused():
    first, second = _system("One"), _system("Two")
    second.clear_distribution_piping()
    second.add_distribution_piping(list(first.distribution_piping)[0].duplicate())
    rooms = [_room("A", 0, _segment("SegA")), _room("B", 10, _segment("SegB"))]
    rooms[0].properties.ph_hvac.set_hot_water_system(first)
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    with pytest.raises(ValueError, match="pipe .* two certified Building Segments"):
        convert_hb_model_to_PhxProject(Model("two", rooms))


def test_systems_disagreeing_on_recirculation_hours_are_named(caplog):
    first = _system("One", recirc_length=2.0)
    second = _system("Two", recirc_length=2.0)
    for segment in list(second.recirc_piping)[0].segments:
        segment.daily_period = 8
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    with caplog.at_level(logging.WARNING):
        collection = _collection(convert_hb_model_to_PhxProject(Model("m", rooms)))

    assert collection._distribution_hw_recirculation_params.daily_recirc_hours == 24
    assert "'One' (24 hours)" in caplog.text and "'Two' (8 hours)" in caplog.text


def test_the_recirculation_temperature_is_written_unrounded():
    system = _system(recirc_length=2.0)
    for segment in list(system.recirc_piping)[0].segments:
        segment.water_temp_c = 55.123456

    collection = _collection(convert_hb_model_to_PhxProject(Model("m", _rooms(system, "A"))))

    assert collection._distribution_hw_recirculation_params.water_temp == pytest.approx(55.123456)


def test_a_tank_shared_by_two_systems_is_one_device():
    first, second = _system("One"), _system("Two")
    second.tank_1 = first.tank_1.duplicate()
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    collection = _collection(convert_hb_model_to_PhxProject(Model("m", rooms)))

    assert len(collection.dhw_tank_devices) == 1


def test_a_recirculation_pipe_listed_by_two_systems_is_refused():
    first, second = _system("One", recirc_length=2.0), _system("Two")
    second.add_recirc_piping(list(first.recirc_piping)[0].duplicate())
    rooms = _rooms(first, "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(second)

    with pytest.raises(ValueError, match="listed by Hot Water Systems 'One' and 'Two'"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


def test_an_explicit_zero_individual_pipes_length_in_two_certified_segments_is_refused():
    from honeybee_phhvac.hot_water_piping_method import PhHwPipingMethodIndividualPipes

    system = _system("Central", n_taps=0)
    system.clear_distribution_piping()
    system.piping_method = PhHwPipingMethodIndividualPipes(_length_m=0.0)

    with pytest.raises(ValueError, match="'Central'.*counted in both"):
        convert_hb_model_to_PhxProject(Model("two", _two_buildings(system)))


def test_equal_recirculation_settings_over_different_lengths_agree(caplog):
    systems = []
    for name, lengths in (("One", (1.0, 1.1, 4.4)), ("Two", (2.0,))):
        system = _system(name)
        for length in lengths:
            pipe = _pipe(length)
            pipe.segments[0].water_temp_c = 55.0
            pipe.segments[0].daily_period = 12.5
            system.add_recirc_piping(pipe)
        systems.append(system)
    rooms = _rooms(systems[0], "AB")
    rooms[1].properties.ph_hvac.set_hot_water_system(systems[1])

    with caplog.at_level(logging.WARNING):
        params = _collection(convert_hb_model_to_PhxProject(Model("m", rooms)))._distribution_hw_recirculation_params

    assert params.water_temp == pytest.approx(55.0) and params.daily_recirc_hours == 13
    assert "disagree on the recirculation" not in caplog.text
