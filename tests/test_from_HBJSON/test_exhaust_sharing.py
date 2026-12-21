# -*- Python Version: 3.10 -*-

"""Shared collections v2 phase 08: a shared Exhaust Ventilator in PHX.

One device assigned to many HB Rooms is one record per simulated Zone, with its own quantity, flow
and runtime, and two certified Variants never each model the same installation.
https://github.com/PH-Tools/honeybee_ph/issues/219
"""

import json
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_phhvac.ventilation import ExhaustVentDryer, ExhaustVentKitchenHood, ExhaustVentUserDefined
from ladybug_geometry.geometry3d import Point3D

from PHX.from_HBJSON import create_project
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.create_variant import add_exhaust_vent_devices_from_hb_rooms
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_HBJSON.test_ventilation_sharing import _collection, _service, _six_rooms

# -- Class, target type code, and whether the record's flow is the total of its units.
KINDS = [(ExhaustVentDryer, 1, False), (ExhaustVentKitchenHood, 2, False), (ExhaustVentUserDefined, 3, True)]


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


def _fan(device_class=ExhaustVentUserDefined, name="Fan", quantity=1, flow_m3h=100.0, minutes=60.0, identifier=None):
    device = device_class()
    device.display_name = name
    device.identifier = identifier or f"id-{name}"
    device.quantity = quantity
    device.exhaust_flow_rate_m3s = flow_m3h / 3600
    device.annual_runtime_minutes = minutes
    return device.as_read_only()  # -- Shared, as the Grasshopper components assign it


def _serve(rooms: list[Room], *devices) -> None:
    for room in rooms:
        for device in devices:
            room.properties.ph_hvac.add_exhaust_vent_device(device)


def _from_file(model: Model) -> Model:
    return convert_hbjson_dict_to_hb_model(json.loads(json.dumps(model.to_dict())))


def _phx_devices(project: PhxProject) -> list:
    return [d for z in project.variants[0].zones for d in z.exhaust_ventilator_collection.devices]


def _records(project: PhxProject) -> list[tuple[str, int, float, float]]:
    """The (name, type, flow, runtime) of every exhaust record, once WUFI XML and METr JSON are seen to agree."""
    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    wufi = [
        (
            str(v.findtext("Name")),
            int(str(v.findtext("Type"))),
            round(float(str(v.findtext("ExhaustVolumeFlowRate"))), 6),
            round(float(str(v.findtext("RunTimePerYear"))), 6),
        )
        for v in root.iter("ExhaustVent")
    ]
    metr = [
        (v["n"], v["typeExhV"], round(v["ExhVfR"], 6), round(v["runTU"], 6))
        for z in generate_metr_json_dict(project)["lVariant"][0]["building"]["lZone"]
        for v in z["lExhVent"]
    ]
    assert wufi == metr
    return sorted(wufi)


@pytest.fixture
def nothing_built(monkeypatch):
    """Fail the test if conversion gets as far as building a PHX Project."""

    def refuse_to_build(*args, **kwargs):
        raise AssertionError("A PHX Project was built before the model was refused.")

    monkeypatch.setattr(create_project, "PhxProject", refuse_to_build)


@pytest.mark.parametrize("device_class, type_code, total_flow", KINDS)
@pytest.mark.parametrize("quantity", [0, 1, 3])
@pytest.mark.parametrize("n_rooms", [1, 5])
@pytest.mark.parametrize("read", [lambda m: m, _from_file], ids=["live", "file"])
def test_one_device_is_one_record_on_one_or_five_hb_rooms(device_class, type_code, total_flow, quantity, n_rooms, read):
    rooms = _rooms(n_rooms)
    _serve(rooms, _fan(device_class, quantity=quantity))
    project = convert_hb_model_to_PhxProject(read(Model("m", rooms)))

    expected = [("Fan", type_code, 100.0 * quantity if total_flow else 100.0, 60.0)] if quantity else []
    assert _records(project) == expected
    assert [(d.identifier, d.quantity) for d in _phx_devices(project)] == ([("id-Fan", quantity)] if quantity else [])


@pytest.mark.parametrize("device_class, type_code, total_flow", KINDS)
def test_three_devices_with_their_own_identifiers_are_three_records(device_class, type_code, total_flow):
    rooms = _rooms(3)
    fans = [_fan(device_class, name) for name in "ABC"]
    _serve(rooms[:1], *fans)
    _serve(rooms[1:], fans[0])

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert _records(project) == [(name, type_code, 100.0, 60.0) for name in "ABC"]


def test_a_second_import_of_the_same_hb_rooms_adds_nothing():
    rooms = _rooms(2)
    _serve(rooms, *(_fan(kind[0], name) for kind, name in zip(KINDS, "ABC")))
    model = _from_file(Model("m", rooms))
    project = convert_hb_model_to_PhxProject(model)
    before = _records(project)

    add_exhaust_vent_devices_from_hb_rooms(project.variants[0], model.rooms[0], _source_hb_rooms=model.rooms)
    assert len(before) == 3 and _records(project) == before


def test_a_duplicated_building_keeps_one_device_and_a_prefixed_copy_adds_its_own():
    rooms = _rooms(2)
    _serve(rooms, _fan())
    model = Model("m", rooms)
    copied = model.duplicate()
    for room in copied.rooms:  # -- A copy without a prefix is the same installation
        room.identifier = room.identifier + "_copy"
    assert len(_records(convert_hb_model_to_PhxProject(_from_file(Model("s", model.rooms + copied.rooms))))) == 1

    for room in copied.rooms:
        room.add_prefix("Bldg2")
    assert len(_records(convert_hb_model_to_PhxProject(_from_file(Model("s", model.rooms + copied.rooms))))) == 2


@pytest.mark.parametrize("device_class", [kind[0] for kind in KINDS])
def test_one_device_on_two_certified_segments_is_refused_before_anything_is_built(nothing_built, device_class):
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Bldg B"), x0=20)
    _serve(rooms, _fan(device_class))

    with pytest.raises(
        ValueError, match="Exhaust Ventilator 'Fan'.*two certified.*'Bldg A'.*'Bldg B'.*the whole installation"
    ):
        convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))


@pytest.mark.parametrize("device_class", [kind[0] for kind in KINDS])
def test_a_device_of_quantity_zero_may_be_on_two_certified_segments(device_class):
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Bldg B"), x0=20)
    _serve(rooms, _fan(device_class, quantity=0))

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert len(project.variants) == 2 and _records(project) == []


def test_a_neighbor_outside_certification_may_share_a_device_and_it_is_counted_once():
    rooms = _rooms(1, _segment("Bldg A")) + _rooms(1, _segment("Neighbor", is_certified=False), x0=20)
    _serve(rooms, _fan())
    _serve(rooms[1:], _fan(name="Neighbor only"))

    project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
    assert len(project.variants) == 1
    assert _records(project) == [("Fan", 3, 100.0, 60.0)]


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_two_device_types_under_one_identifier_are_refused_before_anything_is_built(nothing_built, order):
    """The HB Model route to PHX #267 (a hood and a dryer sharing an identifier)."""
    devices = [
        _fan(ExhaustVentKitchenHood, "Hood", identifier="e-1"),
        _fan(ExhaustVentDryer, "Dryer", identifier="e-1"),
    ]
    rooms = _rooms(2)
    for i, room in zip(order, rooms):
        _serve([room], devices[i])

    with pytest.raises(ValueError, match="Two different Exhaust Ventilators share the identifier 'e-1'.*type"):
        convert_hb_model_to_PhxProject(Model("m", rooms))


def test_ventilation_service_is_unchanged_by_exhaust_devices():
    def service(*exhaust):
        rooms, _, _ = _six_rooms()  # -- Two systems, on HB Rooms with PH Spaces, without, and unassigned
        _serve(rooms, *exhaust)
        project = convert_hb_model_to_PhxProject(_from_file(Model("m", rooms)))
        devices = _collection(project)._devices.items()
        return _service(project), [(k, d.display_name, d.quantity, repr(d.params)) for k, d in devices]

    assert service()[0]["A"][0] == "ERV-1"
    with_exhaust = service(*(_fan(kind[0], name) for kind, name in zip(KINDS, "ABC")))
    assert [name for name, _ in with_exhaust[0].values()] == [name for name, _ in service()[0].values()]
    assert [d[1:] for d in with_exhaust[1]] == [d[1:] for d in service()[1]]
