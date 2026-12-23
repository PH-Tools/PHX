# -*- Python Version: 3.10 -*-

"""Tests that the 'U-Values' writer checks its capacity first, and leaves nothing of an earlier export behind."""

import copy
import json
import pathlib

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model.constructions import PhxConstructionOpaque, PhxLayer, PhxMaterial
from PHX.model.project import PhxProject
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.uvalues_constructor import ConstructorBlock
from PHX.PHPP.sheet_io.io_exceptions import SurfaceAssemblyException, UValuesCapacityException
from PHX.PHPP.sheet_io.io_u_values import UValues
from PHX.PHPP.sheet_io.io_variants import VariantAssemblyLayerName
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

REPLAY_DIR = pathlib.Path("tests", "test_xl_replay", "fixtures")
ROWS_PER_BLOCK = 21


def _connect(_shape_filename: str, _blocks: int) -> tuple[FakeXLFramework, UValues]:
    shape = load_shape(_shape_filename).UVALUES
    header = shape.constructor
    seed = {
        f"{header.locator_col_header}{7 + i * ROWS_PER_BLOCK}": header.locator_string_header for i in range(_blocks)
    }
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    return fake_xl, UValues(XLConnection(xl_framework=fake_xl), shape)


def _assembly(_name: str) -> PhxConstructionOpaque:
    """An Assembly with framing in it, so that it fills all three sections of a block."""
    assembly = PhxConstructionOpaque()
    assembly.display_name = _name
    for i in range(8):
        materials = [
            PhxMaterial(display_name=f"{_name} layer {i} section {n}", conductivity=0.04 * n) for n in (1, 2, 3)
        ]
        layer = PhxLayer(thickness_m=0.1)
        layer.set_material(materials[0])
        layer.divisions.set_column_widths([0.7, 0.2, 0.1])
        layer.divisions.set_row_heights([1.0])
        for column, material in enumerate(materials):
            layer.divisions.set_cell_material(column, 0, material)
        assembly.layers.append(layer)
    return assembly


def _blocks(_u_values: UValues, _count: int) -> list[ConstructorBlock]:
    return [ConstructorBlock(_u_values.shape, _assembly(f"Assembly {i:02d}")) for i in range(_count)]


def _cells(_fake_xl: FakeXLFramework) -> dict[tuple[int, int], object]:
    (sheet,) = _fake_xl.books.active.sheets
    return dict(sheet.cells)


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_an_oversized_list_is_refused_before_anything_is_cleared(shape_filename: str) -> None:
    fake_xl, u_values = _connect(shape_filename, _blocks=4)
    u_values.write_constructor_blocks(_blocks(u_values, 4))  # -- an exact fit
    before = _cells(fake_xl)
    assert u_values.get_used_constructor_names() == [f"Assembly {i:02d}" for i in range(4)]

    with pytest.raises(UValuesCapacityException, match=r"has 6 Assemblies.* has room for 4 \(2 too many\)"):
        u_values.write_constructor_blocks(_blocks(u_values, 6))

    assert _cells(fake_xl) == before


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_a_shorter_list_leaves_no_trace_of_the_longer_one(shape_filename: str) -> None:
    fake_xl, u_values = _connect(shape_filename, _blocks=12)
    fresh_xl, fresh_u_values = _connect(shape_filename, _blocks=12)

    u_values.write_constructor_blocks(_blocks(u_values, 10))
    percentage = u_values.shape.constructor.inputs.sec_2_percentage
    assert fake_xl.written_state()[u_values.shape.name][f"{percentage.column}{6 + percentage.row}"] == pytest.approx(
        0.2
    )

    u_values.write_constructor_blocks(_blocks(u_values, 3))
    fresh_u_values.write_constructor_blocks(_blocks(fresh_u_values, 3))

    assert _cells(fake_xl) == _cells(fresh_xl)

    # -- Variants activation empties the layers and keeps the three names.
    variants = [VariantAssemblyLayerName(f"{i + 1:02d}ud", f"Assembly {i:02d}") for i in range(3)]
    u_values.activate_variants(variants)
    fresh_u_values.activate_variants(variants)

    assert _cells(fake_xl) == _cells(fresh_xl)
    assert u_values.get_used_constructor_names() == ["Assembly 00", "Assembly 01", "Assembly 02"]
    assert not [value for value in _cells(fake_xl).values() if "layer" in str(value)]


def test_a_shorter_list_clears_the_variants_links_and_ids_of_the_longer_one() -> None:
    fake_xl, u_values = _connect("EN_10_6.json", _blocks=12)
    (sheet,) = fake_xl.books.active.sheets
    for i in range(12):
        sheet.cells[(17, 8 + i * ROWS_PER_BLOCK)] = f"{i + 1:02d}ud"  # -- PHPP's own block IDs, in Q
    blocks = _blocks(u_values, 10)
    u_values.write_constructor_blocks(blocks)
    u_values.activate_variants([VariantAssemblyLayerName(f"{i:02d}", f"Assembly {i:02d}") for i in range(10)])
    link_column = u_values.shape.constructor.inputs.variants_layer_name
    assert len([value for value in sheet.range(f"{link_column}1:{link_column}260").value if value]) == 10
    assert u_values.get_constructor_phpp_id_by_name("Assembly 09", _use_cache=True) == "10ud-Assembly 09"

    u_values.write_constructor_blocks(blocks[7:])

    assert not any(sheet.range(f"{link_column}1:{link_column}260").value)
    assert u_values.get_constructor_phpp_id_by_name("Assembly 09", _use_cache=True) == "03ud-Assembly 09"


def test_blocks_are_located_correctly_when_excel_drops_an_error_cell() -> None:
    # xlwings on macOS leaves error cells out of a block read, which shifts every row below them.
    _, u_values = _connect("EN_10_6.json", _blocks=3)
    read_column = u_values.xl.get_single_column_data
    u_values.xl.get_single_column_data = lambda **kwargs: read_column(**kwargs)[1:]  # type: ignore[method-assign]

    assert u_values.get_start_rows() == [6, 27, 48]


def test_blocks_are_counted_again_after_a_recalculation() -> None:
    fake_xl, u_values = _connect("EN_10_6.json", _blocks=2)
    with pytest.raises(UValuesCapacityException):
        u_values.check_constructor_capacity(3)

    (sheet,) = fake_xl.books.active.sheets
    sheet.cells[(12, 7 + 2 * ROWS_PER_BLOCK)] = u_values.shape.constructor.locator_string_header
    u_values.xl.calculate()

    u_values.check_constructor_capacity(3)


def test_a_worksheet_with_no_blocks_has_nothing_to_clear() -> None:
    fake_xl, u_values = _connect("EN_10_6.json", _blocks=0)
    u_values.write_constructor_blocks([])
    assert fake_xl.written_state() == {}


# -----------------------------------------------------------------------------
# -- The full export


def _single_zone_export(_n_assemblies: int) -> tuple[FakeXLFramework, PHPPConnection, PhxProject]:
    """The replay workbook (60 constructor blocks) and its project, padded to '_n_assemblies' Assemblies."""
    fixture = json.loads((REPLAY_DIR / "single_zone_replay.json").read_text(encoding="utf-8"))
    climate_names = {"Klima_Region": "D9", "Klima_Region2": "D10", "Klima_Standort": "D12"}
    climate_names |= {"Klimadaten_Muster": "D67", "Klimadaten_Muster_Quelle": "E76"}
    fake_xl = FakeXLFramework(
        fixture["sheet_names"], fixture["seed"], fixture["epoch_deltas"], named_ranges={"Climate": climate_names}
    )
    hb_dict = read_HBJSON_file.read_hb_json_from_file(REPLAY_DIR / "Single_Zone.hbjson")
    phx_project = create_project.convert_hb_model_to_PhxProject(
        read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_dict), _group_components=True
    )
    with phx_project.identity_scope():
        while len(phx_project.assembly_types) < _n_assemblies:
            extra = PhxConstructionOpaque()
            extra.layers = copy.copy(next(iter(phx_project.assembly_types.values())).layers)
            extra.display_name = extra.identifier = f"Extra {len(phx_project.assembly_types)}"
            phx_project.assembly_types[extra.identifier] = extra
    return fake_xl, PHPPConnection(XLConnection(xl_framework=fake_xl)), phx_project


def test_an_oversized_project_stops_before_the_first_write_to_any_worksheet() -> None:
    fake_xl, phpp, phx_project = _single_zone_export(61)

    with pytest.raises(UValuesCapacityException, match=r"has 61 Assemblies.* has room for 60 \(1 too many\)"):
        write_phx_project_to_phpp(phpp, phx_project)

    assert fake_xl.written_state() == {}


def test_a_project_that_fills_every_block_is_exported() -> None:
    fake_xl, phpp, phx_project = _single_zone_export(60)

    write_phx_project_to_phpp(phpp, phx_project)

    assert len(phpp.u_values.get_used_constructor_names()) == 60


@pytest.mark.parametrize("same_id_num", [False, True])
def test_a_surface_whose_assembly_is_not_in_the_project_stops_before_the_first_write(same_id_num: bool) -> None:
    fake_xl, phpp, phx_project = _single_zone_export(1)
    component = phx_project.variants[0].building.opaque_components[0]
    stray = PhxConstructionOpaque()
    stray.display_name = component.assembly.display_name
    stray.id_num = component.assembly.id_num if same_id_num else 999
    component.assembly = stray  # -- 'assembly_type_id_num' still points at the project's Assembly

    with pytest.raises(SurfaceAssemblyException, match=component.polygons[0].display_name):
        write_phx_project_to_phpp(phpp, phx_project)

    assert fake_xl.written_state() == {}
