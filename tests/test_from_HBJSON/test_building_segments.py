# -*- Python Version: 3.10 -*-

"""Building Segments are the certification partition: one Variant per certified segment, in source order."""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.load.people import People
from honeybee_energy.load.process import Process
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.properties.load.people import PhDwellings
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from honeybee_ph_standards.sourcefactors.factors import Factor
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.from_HBJSON import create_project
from tests.test_from_HBJSON.test_create_variant.test_elec_equip_room_count_invariant import (
    TOTAL_DEMAND,
    _exported_total,
    _mf_equipment,
    _rooms_with_one_shared_device,
)


def _segment(name: str, is_certified: bool = True, identifier: str | None = None) -> BldgSegment:
    seg = BldgSegment()
    seg.identifier = identifier or name
    seg.display_name = name
    seg.is_certified = is_certified
    return seg.as_read_only()


def _rooms(segment: BldgSegment, count: int, x0: float = 0) -> list[Room]:
    rooms = [
        Room.from_box(f"{segment.identifier}_R{i}", 4, 4, 3, origin=Point3D(x0 + 5 * i, 0, 0)) for i in range(count)
    ]
    for rm in rooms:
        rm.properties.ph.ph_bldg_segment = segment
    return rooms


def _convert(model: Model):
    return create_project.convert_hb_model_to_PhxProject(model, _group_components=False)


def test_rooms_with_one_segment_become_one_variant_and_default_segments_stay_separate():
    shared = _segment("Block")
    assert [v.name for v in _convert(Model("M", _rooms(shared, 4))).variants] == ["Block"]

    # -- Four HB Rooms never grouped keep their own default segments: four Variants, as in v1
    rooms = [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(4)]
    assert len(_convert(Model("M", rooms)).variants) == 4


def test_variants_follow_the_order_the_rooms_first_use_their_segments():
    a, b = _segment("A"), _segment("B")
    rooms = _rooms(b, 1) + _rooms(a, 1, x0=10) + _rooms(b, 1, x0=20)
    rooms[2].identifier = "B_R1"
    assert [v.name for v in _convert(Model("M", rooms)).variants] == ["B", "A"]


def test_two_groups_with_one_label_but_distinct_identifiers_are_two_variants():
    rooms = _rooms(_segment("Tower", identifier="t1"), 1) + _rooms(_segment("Tower", identifier="t2"), 1, x0=10)
    assert [v.name for v in _convert(Model("M", rooms)).variants] == ["Tower", "Tower"]

    # -- Marking one non-certified leaves one Variant, and the neighbor can still shade it
    rooms = _rooms(_segment("Tower", identifier="t1"), 1) + _rooms(
        _segment("Tower", identifier="t2", is_certified=False), 1, x0=10
    )
    project = create_project.convert_hb_model_to_PhxProject(Model("M", rooms), _shade_between_segments=True)
    assert [v.name for v in project.variants] == ["Tower"]
    assert project.variants[0].building.shading_components


def test_conflicting_copies_of_one_segment_are_refused_before_conversion():
    """v1 converted this silently, using the first HB Room's copy for the Variant."""
    shared = _segment("Block")
    rooms = _rooms(shared, 2)
    edited = shared.duplicate()
    edited.num_floor_levels = 7
    rooms[1].properties.ph.ph_bldg_segment = edited

    with pytest.raises(ValueError, match="Two different Building Segments share the identifier 'Block'"):
        _convert(Model("M", rooms))


def test_repeated_room_identifiers_are_refused_before_the_certification_map():
    """An uncertified HB Room reusing a certified HB Room's identifier would replace it in the map."""
    certified = _rooms(_segment("A"), 1)
    neighbor = _rooms(_segment("N", is_certified=False), 1, x0=10)
    neighbor[0].identifier = certified[0].identifier

    with pytest.raises(ValueError, match=f"used more than once: '{certified[0].identifier}'"):
        _convert(Model("M", certified + neighbor))


def test_converting_twice_leaves_the_source_segments_unchanged():
    model = Model("M", _rooms(_segment("A"), 2) + _rooms(_segment("N", is_certified=False), 1, x0=20))
    before = json.dumps(model.to_dict(), sort_keys=True)
    first, second = _convert(model), _convert(model)

    assert json.dumps(model.to_dict(), sort_keys=True) == before
    assert [v.name for v in first.variants] == [v.name for v in second.variants] == ["A"]
    assert all(rm.properties.ph.ph_bldg_segment.is_read_only for rm in model.rooms)


# ---------------------------------------------------------------------------------------------------------------------
# -- Totals per segment do not depend on how many HB Rooms carry them


def _non_residential(segment: BldgSegment) -> BldgSegment:
    edited = segment.duplicate()
    edited.phius_certification.building_category_type = 2
    return edited.as_read_only()


def _space(room: Room, x0: float, x1: float) -> Space:
    floor_segment = SpaceFloorSegment()
    floor_segment.geometry = Face3D([Point3D(x0, 0, 0), Point3D(x1, 0, 0), Point3D(x1, 4, 0), Point3D(x0, 4, 0)])
    floor = SpaceFloor()
    floor.add_floor_segment(floor_segment)
    volume = SpaceVolume()
    volume.floor = floor
    volume.avg_ceiling_height = 2.5
    space = Space(_host=room)
    space.add_new_volumes(volume)
    return space


def _split_segment(room_count: int):
    """One 20 m x 4 m segment cut into room_count HB Rooms, with 4 dwellings, 9 people and 12,000 kWh/yr of Process."""
    segment = _non_residential(_segment("Block"))
    dwellings = PhDwellings(4)
    always_on = ScheduleRuleset.from_constant_value("Always_On", 1.0)
    width = 20.0 / room_count
    rooms = []
    for i in range(room_count):
        room = Room.from_box(f"R{i}", width, 4, 3, origin=Point3D(i * width, 0, 0))
        room.properties.ph.ph_bldg_segment = segment
        room.properties.ph.add_new_space(_space(room, i * width, (i + 1) * width))

        people = People(f"People_{i}", 0.01, always_on)
        people.properties.ph.dwellings = dwellings
        people.properties.ph.number_people = 9.0 / room_count
        room.properties.energy.people = people

        process = Process(f"Kiln_{i}", 12_000.0 / 8.760 / room_count, always_on, "Electricity")
        process.display_name = "Kiln"
        room.properties.energy.add_process_load(process)
        rooms.append(room)
    return Model("M", rooms)


@pytest.mark.parametrize("room_count", [1, 2, 10])
def test_dwellings_occupancy_and_process_energy_are_the_same_for_one_two_and_ten_rooms(room_count):
    (variant,) = _convert(_split_segment(room_count)).variants
    zones = variant.building.zones

    assert variant.phius_cert.ph_building_data.num_of_units == 4
    assert sum(z.res_number_dwellings for z in zones) == 4
    assert sum(z.res_occupant_quantity for z in zones) == pytest.approx(9.0)
    process_rows = [row for z in zones for row in z.process_loads if row.display_name.endswith(": Kiln")]
    assert len(process_rows) == room_count
    assert sum(row.annual_energy_kwh for row in process_rows) == pytest.approx(12_000.0)


@pytest.mark.parametrize("room_count", [1, 2, 10])
@pytest.mark.parametrize("reload", [False, True])
def test_a_shared_12000_kwh_equipment_allocation_survives_partition_and_merge(room_count, reload):
    """The Phius MF builders split one device over the HB Rooms; one segment must export the building total."""
    segment = _segment("Block")
    rooms = _rooms_with_one_shared_device(room_count, _mf_equipment("PhCustomAnnualMEL", TOTAL_DEMAND, room_count))
    for i, room in enumerate(rooms):
        room.move(Point3D(6 * i, 0, 0) - Point3D())
        room.properties.ph.ph_bldg_segment = segment
        room.properties.ph.add_new_space(_space(room, 6 * i, 6 * i + 5))
    model = Model("M", rooms)
    if reload:
        model = Model.from_dict(json.loads(json.dumps(model.to_dict())))

    (variant,) = _convert(model).variants
    assert _exported_total(variant) == pytest.approx(TOTAL_DEMAND)


def _configured(name: str, identifier: str, program: int, latitude: float, pe: float, co2: float) -> BldgSegment:
    seg = BldgSegment()
    seg.identifier, seg.display_name = identifier, name
    seg.phius_certification.certification_program = program
    seg.site.location.latitude = latitude
    seg.source_energy_factors.add_factor(Factor("ELECTRICITY", pe, "KWH/KWH"))
    seg.co2e_factors.add_factor(Factor("ELECTRICITY", co2, "G/KWH"))
    return seg.as_read_only()


@pytest.mark.parametrize("reload", [False, True])
def test_each_variant_keeps_its_own_certification_site_and_factors(reload):
    """Two segments with one label: each Variant reads its own settings, in first-use order."""
    b = _configured("Tower", "t2", program=9, latitude=45.0, pe=1.5, co2=200.0)
    a = _configured("Tower", "t1", program=10, latitude=40.0, pe=2.5, co2=300.0)
    model = Model("M", _rooms(b, 1) + _rooms(a, 1, x0=10))
    if reload:
        model = Model.from_dict(json.loads(json.dumps(model.to_dict())))

    variants = _convert(model).variants
    settings = variants[0].phius_cert.phius_certification_settings, variants[1].phius_cert.phius_certification_settings
    assert [s.phius_building_certification_program.value for s in settings] == [9, 10]
    assert [v.site.location.latitude for v in variants] == [45.0, 40.0]
    assert [v.site.energy_factors.pe_factors["ELECTRICITY"].value for v in variants] == [1.5, 2.5]
    assert [v.site.energy_factors.co2_factors["ELECTRICITY"].value for v in variants] == [200.0, 300.0]


def test_copies_with_different_climate_stations_are_refused_in_either_order():
    """Room order must never pick the climate station (review of PH-Tools/PHX#280)."""
    shared = BldgSegment()
    shared.identifier = "Block"
    copies = []
    for station in ("Station_A", "Station_B"):
        seg = shared.duplicate()
        seg.site.climate.identifier = seg.site.climate.display_name = station
        copies.append(seg)
    for order in (copies, copies[::-1]):
        rooms = [Room.from_box(f"R{i}", 4, 4, 3, origin=Point3D(5 * i, 0, 0)) for i in range(2)]
        for rm, seg in zip(rooms, order):
            rm.properties.ph.ph_bldg_segment = seg
        with pytest.raises(ValueError, match="Two different Building Segments share the identifier 'Block'"):
            _convert(Model("M", rooms))
