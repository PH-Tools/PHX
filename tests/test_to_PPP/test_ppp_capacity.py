# -*- Python Version: 3.10 -*-

"""A PPP table has a fixed size, so a model that does not fit is refused before the file is written.

See: https://github.com/PH-Tools/PHX/issues/327 and https://github.com/PH-Tools/PHX/issues/347
"""

import json
import pathlib
import sys
from collections.abc import Callable

import pytest

from PHX import hbjson_to_ppp, run
from PHX.model.building import PhxZone
from PHX.model.components import (
    PhxApertureElement,
    PhxComponentAperture,
    PhxComponentOpaque,
    PhxComponentThermalBridge,
)
from PHX.model.constructions import PhxConstructionOpaque, PhxConstructionWindow
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_PPP.ppp_builder import PppCapacityError, build_ppp_file

REPO_ROOT = pathlib.Path(__file__).parents[2]
SINGLE_ZONE_HBJSON = REPO_ROOT / "tests" / "test_xl_replay" / "fixtures" / "Single_Zone.hbjson"


def _project() -> PhxProject:
    return PhxProject(variants=[PhxVariant()])


def _add_surfaces(_project: PhxProject, _count: int) -> None:
    for i in range(1, _count + 1):
        surface = PhxComponentOpaque()
        surface.display_name = f"Item {i:03d}"
        _project.variants[0].building.add_component(surface)


def _add_thermal_bridges(_project: PhxProject, _count: int) -> None:
    zone = PhxZone()
    _project.variants[0].building.add_zone(zone)
    for i in range(1, _count + 1):
        thermal_bridge = PhxComponentThermalBridge()
        thermal_bridge.identifier = thermal_bridge.display_name = f"Item {i:03d}"
        zone.add_thermal_bridge(thermal_bridge)


def _add_windows(_project: PhxProject, _count: int) -> None:
    host = PhxComponentOpaque()
    _project.variants[0].building.add_component(host)
    aperture = PhxComponentAperture(host)
    host.apertures.append(aperture)
    for i in range(1, _count + 1):
        element = PhxApertureElement(aperture)
        element.display_name = f"Item {i:03d}"
        aperture.add_element(element)


def _add_assemblies(_project: PhxProject, _count: int) -> None:
    for i in range(1, _count + 1):
        _project.add_assembly_type(PhxConstructionOpaque(display_name=f"Item {i:03d}"))


def _add_glazing_types(_project: PhxProject, _count: int) -> None:
    for i in range(1, _count + 1):
        window_type = PhxConstructionWindow()
        window_type.glazing_type_display_name = f"Item {i:03d}"
        _project.add_new_window_type(window_type)


def _add_frame_types(_project: PhxProject, _count: int) -> None:
    for i in range(1, _count + 1):
        window_type = PhxConstructionWindow()
        window_type.frame_type_display_name = f"Item {i:03d}"
        _project.add_new_window_type(window_type)


# -- (add the items, usable limit, name in the message, the section with one name per item, values per row)
TABLES = [
    pytest.param(_add_surfaces, 99, "surfaces", "Flaechen_Flaecheneingabe_Bauteil_Bezeichnung", 1, id="surfaces"),
    pytest.param(
        _add_thermal_bridges, 99, "Thermal Bridges", "Flaechen_Waermebrueckeneingabe_Bezeichnung", 1, id="bridges"
    ),
    pytest.param(_add_windows, 151, "windows", "Fenster_Bezeichnung_Pos", 1, id="windows"),
    pytest.param(_add_assemblies, 17, "Assemblies", "Komponenten_user_Bauteilaufbauten", 4, id="assemblies"),
    pytest.param(_add_glazing_types, 99, "glazing types", "Komponenten_user_Verglasung", 3, id="glazing-types"),
    pytest.param(_add_frame_types, 99, "frame types", "Komponenten_user_Fensterrahmen", 44, id="frame-types"),
]
AddItems = Callable[[PhxProject, int], None]


@pytest.mark.parametrize("below_limit", [1, 0], ids=["one-under", "at-the-limit"])
@pytest.mark.parametrize(("add_items", "limit", "label", "section_name", "cols"), TABLES)
def test_a_table_up_to_its_limit_keeps_every_name(
    add_items: AddItems, limit: int, label: str, section_name: str, cols: int, below_limit: int
) -> None:
    project = _project()
    count = limit - below_limit
    add_items(project, count)

    ppp_file = build_ppp_file(project)

    [section] = [s for s in ppp_file.sections if s.name == section_name]
    assert len(section.values) == section.rows * section.cols
    # -- Read the names from the lines of the file, where the end marker has replaced the last value.
    lines = ppp_file.to_lines()
    start = lines.index(section.to_lines()[0]) + 1
    names = lines[start : start + len(section.values)][::cols]
    assert names[:count] == [f"Item {i:03d}" for i in range(1, count + 1)]
    assert not any(name.startswith("Item") for name in names[count:])


@pytest.mark.parametrize(("add_items", "limit", "label", "section_name", "cols"), TABLES)
def test_one_item_over_the_limit_is_refused(
    add_items: AddItems, limit: int, label: str, section_name: str, cols: int
) -> None:
    project = _project()
    add_items(project, limit + 1)

    with pytest.raises(PppCapacityError) as error:
        build_ppp_file(project)

    assert f"{limit + 1} {label} (limit {limit})" in str(error.value)
    assert str(error.value).count("(limit ") == 1


def test_one_error_names_every_table_that_does_not_fit() -> None:
    project = _project()
    _add_surfaces(project, 120)
    _add_thermal_bridges(project, 99)
    _add_assemblies(project, 18)

    with pytest.raises(PppCapacityError) as error:
        build_ppp_file(project)

    assert str(error.value) == (
        "The model does not fit in a PPP file: 120 surfaces (limit 99), 18 Assemblies (limit 17). "
        "No PPP file was written. Please combine or remove items in the model, then export again."
    )


def test_an_assembly_held_under_two_keys_is_written_once() -> None:
    project = _project()
    _add_assemblies(project, 17)
    [first, *_] = project.assembly_types.values()
    project.add_assembly_type(first, "another key")

    [section] = [s for s in build_ppp_file(project).sections if s.name == "Komponenten_user_Bauteilaufbauten"]

    assert section.values[::4] == [f"Item {i:03d}" for i in range(1, 18)]


def test_two_assemblies_with_one_identifier_keep_their_own_rows() -> None:
    project = _project()
    _add_assemblies(project, 2)
    first, second = project.assembly_types.values()
    second.identifier = first.identifier
    for assembly in (first, second):
        surface = PhxComponentOpaque()
        surface.display_name = assembly.display_name
        surface.set_assembly_type(assembly)
        project.variants[0].building.add_component(surface)

    sections = {s.name: s.values for s in build_ppp_file(project).sections}

    assert sections["Flaechen_Flaecheneingabe_Bauteilaufbau"][:2] == ["83ud-Item 001", "84ud-Item 002"]
    assert sections["Komponenten_user_Bauteilaufbauten"][:8:4] == ["Item 001", "Item 002"]


def test_window_types_that_share_a_glazing_and_a_frame_count_once() -> None:
    project = _project()
    for i in range(120):
        window_type = PhxConstructionWindow(display_name=f"Window type {i}")
        window_type.glazing_type_display_name = "Shared glazing"
        window_type.frame_type_display_name = "Shared frame"
        project.add_new_window_type(window_type)

    assert build_ppp_file(project)


# -----------------------------------------------------------------------------
# -- The command-line export, as 'PHX.run' starts it for the Grasshopper component


@pytest.fixture
def too_large_hbjson(tmp_path) -> pathlib.Path:
    """A model of 17 separate boxes with 6 surfaces each."""
    model = json.loads(SINGLE_ZONE_HBJSON.read_text())
    [room] = model["rooms"]
    del room["properties"]["energy"]["hvac"]  # -- its name holds the name of the room
    text = json.dumps(room)
    model["rooms"] = [json.loads(text.replace(room["identifier"], f"{room['identifier']}_{i}")) for i in range(17)]
    path = tmp_path / "too_large.hbjson"
    path.write_text(json.dumps(model))
    return path


def test_the_command_line_export_writes_a_model_that_fits(tmp_path) -> None:
    hbjson_to_ppp.main(["hbjson_to_ppp.py", str(SINGLE_ZONE_HBJSON), "fits", str(tmp_path)])

    assert "Flaechen_Flaecheneingabe_Bauteil_Bezeichnung" in (tmp_path / "fits.ppp").read_text("utf-16-le")


def test_a_refused_export_writes_no_file_and_exits_with_the_message(too_large_hbjson, tmp_path) -> None:
    with pytest.raises(SystemExit, match=r"^The model does not fit in a PPP file: 102 surfaces \(limit 99\)\."):
        hbjson_to_ppp.main(["hbjson_to_ppp.py", str(too_large_hbjson), "refused", str(tmp_path)])

    assert not (tmp_path / "refused.ppp").exists()


def test_the_grasshopper_component_gets_the_message_without_a_traceback(
    too_large_hbjson, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("PYTHONPATH", str(REPO_ROOT))
    script = str(REPO_ROOT / "PHX" / "hbjson_to_ppp.py")

    with pytest.raises(Exception, match=r"The model does not fit in a PPP file: 102 surfaces") as error:
        run._run_subprocess([sys.executable, script, str(too_large_hbjson), "refused", str(tmp_path)])

    assert "Traceback" not in str(error.value)
    assert not (tmp_path / "refused.ppp").exists()


def _run_child(_exit_code: int) -> tuple[bytes, bytes]:
    code = (
        f"import sys; print('Defaulting to Windows directory.\\nToo large.', file=sys.stderr); sys.exit({_exit_code})"
    )
    return run._run_subprocess([sys.executable, "-c", code])


def test_the_windows_folder_warning_does_not_hide_a_refusal() -> None:
    # -- On Windows, 'cmd' writes this warning to stderr when Rhino works in a network folder.
    with pytest.raises(Exception, match="Too large"):
        _run_child(1)

    _, stderr = _run_child(0)
    assert b"Defaulting to Windows directory." in stderr
