"""Scaling windows: the reported area follows the corners, and shared corners stay put (#420)."""

import math
from collections import Counter
from pathlib import Path

import pytest

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model, read_hb_json_from_file
from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model import geometry
from PHX.model.identity import identity_scope
from PHX.model.identity_validation import validate_project_identities
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

REFERENCE_FILES = Path("tests", "reference_files", "from_grasshopper_tests")
# -- A model whose windows share corners with each other and with their walls.
TOUCHING_WINDOWS_XML = REFERENCE_FILES / "wufi_xml" / "_multifamily_lowrise.xml"
SKYLIGHT_XML = REFERENCE_FILES / "wufi_xml" / "Multi_Room_Complete.xml"
SKYLIGHT_HBJSON = REFERENCE_FILES / "hbjson" / "Multi_Room_Complete.hbjson"
HALF_AREA = math.sqrt(0.5)


def _square(size: float) -> geometry.PhxPolygon:
    polygon = geometry.PhxPolygon(
        "square",
        None,
        None,
        geometry.PhxVector(0, 0, 1),
        geometry.PhxPlane(
            geometry.PhxVector(0, 0, 1),
            geometry.PhxVertix(0, 0, 0),
            geometry.PhxVector(1, 0, 0),
            geometry.PhxVector(0, 1, 0),
        ),
    )
    for x, y in ((0, 0), (0, size), (size, size), (size, 0)):
        polygon.add_vertix(geometry.PhxVertix(x, y, 0))
    return polygon


def test_scaled_polygon_reports_the_area_of_its_corners(reset_class_counters):
    polygon = _square(2.0)
    assert polygon.area == pytest.approx(4.0)  # -- kept from here on

    polygon.scale(HALF_AREA)

    assert polygon.area == pytest.approx(polygon.calculate_area())
    assert polygon.area == pytest.approx(2.0)


def test_set_vertex_forgets_the_kept_area_and_center(reset_class_counters):
    polygon = _square(1.0)
    assert polygon.area == pytest.approx(1.0)
    assert polygon.center.x == pytest.approx(0.5)

    polygon.set_vertex(geometry.PhxVertix(2, 0, 0), 3)

    assert polygon.area == pytest.approx(polygon.calculate_area())
    assert polygon.center.x == pytest.approx(polygon.calculate_center().x)


def test_scaling_leaves_a_shared_corner_where_it_is(reset_class_counters):
    left, right = _square(1.0), _square(1.0)
    for polygon_vertex in right.vertices:
        polygon_vertex.x += 1.0
    # -- The two squares share their common edge, as the WUFI importer builds them.
    right.set_vertex(left.vertices[2], 1)
    right.set_vertex(left.vertices[3], 0)
    shared = [(v.x, v.y, v.z) for v in left.vertices[2:]]

    left.scale(HALF_AREA)

    assert [(v.x, v.y, v.z) for v in right.vertices[:2]] == [shared[1], shared[0]]
    assert right.area == pytest.approx(1.0)
    assert left.area == pytest.approx(0.5)


def _is_rectangle(polygon: geometry.PhxPolygon) -> bool:
    corners = polygon.vertices
    for i in range(len(corners)):
        before = geometry.PhxVector.from_2_points(corners[i - 1], corners[i])
        after = geometry.PhxVector.from_2_points(corners[i], corners[(i + 1) % len(corners)])
        if abs(before.dot(after)) > 1e-6:
            return False
    return True


def _read_wufi_xml(path: Path) -> PhxProject:
    return convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(path)))


def _read_hbjson(path: Path) -> PhxProject:
    return convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(read_hb_json_from_file(path)))


def _windows(project: PhxProject) -> dict[tuple[int, int], geometry.PhxPolygon]:
    """The polygon of every wall window and skylight, by the ID of its variant and its own."""
    return {
        (variant.id_num, polygon.id_num): polygon
        for variant in project.variants
        for component in variant.building.wall_aperture_components + variant.building.roof_aperture_components
        for polygon in component.polygons
    }


def _opaque_corners(project: PhxProject) -> list[tuple[float, float, float]]:
    return [
        (v.x, v.y, v.z)
        for variant in project.variants
        for component in variant.building.opaque_components
        for polygon in component.polygons
        for v in polygon.vertices
    ]


def _scale_all_windows(project: PhxProject) -> None:
    """Halve the area of every window as PH_Baseliner does: with no identity scope."""
    for variant in project.variants:
        variant.building.scale_all_wall_aperture_components(HALF_AREA)
        variant.building.scale_all_roof_aperture_components(HALF_AREA)


def test_touching_rectangular_windows_scale_to_the_size_asked_for(reset_class_counters):
    # -- The HBJSON route: rectangular polygons, whose shared corners are welded.
    corner = {(x, y): geometry.PhxVertix(x, y, 0) for x in (0, 1, 2) for y in (0, 1)}
    windows = []
    for x in (0, 1):
        window = geometry.PhxPolygonRectangular("window", None, None, geometry.PhxVector(0, 0, 1), _square(1.0).plane)
        for index, key in enumerate(((x, 1), (x, 0), (x + 1, 0), (x + 1, 1))):
            window.set_vertex(corner[key], index)
        windows.append(window)

    for window in windows:
        window.scale(HALF_AREA)

    for window in windows:
        assert window.area == pytest.approx(0.5)
        assert window.calculate_area() == pytest.approx(0.5)
        assert _is_rectangle(window)


@pytest.mark.parametrize(
    "read, path",
    [(_read_wufi_xml, TOUCHING_WINDOWS_XML), (_read_wufi_xml, SKYLIGHT_XML), (_read_hbjson, SKYLIGHT_HBJSON)],
    ids=["wufi-touching-windows", "wufi-skylight", "hbjson-skylight"],
)
def test_scaled_windows_have_the_size_asked_for_and_round_trip(reset_class_counters, monkeypatch, tmp_path, read, path):
    project = read(path)
    windows = _windows(project)
    areas = {key: polygon.area for key, polygon in windows.items()}
    rectangular = {key for key, polygon in windows.items() if _is_rectangle(polygon)}
    opaque_corners = _opaque_corners(project)

    # -- Reading the areas above raised the class counter past the project's own numbers. It must not matter.
    monkeypatch.setattr(geometry.PhxVertix, "_count", 0)
    _scale_all_windows(project)

    for key, polygon in windows.items():
        assert polygon.area == pytest.approx(polygon.calculate_area())
        assert polygon.area == pytest.approx(areas[key] / 2)
        if key in rectangular:
            assert _is_rectangle(polygon)
    assert _opaque_corners(project) == opaque_corners

    # -- Both exporters check the identities before they write.
    generate_metr_json_dict(project)
    scaled_xml = tmp_path / "scaled.xml"
    scaled_xml.write_text(generate_WUFI_XML_from_object(project), encoding="utf-8")
    reread = {key: polygon.area for key, polygon in _windows(_read_wufi_xml(scaled_xml)).items()}
    assert reread == pytest.approx({key: area / 2 for key, area in areas.items()}, rel=1e-3)


def test_the_touching_windows_model_has_windows_that_share_corners(reset_class_counters):
    windows = _windows(_read_wufi_xml(TOUCHING_WINDOWS_XML))
    users = Counter(id(vertex) for polygon in windows.values() for vertex in polygon.vertices)
    assert max(users.values()) > 1


def test_scaling_one_component_needs_no_identity_scope(reset_class_counters, monkeypatch):
    project = _read_wufi_xml(TOUCHING_WINDOWS_XML)
    monkeypatch.setattr(geometry.PhxVertix, "_count", 0)

    project.variants[0].building.wall_aperture_components[0].scale(HALF_AREA)

    validate_project_identities(project, "wufi")


def test_a_polygon_added_after_the_conversion_is_numbered_by_the_project(reset_class_counters, monkeypatch):
    project = _read_wufi_xml(SKYLIGHT_XML)
    variant = project.variants[0]
    used = {vertex.id_num for vertex in variant.graphics3D.vertices}
    with project.identity_scope(owner=variant.id_num):
        polygon = _square(1.0)
    used.update(polygon.vertices_id_numbers)
    # -- A corner numbered by the class counter would now repeat a number in use.
    monkeypatch.setattr(geometry.PhxVertix, "_count", min(used) - 1)

    polygon.scale(HALF_AREA)
    with project.identity_scope(owner=variant.id_num):
        later_corner = geometry.PhxVertix()

    assert used.isdisjoint(polygon.vertices_id_numbers)
    assert later_corner.id_num not in used.union(polygon.vertices_id_numbers)


def test_scaling_takes_no_identity_from_another_project(reset_class_counters):
    with identity_scope():
        polygon = _square(1.0)

    with identity_scope() as other_project:
        polygon.scale(HALF_AREA)

    assert other_project.snapshot() == {}


def test_a_polygon_of_no_project_is_numbered_by_the_active_scope(reset_class_counters):
    polygon = _square(1.0)

    with identity_scope():
        used = {geometry.PhxVertix().id_num for _ in range(8)}
        polygon.scale(HALF_AREA)
        later_corner = geometry.PhxVertix()

    assert used.isdisjoint(polygon.vertices_id_numbers)
    assert later_corner.id_num not in used.union(polygon.vertices_id_numbers)


def test_rectangle_scales_about_its_new_center_after_its_corners_change(reset_class_counters):
    rectangle = geometry.PhxPolygonRectangular("window", None, None, geometry.PhxVector(0, 0, 1), _square(1.0).plane)
    for x in (0, 1):  # -- The second pass moves the rectangle 1 m, after its center was read.
        for index, (dx, y) in enumerate(((0, 1), (0, 0), (1, 0), (1, 1))):
            rectangle.set_vertex(geometry.PhxVertix(x + dx, y, 0), index)
        assert rectangle.center.x == pytest.approx(x + 0.5)

    rectangle.scale(0.5)

    assert sorted({vertex.x for vertex in rectangle.vertices}) == pytest.approx([1.25, 1.75])
