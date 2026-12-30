# -*- Python Version: 3.10 -*-

"""Tests for Assemblies with divided layers (framing) on the PHPP 'U-Values' worksheet.

PHPP has one share per area section for a whole block, so it cannot hold two divided layers with different shares.

See: https://github.com/PH-Tools/PHX/issues/460
"""

import itertools
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from honeybee_energy.material.opaque import EnergyMaterial
from honeybee_ph_utils.iso_6946 import get_r_value_mean_of_limits

from PHX.from_HBJSON.create_assemblies import build_layer_from_hb_material
from PHX.model.constructions import PhxConstructionOpaque
from PHX.model.enums.building import ComponentExposureExterior, ComponentFaceType
from PHX.model.project import PhxProject
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.uvalues_constructor import ConstructorBlock
from PHX.PHPP.sheet_io.io_u_values import UValues
from PHX.PHPP.sheet_io.io_variants import VariantAssemblyLayerName
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, cell_name

INSULATION = ("Insulation", 0.0398)
WEB = ("Web", 0.1298)
STUD = ("Stud", 0.1402)
Material = tuple[str, float]
START_ROW = 6


def _solid(_thickness: float, _name: str, _conductivity: float) -> EnergyMaterial:
    return EnergyMaterial(_name, _thickness, _conductivity, density=100, specific_heat=1000)


def _divided(_thickness: float, *_framing: tuple[Material, float]) -> EnergyMaterial:
    """A layer of insulation in Honeybee, with a share of the area for each framing material."""
    material = _solid(_thickness, *INSULATION)
    paths = [(INSULATION, 1 - sum(share for _, share in _framing)), *_framing]
    grid = material.properties.ph.divisions
    grid.set_column_widths([share for _, share in paths])
    grid.set_row_heights([1.0])
    for column, ((name, conductivity), _) in enumerate(paths):
        grid.set_cell_material(column, 0, _solid(_thickness, name, conductivity))
    return material


WALL = [_solid(0.3504, "Other", 1.0), _divided(0.2159, (WEB, 0.015625)), _divided(0.1397, (STUD, 0.0625))]
I_JOIST = [_divided(0.0333, (STUD, 0.1458)), _divided(0.235, (WEB, 0.015625)), _divided(0.0333, (STUD, 0.1458))]
FLOOR = [_solid(0.019, "Deck", 0.13), *I_JOIST, _solid(0.013, "Board", 0.25)]
ROOF = [_solid(0.019, "Deck", 0.13), _divided(0.1397, (STUD, 0.09375)), *I_JOIST, _solid(0.013, "Board", 0.25)]


def _assembly(_hb_materials: list[EnergyMaterial], _name: str = "Assembly") -> PhxConstructionOpaque:
    assembly = PhxConstructionOpaque()
    assembly.display_name = _name
    # -- Through a dict, as in an HBJSON file.
    hb_materials = [EnergyMaterial.from_dict(material.to_dict()) for material in _hb_materials]
    assembly.layers = [build_layer_from_hb_material(material) for material in hb_materials]
    return assembly


def _written(_block: ConstructorBlock) -> dict[str, object]:
    items = [item for item in _block.create_xl_items("U-values", START_ROW) if item.xl_range[0] in "LMNOPQR"]
    cells = {item.xl_range: item.write_value for item in items}
    assert len(items) == len(cells), "a cell is written twice"
    return cells


def _phpp_u_value(_cells: dict, _r_si: float, _r_se: float) -> float:
    """The mean of the two limits, from the cells of the block. Each section runs through all the layers."""
    share_2, share_3 = _cells.get("O21", 0.0), _cells.get("Q21", 0.0)
    shares = (1 - share_2 - share_3, share_2, share_3)
    r_paths, r_lower = [_r_si + _r_se] * 3, _r_si + _r_se
    for row in itertools.takewhile(lambda row: f"R{row}" in _cells, range(13, 21)):
        thickness, base = _cells[f"R{row}"] / 1000, _cells[f"M{row}"]
        sections = (base, _cells.get(f"O{row}", base), _cells.get(f"Q{row}", base))
        r_paths = [r + thickness / conductivity for r, conductivity in zip(r_paths, sections, strict=True)]
        r_lower += thickness / sum(share * conductivity for share, conductivity in zip(shares, sections, strict=True))
    r_upper = 1 / sum(share / r for share, r in zip(shares, r_paths, strict=True))
    return 2 / (r_upper + r_lower)


@pytest.mark.parametrize(
    "hb_materials, face_type, exposure, r_si, r_se",
    [
        (WALL, ComponentFaceType.WALL, ComponentExposureExterior.EXTERIOR, 0.13, 0.04),
        (ROOF, ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR, 0.10, 0.04),
        (FLOOR, ComponentFaceType.FLOOR, ComponentExposureExterior.GROUND, 0.17, 0.0),
        (FLOOR, ComponentFaceType.FLOOR, ComponentExposureExterior.SURFACE, 0.17, 0.17),
    ],
)
def test_layers_with_different_shares_give_the_u_value_of_the_assembly(
    hb_materials, face_type, exposure, r_si, r_se
) -> None:
    block = ConstructorBlock(load_shape().UVALUES, _assembly(hb_materials), face_type, exposure)

    assert block.combines_materials
    cells = _written(block)
    assert not [cell for cell in cells if cell[0] in "NOPQ"]  # -- one section in every layer
    expected = 1 / get_r_value_mean_of_limits(hb_materials, r_si, r_se)
    assert _phpp_u_value(cells, r_si, r_se) == pytest.approx(expected, rel=1e-5)


def test_the_wall_of_the_issue_has_the_expected_u_value() -> None:
    cells = _written(ConstructorBlock(load_shape().UVALUES, _assembly(WALL)))

    assert _phpp_u_value(cells, 0.13, 0.04) == pytest.approx(0.1115, abs=5e-5)
    assert [cells[f"L{row}"] for row in (13, 14, 15)] == ["'Other", "'Insulation + Web", "'Insulation + Stud"]


@pytest.mark.parametrize(
    "hb_materials, sections",
    [
        ([_divided(0.2, (STUD, 0.1))], {"N13": "'Stud", "O13": 0.1402, "O21": 0.1}),
        (
            [_divided(0.2, (STUD, 0.1)), _solid(0.1, "Other", 1.0), _divided(0.1, (WEB, 0.1))],
            {"N13": "'Stud", "O13": 0.1402, "N15": "'Web", "O15": 0.1298, "O21": 0.1},
        ),
        (
            [_divided(0.2, (STUD, 0.1), (WEB, 0.05))],
            {"N13": "'Stud", "O13": 0.1402, "O21": 0.1, "P13": "'Web", "Q13": 0.1298, "Q21": 0.05},
        ),
    ],
    ids=["one divided layer", "equal shares", "three materials"],
)
def test_layers_that_fit_the_sections_keep_their_materials(hb_materials, sections) -> None:
    block = ConstructorBlock(load_shape().UVALUES, _assembly(hb_materials))

    assert not block.combines_materials
    cells = {
        item.xl_range: item.write_value
        for item in block.create_xl_items("U-values", START_ROW)
        if item.xl_range[0] in "NOPQ"
    }
    assert cells == {
        cell: pytest.approx(value) if isinstance(value, float) else value for cell, value in sections.items()
    }


def test_a_layer_with_more_materials_than_sections_becomes_one_material() -> None:
    hb_materials = [_divided(0.2, (STUD, 0.1), (WEB, 0.05), (("Steel", 50.0), 0.001)), _divided(0.1, (STUD, 0.1))]
    block = ConstructorBlock(load_shape().UVALUES, _assembly(hb_materials))

    cells = _written(block)

    expected = 1 / get_r_value_mean_of_limits(hb_materials, 0.13, 0.04)
    assert _phpp_u_value(cells, 0.13, 0.04) == pytest.approx(expected, rel=1e-5)


def test_a_material_with_no_conductivity_gets_the_one_of_the_layer() -> None:
    hb_materials = [_divided(0.2, (("Unknown", 0.0), 0.4)), _divided(0.1, (STUD, 0.1))]

    cells = _written(ConstructorBlock(load_shape().UVALUES, _assembly(hb_materials)))

    expected = 1 / get_r_value_mean_of_limits(hb_materials, 0.13, 0.04)
    assert _phpp_u_value(cells, 0.13, 0.04) == pytest.approx(expected, rel=1e-5)


def test_thin_layers_of_metal_get_a_conductivity_between_those_of_their_materials() -> None:
    hb_materials = [
        _solid(1.000004, "Other", 1.0),
        _divided(0.0002, (("Steel", 200.0), 0.1)),
        _divided(0.0002, (("Copper", 400.0), 0.2)),
    ]

    cells = _written(ConstructorBlock(load_shape().UVALUES, _assembly(hb_materials)))

    assert 0.0398 < cells["M14"] < 200 and 0.0398 < cells["M15"] < 400


def test_a_grid_with_too_many_paths_gets_the_lower_limit() -> None:
    framing = [((f"Material {i}", 0.05 + 0.00137 * i**2), 0.05) for i in range(9)]
    hb_materials = [_divided(0.05 + 0.0071 * i, *framing) for i in range(6)]

    cells = _written(ConstructorBlock(load_shape().UVALUES, _assembly(hb_materials)))

    assert cells["M13"] == pytest.approx(hb_materials[0].properties.ph.divisions.get_equivalent_conductivity())


def test_the_user_is_told_which_assemblies_were_combined() -> None:
    phx_project = PhxProject()
    for name, hb_materials in (("Framed floor", FLOOR), ("Stud wall", [_divided(0.2, (STUD, 0.1))])):
        phx_project.add_assembly_type(_assembly(hb_materials, name), name)
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape()
    connection.u_values = SimpleNamespace(write_constructor_blocks=Mock())
    connection.xl = SimpleNamespace(warn=Mock())

    connection.write_project_constructions(phx_project)

    [warning] = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert "PHPPCombinedLayersWarning" in warning
    assert "'Framed floor'" in warning and "Stud wall" not in warning


def test_with_variants_only_an_assembly_that_is_not_linked_keeps_the_equivalent_values() -> None:
    shape = load_shape().UVALUES
    book = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: {"L7": shape.constructor.locator_string_header}})
    u_values = UValues(XLConnection(xl_framework=book, output=lambda _: None), shape)
    u_values.write_constructor_blocks([ConstructorBlock(shape, _assembly(FLOOR))])

    def layer_cells() -> dict[str, object]:
        cells = book.books.active.sheets[shape.name].cells
        return {cell_name(column, row): value for (column, row), value in cells.items() if column >= 12 and row >= 13}

    before = layer_cells()
    assert u_values.activate_variants([]) == ["Assembly"]
    assert layer_cells() == before and before["L14"] == "Insulation + Stud"

    assert u_values.activate_variants([VariantAssemblyLayerName("a", "Assembly")]) == []
    assert layer_cells() == {"M13": "=F13", "R13": "=G13"}
