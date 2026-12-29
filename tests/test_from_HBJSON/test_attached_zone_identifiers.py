# -*- Python Version: 3.10 -*-

"""Attached Zones: one identifier is one definition, on every HB Face that has it (#489)."""

from __future__ import annotations

import json

import pytest
from honeybee.model import Model
from honeybee_energy_ph.boundarycondition import PhAdditionalZone
from honeybee_ph.bldg_segment import BldgSegment

from PHX.from_HBJSON import create_project
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from tests.test_from_HBJSON.test_cleanup.test_merge_faces import (
    _attached_walls,
    _two_touching_walls_to_attached_zones,
)


def _attached_zones(_model: Model) -> list[PhAdditionalZone]:
    conditions = (face.boundary_condition for room in _model.rooms for face in room.faces)
    return [bc for bc in conditions if isinstance(bc, PhAdditionalZone)]


@pytest.fixture
def nothing_built(monkeypatch):
    """Fail the test if the conversion gets as far as building a PHX Project."""

    def refuse_to_build(*args, **kwargs):
        raise AssertionError("A PHX Project was built before the model was refused.")

    monkeypatch.setattr(create_project, "PhxProject", refuse_to_build)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("merge_faces", [False, True])
@pytest.mark.parametrize("identifier", ["g1", ""])
def test_different_attached_zones_under_one_identifier_are_refused(nothing_built, identifier, merge_faces, reverse):
    model = _two_touching_walls_to_attached_zones("g1", 0.9)
    for bc in _attached_zones(model):
        bc.identifier = identifier
    if reverse:
        model = Model("Test", rooms=list(reversed(model.rooms)))
    before = model.to_dict()

    with pytest.raises(ValueError, match=f"Two different attached Zones share the identifier '{identifier}'") as error:
        convert_hb_model_to_PhxProject(model, _merge_faces=merge_faces)

    for text in ("(West_South) of HB Room 'West'", "(East_South) of HB Room 'East'", "temperature_reduction_factor"):
        assert text in str(error.value)
    assert model.to_dict() == before


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("zone_name", "Other"),
        ("zone_type", "Other"),
        ("temperature", 12.0),
        ("heat_transfer_coefficient", 1.5),
        ("heating_load_reduction_factor", 0.4),
        ("cooling_demand_reduction_factor", 0.4),
        ("cooling_load_reduction_factor", 0.4),
        ("passive_cooling_reduction_factor", 0.4),
        ("adjacent_zone_temperature_c", 12.0),
    ],
)
def test_a_difference_in_any_other_field_is_refused_and_named(field, value):
    model = _two_touching_walls_to_attached_zones("g1", 0.5)
    other = _attached_zones(model)[1].to_dict() | {field: value}
    face = next(f for f in model.rooms[1].faces if isinstance(f.boundary_condition, PhAdditionalZone))
    face.boundary_condition = PhAdditionalZone.from_dict(other)

    with pytest.raises(ValueError, match=rf"they differ in: {field}\)"):
        convert_hb_model_to_PhxProject(model)


@pytest.mark.parametrize("second_is_certified", [True, False])
def test_a_conflict_with_another_building_segment_is_refused(second_is_certified):
    model = _two_touching_walls_to_attached_zones("g1", 0.9)
    other_segment = BldgSegment()
    other_segment.is_certified = second_is_certified
    model.rooms[1].properties.ph.ph_bldg_segment = other_segment

    with pytest.raises(ValueError, match="Two different attached Zones share the identifier 'g1'"):
        convert_hb_model_to_PhxProject(model)


@pytest.mark.parametrize("identifier", ["g1", ""])
@pytest.mark.parametrize("id_nums", [(0, 0), (0, 501)])
def test_equal_attached_zones_read_from_hbjson_are_one_zone_whatever_their_id_numbers(id_nums, identifier):
    model = _two_touching_walls_to_attached_zones("g1", 0.5)
    for bc, id_num in zip(_attached_zones(model), id_nums, strict=True):
        bc.identifier = identifier
        bc.zone_id_num = id_num
    model = Model.from_dict(json.loads(json.dumps(model.to_dict())))
    assert [bc.zone_id_num for bc in _attached_zones(model)] == list(id_nums)

    project = convert_hb_model_to_PhxProject(model, _group_components=False)

    assert [z.display_name for z in project.variants[0].building.zones[1:]] == ["g1"]
    assert _attached_walls(project) == [("g1", 0.5, pytest.approx(12.0)), ("g1", 0.5, pytest.approx(18.0))]
