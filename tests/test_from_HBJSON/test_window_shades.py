# -*- Python Version: 3.10 -*-

"""Each window keeps its own shade in the WUFI XML and METr JSON, also when windows share a base construction.

The same after a WUFI import, when windows share a window type. PHPP and PPP do not get the shades, and say so.
"""

import json
import logging
import xml.etree.ElementTree as ET

import pytest
from honeybee.aperture import Aperture
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.construction.window import WindowConstruction
from honeybee_energy.construction.windowshade import WindowConstructionShade
from honeybee_energy.material.glazing import EnergyWindowMaterialSimpleGlazSys
from honeybee_energy.material.shade import EnergyWindowMaterialShade
from ladybug_geometry.geometry3d import Face3D, Point3D

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.project import PhxProject
from PHX.model.shades import PhxWindowShade
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from PHX.to_PPP.ppp_builder import build_ppp_file
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_WUFI._round_trip import round_trip
from tests.test_PHPP.test_phpp_app_window_shading import _connection
from tests.test_PHPP.test_sheet_io.conftest import load_shape


def _project(_shades: list[str | None], _group_components: bool) -> PhxProject:
    """Return the project of one wall with a window for each shade name. All have one base construction.

    The windows are 1 m high, and 1 m, 2 m, 3 m... wide, so each has its own area.
    """
    base = WindowConstruction("Base", [EnergyWindowMaterialSimpleGlazSys("Glazing", 1.0, 0.5)])
    room = Room.from_box("Room", 30, 5, 3)
    wall = room[1]
    y = wall.geometry.center.y
    x = 0.5
    for width, shade in enumerate(_shades, start=1):
        points = (Point3D(x, y, 1), Point3D(x, y, 2), Point3D(x + width, y, 2), Point3D(x + width, y, 1))
        aperture = Aperture(f"Window_{width}", Face3D(points))
        aperture.properties.energy.construction = (
            WindowConstructionShade(f"With_{shade}", base, EnergyWindowMaterialShade(shade)) if shade else base
        )
        wall.add_aperture(aperture)
        x += width + 0.5
    return convert_hb_model_to_PhxProject(Model("Model", [room]), _group_components=_group_components)


def _shades_in_wufi(_project: PhxProject) -> list[str | None]:
    """Return the shade name of each window, from narrow to wide, as the WUFI XML has it."""
    root = ET.fromstring(generate_WUFI_XML_from_object(_project))
    names = {shade.findtext("IdentNr"): shade.findtext("Name") for shade in root.iter("SolarProtectionType")}
    shades = {
        int(polygon_id.text or 0): names.get(component.findtext("IdentNrSolarProtection"))
        for component in root.iter("Component")
        if component.findtext("IdentNrWindowType") != "-1"
        for polygon_id in component.iterfind("IdentNrPolygons/IdentNr")
    }
    return _from_narrow_to_wide(_project, shades)


def _shades_in_metr(_project: PhxProject) -> list[str | None]:
    """Return the shade name of each window, from narrow to wide, as the METr JSON has it."""
    data = json.loads(generate_metr_json_text(_project))
    names = {shade["id"]: shade["n"] for shade in data["lSolProt"]}
    shades = {
        polygon_id: names.get(component["idSolPC"])
        for component in data["lVariant"][0]["building"]["lComponent"]
        if component["idWtC"] != -1
        for polygon_id in component["idPolyC"]
    }
    return _from_narrow_to_wide(_project, shades)


def _from_narrow_to_wide(_project: PhxProject, _shades: dict[int, str | None]) -> list[str | None]:
    polygons = [p for aperture in _project.variants[0].building.aperture_components for p in aperture.polygons]
    return [_shades[polygon.id_num] for polygon in sorted(polygons, key=lambda p: p.area)]


@pytest.mark.parametrize("group_components", [True, False])
@pytest.mark.parametrize(
    "shades",
    [
        [None, "Blind"],
        ["Blind", None],
        ["Blind", "Screen"],
        ["Screen", "Blind", None, "Screen"],
    ],
)
def test_windows_with_one_base_construction_keep_their_own_shade(
    shades: list[str | None], group_components: bool
) -> None:
    project = _project(shades, group_components)

    assert _shades_in_wufi(project) == shades
    assert _shades_in_metr(project) == shades
    assert list(project.window_types) == ["Base"]  # -- PHPP and PPP write one frame and one glazing


def test_windows_with_the_same_shade_stay_one_component() -> None:
    project = _project(["Blind", "Blind"], True)

    assert _shades_in_wufi(project) == ["Blind", "Blind"]
    assert _shades_in_metr(project) == ["Blind", "Blind"]
    assert len(project.variants[0].building.aperture_components) == 1


def test_a_shade_set_on_the_window_type_after_conversion_reaches_the_bare_windows() -> None:
    project = _project([None, "Blind"], True)
    awning = PhxWindowShade(display_name="Awning")
    project.add_new_shade_type(awning)

    project.window_types["Base"].id_num_shade = awning.id_num

    assert _shades_in_wufi(project) == ["Awning", "Blind"]
    assert _shades_in_metr(project) == ["Awning", "Blind"]


@pytest.mark.parametrize(
    "shades",
    [[None, "Blind"], ["Blind", None], ["Blind", "Screen"], ["Blind", "Blind"]],
)
def test_windows_with_one_window_type_keep_their_own_shade_after_a_wufi_import(shades: list[str | None]) -> None:
    project = round_trip(_project(shades, True))

    assert _shades_in_wufi(project) == shades
    assert _shades_in_metr(project) == shades
    assert len(project.window_types) == 1


def _phpp_warnings(_project: PhxProject, _shape_filename: str = "EN_10_6.json") -> list[str]:
    connection = _connection()
    connection.shape = load_shape(_shape_filename)
    connection.write_project_window_shading(_project)
    return [call.args[0] for call in connection.xl.warn.call_args_list]


def _ppp_warnings(_project: PhxProject, _caplog: pytest.LogCaptureFixture) -> list[str]:
    _caplog.clear()
    with _caplog.at_level(logging.WARNING, logger="PHX.to_PPP"):
        build_ppp_file(_project)
    return [record.getMessage() for record in _caplog.records if record.name.startswith("PHX.to_PPP")]


@pytest.mark.parametrize("group_components", [True, False])
def test_phpp_and_ppp_exports_name_the_shades_they_leave_out(group_components: bool, caplog) -> None:
    project = _project(["Screen", "Blind", None, "Screen"], group_components)
    project.add_new_shade_type(PhxWindowShade(display_name="Unused"))

    for [warning] in (_phpp_warnings(project), _ppp_warnings(project, caplog)):
        assert "'Screen', 'Blind'" in warning
        assert "temporary sun protection" in warning
        assert "Unused" not in warning


@pytest.mark.parametrize("shape_filename, column", [("EN_9_7IP.json", "AH"), ("EN_10_6.json", "AJ")])
def test_the_phpp_warning_names_the_column_for_temporary_sun_protection(shape_filename: str, column: str) -> None:
    [warning] = _phpp_warnings(_project(["Blind"], True), shape_filename)
    assert f"in column {column} of worksheet 'Shading'" in warning


def test_the_ppp_warning_can_be_printed_in_any_encoding(caplog) -> None:
    project = _project(["Blind"], True)
    next(iter(project.shade_types.values())).display_name = "Blind \u906e\u9633"
    [warning] = _ppp_warnings(project, caplog)
    assert warning.isascii() and "'Blind " in warning


def test_phpp_and_ppp_exports_do_not_warn_about_a_shade_that_no_window_uses(caplog) -> None:
    project = _project([None, None], True)
    project.add_new_shade_type(PhxWindowShade(display_name="Unused"))

    assert _phpp_warnings(project) == []
    assert _ppp_warnings(project, caplog) == []
