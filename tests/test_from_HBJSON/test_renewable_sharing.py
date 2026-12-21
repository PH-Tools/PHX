# -*- Python Version: 3.10 -*-

"""Shared collections v2 phase 06: a shared PV array in PHX.

One array assigned to many HB Rooms is one record, equal arrays with their own identifiers
stay separate, and one array is never credited in full by two certified Variants.
https://github.com/PH-Tools/honeybee_ph/issues/215
"""

import json
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from honeybee_phhvac.hot_water_system import PhHotWaterSystem
from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.from_HBJSON import create_project
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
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


def _array(
    kwh: float, name: str = "Roof PV", size: float = 6.5, utilization: float = 0.8, **methods: int | None
) -> PhPhotovoltaicDevice:
    array = PhPhotovoltaicDevice()
    array.display_name = name
    array.photovoltaic_renewable_energy = kwh
    array.array_size = size  # -- kW, as typed (never inferred from an area)
    array.utilization_factor = utilization
    for k, v in methods.items():
        setattr(array, k, v)
    return array.as_read_only()  # -- Shared, as Add Renewable assigns it


def _rooms(n: int, segment: BldgSegment | None = None, x0: float = 0.0) -> list[Room]:
    segment = segment or _segment("Building")
    return [_room(f"{segment.identifier.replace(' ', '_')}_R{i}", x0 + 6 * i, segment) for i in range(n)]


def _from_file(model: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))


def _records(project: PhxProject, variant: int = 0) -> list[tuple[str, float]]:
    devices = project.variants[variant].default_mech_collection.renewable_devices.devices
    return sorted((d.display_name, d.params.photovoltaic_renewable_energy) for d in devices)


def _convert(model: Model) -> PhxProject:
    return convert_hb_model_to_PhxProject(_from_file(model))


@pytest.fixture
def nothing_built(monkeypatch):
    """Fail the test if conversion gets as far as building a PHX Project."""

    def refuse_to_build(*args, **kwargs):
        raise AssertionError("A PHX Project was built before the model was refused.")

    monkeypatch.setattr(create_project, "PhxProject", refuse_to_build)


@pytest.mark.parametrize("n_rooms", [1, 2, 10])
def test_one_array_on_one_two_or_ten_hb_rooms_is_one_record(n_rooms):
    roof = _array(1000)
    rooms = _rooms(n_rooms)
    for room in rooms:
        room.properties.ph_hvac.add_renewable_device(roof)

    assert _records(_convert(Model("m", rooms))) == [("Roof PV", 1000)]


def test_a_second_array_on_one_hb_room_adds_a_record_and_removing_its_last_carrier_restores_the_total():
    roof, garage = _array(1000, "Roof"), _array(600, "Garage")
    a, b = _rooms(2)
    a.properties.ph_hvac.add_renewable_device(roof)
    b.properties.ph_hvac.add_renewable_device(roof)
    b.properties.ph_hvac.add_renewable_device(garage)
    model = Model("m", [a, b])
    assert _records(_convert(model)) == [("Garage", 600), ("Roof", 1000)]

    b.properties.ph_hvac.remove_renewable_device(garage)
    assert _records(_convert(model)) == [("Roof", 1000)]


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_equal_arrays_with_their_own_identifiers_are_two_records_in_either_order(order):
    arrays = [_array(1000, "Same name"), _array(1000, "Same name")]
    a, b = _rooms(2)
    a.properties.ph_hvac.add_renewable_device(arrays[order[0]])
    b.properties.ph_hvac.add_renewable_device(arrays[order[1]])

    assert _records(_convert(Model("m", [a, b]))) == [("Same name", 1000), ("Same name", 1000)]


@pytest.mark.parametrize("pv_first", [True, False])
def test_an_array_on_one_hb_room_of_a_segment_is_one_record_whether_assigned_before_or_after_the_segment(pv_first):
    roof = _array(1000)
    a, b = Room.from_box("A", 4, 4, 3), Room.from_box("B", 4, 4, 3, origin=Point3D(6, 0, 0))
    segment = BldgSegment()
    if pv_first:
        a.properties.ph_hvac.add_renewable_device(roof)
    for room in (a, b):
        room.properties.ph.ph_bldg_segment = segment
    if not pv_first:
        a.properties.ph_hvac.add_renewable_device(roof)
    model = _from_file(Model("m", [a, b]))

    assert [len(r.properties.ph_hvac.renewable_devices) for r in model.rooms] == [1, 0]
    assert _records(convert_hb_model_to_PhxProject(model)) == [("Roof PV", 1000)]


def test_a_duplicated_building_keeps_one_array_and_a_prefixed_copy_is_a_second_array():
    roof = _array(1000)
    rooms = _rooms(2)
    for room in rooms:
        room.properties.ph_hvac.add_renewable_device(roof)
    model = Model("m", rooms)

    duplicated = model.duplicate()
    for room in duplicated.rooms:  # -- A copy without a prefix (HB Move with none) is the same installation
        room.identifier = room.identifier + "_copy"
    assert _records(_convert(Model("site", model.rooms + duplicated.rooms))) == [("Roof PV", 1000)]

    for room in duplicated.rooms:
        room.add_prefix("Bldg2")  # -- A new building with its own array
    assert _records(_convert(Model("site", model.rooms + duplicated.rooms))) == [
        ("Roof PV", 1000),
        ("Roof PV", 1000),
    ]


def test_a_copied_branch_keeps_its_hot_water_taps_and_one_array():
    system = PhHotWaterSystem()
    system.number_tap_points = 4
    roof = _array(1000)
    rooms = _rooms(2)
    for room in rooms:
        room.properties.ph_hvac.set_hot_water_system(system.as_read_only())
        room.properties.ph_hvac.add_renewable_device(roof)
    copied = [r.duplicate() for r in Model("m", rooms).duplicate().rooms]

    project = _convert(Model("m", copied))
    assert _records(project) == [("Roof PV", 1000)]
    assert project.variants[0].default_mech_collection._distribution_num_hw_tap_points == 4


def test_one_array_on_two_certified_segments_is_refused_before_anything_is_built(nothing_built):
    roof = _array(1000)
    a = _rooms(1, _segment("Bldg A"))[0]
    b = _rooms(1, _segment("Bldg B"), x0=20)[0]
    for room in (a, b):
        room.properties.ph_hvac.add_renewable_device(roof)

    with pytest.raises(ValueError, match="two certified Building Segments, 'Bldg A'.*'Bldg B'.*full generation"):
        _convert(Model("m", [a, b]))


def test_one_array_on_a_certified_segment_and_a_non_certified_neighbor_is_credited_once():
    roof = _array(1000)
    a = _rooms(1, _segment("Bldg A"))[0]
    neighbor = _rooms(1, _segment("Neighbor", is_certified=False), x0=20)[0]
    for room in (a, neighbor):
        room.properties.ph_hvac.add_renewable_device(roof)

    project = _convert(Model("m", [a, neighbor]))
    assert len(project.variants) == 1
    assert _records(project) == [("Roof PV", 1000)]


def test_each_array_reaches_wufi_and_metr_with_its_own_size_energy_and_methods():
    roof = _array(1000, "Roof", 6.5, 0.8, location_type=1, onsite_utilization_type=1)
    offsite = _array(600, "Community", 4.0, 0.6, location_type=2, offsite_utilization_type=2)
    rooms = _rooms(2)
    rooms[0].properties.ph_hvac.add_renewable_device(roof)
    rooms[1].properties.ph_hvac.add_renewable_device(roof)
    rooms[1].properties.ph_hvac.add_renewable_device(offsite)
    project = _convert(Model("m", rooms))

    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    wufi = sorted(
        (
            d.findtext("Name"),
            float(d.findtext("PH_Parameters/PhotovoltaicRenewableEnergy")),
            float(d.findtext("PH_Parameters/ArraySizePV")),
            float(d.findtext("PH_Parameters/OnsiteUtilization")),
            d.findtext("PH_Parameters/SelectionLocation"),
            d.findtext("PH_Parameters/SelectionOnSiteUtilization"),
            d.findtext("PH_Parameters/SelectionUtilization"),
        )
        for d in root.iter("Device")
        if d.findtext("TypeDevice") == "10"
    )
    assert wufi == [("Community", 600.0, 4.0, 0.6, "2", "2", "2"), ("Roof", 1000.0, 6.5, 0.8, "1", "1", "1")]

    systems = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"]
    metr = sorted(
        (d["renEnPV"], d["aSizePV"], d["sUtilPV"], d["sUtilPVro"], d["sitePV"], d["suPV"], d["ouPV"])
        for s in systems
        for d in s["lDevice"]
        if d["typeDev"] == 10
    )
    assert metr == [(600, 4.0, 0.6, 0.6, 2, 1, 2), (1000, 6.5, 0.8, 0.8, 1, 1, 2)]


def test_two_different_arrays_under_one_identifier_are_refused_before_anything_is_built(nothing_built):
    small, large = PhPhotovoltaicDevice(), PhPhotovoltaicDevice()
    small.identifier = large.identifier = "pv-1"
    small.photovoltaic_renewable_energy, large.photovoltaic_renewable_energy = 1000, 3000
    a, b = _rooms(2)
    a.properties.ph_hvac.add_renewable_device(small)
    b.properties.ph_hvac.add_renewable_device(large)

    with pytest.raises(ValueError, match="share the identifier 'pv-1'.*photovoltaic_renewable_energy"):
        convert_hb_model_to_PhxProject(Model("m", [a, b]))
