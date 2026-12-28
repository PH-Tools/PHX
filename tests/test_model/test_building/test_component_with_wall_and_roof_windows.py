"""One WUFI window component can hold the windows of a wall and of a roof (#459)."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model import building, components

# -- Four wall windows and one skylight, in a WUFI component each.
SOURCE_XML = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml", "Multi_Room_Complete.xml")
SEVERAL_WALLS_XML = SOURCE_XML.with_name("_multifamily_lowrise.xml")
WINDOW_COMPONENT = "2"
WALL_FACTOR, ROOF_FACTOR = 0.9, 0.5


def _read_building(path: Path) -> building.PhxBuilding:
    project = convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(path)))
    return project.variants[0].building


@pytest.fixture
def separate() -> building.PhxBuilding:
    return _read_building(SOURCE_XML)


def _write_shared(_path: Path, _unlisted_id: str | None = None) -> Path:
    """Write the same model with all its windows in one component, and one window left out of its wall's list."""
    tree = ET.parse(SOURCE_XML)
    [component_list] = tree.iter("Components")
    first, *others = [c for c in component_list if c.findtext("Type") == WINDOW_COMPONENT]
    polygon_ids = first.find("IdentNrPolygons")
    for component in others:
        polygon_ids.extend(component.find("IdentNrPolygons"))
        component_list.remove(component)
    for children in tree.iter("IdentNrPolygonsInside"):
        for child in [c for c in children if c.text == _unlisted_id]:
            children.remove(child)
            children.set("count", str(len(children)))
    polygon_ids.set("count", str(len(polygon_ids)))
    component_list.set("count", str(len(component_list)))
    tree.write(_path, encoding="utf-8")
    return _path


@pytest.fixture
def shared(tmp_path) -> building.PhxBuilding:
    phx_building = _read_building(_write_shared(tmp_path / "shared.xml"))
    assert len(phx_building.aperture_components) == 1
    return phx_building


def _areas(_building: building.PhxBuilding, _hosts: list[components.PhxComponentOpaque]) -> dict[int, float]:
    """The area of each window whose polygon is a child of one of the hosts, by polygon ID."""
    child_ids = {id_num for host in _hosts for polygon in host.polygons for id_num in polygon.child_polygon_ids}
    return {p.id_num: p.area for ap in _building.aperture_components for p in ap.polygons if p.id_num in child_ids}


@pytest.mark.parametrize("walls_first", [True, False])
def test_wall_windows_and_skylights_scale_by_their_own_factor(shared, walls_first):
    wall_areas = _areas(shared, shared.above_grade_wall_components)
    roof_areas = _areas(shared, shared.roof_components)
    assert (len(wall_areas), len(roof_areas)) == (4, 1)
    scaled_walls = {id_num: area * WALL_FACTOR**2 for id_num, area in wall_areas.items()}
    scaled_roofs = {id_num: area * ROOF_FACTOR**2 for id_num, area in roof_areas.items()}

    if walls_first:
        shared.scale_all_wall_aperture_components(WALL_FACTOR)
        assert _areas(shared, shared.roof_components) == roof_areas
        shared.scale_all_roof_aperture_components(ROOF_FACTOR)
    else:
        shared.scale_all_roof_aperture_components(ROOF_FACTOR)
        assert _areas(shared, shared.above_grade_wall_components) == wall_areas
        shared.scale_all_wall_aperture_components(WALL_FACTOR)

    assert _areas(shared, shared.above_grade_wall_components) == pytest.approx(scaled_walls)
    assert _areas(shared, shared.roof_components) == pytest.approx(scaled_roofs)


@pytest.mark.parametrize(
    "area_method",
    [
        "get_total_wall_aperture_area",
        "get_total_roof_aperture_area",
        "get_total_net_wall_area",
        "get_total_net_roof_area",
    ],
)
def test_wall_and_roof_areas_do_not_depend_on_how_windows_are_grouped(separate, shared, area_method):
    assert getattr(shared, area_method)() == pytest.approx(getattr(separate, area_method)())


def test_a_window_in_two_wall_components_is_scaled_and_counted_once(separate):
    [wall] = separate.above_grade_wall_components
    area = separate.get_total_wall_aperture_area()
    same_wall = components.PhxComponentOpaque()
    same_wall.add_polygons(wall.polygons)
    same_wall.add_aperture(wall.apertures[0])
    separate.add_component(same_wall)
    assert separate.get_total_wall_aperture_area() == pytest.approx(area)

    separate.scale_all_wall_aperture_components(WALL_FACTOR)

    assert separate.get_total_wall_aperture_area() == pytest.approx(area * WALL_FACTOR**2)


def test_each_window_is_in_one_component_only():
    """In this file, 7 window components are in several walls, and 5 windows are in no wall's list."""
    phx_building = _read_building(SEVERAL_WALLS_XML)
    hosts = phx_building.opaque_components
    assert sum(len(host.apertures) for host in hosts) > len(phx_building.aperture_components)

    hosted_ids = [element.polygon.id_num for host in hosts for element in host.hosted_aperture_elements]

    assert sorted(hosted_ids) == sorted(element.polygon.id_num for element in phx_building.aperture_elements)
    assert phx_building.get_total_gross_wall_area() == pytest.approx(
        phx_building.get_total_net_wall_area() + phx_building.get_total_wall_aperture_area()
    )


def test_merged_components_keep_only_their_own_windows(shared):
    """A roof merged with a roof still leaves out the wall windows, and with the wall it has all of them."""
    [wall], [roof] = shared.above_grade_wall_components, shared.roof_components

    assert len((roof + components.PhxComponentOpaque()).hosted_aperture_elements) == 1
    assert len((components.PhxComponentOpaque() + roof).hosted_aperture_elements) == 1
    assert len((roof + wall).hosted_aperture_elements) == 5


def test_a_window_that_the_file_lists_in_no_wall_goes_with_the_walls(separate, tmp_path):
    wall_window_id = min(_areas(separate, separate.above_grade_wall_components))
    unlisted = _read_building(_write_shared(tmp_path / "unlisted.xml", str(wall_window_id)))
    assert wall_window_id not in _areas(unlisted, unlisted.opaque_components)
    wall_area, roof_area = separate.get_total_wall_aperture_area(), separate.get_total_roof_aperture_area()
    assert unlisted.get_total_wall_aperture_area() == pytest.approx(wall_area)
    assert unlisted.get_total_roof_aperture_area() == pytest.approx(roof_area)
    assert unlisted.get_total_net_wall_area() == pytest.approx(separate.get_total_net_wall_area())

    unlisted.scale_all_wall_aperture_components(WALL_FACTOR)
    unlisted.scale_all_roof_aperture_components(ROOF_FACTOR)

    assert unlisted.get_total_wall_aperture_area() == pytest.approx(wall_area * WALL_FACTOR**2)
    assert unlisted.get_total_roof_aperture_area() == pytest.approx(roof_area * ROOF_FACTOR**2)


def test_a_window_added_by_hand_without_a_child_id_still_counts(separate):
    """A model built by hand may add a window to a wall and not to the wall's polygon."""
    wall = components.PhxComponentOpaque()
    window = components.PhxComponentAperture(_host=wall)
    element = components.PhxApertureElement(_host=window)
    element.polygon = separate.aperture_elements[0].polygon
    window.add_element(element)
    wall.add_aperture(window)
    phx_building = building.PhxBuilding()
    phx_building.add_component(wall)
    area = element.area
    assert phx_building.get_total_wall_aperture_area() == wall.get_total_aperture_area() == area

    phx_building.scale_all_wall_aperture_components(WALL_FACTOR)

    assert phx_building.get_total_wall_aperture_area() == pytest.approx(area * WALL_FACTOR**2)
