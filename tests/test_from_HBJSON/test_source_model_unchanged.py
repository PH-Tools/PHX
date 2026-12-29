"""A conversion does not change the Honeybee Model it reads."""

from __future__ import annotations

import json

import pytest

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model, read_hb_json_from_file
from tests.reference_exports import HBJSON


# -- Read from a file, a Model has its own constructions and schedules, not the defaults that Honeybee shares
# -- between Models. An earlier conversion in the same process can then not hide a change.
@pytest.mark.parametrize("name", ["Multi_Room_Complete", "occupancy_scenarios/06_res_with_hallway"])
def test_the_first_conversion_of_a_model_leaves_it_unchanged(name):
    model = convert_hbjson_dict_to_hb_model(read_hb_json_from_file(HBJSON / f"{name}.hbjson"))
    before = json.dumps(model.to_dict(), sort_keys=True)

    convert_hb_model_to_PhxProject(model)

    assert json.dumps(model.to_dict(), sort_keys=True) == before
