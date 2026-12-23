# -*- Python Version: 3.10 -*-

"""Tests that each Assembly keeps the PHPP ID of its own 'U-Values' block, whatever it is called."""

import pytest

from PHX.model.constructions import PhxConstructionOpaque, PhxLayer, PhxMaterial
from PHX.PHPP.phpp_model.uvalues_constructor import ConstructorBlock
from PHX.PHPP.sheet_io.io_components import Components
from PHX.PHPP.sheet_io.io_exceptions import ResolveComponentIDException
from PHX.PHPP.sheet_io.io_u_values import UValues
from PHX.PHPP.sheet_io.io_variants import VariantAssemblyLayerName
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import col_offset
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

ROWS_PER_BLOCK = 21
FIRST_BLOCK = 6


def _connect(_blocks: int = 4, _without_id: int | None = None) -> tuple[FakeXLFramework, UValues]:
    """A worksheet with '_blocks' empty blocks. Block '_without_id' has an empty ID cell."""
    shape = load_shape("EN_10_6.json").UVALUES
    constructor = shape.constructor
    id_column = col_offset(str(constructor.inputs.display_name.column), constructor.inputs.phpp_id_num_col_offset)
    seed = {}
    for i in range(_blocks):
        start_row = FIRST_BLOCK + i * ROWS_PER_BLOCK
        seed[f"{constructor.locator_col_header}{start_row + 1}"] = constructor.locator_string_header
        if i != _without_id:
            seed[f"{id_column}{start_row + constructor.inputs.name_row_offset}"] = f"{i + 1:02d}ud"
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    return fake_xl, UValues(XLConnection(xl_framework=fake_xl), shape)


def _assembly(_name: str, _material: str = "Insulation", _conductivity: float = 0.04) -> PhxConstructionOpaque:
    assembly = PhxConstructionOpaque()
    assembly.display_name = _name
    layer = PhxLayer(thickness_m=0.1)
    layer.set_material(PhxMaterial(display_name=_material, conductivity=_conductivity))
    assembly.layers.append(layer)
    return assembly


def _write(_u_values: UValues, *_assemblies: PhxConstructionOpaque) -> None:
    for id_num, assembly in enumerate(_assemblies, start=1):
        assembly.id_num = id_num
    _u_values.write_constructor_blocks([ConstructorBlock(_u_values.shape, assembly) for assembly in _assemblies])


def test_assemblies_that_share_a_name_have_their_own_ids() -> None:
    _, u_values = _connect()
    first, second = _assembly("Wall"), _assembly("Wall", _conductivity=0.4)
    _write(u_values, first, second)

    assert u_values.get_constructor_phpp_id(first) == "01ud-Wall"
    assert u_values.get_constructor_phpp_id(second) == "02ud-Wall"


def test_an_assembly_that_moves_to_another_block_gets_the_id_of_that_block() -> None:
    _, u_values = _connect()
    first, second = _assembly("Wall"), _assembly("Roof")
    _write(u_values, first, second)
    assert u_values.get_constructor_phpp_id(second) == "02ud-Roof"

    _write(u_values, second)

    assert u_values.get_constructor_phpp_id(second) == "01ud-Roof"
    with pytest.raises(KeyError):
        first.id_num = 99
        u_values.get_constructor_phpp_id(first)


def test_a_layer_with_the_name_of_an_assembly_is_not_mistaken_for_it() -> None:
    _, u_values = _connect()
    wall, brick = _assembly("Wall", _material="Brick"), _assembly("Brick")
    _write(u_values, wall, brick)

    assert u_values.get_constructor_phpp_id(brick) == "02ud-Brick"
    assert u_values.get_constructor_phpp_id_by_name("Brick") == "02ud-Brick"
    assert u_values.get_constructor_phpp_id_by_name("Insulation") is None


def test_a_block_with_no_id_is_refused() -> None:
    _, u_values = _connect(_without_id=1)
    wall, roof = _assembly("Wall"), _assembly("Roof")
    _write(u_values, wall, roof)

    with pytest.raises(ResolveComponentIDException, match="'Roof'"):
        u_values.get_constructor_phpp_id(roof)
    with pytest.raises(ResolveComponentIDException, match="'Roof'"):
        u_values.get_constructor_phpp_id_by_name("Roof")


def test_variants_link_only_the_assemblies_that_have_a_slot() -> None:
    fake_xl, u_values = _connect()
    inputs = u_values.shape.constructor.inputs
    _write(u_values, _assembly("Wall"), _assembly("Wall", _conductivity=0.4), _assembly("Roof"))
    (sheet,) = fake_xl.books.active.sheets
    before = dict(sheet.cells)

    not_linked = u_values.activate_variants(
        [VariantAssemblyLayerName("a", "Wall"), VariantAssemblyLayerName("b", "Wall")]
    )

    assert not_linked == ["Roof"]
    layer_rows = [FIRST_BLOCK + i * ROWS_PER_BLOCK + inputs.first_layer_row_offset for i in range(3)]
    links = [sheet.range(f"{inputs.variants_layer_name}{row}").value for row in layer_rows]
    assert links == ["a-Wall", "b-Wall", None]
    # -- The Assembly without a slot is untouched: its layers and its surface-resistance selectors are still there.
    roof_rows = range(FIRST_BLOCK + 2 * ROWS_PER_BLOCK, FIRST_BLOCK + 3 * ROWS_PER_BLOCK)
    assert {key: v for key, v in sheet.cells.items() if key[1] in roof_rows and v is not None} == {
        key: v for key, v in before.items() if key[1] in roof_rows and v is not None
    }


@pytest.mark.parametrize("section", ["glazings", "frames"])
def test_a_component_name_is_searched_in_its_entry_section_only(section: str) -> None:
    shape = load_shape("EN_10_6.json").COMPONENTS
    column = str(getattr(shape, section).inputs.description.column)
    seed = {
        f"{column}5": "Triple",
        f"{column}20": "Triple",
        f"{col_offset(column, -1)}20": "03ud",
        f"{column}21": "No ID",
    }
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    block = getattr(Components(XLConnection(xl_framework=fake_xl), shape), section)
    block._section_first_entry_row, block._section_last_entry_row = 13, 60
    find = block.get_glazing_phpp_id_by_name if section == "glazings" else block.get_frame_phpp_id_by_name

    assert find("Triple") == "03ud-Triple"
    with pytest.raises(ResolveComponentIDException, match="'No ID'"):
        find("No ID")
