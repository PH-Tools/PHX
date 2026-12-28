"""The PHPP and PPP exports of a WUFI window component with windows in several walls or roofs (#461)."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.phx_schemas import _give_each_window_one_host
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model.components import PhxComponentOpaque
from PHX.model.enums.building import ComponentExposureExterior
from PHX.model.project import PhxProject
from PHX.PHPP.phpp_app import _find_host_surface
from PHX.to_PPP.ppp_builder import build_ppp_file
from PHX.to_PPP.ppp_schemas import exported_window_elements
from tests.test_model.test_building.test_component_with_wall_and_roof_windows import (
    SEVERAL_WALLS_XML,
    SOURCE_XML,
    _write_shared,
)
from tests.test_PHPP.test_phpp_app_window_types import _connection


def _read_project(_path: Path) -> PhxProject:
    return convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(_path)))


def _ppp_hosts(_project: PhxProject) -> list[tuple[int, int]]:
    """The polygon ID of each window in the PPP window table, with the ID of its host Component."""
    return sorted(
        (element.polygon.id_num, host.id_num) for element, host in exported_window_elements(_project.variants[0])
    )


def _phpp_hosts(_project: PhxProject) -> list[tuple[int, int]]:
    """The polygon ID of each window on the PHPP 'Windows' worksheet, with the ID of its host surface."""
    windows, without_host = _connection()._windows_in_worksheet_order(_project)
    assert without_host == []
    return sorted((window.polygon.id_num, window.host_surface.id_num) for window in windows)


@pytest.fixture
def separate() -> PhxProject:
    """Four wall windows and one skylight, in a WUFI component each."""
    return _read_project(SOURCE_XML)


@pytest.mark.parametrize("hosts_in_export", [_ppp_hosts, _phpp_hosts])
def test_each_window_is_exported_once_with_its_own_host(separate, tmp_path, hosts_in_export):
    shared = _read_project(_write_shared(tmp_path / "shared.xml"))
    assert len(shared.variants[0].building.aperture_components) == 1

    assert len(hosts_in_export(separate)) == 5
    assert hosts_in_export(shared) == hosts_in_export(separate)


def test_the_ppp_file_has_the_same_window_hosts_as_with_separate_components(separate, tmp_path):
    shared = _read_project(_write_shared(tmp_path / "shared.xml"))

    [hosts], [expected] = (
        [section.values for section in build_ppp_file(project).sections if section.name == "Fenster_eingebaut"]
        for project in (shared, separate)
    )

    assert len([host for host in expected if host]) == 5
    assert sorted(hosts) == sorted(expected)


@pytest.mark.parametrize("hosts_in_export", [_ppp_hosts, _phpp_hosts])
def test_a_wall_window_that_no_polygon_lists_keeps_its_wall(separate, tmp_path, hosts_in_export):
    [wall] = separate.variants[0].building.above_grade_wall_components
    for window in wall.hosted_aperture_elements:
        path = _write_shared(tmp_path / "unlisted.xml", str(window.polygon.id_num))

        assert hosts_in_export(_read_project(path)) == hosts_in_export(separate)


def test_phpp_leaves_out_and_names_a_window_that_is_in_the_plane_of_no_surface(separate):
    [roof] = separate.variants[0].building.roof_components
    [skylight] = roof.hosted_aperture_elements
    [surface] = roof.polygons
    surface.child_polygon_ids.remove(skylight.polygon.id_num)
    for vertex in skylight.polygon.vertices:
        vertex.z += 1.0
    connection = _connection()

    connection.write_project_window_surfaces(separate)

    rows = connection.windows.write_windows.call_args.args[0]
    assert len(rows) == 4
    assert skylight.polygon.id_num not in [row.phx_polygon.id_num for row in rows]
    (warning,) = connection.xl.warn.call_args.args
    assert f"'{skylight.polygon.display_name}'" in warning


def test_a_window_that_an_inner_partition_and_a_wall_list_is_in_the_wall(separate):
    phx_building = separate.variants[0].building
    [wall] = phx_building.above_grade_wall_components
    window = wall.apertures[0].elements[0]
    partition = PhxComponentOpaque()
    partition.exposure_exterior = ComponentExposureExterior(partition.exposure_interior)
    partition.add_polygons(wall.polygons)
    partition.add_aperture(window.host)
    assert partition.is_inner_partition

    _give_each_window_one_host(window.host, [partition, wall])

    assert window not in partition.hosted_aperture_elements
    assert window in wall.hosted_aperture_elements


def test_an_unlisted_window_gets_the_surface_it_lies_in_and_not_the_one_with_the_nearest_center():
    """For some windows in this file, the center of a neighbouring surface is nearer than the center of their own."""
    project = _read_project(SEVERAL_WALLS_XML)
    components = project.variants[0].building.opaque_components
    surfaces = {
        child_id: surface
        for component in components
        for surface in component.polygons
        for child_id in surface.child_polygon_ids
    }
    listed = [
        (component, window.polygon, surfaces[window.polygon.id_num])
        for component in components
        for window in component.hosted_aperture_elements
        if window.polygon.id_num in surfaces
    ]
    for surface in surfaces.values():
        surface.child_polygon_ids = []

    assert len(listed) > 600
    assert all(_find_host_surface(component, window) is surface for component, window, surface in listed)


@pytest.mark.parametrize("hosts_in_export", [_ppp_hosts, _phpp_hosts])
def test_a_window_that_a_wall_and_a_roof_list_is_exported_once(tmp_path, hosts_in_export):
    path = _write_shared(tmp_path / "shared.xml")
    tree = ET.parse(path)
    wall_children, roof_children = [c for c in tree.iter("IdentNrPolygonsInside") if len(c)][:2]
    ET.SubElement(roof_children, "IdentNr", index="1").text = wall_children[0].text
    roof_children.set("count", str(len(roof_children)))
    tree.write(path, encoding="utf-8")

    assert len({window_id for window_id, _ in hosts_in_export(_read_project(path))}) == 5
    assert len(hosts_in_export(_read_project(path))) == 5


def test_a_file_with_windows_that_no_wall_lists_is_exported_with_each_window_once():
    project = _read_project(SEVERAL_WALLS_XML)
    window_ids = sorted(element.polygon.id_num for element in project.variants[0].building.aperture_elements)

    assert [window_id for window_id, _ in _ppp_hosts(project)] == window_ids
    windows, without_host = _connection(_surface_rows=10_000)._windows_in_worksheet_order(project)
    assert without_host == []
    assert len(windows) == sum(len(variant.building.aperture_elements) for variant in project.variants)
