# -*- Python Version: 3.10 -*-

"""The class of a refused model. See: https://github.com/PH-Tools/PHX/issues/497"""

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.material.opaque import EnergyMaterialVegetation
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.foundations import PhSlabOnGrade

from PHX.conversion import from_honeybee
from PHX.from_HBJSON import _bare_project, create_assemblies
from PHX.model.refusal import ModelRefusedError


def _with_two_slabs(_rooms: list[Room]) -> None:
    for area, room in enumerate(_rooms, start=1):
        slab = PhSlabOnGrade()
        slab.identifier = "slab"
        slab.floor_slab_area_m2 = area
        room.properties.ph.add_foundation(slab)


def _with_two_segments(_rooms: list[Room]) -> None:
    for name, room in zip(("one", "two"), _rooms, strict=True):
        segment = BldgSegment()
        segment.identifier, segment.display_name = "segment", name
        room.properties.ph.ph_bldg_segment = segment.as_read_only()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_with_two_slabs, "Two different Foundations share the identifier 'slab'"),
        (_with_two_segments, "Two different Building Segments share the identifier 'segment'"),
    ],
)
def test_a_live_model_that_honeybee_ph_refuses_raises_the_class_of_phx(change, reason):
    rooms = [Room.from_box(name, 4, 4, 3) for name in ("a", "b")]
    change(rooms)

    with pytest.raises(ModelRefusedError, match=reason) as refusal:
        from_honeybee(Model("m", rooms))

    assert type(refusal.value.__cause__) is ValueError


@pytest.mark.parametrize("build_layer", [create_assemblies.build_layer_from_hb_material, _bare_project._build_layer])
def test_an_unsupported_material_is_refused_with_the_error_it_was_before(build_layer):
    with pytest.raises(ModelRefusedError, match="does not support the Material type: .*EnergyMaterialVegetation") as e:
        build_layer(EnergyMaterialVegetation("green_roof"))

    assert isinstance(e.value, TypeError)
