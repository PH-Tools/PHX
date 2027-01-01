# -*- Python Version: 3.10 -*-

"""The class of a refused model. See: https://github.com/PH-Tools/PHX/issues/497"""

import json
import pathlib

import pytest
from honeybee.aperture import Aperture
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.material.opaque import EnergyMaterialVegetation
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.foundations import PhSlabOnGrade
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.conversion import from_honeybee
from PHX.from_HBJSON import _bare_project, create_assemblies, create_geometry, read_HBJSON_file
from PHX.model.refusal import ModelRefusedError

MODEL_WITH_SPACES = pathlib.Path("tests", "test_xl_replay", "fixtures", "Multi_Room_Apertures.hbjson")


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


def test_a_live_model_in_feet_with_a_space_face_that_cannot_be_built_is_refused():
    hbjson = json.loads(MODEL_WITH_SPACES.read_text(encoding="utf-8"))
    hbjson["units"] = "Feet"
    hbjson["rooms"][0]["properties"]["ph"]["spaces"][0]["volumes"][0]["geometry"][0]["boundary"] = []

    with pytest.raises(ModelRefusedError, match="The geometry of SpaceVolume"):
        from_honeybee(Model.from_dict(hbjson))


def test_an_aperture_with_three_corners_is_refused():
    corners = [Point3D(0, 0, 0), Point3D(1, 0, 0), Point3D(0, 0, 1)]

    with pytest.raises(ModelRefusedError, match="Only 3 vertices"):
        create_geometry.create_PhxPolygonRectangular_from_hb_Face(Aperture("triangle", Face3D(corners)))


def test_a_file_that_is_no_model_is_refused(tmp_path):
    (tmp_path / "room.hbjson").write_text('{"type": "Room"}')

    with pytest.raises(ModelRefusedError, match="object of type: Room"):
        read_HBJSON_file.read_hb_json_from_file(tmp_path / "room.hbjson")


def test_a_space_with_a_quantity_saved_as_text_is_refused():
    hbjson = json.loads(MODEL_WITH_SPACES.read_text(encoding="utf-8"))
    space = hbjson["rooms"][0]["properties"]["ph"]["spaces"][0]
    space.update(number="01", name="Study", quantity="2")

    with pytest.raises(ModelRefusedError, match="Space '01-Study'.*quantity"):
        from_honeybee(Model.from_dict(hbjson))
