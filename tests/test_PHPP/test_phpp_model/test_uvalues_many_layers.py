# -*- Python Version: 3.10 -*-

"""Tests for Assemblies with more layers than a block on the PHPP 'U-Values' worksheet has rows.

See: https://github.com/PH-Tools/PHX/issues/553
"""

import re
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PHX.model.constructions import PhxConstructionOpaque, PhxLayer, PhxMaterial
from PHX.model.project import PhxProject
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.uvalues_constructor import ConstructorBlock
from PHX.PHPP.sheet_io.io_u_values import UValues
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.private_templates import load_fake_workbook, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import cell_name

START_ROW = 6
R_SI, R_SE = 0.13, 0.04
MASS = (0.1, [("MAT_Mass", 100.0, 1.0)])
Layer = tuple[float, list[tuple[str, float, float]]]


def _solid(_name: str, _thickness: float, _conductivity: float) -> Layer:
    return _thickness, [(_name, _conductivity, 1.0)]


def _framed(_name: str, _thickness: float, _stud_share: float) -> Layer:
    return _thickness, [(_name, 0.04, 1 - _stud_share), ("Stud", 0.14, _stud_share)]


def _solids(_count: int) -> list[Layer]:
    return [_solid(f"Layer {i}", 0.01 + 0.003 * i, 0.04 + 0.02 * i) for i in range(_count)]


def _assembly(_layers: list[Layer], _name: str = "Assembly") -> PhxConstructionOpaque:
    assembly = PhxConstructionOpaque()
    assembly.display_name = _name
    for thickness, materials in _layers:
        layer = PhxLayer(thickness_m=thickness)
        phx_materials = [PhxMaterial(display_name=name, conductivity=value) for name, value, _ in materials]
        layer.set_material(phx_materials[0])
        if len(materials) > 1:
            layer.divisions.set_column_widths([share for _, _, share in materials])
            layer.divisions.set_row_heights([1.0])
            for column, material in enumerate(phx_materials):
                layer.divisions.set_cell_material(column, 0, material)
        assembly.layers.append(layer)
    return assembly


def _block(_layers: list[Layer], _shape_filename: str = "EN_10_6.json") -> ConstructorBlock:
    return ConstructorBlock(load_shape(_shape_filename).UVALUES, _assembly(_layers))


def _layer_rows(_block: ConstructorBlock) -> list[dict[str, object]]:
    """Return {column: value} for each of the layer rows, as written with the SI shape file of PHPP 10.6."""
    cells = {item.xl_range: item.write_value for item in _block.create_xl_items("U-values", START_ROW)}
    return [{col: cells[f"{col}{row}"] for col in "LMNOPQR" if f"{col}{row}" in cells} for row in range(13, 21)]


def _r_value(_layers: list[Layer], _shares: tuple[float, ...]) -> float:
    """The mean of the two limits in EN ISO 6946, with section 2 of every layer in the same heat-flow path."""
    paths = [R_SI + R_SE for _ in _shares]
    lower = R_SI + R_SE
    for thickness, materials in _layers:
        conductivities = [value for _, value, _ in materials]
        conductivities += conductivities[:1] * (len(_shares) - len(conductivities))
        if not any(conductivities):
            continue
        paths = [r + thickness / value for r, value in zip(paths, conductivities, strict=True)]
        lower += thickness / sum(share * value for share, value in zip(_shares, conductivities, strict=True))
    upper = 1 / sum(share / r for share, r in zip(_shares, paths, strict=True))
    return (upper + lower) / 2


def _written_layers(_rows: list[dict]) -> list[Layer]:
    """Return the rows as layers again. The shares are those of the block, so they are not read here."""
    return [
        (row["R"] / 1000, [("", row[column], 0.0) for column in "MOQ" if column in row]) for row in _rows if "R" in row
    ]


@pytest.mark.parametrize("count", [9, 10, 13])
@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_no_layer_is_written_past_the_rows_of_the_block(shape_filename: str, count: int) -> None:
    block = _block(_solids(count), shape_filename)
    inputs = block.shape.constructor.inputs

    rows = [
        int(re.sub(r"\D", "", item.xl_range))
        for item in block.create_xl_items("U-values", START_ROW)
        if item.xl_range.startswith(str(inputs.thickness.column))
    ]

    first, last = START_ROW + inputs.first_layer_row_offset, START_ROW + inputs.last_layer_row_offset
    assert rows == list(range(first, last + 1))


@pytest.mark.parametrize("count", [9, 10, 13])
def test_the_u_value_and_the_total_thickness_stay_the_same(count: int) -> None:
    layers = _solids(count)

    written = _written_layers(_layer_rows(_block(layers)))

    assert _r_value(written, (1.0,)) == pytest.approx(_r_value(layers, (1.0,)), rel=1e-9)
    assert sum(thickness for thickness, _ in written) == pytest.approx(sum(thickness for thickness, _ in layers))


def test_the_neighbours_with_the_lowest_resistance_are_combined() -> None:
    layers = [
        _solid("Gypsum", 0.0125, 0.25),
        _solid("Gypsum", 0.0125, 0.25),
        _solid("Wood fiber", 0.1, 0.04),
        _solid("Membrane", 0.001, 0.2),
        _solid("Sheathing", 0.018, 0.13),
        *(_solid(f"Insulation {i}", 0.1, 0.035) for i in range(5)),
    ]

    rows = _layer_rows(_block(layers))

    assert [row["L"] for row in rows] == [
        "'Gypsum",
        "'Wood fiber",
        "'Membrane + Sheathing",
        *(f"'Insulation {i}" for i in range(5)),
    ]
    assert (rows[0]["R"], rows[0]["M"]) == (pytest.approx(25), pytest.approx(0.25))
    assert (rows[2]["R"], rows[2]["M"]) == (pytest.approx(19), pytest.approx(0.019 / (0.001 / 0.2 + 0.018 / 0.13)))


def test_framing_keeps_its_materials_if_the_other_layers_can_be_combined() -> None:
    layers = [*_solids(5), _framed("Insulation", 0.2, 0.1), *_solids(4)]
    block = _block(layers)

    rows = _layer_rows(block)

    assert block.combines_layers and not block.combines_materials
    [framed] = [row for row in rows if "O" in row]
    assert (framed["L"], framed["N"], framed["R"]) == ("'Insulation", "'Stud", pytest.approx(200))
    shares = (0.9, 0.1)
    assert _r_value(_written_layers(rows), shares) == pytest.approx(_r_value(layers, shares), rel=1e-9)


def test_framing_becomes_one_material_if_the_other_layers_have_no_neighbours() -> None:
    solids = _solids(5)
    layers = [layer for solid in solids for layer in (solid, _framed("Insulation", 0.05, 0.1))][:9]
    block = _block(layers)

    rows = _layer_rows(block)

    assert block.combines_layers and block.combines_materials
    assert len(_written_layers(rows)) == 8 and not [row for row in rows if "O" in row]
    # -- The same equivalent conductivities as for an Assembly that fits, so the same resistance.
    equivalent = block._equivalent_conductivities()
    expected = R_SI + R_SE
    for layer in block.phx_construction.layers:
        expected += layer.thickness_m / equivalent.get(id(layer), layer.material.conductivity)
    assert _r_value(_written_layers(rows), (1.0,)) == pytest.approx(expected, rel=1e-9)
    assert _r_value(layers, (0.9, 0.1)) < expected  # -- PHX takes the framing as staggered, PHPP does not


def test_a_layer_with_no_conductivity_is_combined_last() -> None:
    layers = [_solid("Unknown", 0.1, 0.0), *_solids(8)]

    rows = _layer_rows(_block(layers))

    assert (rows[0]["L"], rows[0]["M"]) == ("'Unknown", 0.0)
    assert _r_value(_written_layers(rows), (1.0,)) == pytest.approx(_r_value(layers, (1.0,)), rel=1e-9)


def test_layers_without_any_conductivity_still_fit_the_block() -> None:
    unknown = (0.1, [("Unknown", 0.0, 0.9), ("Also unknown", 0.0, 0.1)])

    rows = _layer_rows(_block([unknown] * 10))

    assert [row["M"] for row in rows] == [0.0] * 8
    assert sum(row["R"] for row in rows) == pytest.approx(1000)


@pytest.mark.parametrize("layer_count", [7, 8])
def test_a_mass_layer_leaves_an_empty_row_only_if_there_is_room(layer_count: int) -> None:
    solids = _solids(layer_count)
    block = _block([solids[0], MASS, *solids[1:]])

    rows = _layer_rows(block)

    assert not block.combines_layers
    names = [f"'Layer {i}" for i in range(layer_count)]
    expected = [names[0], None, *names[1:]] if layer_count == 7 else names
    assert [row.get("L") for row in rows] == expected


def test_the_user_is_told_which_assemblies_have_too_many_layers() -> None:
    phx_project = PhxProject()
    for name, count in (("Thick wall", 9), ("Thin wall", 8)):
        phx_project.add_assembly_type(_assembly(_solids(count), name), name)
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape()
    connection.u_values = SimpleNamespace(write_constructor_blocks=Mock())
    connection.xl = SimpleNamespace(warn=Mock())

    connection.write_project_constructions(phx_project)

    [warning] = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert "PHPPLayerCountWarning" in warning
    assert "'Thick wall'" in warning and "Thin wall" not in warning


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_the_cells_below_the_layers_of_the_blank_workbook_stay_as_they_are(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")
    shape = load_shape(shape_filename).UVALUES
    fake_xl = load_fake_workbook(path, {shape.name})
    u_values = UValues(XLConnection(xl_framework=fake_xl, output=lambda _: None), shape)
    [sheet] = [sheet for sheet in fake_xl.books.active.sheets if sheet.name.upper() == shape.name.upper()]
    first_block, second_block = u_values.all_constructor_start_rows[:2]
    last_layer_row = first_block + shape.constructor.inputs.last_layer_row_offset

    def cells_below() -> dict[str, object]:
        return {
            cell_name(col, row): value
            for (col, row), value in sheet.cells.items()
            if last_layer_row < row < second_block and value is not None
        }

    before = cells_below()
    assert before

    u_values.write_constructor_blocks([ConstructorBlock(shape, _assembly(_solids(13)))])

    assert cells_below() == before
