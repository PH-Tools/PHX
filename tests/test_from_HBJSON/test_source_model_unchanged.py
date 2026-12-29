"""A conversion does not change the Honeybee Model it reads."""

from __future__ import annotations

import json
from itertools import zip_longest

import pytest
from honeybee.model import Model

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model, read_hb_json_from_file
from tests.reference_exports import HBJSON
from tests.test_from_HBJSON.test_cleanup.test_merge_faces import (
    _attached_walls,
    _two_touching_walls_to_attached_zones,
)


def _lines(_model: Model) -> list[str]:
    return json.dumps(_model.to_dict(), sort_keys=True, indent=1).splitlines()


def _changed_lines(_before: list[str], _model: Model) -> list[tuple[str | None, str | None]]:
    """Return only the changed lines: pytest needs about 40 seconds to show the difference of two whole Models."""
    return [(old, new) for old, new in zip_longest(_before, _lines(_model)) if old != new]


# -- Read from a file, a Model has its own constructions and schedules, not the defaults that Honeybee shares
# -- between Models. An earlier conversion in the same process can then not hide a change.
@pytest.mark.parametrize("name", ["Multi_Room_Complete", "occupancy_scenarios/06_res_with_hallway"])
def test_the_first_conversion_of_a_model_leaves_it_unchanged(name):
    model = convert_hbjson_dict_to_hb_model(read_hb_json_from_file(HBJSON / f"{name}.hbjson"))
    energy = model.properties.energy
    for i, item in enumerate([*energy.constructions, *energy.schedules], start=501):
        item.properties.ph.id_num = i  # -- Not 0, so that a reset to 0 is a change too
    before = _lines(model)

    convert_hb_model_to_PhxProject(model)

    assert _changed_lines(before, model) == []


@pytest.mark.parametrize(
    ("second_zone", "merge_faces", "walls"),
    [
        (("g2", 0.9), False, [("g1", 0.5, 12.0), ("g2", 0.9, 18.0)]),
        (("g2", 0.9), True, [("g1", 0.5, 12.0), ("g2", 0.9, 18.0)]),
        (("g1", 0.5), False, [("g1", 0.5, 12.0), ("g1", 0.5, 18.0)]),
        (("g1", 0.5), True, [("g1", 0.5, 30.0)]),  # -- The two walls become one
    ],
)
def test_attached_zones_leave_the_source_boundary_conditions_unchanged(second_zone, merge_faces, walls):
    model = _two_touching_walls_to_attached_zones(*second_zone)
    for room in model.rooms:
        next(f for f in room.faces if f.identifier.endswith("_South")).boundary_condition.zone_id_num = 501
    before = _lines(model)

    project = convert_hb_model_to_PhxProject(model, _group_components=False, _merge_faces=merge_faces)

    assert _changed_lines(before, model) == []
    assert _attached_walls(project) == [(name, factor, pytest.approx(area)) for name, factor, area in walls]
