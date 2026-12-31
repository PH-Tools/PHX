# -*- Python Version: 3.10 -*-

"""The opaque shading factor of each Honeybee Face reaches METr as 'shadeC' of its own polygon (#590)."""

import json

import pytest
from honeybee.aperture import Aperture
from honeybee.door import Door
from honeybee.model import Model
from honeybee_ph.bldg_segment import BldgSegment
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.conversion import from_honeybee
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.model.refusal import ModelRefusedError
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from tests.test_from_HBJSON.test_shared_segment_exposure import _box_room, _pair_faces, _wall_construction

UNSET = None
BOTH_MERGES = pytest.mark.parametrize("merge_faces", [True, False])
BOTH_GROUPS = pytest.mark.parametrize("group", [True, False])


def _rectangle(_x: float, _width: float, _z: float, _height: float) -> Face3D:
    corners = ((_x, _z), (_x + _width, _z), (_x + _width, _z + _height), (_x, _z + _height))
    return Face3D([Point3D(x, 0, z) for x, z in corners])


def _hbjson(_west: float | None, _east: float | None, _reverse: bool = False) -> dict:
    """Return a Model of two Rooms in a row, as JSON. Their south walls are A (x 0-4) and B (x 4-10), on one plane.

    A has a window, and B has an opaque door. The walls have one construction.
    """
    segment, construction = BldgSegment(), _wall_construction()
    west = _box_room("A", 0, 4, 0, 4, 0, 3, segment, construction)
    east = _box_room("B", 4, 10, 0, 4, 0, 3, segment, construction)
    faces = {f.identifier: f for f in (*west.faces, *east.faces)}
    _pair_faces(faces["A_East"], faces["B_West"], construction)

    window = Aperture("window", _rectangle(1, 2, 1, 1))
    window.properties.ph.default_monthly_shading_correction_factor = 0.7
    faces["A_South"].add_aperture(window)
    door = Door("door", _rectangle(6, 1, 0.1, 2))
    door.properties.energy.construction = _wall_construction("Door")
    faces["B_South"].add_door(door)

    for name, factor in (("A_South", _west), ("B_South", _east)):
        faces[name].properties.ph.opaque_shading_factor = factor
    rooms = [east, west] if _reverse else [west, east]
    model = Model("Test", rooms=rooms, units="Meters", tolerance=0.001, angle_tolerance=1.0)
    return json.loads(json.dumps(model.to_dict()))


def _metr(_data: dict, **_options: bool) -> dict:
    """Return the one Case of the METr JSON text made from an HBJSON."""
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(_data), **_options)
    (case,) = json.loads(generate_metr_json_text(project))["lVariant"]
    return case


def _find(_item, _key: str):
    """Return every value of a key, at any depth."""
    if isinstance(_item, dict):
        for key, value in _item.items():
            if key == _key:
                yield value
            yield from _find(value, _key)
    elif isinstance(_item, list):
        for value in _item:
            yield from _find(value, _key)


def _components(_case: dict) -> list[dict]:
    return [c for components in _find(_case, "lComponent") for c in components]


def _south_parts(_case: dict) -> dict[tuple[float, float], dict]:
    """Return the Component of each polygon on the south plane, by the polygon's (lowest, highest) x."""
    corners = {number: xyz for number, *xyz in _case["geom"]["lIDXYZ"]}
    parts = {}
    for polygon in _case["geom"]["lPoly"]:
        points = [corners[i] for i in polygon["idVert"]]
        if all(abs(y) < 1e-6 for _, y, _ in points):
            (component,) = [c for c in _components(_case) if polygon["id"] in c["idPolyC"]]
            xs = [x for x, _, _ in points]
            parts[round(min(xs), 3), round(max(xs), 3)] = component
    return parts


A, B, WINDOW, DOOR = (0, 4), (4, 10), (1, 3), (6, 7)


@BOTH_MERGES
@BOTH_GROUPS
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("west", "east"), [(UNSET, 0.0), (0.0, UNSET), (0.4, 1.0), (1.0, 0.4), (0.4, UNSET), (0.0, 0.4)]
)
def test_each_polygon_has_the_factor_of_its_own_face(west, east, reverse, group, merge_faces):
    parts = _south_parts(_metr(_hbjson(west, east, reverse), _group_components=group, _merge_faces=merge_faces))

    assert set(parts) == {A, B, WINDOW, DOOR}
    assert parts[A]["shadeC"] == (1.0 if west is UNSET else west)
    assert parts[B]["shadeC"] == (1.0 if east is UNSET else east)
    assert parts[A]["id"] != parts[B]["id"]
    assert parts[A]["idAssC"] == parts[B]["idAssC"]


@pytest.mark.parametrize(
    ("west", "east"), [(UNSET, UNSET), (0.4, 0.4), (0.0, 0.0), (0.0, -0.0), (UNSET, 1.0), (1.0, UNSET)]
)
def test_faces_with_one_effective_factor_still_merge(west, east):
    data = _hbjson(west, east)
    expected = 1.0 if west is UNSET else west

    merged = _south_parts(_metr(data, _group_components=False, _merge_faces=True))
    assert set(merged) == {(0, 10), WINDOW, DOOR}
    assert merged[0, 10]["shadeC"] == expected

    grouped = _south_parts(_metr(data, _group_components=True, _merge_faces=False))
    assert grouped[A] is not None and grouped[A]["id"] == grouped[B]["id"]
    assert grouped[A]["shadeC"] == expected


@BOTH_MERGES
@BOTH_GROUPS
@pytest.mark.parametrize(("west", "east", "shaded_part"), [(UNSET, 0.0, B), (0.4, UNSET, A)])
def test_only_the_shading_and_the_split_change(west, east, shaded_part, group, merge_faces):
    options = {"_group_components": group, "_merge_faces": merge_faces}
    plain, shaded = _metr(_hbjson(UNSET, UNSET), **options), _metr(_hbjson(west, east), **options)

    def areas(_case: dict) -> dict[tuple, float]:
        """Return the net area for each construction, zone, boundary and kind of Component."""
        totals: dict[tuple, float] = {}
        for c in _components(_case):
            key = (c["idAssC"], c["idWtC"], c["idIC"], c["idEC"], c["typeC"], c["Uph"], c["dCorShadeMC"])
            totals[key] = totals.get(key, 0.0) + c["areaC"]
        return {key: pytest.approx(area) for key, area in totals.items()}

    assert areas(shaded) == areas(plain)
    parts = _south_parts(shaded)
    assert parts[WINDOW]["dCorShadeMC"] == 0.7
    assert parts[WINDOW]["areaC"] == 2.0
    assert [parts[WINDOW][key] for key in ("shadeC", "otherShadeC", "shadeSumC")] == [1.0, 1.0, 1.0]
    # -- The door is a Component of its own, without the factor of its wall.
    assert (parts[DOOR]["areaC"], parts[DOOR]["shadeC"]) == (2.0, 1.0)
    # -- The window is still in its own wall.
    polygons = shaded["geom"]["lPoly"]
    (window_id,) = parts[WINDOW]["idPolyC"]
    (host,) = [p["id"] for p in polygons if window_id in p["idPolyI"]]
    assert host in parts[A]["idPolyC"]
    # -- Nothing but the wall itself is shaded.
    assert [c["id"] for c in _components(shaded) if c["shadeC"] != 1.0] == [parts[shaded_part]["id"]]


def test_a_model_without_the_property_exports_as_before():
    data = _hbjson(UNSET, UNSET)
    assert "opaque_shading_factor" not in json.dumps(data)

    assert {c["shadeC"] for c in _components(_metr(data))} == {1.0}


def test_a_live_model_keeps_zero():
    model = convert_hbjson_dict_to_hb_model(_hbjson(UNSET, 0.0))

    (case,) = json.loads(generate_metr_json_text(from_honeybee(model, merge_faces=True)))["lVariant"]

    assert _south_parts(case)[B]["shadeC"] == 0.0


def _face(_data: dict, _identifier: str) -> dict:
    (face,) = [f for room in _data["rooms"] for f in room["faces"] if f["identifier"] == _identifier]
    return face


@pytest.mark.parametrize("value", [-0.1, 1.1, float("nan"), float("inf"), "0.4", True])
def test_a_value_that_is_not_a_factor_is_refused_with_the_name_of_the_face(value):
    data = _hbjson(UNSET, 0.0)
    _face(data, "B_South")["properties"]["ph"]["opaque_shading_factor"] = value

    with pytest.raises(ModelRefusedError, match="'B_South'.*opaque_shading_factor.*0 to 1") as refusal:
        convert_hbjson_dict_to_hb_model(data)

    assert repr(value) in str(refusal.value)


def test_an_orphaned_face_with_an_invalid_factor_is_named():
    data = _hbjson(UNSET, UNSET)
    ph = {"type": "FacePhPropertiesAbridged", "id_num": 0, "opaque_shading_factor": -0.2}
    data["orphaned_faces"] = [{**_face(data, "B_North"), "identifier": "orphan", "properties": {"ph": ph}}]

    with pytest.raises(ModelRefusedError, match="'orphan' has the value -0.2"):
        convert_hbjson_dict_to_hb_model(data)


def test_a_factor_is_refused_if_the_model_has_no_ph_properties():
    """Honeybee would read the Model without any PH data, and the Face would get full sun."""
    data = _hbjson(UNSET, 0.0)
    del data["properties"]["ph"]

    with pytest.raises(ModelRefusedError, match="'B_South' has an opaque_shading_factor, but the Model has no 'ph'"):
        convert_hbjson_dict_to_hb_model(data)


def test_honeybee_still_reports_a_malformed_face():
    data = _hbjson(UNSET, UNSET)
    _face(data, "B_South")["properties"] = "text"

    with pytest.raises(ValueError, match="B_South"):
        convert_hbjson_dict_to_hb_model(data)
