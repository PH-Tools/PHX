"""A conversion does not change the Honeybee Model it reads."""

from __future__ import annotations

import json
from itertools import zip_longest

import pytest
from honeybee.model import Model

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model, read_hb_json_from_file
from tests.reference_exports import HBJSON


def _lines(_model: Model) -> list[str]:
    return json.dumps(_model.to_dict(), sort_keys=True, indent=1).splitlines()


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

    # -- Only the changed lines: pytest needs about 40 seconds to show the difference of two whole Models
    assert [(old, new) for old, new in zip_longest(before, _lines(model)) if old != new] == []
