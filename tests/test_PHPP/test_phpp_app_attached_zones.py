# -*- Python Version: 3.10 -*-

"""Full PHPP exports of a model with surfaces towards attached Zones (#65)."""

import json
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from honeybee.boundarycondition import boundary_conditions
from honeybee_energy_ph.boundarycondition import PhAdditionalZone

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model.building import PhxZone
from PHX.model.enums.building import ComponentExposureExterior, ZoneType
from PHX.model.project import PhxProject
from PHX.model.refusal import ModelRefusedError
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_areas import Areas
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.private_templates import load_fake_workbook, load_formulas, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework
from tests.test_xl_replay.test_replay_invariant import APERTURE_HBJSON_FILE, FIXTURE_FILE, HBJSON_FILE, NAMED_RANGES

FACTORS = {"Attic": (0.5, 0.6, 0.7, 0.8, 0.9), "Garage": (0.1, 0.2, 0.3, 0.4, 0.55)}
FACTOR_COLUMNS = ("Z", "AA", "AC", "AE", "AF")
PHPP_10_SHAPES = [name for name in SHAPE_FILENAMES if name.startswith("EN_10")]


def _project(*_zone_names: str, _floor_over_air: bool = False) -> PhxProject:
    """Return a one-room project with its roof, and then its walls, towards these attached Zones."""
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(HBJSON_FILE))
    by_type: dict[str, list] = {"RoofCeiling": [], "Wall": [], "Floor": []}
    for room in hb_model.rooms:
        for face in room.faces:
            by_type[str(face.type)].append(face)
    for name, face in zip(_zone_names, [*by_type["RoofCeiling"][:1], *by_type["Wall"]], strict=False):
        factors = FACTORS.get(name, (0.5,) * 5)
        face.properties.energy.construction = face.properties.energy.construction  # -- Keep that of an outdoor face
        face.boundary_condition = PhAdditionalZone(name, zone_name=name, temperature_reduction_factor=factors[0])
        for kind, factor in zip(
            ("heating_load", "cooling_demand", "cooling_load", "passive_cooling"), factors[1:], strict=True
        ):
            setattr(face.boundary_condition, f"{kind}_reduction_factor", factor)
    if _floor_over_air:
        for face in by_type["Floor"]:
            face.boundary_condition = boundary_conditions.outdoors
    return create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)


def _workbook() -> FakeXLFramework:
    """Return the PHPP 10.6 that the replay test uses."""
    fixture = json.loads(FIXTURE_FILE.read_text(encoding="utf-8"))
    return FakeXLFramework(
        sheet_names=fixture["sheet_names"],
        seed=fixture["seed"],
        epoch_deltas=fixture["epoch_deltas"],
        named_ranges=NAMED_RANGES,
    )


def _export(
    _book: FakeXLFramework,
    _phx_project: PhxProject,
    _before_first_write: Callable[[], None] | None = None,
    **_options: bool,
) -> list[str]:
    """Run a full export, and return its warnings about area groups and attached Zones."""
    warnings: list[str] = []
    phpp = PHPPConnection(XLConnection(xl_framework=_book, output=lambda _: None, warn=warnings.append))
    write_phx_project_to_phpp(phpp, _phx_project, before_first_write=_before_first_write, **_options)
    return [text for text in warnings if "PHPPAreaGroupWarning" in text or "PHPPAttachedZone" in text]


def _custom_group_cells(_book: FakeXLFramework) -> dict[str, Any]:
    cells = _book.books.active.sheets["Areas"]
    addresses = [f"{column}{row}" for row in (19, 20, 21) for column in ("K", "M", *FACTOR_COLUMNS)]
    return {address: value for address in addresses if (value := cells.range(address).value) is not None}


def _zone_cells(_row: int, _letter: str, _name: str) -> dict[str, Any]:
    factors = zip(FACTOR_COLUMNS, FACTORS[_name], strict=True)
    return {f"K{_row}": _letter, f"M{_row}": _name} | {f"{column}{_row}": factor for column, factor in factors}


def _surfaces_in_group(_book: FakeXLFramework, _number: int) -> set[str]:
    """Return the kinds of the surfaces in a group, by their angle: 'roof' or 'wall'."""
    cells = _book.books.active.sheets["Areas"]
    rows = [row for row in range(41, 141) if cells.range(f"M{row}").value == f"{_number}-"]
    return {"wall" if cells.range(f"AF{row}").value == pytest.approx(90) else "roof" for row in rows}


def test_a_roof_and_a_wall_get_the_groups_of_their_zones():
    book = _workbook()
    assert _export(book, _project("Attic", "Garage")) == []
    assert _custom_group_cells(book) == _zone_cells(19, "X", "Attic") | _zone_cells(20, "Y", "Garage")
    assert _surfaces_in_group(book, 12) == {"roof"}
    assert _surfaces_in_group(book, 13) == {"wall"}


def test_a_group_of_several_surfaces_is_written_once(monkeypatch):
    written: list[list] = []
    monkeypatch.setattr(Areas, "write_custom_group_summaries", lambda _self, groups, **_: written.append(groups))
    project = _project("Attic", "Attic", "Attic")
    _export(_workbook(), project)
    [zone] = [zone for zone in project.variants[0].building.zones if zone.zone_type == ZoneType.ATTACHED]
    facing = [c for c in project.variants[0].building.opaque_components if c.exposure_exterior.value == zone.id_num]
    assert len(facing) > 1
    assert [[group.number for group in groups] for groups in written] == [[12]]


def test_a_floor_over_outdoor_air_keeps_group_12_beside_a_zone():
    book = _workbook()
    _export(book, _project("Attic", _floor_over_air=True))
    assert _custom_group_cells(book) == {"K19": "A", "M19": "Exposed to outdoor air"} | _zone_cells(20, "Y", "Attic")


def test_a_model_that_needs_four_groups_is_refused_with_the_workbook_untouched():
    book = _workbook()
    started: list[bool] = []
    project = _project("Attic", "Garage", "Stair", _floor_over_air=True)
    with pytest.raises(ModelRefusedError, match="'Attic'.*'Garage'.*'Stair'.*floors .*to outdoor air"):
        _export(book, project, lambda: started.append(True))
    assert not started
    assert not any(book.written_state().values())


@pytest.mark.parametrize(
    ("facing", "shape_filename", "warns"),
    [
        ("window", "EN_10_6.json", True),
        ("host", "EN_10_6.json", True),
        ("nothing", "EN_10_6.json", False),
        ("window", "EN_9_6A.json", False),
    ],
)
def test_a_window_to_an_attached_zone_is_reported(facing, shape_filename, warns):
    """Honeybee allows no Aperture on such a Face, but a WUFI model can have one."""
    hb_dict = read_HBJSON_file.read_hb_json_from_file(APERTURE_HBJSON_FILE)
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_dict)
    project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)
    building = project.variants[0].building
    with project.identity_scope(owner=project.variants[0].id_num):
        zone = PhxZone(display_name="Garage", zone_type=ZoneType.ATTACHED)
    building.add_zone(zone)
    host = next(component for component in building.opaque_components if component.apertures)
    if facing != "nothing":
        component = host if facing == "host" else host.apertures[0]
        component.exposure_exterior = ComponentExposureExterior(zone.id_num)
    connection = object.__new__(PHPPConnection)
    connection.shape, connection.xl = load_shape(shape_filename), Mock()
    connection.areas = SimpleNamespace(surfaces=SimpleNamespace(row_capacity=100))

    windows, _ = connection._windows_in_worksheet_order(project)
    connection._warn_windows_to_attached_zones(project, windows)

    warnings = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert len(warnings) == warns
    name = host.apertures[0].elements[0].polygon.display_name
    assert all(f"'{name}'" in warning and "without the reduction factors" in warning for warning in warnings)


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_the_blank_workbook_takes_the_factors_in_the_row_of_the_group(shape_filename: str) -> None:
    """PHPP 10 takes them in empty input cells beside its own letter. PHPP 9 gets what it always got."""
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")
    shape = load_shape(shape_filename)
    book = load_fake_workbook(path, {"Data"} | {worksheet.name for _, worksheet in shape})
    cells = book.books.active.sheets["Areas"]
    before = _custom_group_cells(book)

    assert _export(book, _project("Attic", "Garage")) == []

    if shape_filename in PHPP_10_SHAPES:
        assert before == {}
        assert [cells.range(f"Y{row}").value for row in (19, 20, 21)] == ["X", "Y", "Z"]
        assert _custom_group_cells(book) == _zone_cells(19, "X", "Attic") | _zone_cells(20, "Y", "Garage")
        assert not set(_custom_group_cells(book)) & set(load_formulas(path, "Areas"))
    else:
        written = book.written_state()["Areas"]
        summary = {cell: value for cell, value in written.items() if cell[-2:] in ("19", "20", "21") and len(cell) < 5}
        assert summary == {"K19": "A", "L19": "Exposed / attached zone (ambient)"}


def test_a_second_export_with_other_zones_gives_its_surfaces_their_own_factors():
    book = _workbook()
    _export(book, _project("Attic", "Garage"))

    [warning] = _export(book, _project("Garage"))

    # -- 'Garage' moved to group 12. Its old entries in the row of group 13 stay, because no surface uses them.
    assert _custom_group_cells(book) == _zone_cells(19, "X", "Garage") | _zone_cells(20, "Y", "Garage")
    assert "does not use area group 13" in warning


@pytest.mark.parametrize("second", [("Garage",), ()])
def test_clear_stale_leaves_nothing_of_the_zones_of_an_earlier_export(second):
    path = template_path("EN_10_6.json")
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")
    sheets = {"Data"} | {worksheet.name for _, worksheet in load_shape("EN_10_6.json")}
    book, expected = load_fake_workbook(path, sheets), load_fake_workbook(path, sheets)
    _export(book, _project("Attic", "Garage"))

    warnings = _export(book, _project(*second), clear_stale=True)

    _export(expected, _project(*second), clear_stale=True)
    assert _custom_group_cells(book) == _custom_group_cells(expected)
    assert len(warnings) == 2 - len(second)
