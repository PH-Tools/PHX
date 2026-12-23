# -*- Python Version: 3.10 -*-

"""Tests for writing window types to the PHPP 'Variants' worksheet."""

import pytest

from PHX.PHPP.sheet_io.io_variants import Variants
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
    for slot in range(_slots):
        row = first_row + slot * _row_step
        seed[f"{id_col}{row}"] = "abcdefg"[slot]
        seed[f"{name_col}{row + _row_step - 1}"] = "label"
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
