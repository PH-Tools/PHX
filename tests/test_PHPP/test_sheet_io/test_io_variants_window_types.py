# -*- Python Version: 3.10 -*-

"""Tests for writing window types to the PHPP 'Variants' worksheet."""

import pytest

from PHX.PHPP.sheet_io.io_variants import Variants
from PHX.PHPP.sheet_io.io_windows import Windows
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

ASSEMBLIES_ROW = 10
WINDOWS_ROW = 20


def _variants(_shape_filename: str, _row_step: int, _slots: int = 3) -> tuple[Variants, FakeXLFramework, list[str]]:
    """Return a Variants controller on a synthetic worksheet with '_slots' window types, '_row_step' rows apart."""
    shape = load_shape(_shape_filename).VARIANTS
    name_col = shape.windows.input_col
    id_col = chr(ord(name_col) - 1)
    first_row = WINDOWS_ROW + 1
    end_row = first_row + _slots * _row_step
    seed = {
        f"{shape.input_header.locator_col_header}5": shape.input_header.locator_string_header,
        f"{name_col}{ASSEMBLIES_ROW}": shape.assemblies.locator_string_header,
        f"{name_col}{WINDOWS_ROW}": shape.windows.locator_string_header,
        f"{name_col}{end_row}": shape.ventilation.locator_string_header,
        # -- An ID beyond the block, which must not be taken for a window type.
        f"{id_col}{end_row + 1}": "z",
    }
    seed.update({"B11": "01ud", "B13": "02ud", "B15": "03ud"})
    for slot in range(_slots):
        row = first_row + slot * _row_step
        seed.update({f"{id_col}{row}": "abcdefg"[slot], f"{name_col}{row + _row_step - 1}": "label"})
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})
    warnings: list[str] = []

    def output(message: str) -> None:
        if "Warning" in message:
            warnings.append(message)

    return Variants(XLConnection(xl_framework=fake_xl, output=output), shape), fake_xl, warnings


@pytest.mark.parametrize("shape_filename, row_step, name_col", [("EN_9_6A.json", 8, "B"), ("EN_10_6.json", 9, "C")])
def test_each_distinct_type_is_written_once_beside_its_own_id(shape_filename, row_step, name_col) -> None:
    variants, fake_xl, warnings = _variants(shape_filename, row_step)

    ids = variants.write_window_types(["Fixed", "Casement", "Fixed", "Casement"])

    assert {name: item.phpp_id for name, item in ids.items()} == {"Casement": "a-Casement", "Fixed": "b-Fixed"}
    assert fake_xl.written_state() == {"Variants": {f"{name_col}21": "Casement", f"{name_col}{21 + row_step}": "Fixed"}}
    assert warnings == []


def test_types_past_the_last_slot_are_reported_and_not_written() -> None:
    variants, fake_xl, warnings = _variants("EN_10_6.json", 9, _slots=2)

    ids = variants.write_window_types(["A", "B", "C", "D"])

    assert set(ids) == {"A", "B"}
    assert fake_xl.written_state() == {"Variants": {"C21": "A", "C30": "B"}}
    assert len(warnings) == 1
    assert "4 window types" in warnings[0] and "2" in warnings[0] and "C, D" in warnings[0]


def test_no_types_leaves_the_worksheet_untouched() -> None:
    variants, fake_xl, warnings = _variants("EN_10_6.json", 9)

    assert variants.write_window_types([]) == {}
    assert fake_xl.written_state() == {} and warnings == []


def test_ids_match_the_names_as_excel_stores_them() -> None:
    variants, fake_xl, _ = _variants("EN_10_6.json", 9)

    ids = variants.write_window_types(["", "'Quoted", "1-2"])

    stored = fake_xl.written_state()["Variants"]
    assert [item.phpp_id for item in ids.values()] == [f"a-{stored['C21']}", f"b-{stored['C30']}"]
    assert stored == {"C21": "'Quoted", "C30": "1-2"}


def test_a_type_named_like_the_next_section_is_not_taken_for_its_header() -> None:
    variants, fake_xl, _ = _variants("EN_10_6.json", 9)
    variants.write_window_types(["Casement", "Ventilation"])

    second_export = Variants(XLConnection(xl_framework=fake_xl), variants.shape)

    assert second_export.get_window_type_slots() == [("a", 21), ("b", 30), ("c", 39)]
    assert second_export.get_ventilation_start() == 48


@pytest.mark.parametrize("shape_filename, row_step, name_col", [("EN_9_6A.json", 8, "B"), ("EN_10_6.json", 9, "C")])
def test_single_type_is_written_to_a_numbered_slot_and_read_back(shape_filename, row_step, name_col) -> None:
    variants, fake_xl, _ = _variants(shape_filename, row_step)

    variants.write_window_type("Fixed", 1)

    assert fake_xl.written_state() == {"Variants": {f"{name_col}{21 + row_step}": "Fixed"}}
    assert {name: item.phpp_id for name, item in variants.get_window_type_phpp_ids().items()} == {"Fixed": "b-Fixed"}


def test_single_type_outside_the_slots_raises() -> None:
    variants, fake_xl, _ = _variants("EN_10_6.json", 9)

    with pytest.raises(ValueError, match="3 slots"):
        variants.write_window_type("Fixed", 3)
    assert fake_xl.written_state() == {}


def test_activating_variants_leaves_a_window_without_a_type_on_its_own_components() -> None:
    shape = load_shape("EN_10_6.json").WINDOWS
    inputs = shape.window_rows.inputs
    quantity, type_, glazing = inputs.quantity.column, inputs.variant_input.column, inputs.glazing_id.column
    seed = {
        f"{shape.window_rows.locator_col_entry}8": shape.window_rows.locator_string_entry,
        f"{shape.window_rows_end.locator_col_entry}20": shape.window_rows_end.locator_string_entry,
        **{f"{quantity}10": 1.0, f"{type_}10": "a-Casement", f"{glazing}10": "01ud-G"},
        **{f"{quantity}11": 1.0, f"{glazing}11": "02ud-G"},
    }
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})

    Windows(XLConnection(xl_framework=fake_xl), shape).activate_variants()

    written = fake_xl.written_state()[shape.name]
    assert written[f"{glazing}10"].startswith("=")
    assert f"{glazing}11" not in written and f"{inputs.frame_id.column}11" not in written
    assert f"{glazing}12" in written  # -- an empty row is still linked, for windows added later


def test_reexport_keeps_a_window_types_slot() -> None:
    variants, fake_xl, warnings = _variants("EN_10_6.json", 9)
    variants.write_window_types(["Casement"])

    ids = variants.write_window_types(["Awning", "Casement"])

    assert {name: item.phpp_id for name, item in ids.items()} == {
        "Awning": "b-Awning",
        "Casement": "a-Casement",
    }
    assert fake_xl.written_state() == {"Variants": {"C21": "Casement", "C30": "Awning"}}
    assert warnings == []


def test_reexport_leaves_a_stale_window_type_in_its_slot() -> None:
    variants, fake_xl, warnings = _variants("EN_10_6.json", 9)
    variants.write_window_types(["Old"])

    ids = variants.write_window_types(["Casement"])

    assert {name: item.phpp_id for name, item in ids.items()} == {"Casement": "b-Casement"}
    assert fake_xl.written_state() == {"Variants": {"C21": "Old", "C30": "Casement"}}
    assert len(warnings) == 1
    assert "Old" in warnings[0]


def test_stale_window_types_can_leave_no_slot_for_a_new_type() -> None:
    variants, fake_xl, warnings = _variants("EN_10_6.json", 9, _slots=2)
    variants.write_window_types(["Old1", "Old2"])

    ids = variants.write_window_types(["Casement"])

    assert ids == {}
    assert fake_xl.written_state() == {"Variants": {"C21": "Old1", "C30": "Old2"}}
    assert any("Casement" in warning for warning in warnings)
    assert any("Old1" in warning and "Old2" in warning for warning in warnings)


def test_reexport_keeps_an_assemblys_slot() -> None:
    variants, fake_xl, warnings = _variants("EN_10_6.json", 9)
    variants.write_assembly_layers(["Roof"])

    variants.write_assembly_layers(["Attic", "Roof"])

    written = fake_xl.written_state()["Variants"]
    assert written["C11"].endswith("Roof")
    assert written["C13"].endswith("Attic")
    assert warnings == []


def test_reexport_leaves_a_stale_assembly_in_its_slot() -> None:
    variants, fake_xl, warnings = _variants("EN_10_6.json", 9)
    variants.write_assembly_layers(["Old", "Roof"])

    variants.write_assembly_layers(["Roof", "Wall"])

    written = fake_xl.written_state()["Variants"]
    assert written["C11"].endswith("Old")
    assert written["C13"].endswith("Roof")
    assert written["C15"].endswith("Wall")
    assert len(warnings) == 1
    assert "Old" in warnings[0]
