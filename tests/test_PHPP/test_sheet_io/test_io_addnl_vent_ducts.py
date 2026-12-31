# -*- Python Version: 3.10 -*-

"""Tests for the PHPP Additional Ventilation duct-section locator."""

from pathlib import Path
from unittest.mock import Mock, call

import pytest

from PHX.PHPP.phpp_localization.shape_model import PhppShape
from PHX.PHPP.sheet_io.io_addnl_vent import VentDucts
from PHX.xl.xl_app import XLConnection
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

SHAPE_DIR = Path("PHX", "PHPP", "phpp_localization")
SHAPE_FILENAMES = (
    "EN_9_6A.json",
    "EN_9_7IP.json",
    "EN_10_3.json",
    "EN_10_4A.json",
    "EN_10_4IP.json",
    "EN_10_6.json",
    "EN_10_6IP.json",
)


def _load_addnl_vent_shape(filename: str):
    return PhppShape.model_validate_json((SHAPE_DIR / filename).read_bytes()).ADDNL_VENT


def test_duct_header_search_includes_phpp_10_6_row_86():
    shape = _load_addnl_vent_shape("EN_10_6.json")
    xl = Mock()
    xl.get_single_column_data.return_value = [None] * 85 + ["Round duct diameter"]

    header_row = VentDucts(xl, shape).find_section_header_row()

    assert header_row == 86
    xl.get_single_column_data.assert_called_once_with(
        _sheet_name="Addl vent",
        _col="E",
        _row_start=1,
        _row_end=300,
    )


def test_duct_header_search_continues_after_inserted_room_rows():
    shape = _load_addnl_vent_shape("EN_10_6.json")
    xl = Mock()
    xl.get_single_column_data.side_effect = (
        [None] * 300,
        [None] * 5 + ["Round duct diameter"],
    )

    header_row = VentDucts(xl, shape).find_section_header_row()

    assert header_row == 306
    assert xl.get_single_column_data.call_args_list == [
        call(
            _sheet_name="Addl vent",
            _col="E",
            _row_start=1,
            _row_end=300,
        ),
        call(
            _sheet_name="Addl vent",
            _col="E",
            _row_start=301,
            _row_end=600,
        ),
    ]


@pytest.mark.parametrize("name_row", [31, 70, 420], ids=["Space", "unit", "added Space row"])
def test_a_space_or_unit_named_like_the_duct_header_is_not_the_header(name_row):
    shape = _load_addnl_vent_shape("EN_10_6.json")
    header_row = max(86, name_row + 50)
    seed = {f"C{name_row}": 1.0, f"E{name_row}": "Round", f"E{header_row}": "Round"}
    fake_xl = FakeXLFramework(sheet_names=[shape.name], seed={shape.name: seed})

    assert VentDucts(XLConnection(xl_framework=fake_xl), shape).find_section_header_row() == header_row


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_duct_first_entry_row_is_the_header_plus_the_shape_offset(shape_filename):
    shape = _load_addnl_vent_shape(shape_filename)
    ducts = VentDucts(Mock(), shape)
    ducts.section_header_row = 86

    assert ducts.find_section_first_entry_row() == 86 + shape.ducts.first_entry_row_offset == 95


def test_duct_first_entry_row_reads_the_offset_from_the_shape():
    shape = _load_addnl_vent_shape("EN_10_6.json")
    shape = shape.model_copy(update={"ducts": shape.ducts.model_copy(update={"first_entry_row_offset": 12})})
    ducts = VentDucts(Mock(), shape)
    ducts.section_header_row = 86

    assert ducts.find_section_first_entry_row() == 98


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
@pytest.mark.parametrize(
    "marker",
    (
        "Additional lines",
        "Additional rows: please select full rows above, and compy and insert them multiple times.",
    ),
)
def test_duct_end_search_matches_additional_row_markers(shape_filename, marker):
    shape = _load_addnl_vent_shape(shape_filename)
    xl = Mock()
    xl.get_single_column_data.return_value = [None] * 20 + [marker]
    ducts = VentDucts(xl, shape)
    ducts.section_first_entry_row = 95

    last_entry_row = ducts.find_section_last_entry_row()

    assert last_entry_row == 114
    xl.get_single_column_data.assert_called_once_with(
        _sheet_name=shape.name,
        _col="D",
        _row_start=95,
        _row_end=195,
    )
