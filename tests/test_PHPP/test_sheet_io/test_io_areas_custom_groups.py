# -*- Python Version: 3.10 -*-

"""The custom area groups (12-14) of the PHPP 'Areas' worksheet: who gets one, and what is written for it."""

import itertools
from typing import Any

import pytest

from PHX.model import components, geometry
from PHX.model.building import PhxZone
from PHX.model.enums.building import ComponentExposureExterior, ComponentFaceType, ZoneType
from PHX.model.refusal import ModelRefusedError
from PHX.PHPP.phpp_model.areas_custom_groups import CustomAreaGroup, assign_custom_groups
from PHX.PHPP.phpp_model.areas_surface import phpp_group_number
from PHX.PHPP.sheet_io.io_areas import Areas
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, parse_cell

WALL, FLOOR, ROOF = ComponentFaceType.WALL, ComponentFaceType.FLOOR, ComponentFaceType.ROOF_CEILING
EXTERIOR, GROUND = ComponentExposureExterior.EXTERIOR, ComponentExposureExterior.GROUND
SURFACE, NONE = ComponentExposureExterior.SURFACE, ComponentExposureExterior.NONE

FACTORS = (0.5, 0.6, 0.7, 0.8, 0.9)
FACTOR_COLUMNS = ("Z", "AA", "AC", "AE", "AF")
PHPP_10_SHAPES = [name for name in SHAPE_FILENAMES if name.startswith("EN_10")]


def _component(
    _face_type: ComponentFaceType, _exposure: ComponentExposureExterior | PhxZone, _name: str = "Surface"
) -> components.PhxComponentOpaque:
    component = components.PhxComponentOpaque()
    component.face_type = _face_type
    component.exposure_interior = 1
    component.exposure_exterior = (
        ComponentExposureExterior(_exposure.id_num) if isinstance(_exposure, PhxZone) else _exposure
    )
    plane = geometry.PhxPlane(
        geometry.PhxVector(0, 0, 1),
        geometry.PhxVertix(0, 0, 0),
        geometry.PhxVector(1, 0, 0),
        geometry.PhxVector(0, 1, 0),
    )
    component.add_polygons(geometry.PhxPolygon(_name, 100.0, plane.origin, plane.normal, plane))
    return component


def _zone(_id_num: int, _name: str = "", _type: ZoneType = ZoneType.ATTACHED, _scale: float = 1.0) -> PhxZone:
    factors = [factor * _scale for factor in FACTORS]
    zone = PhxZone(
        display_name=_name,
        zone_type=_type,
        attached_zone_reduction_factor=factors[0],
        attached_zone_heating_load_factor=factors[1],
        attached_zone_cooling_demand_factor=factors[2],
        attached_zone_cooling_load_factor=factors[3],
        attached_zone_passive_cooling_factor=factors[4],
    )
    zone.id_num = _id_num
    return zone


def _groups(_components: list[components.PhxComponentOpaque], _zones: list[PhxZone]) -> list[tuple | None]:
    """Return (group number, temperature zone) of each Component, or None."""
    groups = assign_custom_groups(_components, _zones)
    return [group and group[:2] for group in (groups.get(id(component)) for component in _components)]


# ===========================================================================
# Without a surface towards an attached Zone
# ===========================================================================


@pytest.mark.parametrize("zones", [[], [_zone(9, "Nothing faces it")], [_zone(2, "Heated", ZoneType.SIMULATED)]])
def test_without_a_surface_to_an_attached_zone_the_groups_are_fixed(zones):
    in_group = {
        (FLOOR, EXTERIOR): (12, "A", "Exposed / attached zone (ambient)", None),
        (FLOOR, ComponentExposureExterior(2)): (13, "A", "Floor over uncond. zone", None),
        (ROOF, GROUND): (14, "B", "Underground roof / ceiling", None),
        (WALL, ComponentExposureExterior(2)): (12, "A", "Exposed / attached zone (ambient)", None),
        (FLOOR, NONE): (13, "A", "Floor over uncond. zone", None),
        (WALL, NONE): (12, "A", "Exposed / attached zone (ambient)", None),
    }
    exposures = (EXTERIOR, GROUND, SURFACE, NONE, ComponentExposureExterior(2))
    surfaces = {key: _component(*key) for key in itertools.product((WALL, FLOOR, ROOF), exposures)}

    groups = assign_custom_groups(list(surfaces.values()), zones)

    assert {key: groups[id(surface)] for key, surface in surfaces.items() if id(surface) in groups} == in_group


# ===========================================================================
# With surfaces towards attached Zones
# ===========================================================================


@pytest.mark.parametrize("is_exterior_door", [False, True])
def test_all_surfaces_of_an_attached_zone_share_its_group(is_exterior_door):
    attic, garage = _zone(2, "Attic"), _zone(3, "Garage", _scale=0.5)
    surfaces = [_component(face_type, zone) for zone in (attic, garage) for face_type in (WALL, FLOOR, ROOF)]
    for surface in surfaces:
        surface.is_exterior_door = is_exterior_door

    groups = assign_custom_groups(surfaces, [_zone(1, "Heated", ZoneType.SIMULATED), attic, garage])

    assert [groups[id(surface)] for surface in surfaces] == [
        *[(12, "X", "'Attic", attic.attached_zone_factors)] * 3,
        *[(13, "Y", "'Garage", garage.attached_zone_factors)] * 3,
    ]


@pytest.mark.parametrize(
    ("exposed_floor", "ground_roof", "n_zones", "zone_groups"),
    [
        (True, False, 1, [(13, "Y")]),
        (True, False, 2, [(13, "Y"), (14, "Z")]),
        (False, True, 1, [(12, "X")]),
        (False, True, 2, [(12, "X"), (13, "Y")]),
        (True, True, 1, [(13, "Y")]),
        (False, False, 3, [(12, "X"), (13, "Y"), (14, "Z")]),
    ],
)
def test_zones_take_the_groups_that_are_left(exposed_floor, ground_roof, n_zones, zone_groups):
    zones = [_zone(2 + i) for i in range(n_zones)]
    others = [_component(FLOOR, EXTERIOR)] * exposed_floor + [_component(ROOF, GROUND)] * ground_roof
    expected = [(12, "A")] * exposed_floor + [(14, "B")] * ground_roof

    assert _groups([*others, *(_component(WALL, zone) for zone in zones)], zones) == [*expected, *zone_groups]


def test_a_floor_over_a_heated_zone_does_not_take_a_group_of_its_own():
    zones = [_zone(2, "Attic"), _zone(3, "Garage"), _zone(4, "Heated", ZoneType.SIMULATED)]
    surfaces = [_component(FLOOR, EXTERIOR), *(_component(FLOOR, zone) for zone in zones)]
    assert _groups(surfaces, zones) == [(12, "A"), (13, "Y"), (14, "Z"), (12, "A")]


def test_a_zone_without_a_name_gets_one():
    zone = _zone(2)
    surface = _component(WALL, zone)
    assert assign_custom_groups([surface], [zone])[id(surface)].description == "'Attached zone X"


@pytest.mark.parametrize("n_zones, exposed_floor", [(4, False), (3, True)])
def test_a_model_that_needs_four_groups_is_refused_by_name(n_zones, exposed_floor):
    zones = [_zone(2 + i, f"Zone {i}") for i in range(n_zones)]
    others = [_component(FLOOR, EXTERIOR, f"Floor {i}") for i in range(4)] * exposed_floor
    surfaces = [*others, *(_component(WALL, zone) for zone in zones)]

    with pytest.raises(ModelRefusedError, match="this model needs 4") as error:
        assign_custom_groups(surfaces, zones)

    assert all(f"the attached Zone 'Zone {i}'" in str(error.value) for i in range(n_zones))
    assert ("to outdoor air ('Floor 0', 'Floor 1', 'Floor 2', ...)" in str(error.value)) == exposed_floor


def test_zones_without_a_name_are_refused_too():
    zones = [_zone(2 + i) for i in range(4)]
    with pytest.raises(ModelRefusedError, match="an attached Zone without a name; an attached Zone without a name"):
        assign_custom_groups([_component(WALL, zone) for zone in zones], zones)


@pytest.mark.parametrize("value", ["0.5", [0.5], float("nan")])
def test_a_factor_that_is_not_a_number_is_refused(value):
    zone = _zone(2, "Attic")
    zone.attached_zone_cooling_load_factor = value
    with pytest.raises(ModelRefusedError, match="The cooling load reduction factor of the attached Zone 'Attic'"):
        assign_custom_groups([_component(WALL, zone)], [zone])


# ===========================================================================
# What is written
# ===========================================================================


def _sheet(_shape_filename: str, _cells: dict[str, Any] | None = None) -> tuple[FakeXLFramework, Areas, list[str]]:
    """Return a workbook with the group numbers of an 'Areas' worksheet, the controller, and its warnings."""
    shape = load_shape(_shape_filename).AREAS
    numbers = {f"{shape.summary_rows.group_number}{row}": float(row - 7) for row in range(8, 22)}
    book = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: numbers | (_cells or {})})
    warnings: list[str] = []
    return book, Areas(XLConnection(xl_framework=book, output=lambda _: None, warn=warnings.append), shape), warnings


def _filled(_book: FakeXLFramework) -> dict[str, Any]:
    """Return the filled cells in the rows of the custom groups."""
    cells = _book.books.active.sheets["Areas"]
    columns = ("K", "M", *FACTOR_COLUMNS)
    values = {f"{column}{row}": cells.range(f"{column}{row}").value for row in (19, 20, 21) for column in columns}
    return {cell: value for cell, value in values.items() if value is not None}


def _zone_cells(_row: int, _letter: str, _name: str) -> dict[str, Any]:
    factors = {f"{column}{_row}": factor for column, factor in zip(FACTOR_COLUMNS, FACTORS, strict=True)}
    return {f"K{_row}": _letter, f"M{_row}": _name} | factors


OUTDOOR_AIR = CustomAreaGroup(12, "A", "Exposed to outdoor air")
GARAGE = CustomAreaGroup(13, "Y", "'Garage", _zone(2).attached_zone_factors)


@pytest.mark.parametrize("shape_filename", PHPP_10_SHAPES)
def test_a_zone_gets_its_name_letter_and_five_factors_in_the_row_of_its_group(shape_filename):
    book, areas, warnings = _sheet(shape_filename)
    areas.write_custom_group_summaries([OUTDOOR_AIR, GARAGE])
    assert _filled(book) == {"K19": "A", "M19": "Exposed to outdoor air"} | _zone_cells(20, "Y", "Garage")
    assert warnings == []


@pytest.mark.parametrize("clear_stale", [False, True])
def test_old_factors_do_not_stay_beside_a_group_that_takes_none(clear_stale):
    book, areas, warnings = _sheet("EN_10_6.json", _zone_cells(19, "X", "Attic") | _zone_cells(20, "Y", "Attic"))
    areas.write_custom_group_summaries([OUTDOOR_AIR, GARAGE], clear_stale=clear_stale)
    assert _filled(book) == {"K19": "A", "M19": "Exposed to outdoor air"} | _zone_cells(20, "Y", "Garage")
    [warning] = warnings
    assert "Z19, AA19, AC19, AE19, AF19" in warning
    assert "were cleared" in warning


@pytest.mark.parametrize("groups", [[], [GARAGE]])
@pytest.mark.parametrize("clear_stale", [False, True])
def test_a_group_that_is_no_longer_used_is_reported_and_cleared_on_request(groups, clear_stale):
    old = _zone_cells(21, "Z", "Attic")
    book, areas, warnings = _sheet("EN_10_6.json", old)
    areas.write_custom_group_summaries(groups, clear_stale=clear_stale)
    garage = _zone_cells(20, "Y", "Garage") if groups else {}
    assert _filled(book) == garage | ({} if clear_stale else old)
    [warning] = warnings
    assert "does not use area group 14" in warning
    assert ("They were cleared." in warning) == clear_stale


def test_an_old_formula_with_an_empty_result_is_cleared_beside_a_group_that_takes_no_factors():
    book, areas, warnings = _sheet("EN_10_6.json")
    formulas = book.books.active.sheets["Areas"].formulas
    formulas[parse_cell("Z19")] = '=IF(K19="A",0.25,"")'
    areas.write_custom_group_summaries([OUTDOOR_AIR])
    assert formulas == {}
    assert len(warnings) == 1


def test_an_error_cell_above_the_groups_does_not_move_their_rows(monkeypatch):
    """On macOS, a block read can leave out error cells (xlwings #1924)."""
    book, areas, _ = _sheet("EN_10_6.json", _zone_cells(18, "B", "Attic"))
    read = areas.xl.get_single_column_data

    def read_without_one_cell(_sheet_name, _col, _row_start=None, _row_end=None):
        return read(_sheet_name, _col, _row_start, _row_end)[1:]

    monkeypatch.setattr(areas.xl, "get_single_column_data", read_without_one_cell)
    areas.write_custom_group_summaries([GARAGE], clear_stale=True)
    assert _filled(book) == _zone_cells(20, "Y", "Garage")
    assert book.books.active.sheets["Areas"].range("K18").value == "B"


def test_plain_tuples_are_accepted():
    book, areas, _ = _sheet("EN_10_6.json")
    areas.write_custom_group_summaries({(12, "A", "Exposed")})
    assert _filled(book) == {"K19": "A", "M19": "Exposed"}


def test_phpp_9_keeps_the_factor_of_its_own_zone():
    seed = {"K21": "X", "AB21": 0.75}
    book, areas, warnings = _sheet("EN_9_6A.json", seed)
    areas.write_custom_group_summaries([CustomAreaGroup(12, "A", "Exposed")], clear_stale=True)
    assert book.written_state() == {"Areas": {"K19": "A", "L19": "Exposed"}}
    assert warnings == []


# ===========================================================================
# The group number of a row
# ===========================================================================


def test_the_default_group_of_a_ceiling_under_an_attached_zone_is_still_the_roof_group():
    """PHPP 9 has no factors for an attached Zone, so its groups do not change."""
    assert phpp_group_number(_component(ROOF, ComponentExposureExterior(2))) == 10
    assert assign_custom_groups([_component(ROOF, ComponentExposureExterior(2))], []) == {}
