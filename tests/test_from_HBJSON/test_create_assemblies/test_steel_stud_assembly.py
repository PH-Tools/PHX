import pathlib

import pytest
from honeybee_energy.construction.opaque import OpaqueConstruction

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.from_HBJSON.create_assemblies import build_layer_from_hb_material
from PHX.model.constructions import PhxConstructionOpaque
from PHX.PHPP.phpp_model.uvalues_constructor import ConstructorBlock
from PHX.to_METr_JSON import metr_schemas
from tests.test_PHPP.test_sheet_io.conftest import load_shape

HBJSON_FILE = pathlib.Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "Multi_Room_Complete.hbjson")
NAME = "My New Assembly"


@pytest.fixture(scope="module")
def steel_stud() -> tuple[OpaqueConstruction, PhxConstructionOpaque]:
    """The same steel-stud Assembly in Honeybee and in PHX."""
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(HBJSON_FILE))
    phx_project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)
    hb_construction = next(c for c in hb_model.properties.energy.constructions if c.display_name == NAME)
    return hb_construction, next(a for a in phx_project.assembly_types.values() if a.display_name == NAME)


def test_steel_stud_assembly_keeps_the_honeybee_r_value(steel_stud) -> None:
    hb_construction, phx_assembly = steel_stud

    assert phx_assembly.r_value == pytest.approx(hb_construction.r_value)
    assert phx_assembly.layers[2].divisions.is_a_steel_stud_cavity
    assert phx_assembly.exchange_materials == []


def test_steel_stud_assembly_exports_only_the_stud_corrected_material(steel_stud) -> None:
    hb_construction, phx_assembly = steel_stud

    shape = load_shape("EN_10_6.json").UVALUES
    written = {
        item.xl_range: item.write_value for item in ConstructorBlock(shape, phx_assembly).create_xl_items("U-Values", 1)
    }
    row = 1 + shape.constructor.inputs.first_layer_row_offset + 2
    inputs = shape.constructor.inputs
    assert written[f"{inputs.sec_1_conductivity.column}{row}"] == pytest.approx(
        hb_construction.materials[2].conductivity
    )
    assert not written.get(f"{inputs.sec_2_conductivity.column}{row}")

    metr = metr_schemas._PhxConstructionOpaque(phx_assembly)
    assert metr["tRes"] == pytest.approx(hb_construction.r_value)
    assert [layer["lExMat"] for layer in metr["lLayer"]] == [[], [], [], []]


def test_wood_framing_stays_a_mixed_layer(steel_stud) -> None:
    hb_construction, _ = steel_stud
    material = hb_construction.materials[2].duplicate()
    grid = material.properties.ph.divisions
    cavity = grid.get_cell_material(0, 0)
    framing = cavity.duplicate()
    framing.identifier, framing.conductivity = "framing", 0.12
    grid.steel_stud_spacing_mm = None
    grid.set_column_widths([1.0, 3.0])
    grid.set_cell_material(0, 0, framing)
    grid.set_cell_material(1, 0, cavity)

    layer = build_layer_from_hb_material(material)

    assert layer.material.conductivity == pytest.approx(cavity.conductivity)
    assert [m.conductivity for m in layer.exchange_materials] == [pytest.approx(0.12)]
