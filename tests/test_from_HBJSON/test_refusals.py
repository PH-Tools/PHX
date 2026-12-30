# -*- Python Version: 3.10 -*-

"""The class of a refused model. See: https://github.com/PH-Tools/PHX/issues/497"""

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph.foundations import PhSlabOnGrade

from PHX.conversion import from_honeybee
from PHX.model.refusal import ModelRefusedError, UnsupportedMaterialError


def test_a_live_model_that_honeybee_ph_refuses_raises_the_class_of_phx():
    rooms = [Room.from_box(name, 4, 4, 3) for name in ("a", "b")]
    for area, room in enumerate(rooms, start=1):
        slab = PhSlabOnGrade()
        slab.identifier = "slab"
        slab.floor_slab_area_m2 = area
        room.properties.ph.add_foundation(slab)

    with pytest.raises(ModelRefusedError, match="Two different Foundations share the identifier 'slab'") as refusal:
        from_honeybee(Model("m", rooms))

    assert type(refusal.value.__cause__) is ValueError


@pytest.mark.parametrize("caught_before", [ValueError, TypeError])
def test_an_unsupported_material_is_also_the_error_it_was_before(caught_before):
    with pytest.raises(caught_before, match="does not support the Material type: '<class 'int'>'"):
        raise UnsupportedMaterialError(1)
