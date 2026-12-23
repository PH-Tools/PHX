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


def test_an_assembly_with_no_name_keeps_its_layers() -> None:
    fake_xl, u_values = _connect()
    unnamed = _assembly("")
    _write(u_values, unnamed)
    before = dict(fake_xl.books.active.sheets[u_values.shape.name].cells)

    assert u_values.get_constructor_phpp_id(unnamed) == "01ud-"
    assert u_values.activate_variants([]) == ["(an Assembly with no name)"]
    after = fake_xl.books.active.sheets[u_values.shape.name].cells
    assert {k: v for k, v in after.items() if v is not None} == {k: v for k, v in before.items() if v is not None}


def test_writing_or_clearing_a_single_block_updates_the_ids() -> None:
    _, u_values = _connect()
    wall, roof, floor = _assembly("Wall"), _assembly("Roof"), _assembly("Floor")
    _write(u_values, wall)
    roof.id_num, floor.id_num = 2, 3

    assert u_values.add_new_phx_construction(roof) == "02ud-Roof"
    assert u_values.get_constructor_phpp_id(roof) == "02ud-Roof"
    assert u_values.get_constructor_phpp_id(wall) == "01ud-Wall"

    u_values.write_single_PHX_construction(floor, FIRST_BLOCK)
    assert u_values.get_constructor_phpp_id(floor) == "01ud-Floor"
    with pytest.raises(KeyError):
        u_values.get_constructor_phpp_id(wall)

    u_values.clear_single_constructor_data(FIRST_BLOCK, _clear_name=True)
    with pytest.raises(KeyError):
        u_values.get_constructor_phpp_id(floor)


def test_a_name_changed_in_the_workbook_is_found_without_the_cache() -> None:
    fake_xl, u_values = _connect()
    _write(u_values, _assembly("Wall"))
    assert u_values.get_constructor_phpp_id_by_name("Wall") == "01ud-Wall"

    inputs = u_values.shape.constructor.inputs
    name_cell = f"{inputs.display_name.column}{FIRST_BLOCK + inputs.name_row_offset}"
    fake_xl.books.active.sheets[u_values.shape.name].range(name_cell).value = "Changed"

    assert u_values.get_constructor_phpp_id_by_name("Changed") == "01ud-Changed"
    assert u_values.get_constructor_phpp_id_by_name("Wall") is None


@pytest.mark.parametrize("section", ["glazings", "frames"])
def test_a_component_name_is_searched_in_its_entry_section_only(section: str) -> None:
    shape = load_shape("EN_10_6.json").COMPONENTS
    column = str(getattr(shape, section).inputs.description.column)
    id_column = str(getattr(shape, section).inputs.id.column)
    seed = {f"{id_column}{row}": f"{row - 12:02d}ud" for row in range(13, 112)}
    seed |= {f"{shape.frames.locator_col_header}8": shape.frames.locator_string_header}
    seed |= {f"{column}5": "Triple", f"{column}20": "Triple", f"{column}120": "Library", f"{id_column}120": "0001gl03"}
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    block = getattr(Components(XLConnection(xl_framework=fake_xl), shape), section)

    if section == "glazings":
        assert block.get_glazing_phpp_id_by_name("Triple") == "08ud-Triple"
        assert block.get_glazing_phpp_id_by_name("Library") is None
    else:
        assert block.get_frame_phpp_id_by_name("Triple") == "08ud-Triple"
        with pytest.raises(Exception, match="Cannot find a Frame"):
            block.get_frame_phpp_id_by_name("Library")


@pytest.mark.parametrize("section", ["glazings", "frames"])
def test_a_component_row_with_no_id_is_refused(section: str) -> None:
    shape = load_shape("EN_10_6.json").COMPONENTS
    column = str(getattr(shape, section).inputs.description.column)
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: {f"{column}21": "No ID"}})
    block = getattr(Components(XLConnection(xl_framework=fake_xl), shape), section)
    by_row = block.get_glazing_phpp_id_by_row_num if section == "glazings" else block.get_frame_phpp_id_by_row_num

    with pytest.raises(ResolveComponentIDException, match="'No ID'"):
        by_row(21)
