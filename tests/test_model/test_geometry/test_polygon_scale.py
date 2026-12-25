"""Scaling windows: the reported area follows the corners, and shared corners stay put (#420)."""

import itertools
import math
from pathlib import Path

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model import geometry
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

# -- A model whose windows share corners with each other and with their walls.
TOUCHING_WINDOWS_XML = Path(
    "tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "_multifamily_lowrise.xml"
)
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


def _window_areas(project) -> dict[int, float]:
    building = project.variants[0].building
    return {
        polygon.id_num: polygon.calculate_area()
        for component in building.wall_aperture_components
        for polygon in component.polygons
    }


def test_touching_wufi_windows_scale_to_the_size_asked_for_and_round_trip(reset_class_counters, tmp_path):
    wufi_model = WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(TOUCHING_WINDOWS_XML))
    project = convert_WUFI_XML_to_PHX_project(wufi_model)
    building = project.variants[0].building
    windows = [polygon for component in building.wall_aperture_components for polygon in component.polygons]
    assert any(
        {id(v) for v in a.vertices} & {id(v) for v in b.vertices} for a, b in itertools.combinations(windows, 2)
    ), "the fixture should have windows that share corners"
    before = _window_areas(project)
    opaque_before = [
        [(v.x, v.y, v.z) for v in polygon.vertices]
        for component in building.opaque_components
        for polygon in component.polygons
    ]
    rectangular = {polygon.id_num for polygon in windows if _is_rectangle(polygon)}

    with project.identity_scope(owner=project.variants[0].id_num):
        building.scale_all_wall_aperture_components(HALF_AREA)

    for polygon in windows:
        assert polygon.area == pytest.approx(polygon.calculate_area())
        assert polygon.calculate_area() == pytest.approx(before[polygon.id_num] / 2)
        if polygon.id_num in rectangular:
            assert _is_rectangle(polygon)
    assert [
        [(v.x, v.y, v.z) for v in polygon.vertices]
        for component in building.opaque_components
        for polygon in component.polygons
    ] == opaque_before

    # -- Both exporters check the identities before they write.
    generate_metr_json_dict(project)
    scaled_xml = tmp_path / "scaled.xml"
    scaled_xml.write_text(generate_WUFI_XML_from_object(project), encoding="utf-8")
    reread = convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(scaled_xml)))
    for polygon_id, area in _window_areas(reread).items():
        assert area == pytest.approx(before[polygon_id] / 2, rel=1e-3)
