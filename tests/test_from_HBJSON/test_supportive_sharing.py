# -*- Python Version: 3.10 -*-

"""Shared collections v2 phase 07: a shared Supportive Device in PHX.

One device assigned to many HB Rooms is one record with its own quantity, power, hours and heat-gain
profile, and two certified Variants never each count its full electricity use.
https://github.com/PH-Tools/honeybee_ph/issues/217
"""

import json
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_phhvac.supportive_device import PhSupportiveDevice
from ladybug_geometry.geometry3d import Point3D

from PHX.from_HBJSON import create_project
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.create_variant import add_supportive_devices_from_hb_room
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.hvac.supportive_devices import PhxSupportiveDevice
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _segment(name: str = "Building", is_certified: bool | None = True) -> BldgSegment:
    segment = BldgSegment()
    segment.display_name = segment.identifier = name
    segment.is_certified = is_certified
    return segment


def _rooms(n: int, segment: BldgSegment | None = None, x0: float = 0.0) -> list[Room]:
    segment = segment or _segment()
    rooms = []
    for i in range(n):
        name = f"{segment.identifier.replace(' ', '_')}_R{i}"
        room = Room.from_box(name, 4, 4, 3, origin=Point3D(x0 + 6 * i, 0, 0))
        room.properties.ph.ph_bldg_segment = segment
        rooms.append(room)
    return rooms


def _device(name: str = "Pump", watts: float = 10.0, khrs: float = 1.0, quantity: int = 2, **settings):
    device = PhSupportiveDevice()
    device.display_name = name
    device.device_type = settings.pop("device_type", 4)  # -- Seeds the heat-gain profile, so it is set first
    device.norm_energy_demand_W = watts
    device.annual_period_operation_khrs = khrs
    device.quantity = quantity
    for key, value in settings.items():
        setattr(device, key, value)
    return device.as_read_only()  # -- Shared, as the Grasshopper components assign it


def _serve(rooms: list[Room], *devices: PhSupportiveDevice) -> None:
    for room in rooms:
        for device in devices:
            room.properties.ph_hvac.add_supportive_device(device)


def _from_file(model: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))


def _devices(source: PhxProject | PhxVariant) -> list[PhxSupportiveDevice]:
    variant = source.variants[0] if isinstance(source, PhxProject) else source
    return sorted(variant.default_mech_collection.supportive_devices.devices, key=lambda d: d.display_name)


def _kwh(source: PhxProject | PhxVariant) -> float:
    return sum(
        d.quantity * d.params.norm_energy_demand_W * d.params.annual_period_operation_khrs for d in _devices(source)
    )


@pytest.fixture
def nothing_built(monkeypatch):
    """Fail the test if conversion gets as far as building a PHX Project."""

    def refuse_to_build(*args, **kwargs):
        raise AssertionError("A PHX Project was built before the model was refused.")

    monkeypatch.setattr(create_project, "PhxProject", refuse_to_build)


@pytest.mark.parametrize("n_rooms", [1, 5])
@pytest.mark.parametrize("read", [lambda m: m, _from_file], ids=["live", "file"])
def test_two_10_w_units_for_1000_hours_are_20_kwh_on_one_or_five_hb_rooms(n_rooms, read):
    pump = _device()
    rooms = _rooms(n_rooms)
    _serve(rooms, pump)

    project = convert_hb_model_to_PhxProject(read(Model("m", rooms)))
    assert [(d.identifier, d.quantity) for d in _devices(project)] == [(pump.identifier, 2)]
    assert _kwh(project) == 20.0


@pytest.mark.parametrize("merge", [True, False], ids=["merged (default)", "unmerged"])
@pytest.mark.parametrize("reverse", [False, True])
def test_devices_with_the_same_energy_stay_separate_and_a_second_import_adds_nothing(merge, reverse):
    # -- All 20 kWh/yr, in different seasons, hours or places: they cannot stand in for each other.
    devices = [
        _device("A winter", 10, 1.0, ihg_usage_profile=2),
        _device("B summer", 10, 1.0, ihg_usage_profile=3),
        _device("C longer", 5, 2.0, ihg_usage_profile=2),
        _device("D outside", 10, 1.0, ihg_usage_profile=2, in_conditioned_space=False),
        _device("D twin", 10, 1.0, ihg_usage_profile=2, in_conditioned_space=False),
        _device("E DHW", 10, 1.0, device_type=6),
    ]
    rooms = _rooms(2)
    _serve(rooms[:1], *(reversed(devices) if reverse else devices))
    _serve(rooms[1:], *devices[:3])
    model = _from_file(Model("m", rooms))

    variant = PhxVariant()
    for _ in range(2):
        add_supportive_devices_from_hb_room(variant, model.rooms[0], merge, _source_hb_rooms=model.rooms)

    assert [
        (
            d.identifier,
            d.params.norm_energy_demand_W,
            d.params.annual_period_operation_khrs,
            d.params.ihg_usage_profile,
            d.params.in_conditioned_space,
        )
        for d in _devices(variant)
    ] == [
        (
            d.identifier,
            d.norm_energy_demand_W,
            d.annual_period_operation_khrs,
            d.ihg_usage_profile,
            d.in_conditioned_space,
        )
        for d in devices
    ]
    assert _kwh(variant) == 120.0


def test_a_duplicated_building_keeps_one_device_and_a_prefixed_copy_adds_its_own():
    rooms = _rooms(2)
    _serve(rooms, _device())
    model = Model("m", rooms)
    copied = model.duplicate()
    for room in copied.rooms:  # -- A copy without a prefix is the same installation
        room.identifier = room.identifier + "_copy"
    assert _kwh(convert_hb_model_to_PhxProject(_from_file(Model("s", model.rooms + copied.rooms)))) == 20.0

    for room in copied.rooms:
        room.add_prefix("Bldg2")
    assert _kwh(convert_hb_model_to_PhxProject(_from_file(Model("s", model.rooms + copied.rooms)))) == 40.0


def test_one_device_on_two_certified_segments_is_refused_before_anything_is_built(nothing_built):
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Bldg B"), x0=20)
    _serve(rooms, _device())

    with pytest.raises(
        ValueError, match="Supportive Device 'Pump'.*two certified.*'Bldg A'.*'Bldg B'.*full electricity use"
    ):
        convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))


def test_a_neighbor_outside_certification_may_share_a_device_and_it_is_counted_once():
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Neighbor", is_certified=False), x0=20)
    _serve(rooms, _device())

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert len(project.variants) == 1 and _kwh(project) == 20.0


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_two_device_types_under_one_identifier_are_refused_before_anything_is_built(nothing_built, order):
    """The HB Model route to PHX #267 (a pump and an 'other' device sharing an identifier)."""
    devices = [_device("Pump", identifier="d-1"), _device("Other", identifier="d-1", device_type=10)]
    rooms = _rooms(2)
    for i, room in zip(order, rooms):
        _serve([room], devices[i])

    with pytest.raises(ValueError, match="Two different Supportive Devices share the identifier 'd-1'.*device_type"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


def test_each_device_reaches_wufi_and_metr_with_its_own_values():
    rooms = _rooms(3)
    _serve(rooms, _device("Pump", 10, 1.0, 2))
    _serve(rooms[2:], _device("Fan", 25, 4.0, 1, device_type=10, in_conditioned_space=False), _device("Off", 0, 0, 0))
    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))

    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    fields = ("Name", "Type", "Quantity", "InConditionedSpace", "NormEnergyDemand", "PeriodOperation")
    assert sorted(tuple(d.findtext(f) for f in fields) for d in root.iter("SupportiveDevice")) == [
        ("Fan", "10", "1", "false", "25", "4.0"),
        ("Off", "4", "0", "true", "0", "0"),
        ("Pump", "4", "2", "true", "10", "1.0"),
    ]

    systems = generate_metr_json_dict(project)["lVariant"][0]["HVAC"]["lSystem"]
    records = [d for s in systems for d in s["suppDev"]["lSuppDev"]]
    assert sorted((d["n"], d["tsDev"], d["quantity"], d["inCondSp"], d["nEdem"], d["poOper"]) for d in records) == [
        ("Fan", 10, 1, False, 25, 4.0),
        ("Off", 4, 0, True, 0, 0),
        ("Pump", 4, 2, True, 10, 1.0),
    ]
