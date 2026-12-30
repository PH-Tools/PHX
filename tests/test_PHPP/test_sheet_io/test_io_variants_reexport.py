# -*- Python Version: 3.10 -*-

"""Tests for exporting again to a 'Variants' worksheet where the user has typed values beside the names."""

from string import ascii_lowercase

import pytest

from PHX.PHPP.sheet_io.io_variants import Variants
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import col_offset
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeRange, FakeXLFramework, parse_cell


class Sheet:
    """A synthetic Variants worksheet with 26 slots in one section, as PHPP 9 or PHPP 10 lays it out."""

    def __init__(self, _shape_filename: str, _section: str) -> None:
        self.shape = load_shape(_shape_filename).VARIANTS
        self.section = _section
        block = getattr(self.shape, _section)
        self.name_col = block.input_col
        is_version_9 = _shape_filename.startswith("EN_9")
        self.rows_per_slot = {"assemblies": 2, "windows": 8 if is_version_9 else 9}[_section]
        self.first_row = {"assemblies": 11, "windows": 71}[_section]
        id_col = col_offset(self.name_col, -1)
        formula_col = col_offset(self.shape.active_value_column, 1)
        seed: dict[str, object] = {
            f"{self.shape.input_header.locator_col_header}5": self.shape.input_header.locator_string_header,
            f"{self.shape.assemblies.locator_col_header}10": self.shape.assemblies.locator_string_header,
            f"{self.shape.windows.locator_col_header}70": self.shape.windows.locator_string_header,
        }
        for letter in ascii_lowercase:
            seed[f"{id_col}{self.row(letter)}"] = letter
            # -- PHPP's own formula column, and its active value: neither is something the user typed.
            seed[f"{formula_col}{self.row(letter) + 1}"] = "=1"
            seed[f"{self.shape.active_value_column}{self.row(letter) + 1}"] = 1000
        self.xl = FakeXLFramework(sheet_names=[self.shape.name], seed={self.shape.name: seed})
        self.cells = self.xl.books.active.sheets[self.shape.name]
        self.warnings: list[str] = []

    def row(self, _letter: str) -> int:
        return self.first_row + ascii_lowercase.index(_letter) * self.rows_per_slot

    def type_value(self, _letter: str, _value: object = 0.035, _variant: int = 1, _row: int = 1) -> None:
        column = col_offset(self.shape.active_value_column, 1 + _variant)
        self.cells.range(f"{column}{self.row(_letter) + _row}").value = _value

    def type_name(self, _letter: str, _name: str | None) -> None:
        self.cells.range(f"{self.name_col}{self.row(_letter)}").value = _name

    def connect(self) -> Variants:
        xl = XLConnection(xl_framework=self.xl, output=lambda _: None, warn=lambda text: self.warnings.append(text))
        return Variants(xl, self.shape)

    def export(self, *_names: str, connection: Variants | None = None) -> list[str]:
        """Write the names, with a new connection as a new export does. Return the PHPP IDs."""
        self.warnings.clear()
        variants = connection or self.connect()
        if self.section == "assemblies":
            return [item.phpp_id for item in variants.write_assembly_layers(_names)]
        return [item.phpp_id for item in variants.write_window_types(_names).values()]

    def names(self) -> dict[str, object]:
        cells = {letter: self.cells.range(f"{self.name_col}{self.row(letter)}").value for letter in ascii_lowercase}
        return {letter: name for letter, name in cells.items() if name}


@pytest.fixture(params=["EN_9_6A.json", "EN_10_6.json"])
def shape_filename(request) -> str:
    return request.param


@pytest.fixture(params=["assemblies", "windows"])
def sheet(shape_filename: str, request) -> Sheet:
    return Sheet(shape_filename, request.param)


def test_a_name_keeps_its_slot_when_others_are_added_removed_and_reordered(sheet: Sheet) -> None:
    assert sheet.export("Wall", "Roof", "Slab") == ["a-Roof", "b-Slab", "c-Wall"]
    for letter in "abc":
        sheet.type_value(letter)

    assert sheet.export("Wall", "Attic", "Roof", "Slab") == ["a-Roof", "b-Slab", "c-Wall", "d-Attic"]
    assert sheet.warnings == []
    assert sheet.export("Wall", "Attic", "Slab") == ["b-Slab", "c-Wall", "d-Attic"]


def test_a_slot_with_typed_values_keeps_its_unused_name_and_the_user_is_told(sheet: Sheet) -> None:
    sheet.export("Old Wall", "Roof")
    sheet.type_value("a", _variant=99, _row=0)  # -- the last variant column

    # -- A renamed item cannot be told from a removed one and a new one.
    assert sheet.export("New Wall", "Roof") == ["b-Roof", "c-New Wall"]

    assert sheet.names() == {"a": "Old Wall", "b": "Roof", "c": "New Wall"}
    assert len(sheet.warnings) == 1
    assert "'Old Wall' (slot a)" in sheet.warnings[0] and "Roof" not in sheet.warnings[0]


def test_an_unused_name_with_no_typed_values_makes_room(sheet: Sheet) -> None:
    sheet.export("Old", "Roof")

    assert sheet.export("New", "Roof") == ["a-New", "b-Roof"]
    assert sheet.names() == {"a": "New", "b": "Roof"}
    assert sheet.warnings == []


def test_a_zero_and_a_formula_with_an_error_count_as_typed_values(sheet: Sheet) -> None:
    sheet.export("Old 1", "Old 2")
    sheet.type_value("a", 0)
    # -- On macOS the value of a cell with an error reads as None. Its formula can still be read.
    column = col_offset(sheet.shape.active_value_column, 2)
    sheet.cells.formulas[parse_cell(f"{column}{sheet.row('b')}")] = "=NA()"

    assert sheet.export("New") == ["c-New"]
    assert "'Old 1' (slot a), 'Old 2' (slot b)" in sheet.warnings[0]


def test_a_block_with_cells_left_out_makes_no_slot_free(sheet: Sheet, monkeypatch) -> None:
    sheet.export("Old")
    compose = FakeRange.__getattr__

    def without_a_cell(self, name: str):
        data = compose(self, name)
        if name in ("formula", "value") and isinstance(data, list) and isinstance(data[0], list):
            data[-1].pop()
        return data

    monkeypatch.setattr(FakeRange, "__getattr__", without_a_cell)

    assert sheet.export("New") == ["b-New"]
    assert "'Old' (slot a)" in sheet.warnings[0]


def test_removing_every_name_still_gives_the_warning(sheet: Sheet) -> None:
    sheet.export("Old")
    sheet.type_value("a")

    assert sheet.export() == []
    assert sheet.names() == {"a": "Old"} and "'Old' (slot a)" in sheet.warnings[0]


def test_a_name_that_the_user_changed_is_read_again_on_the_same_connection(sheet: Sheet) -> None:
    connection = sheet.connect()
    assert sheet.export("Old", connection=connection) == ["a-Old"]
    assert sheet.export("Old", connection=connection) == ["a-Old"]
    sheet.type_name("a", "Mine")
    sheet.type_value("a")

    assert sheet.export("Old", connection=connection) == ["b-Old"]


def test_a_name_that_goes_to_a_slot_with_values_and_no_name_is_reported(sheet: Sheet) -> None:
    sheet.type_value("a")

    assert sheet.export("Roof", "Wall") == ["a-Roof", "b-Wall"]
    assert len(sheet.warnings) == 1
    assert "'Roof' (slot a)" in sheet.warnings[0] and "Wall" not in sheet.warnings[0]


def test_unused_names_with_values_can_leave_no_room(sheet: Sheet) -> None:
    names = [f"Type {i:02d}" for i in range(26)]
    assert len(sheet.export(*names)) == 26
    sheet.type_value("a")
    sheet.type_value("z")

    # -- 24 names stay, one leaves its slot with values, and the last new one finds no slot.
    ids = sheet.export(*names[1:], "A new one")

    assert len(ids) == 25 and "z-Type 25" in ids and not any("A new one" in phpp_id for phpp_id in ids)
    assert sheet.names()["a"] == "Type 00"


def test_assemblies_that_share_a_name_keep_a_slot_each(shape_filename: str) -> None:
    sheet = Sheet(shape_filename, "assemblies")
    assert sheet.export("Wall", "Roof", "Wall") == ["a-Roof", "b-Wall", "c-Wall"]
    for letter in "abc":
        sheet.type_value(letter)

    assert sheet.export("Attic", "Roof", "Wall", "Wall") == ["a-Roof", "b-Wall", "c-Wall", "d-Attic"]
    assert sheet.warnings == []

    # -- Nothing on the worksheet tells them apart, so the user has to check when their number changes.
    assert sheet.export("Attic", "Roof", "Wall") == ["a-Roof", "b-Wall", "d-Attic"]
    assert "'Wall' (slot c)" in sheet.warnings[0]
    assert "e-Wall" in sheet.export("Attic", "Roof", "Wall", "Wall", "Wall")
    assert "SameName" in sheet.warnings[0] and "'Wall' (slot e)" in sheet.warnings[0]


def test_assembly_names_are_stored_as_text(shape_filename: str) -> None:
    sheet = Sheet(shape_filename, "assemblies")

    assert sheet.export("1-2", "'Quoted") == ["a-'Quoted", "b-1-2"]
    assert sheet.export("1-2", "'Quoted") == ["a-'Quoted", "b-1-2"]
    assert sheet.names() == {"a": "'Quoted", "b": "1-2"}
