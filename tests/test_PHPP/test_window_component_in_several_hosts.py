"""The PHPP and PPP exports of a WUFI window component with windows in several walls or roofs (#461)."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.phx_schemas import _give_each_window_one_host
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model.building import PhxZone
from PHX.model.components import PhxComponentOpaque
from PHX.model.enums.building import ComponentExposureExterior, ZoneType
from PHX.model.geometry import PhxPolygon
from PHX.model.project import PhxProject
from PHX.PHPP.phpp_app import PHPPConnection, _find_host_surface
from PHX.to_PPP.ppp_builder import build_ppp_file
from PHX.to_PPP.ppp_schemas import exported_window_elements
from PHX.xl.xl_app import XLConnection
from tests.test_model.test_building.test_component_with_wall_and_roof_windows import (
    SEVERAL_WALLS_XML,
    SOURCE_XML,
    _write_shared,
)
from tests.test_PHPP.private_templates import load_fake_workbook, template_path
from tests.test_PHPP.test_phpp_app_window_types import _connection
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

SOURCE_HBJSON = SOURCE_XML.parents[1] / "hbjson" / "Multi_Room_Complete.hbjson"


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


def _window_rows_written(_project: PhxProject) -> list[tuple[str, str, float, float]]:
    """The name, host surface, width and height that the PHPP export writes for each window."""
    connection = _connection()
    connection.write_project_window_surfaces(_project)

    inputs = connection.shape.WINDOWS.window_rows.inputs
    columns = [getattr(inputs, name).column for name in ("description", "host", "width", "height")]
    rows = []
    for window_row in connection.windows.write_windows.call_args.args[0]:
        sheet = FakeXLFramework(["Windows"]).books.active.sheets["Windows"]
        for item in window_row.create_xl_items("Windows", 20):
            sheet.range(item.xl_range).value = item.write_value
        rows.append(tuple(sheet.range(f"{column}20").value for column in columns))
    return sorted(rows)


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


def _place(_polygon: PhxPolygon) -> tuple[float, float, float]:
    return tuple(round(value, 3) for value in (_polygon.center.x, _polygon.center.y, _polygon.center.z))


def _expected_windows(_project: PhxProject) -> list[tuple[int, int, float, float]]:
    """The window and host IDs of the WUFI model, with the size of the window in the same place of its HBJSON file."""
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(SOURCE_HBJSON))
    source = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)
    sizes = {_place(e.polygon): (e.width, e.height) for e in source.variants[0].building.aperture_elements}
    places = {e.polygon.id_num: _place(e.polygon) for e in _project.variants[0].building.aperture_elements}
    assert sorted(places.values()) == sorted(sizes)  # -- each window of the HBJSON file is in the WUFI file, once
    return [(window_id, host_id, *sizes[places[window_id]]) for window_id, host_id in _phpp_hosts(_project)]


def test_each_phpp_window_row_has_its_own_host_surface_and_size(separate, tmp_path):
    expected = _expected_windows(separate)
    assert len({round(width, 3) for *_, width, _ in expected}) > 1

    for project in (separate, _read_project(_write_shared(tmp_path / "shared.xml"))):
        rows = sorted(
            (int(name.strip("'")), int(host.split("-")[1]), *size)
            for name, host, *size in _window_rows_written(project)
        )

        assert rows == [pytest.approx(window, abs=1e-6) for window in expected]


def test_each_ppp_window_has_its_own_size(separate, tmp_path):
    expected = {window_id: size for window_id, _, *size in _expected_windows(separate)}

    for project in (separate, _read_project(_write_shared(tmp_path / "shared.xml"))):
        sections = {section.name: section.values for section in build_ppp_file(project).sections}
        window_ids = [element.polygon.id_num for element, _ in exported_window_elements(project.variants[0])]
        for i, window_id in enumerate(window_ids):
            size = [float(sections[f"Fenster_Rohbaumasze_{side}"][i]) for side in ("Breite", "Hoehe")]
            assert size == pytest.approx(expected[window_id], abs=2e-6)


def test_a_wufi_model_is_exported_to_the_blank_phpp(tmp_path):
    shape_filename = "EN_10_6.json"
    template = template_path(shape_filename)
    if not template.exists():
        pytest.skip(f"licensed workbook absent: {template}")
    workbook = load_fake_workbook(template, {"Data"} | {worksheet.name for _, worksheet in load_shape(shape_filename)})
    phpp = PHPPConnection(XLConnection(xl_framework=workbook))

    project = _read_project(_write_shared(tmp_path / "shared.xml"))

    write_phx_project_to_phpp(phpp, project)

    host_column = phpp.shape.WINDOWS.window_rows.inputs.host.column
    cells = workbook.written_state()[phpp.shape.WINDOWS.name]
    hosts = [value for address, value in cells.items() if re.fullmatch(rf"{host_column}\d+", address)]
    assert sorted(int(host.split("-")[1]) for host in hosts) == sorted(host for _, host in _phpp_hosts(project))


def test_only_the_window_whose_host_faces_an_attached_zone_is_reported(tmp_path):
    project = _read_project(_write_shared(tmp_path / "shared.xml"))
    building = project.variants[0].building
    zone = PhxZone(display_name="Attic", zone_type=ZoneType.ATTACHED)
    zone.id_num = 99
    building.add_zone(zone)
    roof = next(c for c in building.opaque_components if c.is_roof and c.hosted_aperture_elements)
    roof.exposure_exterior = ComponentExposureExterior(zone.id_num)
    connection = _connection()

    connection._warn_windows_to_attached_zones(project, connection._windows_in_worksheet_order(project)[0])

    [skylight] = roof.hosted_aperture_elements
    [call] = connection.xl.warn.call_args_list
    assert f": 1 windows face an attached Zone: '{skylight.polygon.display_name}'. " in call.args[0]
