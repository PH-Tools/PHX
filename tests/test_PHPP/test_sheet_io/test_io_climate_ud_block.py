# -*- Python Version: 3.10 -*-

"""Tests for PHPP climate-block writing and active-data-set selection."""

from dataclasses import fields

import pytest

from PHX.model import phx_site, project
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model import climate_entry
from PHX.PHPP.sheet_io.io_climate import Climate
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, parse_cell

SHAPE_CLIMATE_LAYOUTS = (
    ("EN_9_6A.json", 61, "L", "P", "Klimadaten_Muster", "ud-User Data", ("AE", 63, 162)),
    ("EN_9_7IP.json", 61, "L", "P", "IP_Klimadaten_Muster", "ud-User Data", ("AE", 63, 162)),
    ("EN_10_3.json", 67, "D", "E", "Klimadaten_Muster", "ud-User-defined data", ("AE", 69, 175)),
    ("EN_10_4A.json", 67, "D", "E", "Klimadaten_Muster", "ud-User-defined data", ("AE", 69, 175)),
    ("EN_10_4IP.json", 67, "D", "E", "IP_Klimadaten_Muster", "ud-User-defined data", ("AE", 69, 175)),
    ("EN_10_6.json", 67, "D", "E", "Klimadaten_Muster", "ud-User-defined data", ("AE", 69, 175)),
    ("EN_10_6IP.json", 67, "D", "E", "IP_Klimadaten_Muster", "ud-User-defined data", ("AE", 69, 175)),
)

MONTHLY_FIELDS = (
    "temperature_air",
    "radiation_north",
    "radiation_east",
    "radiation_south",
    "radiation_west",
    "radiation_global",
    "temperature_dewpoint",
    "temperature_sky",
)


def _named_ranges() -> dict[str, dict[str, str]]:
    return {
        "Climate": {
            "Klima_Region": "D9",
            "Klima_Region2": "D10",
            "Klima_Standort": "D12",
            "Klimadaten_Muster": "D67",
            "Klimadaten_Muster_Quelle": "E76",
        }
    }


def _site() -> phx_site.PhxSite:
    site = phx_site.PhxSite(display_name="Synthetic Climate", source="Synthetic source")
    site.location.latitude = 41.25
    site.location.longitude = -73.5
    site.climate.station_elevation = 125.0
    site.climate.daily_temp_swing = 9.5
    for field_index, field_name in enumerate(MONTHLY_FIELDS):
        setattr(site.climate, field_name, [float(field_index * 100 + month) for month in range(12)])
    return site


def _connection(
    _seed: dict[str, object] | None = None,
    _epoch_deltas: list[dict[str, dict[str, object]]] | None = None,
) -> tuple[FakeXLFramework, PHPPConnection]:
    shape = load_shape("EN_10_6.json")
    fake_xl = FakeXLFramework(
        sheet_names=[shape.CLIMATE.name],
        seed={shape.CLIMATE.name: _seed or {}},
        epoch_deltas=_epoch_deltas,
        named_ranges=_named_ranges(),
    )
    xl = XLConnection(xl_framework=fake_xl)
    phpp = object.__new__(PHPPConnection)
    phpp.easyPh = False
    phpp.xl = xl
    phpp.shape = shape
    phpp.climate = Climate(xl, shape.CLIMATE)
    return fake_xl, phpp


def _export(_epoch_deltas: list[dict[str, dict[str, object]]]) -> tuple[FakeXLFramework, dict[str, object]]:
    fake_xl, phpp = _connection(_epoch_deltas=_epoch_deltas)
    variant = project.PhxVariant(site=_site())
    phpp.write_climate_data(project.PhxProject(variants=[variant]))
    return fake_xl, fake_xl.written_state()["Climate"]


@pytest.mark.parametrize(
    "shape_filename,start_row,name_col,comment_col,name_range,country_literal,country_validation",
    SHAPE_CLIMATE_LAYOUTS,
)
def test_localized_climate_shape_carries_verified_block_and_gate_data(
    shape_filename: str,
    start_row: int,
    name_col: str,
    comment_col: str,
    name_range: str,
    country_literal: str,
    country_validation: tuple[str, int, int],
) -> None:
    climate = load_shape(shape_filename).CLIMATE

    assert climate.ud_block.start_row == start_row
    assert climate.ud_block.input_columns.name == name_col
    assert climate.ud_block.input_columns.comment == comment_col
    assert climate.named_ranges.ud_block_name == name_range
    assert climate.user_defined_selectors is not None
    assert climate.user_defined_selectors.country == country_literal
    assert climate.library_validation_ranges is not None
    country = climate.library_validation_ranges.country
    assert (country.column, country.start_row, country.end_row) == country_validation


def test_user_defined_block_writes_name_comment_and_existing_data_cells() -> None:
    fake_xl, phpp = _connection()
    phpp.climate.write_climate_block(climate_entry.ClimateDataBlock(phpp.shape.CLIMATE, _site()))

    written = fake_xl.written_state()["Climate"]
    assert written["D67"] == "Synthetic Climate"
    assert written["E76"] == "Synthetic source"
    assert "L67" not in written
    assert "P67" not in written
    assert written["F67"] == pytest.approx(41.25)
    assert written["H67"] == pytest.approx(-73.5)
    assert written["J67"] == pytest.approx(125.0)
    assert written["N67"] == pytest.approx(9.5)
    assert all(f"{column}{row}" in written for row in range(68, 76) for column in "EFGHIJKLMNOP")
    assert written["E68"] == pytest.approx(0.0)
    assert written["P75"] == pytest.approx(711.0)


def test_valid_library_triple_skips_user_defined_block() -> None:
    fake_xl, written = _export(
        [
            {"Climate": {"AE69": "US-United States of America"}},
            {"Climate": {"AJ69": "New York"}},
            {"Climate": {"AU69": "US0055b-New York"}},
        ]
    )

    assert written["D9"] == "US-United States of America"
    assert written["D10"] == "New York"
    assert written["D12"] == "US0055b-New York"
    assert "D67" not in written
    assert "E76" not in written
    assert fake_xl._epoch == 3


def test_invalid_data_set_falls_back_without_library_codes() -> None:
    fake_xl, written = _export(
        [
            {"Climate": {"AE69": "US-United States of America"}},
            {"Climate": {"AJ69": "New York"}},
            {"Climate": {"AU69": "A different data set"}},
        ]
    )

    assert written["D9"] == "ud-User-defined data"
    assert written["D10"] == "All"
    assert written["D12"] == "ud---00-Synthetic Climate"
    assert written["D67"] == "Synthetic Climate"
    assert written["E76"] == "Synthetic source"
    assert fake_xl._epoch == 3


def test_invalid_country_falls_back_cleanly() -> None:
    fake_xl, written = _export([{"Climate": {"AE69": "A different country"}}])

    assert written["D9"] == "ud-User-defined data"
    assert written["D10"] == "All"
    assert written["D12"] == "ud---00-Synthetic Climate"
    assert written["D67"] == "Synthetic Climate"
    assert fake_xl._epoch == 1


def test_phpp_dataset_name_is_a_dataclass_field() -> None:
    assert "dataset_name" in {field.name for field in fields(phx_site.PhxPHPPCodes)}
    assert phx_site.PhxPHPPCodes(dataset_name="Synthetic data").dataset_name == "Synthetic data"


def _site_without_climate() -> phx_site.PhxSite:
    """A Site as a honeybee-ph model with the default Climate gives it."""
    site = phx_site.PhxSite()
    site.climate.display_name = "New York"
    for field_name in MONTHLY_FIELDS:
        setattr(site.climate, field_name, [0.0] * 12)
    return site


def _set_codes(_site: phx_site.PhxSite, *_codes: str) -> phx_site.PhxSite:
    _site.phpp_codes = phx_site.PhxPHPPCodes(*_codes)
    return _site


def _export_over_selection(_site: phx_site.PhxSite) -> tuple[dict[str, object], dict[str, object], list[str]]:
    """Export to a workbook with a selected climate. Return its selection, what was written, and the warnings."""
    fake_xl, phpp = _connection(
        _seed={"D9": "DE-Germany", "D10": "All", "D12": "DE-0000-Synthetic", "D18": 12.0},
        _epoch_deltas=[
            {"Climate": {"AE69": "US-United States of America"}},
            {"Climate": {"AJ69": "New York"}},
            {"Climate": {"AU69": "US0055b-New York"}},
        ],
    )
    warnings: list[str] = []
    phpp.xl.warn = warnings.append
    phpp.write_climate_data(project.PhxProject(variants=[project.PhxVariant(site=_site)]))
    selection = {address: phpp.xl.get_single_data_item("Climate", address) for address in ("D9", "D10", "D12", "D18")}
    return selection, fake_xl.written_state().get("Climate", {}), warnings


@pytest.mark.parametrize(
    "codes",
    (
        ("", "", ""),
        ("Not a country", "New York", "US0055b-New York"),
        ("US-United States of America", "Not a region", "US0055b-New York"),
        ("US-United States of America", "New York", "Not a data set"),
        ("US-United States of America", "New York", ""),
    ),
)
def test_without_a_climate_the_workbook_keeps_its_selection(codes: tuple[str, str, str]) -> None:
    selection, written, [warning] = _export_over_selection(_set_codes(_site_without_climate(), *codes))

    assert selection == {"D9": "DE-Germany", "D10": "All", "D12": "DE-0000-Synthetic", "D18": 12.0}
    assert set(written) <= {"D9", "D10"}
    assert "PHPPClimateWarning" in warning
    assert "was not changed" in warning
    assert all(code in warning for code in codes)


def test_codes_that_are_not_found_keep_the_formula_of_a_selector() -> None:
    fake_xl, phpp = _connection(_seed={"D9": "DE-Germany"})
    sheet = fake_xl.books.active.sheets["Climate"]
    sheet.formulas[parse_cell("D9")] = "=B1"

    phpp.climate.try_library_codes(climate_entry.ClimateSettings(phpp.shape.CLIMATE, _site_without_climate()))

    assert fake_xl.written_state()["Climate"]["D9"] == "=B1"


@pytest.mark.parametrize(
    "codes",
    (
        (None, "New York", "US0055b-New York"),
        ("US-United States of America", "New York", None),
        (123, "New York", "US0055b-New York"),
    ),
)
def test_a_code_that_is_missing_or_not_text_is_not_found(codes: tuple) -> None:
    """An empty cell of a PHPP list must not match a missing code."""
    selection, _, [warning] = _export_over_selection(_set_codes(_site_without_climate(), *codes))

    assert selection == {"D9": "DE-Germany", "D10": "All", "D12": "DE-0000-Synthetic", "D18": 12.0}
    assert all(f"'{code}'" in warning for code in codes)


def test_without_a_climate_the_site_elevation_is_still_written() -> None:
    site = _set_codes(_site_without_climate(), "", "", "")
    site.location.site_elevation = 250.0

    _, written, _ = _export_over_selection(site)

    assert written == {"D18": 250.0}


def test_codes_that_are_not_found_give_a_warning_when_the_model_has_a_climate() -> None:
    site = _set_codes(_site(), "US-United States of America", "New York", "Not a data set")

    selection, _, [warning] = _export_over_selection(site)

    assert selection["D12"] == "ud---00-Synthetic Climate"
    assert "'US-United States of America', 'New York', 'Not a data set'" in warning
    assert "'Synthetic Climate' is used" in warning


def test_blank_codes_with_a_climate_give_no_warning() -> None:
    selection, _, warnings = _export_over_selection(_set_codes(_site(), "", "", ""))

    assert selection["D12"] == "ud---00-Synthetic Climate"
    assert warnings == []


def test_user_defined_block_has_the_name_of_the_climate() -> None:
    site = _set_codes(_site(), "", "", "")
    site.climate.display_name = "Test Station"

    selection, written, _ = _export_over_selection(site)

    assert written["D67"] == "Test Station"
    assert selection["D12"] == "ud---00-Test Station"


def test_user_defined_block_name_is_written_as_text() -> None:
    """Excel would turn the name '0123' into a number, and the IP editions ignore a name that is not text."""
    _, phpp = _connection()
    site = _site()
    site.climate.display_name = "0123"

    items = climate_entry.ClimateDataBlock(phpp.shape.CLIMATE, site).create_xl_items("Climate", 67)

    assert items[0].write_value == "'0123"


def test_shape_without_lists_selects_the_codes_and_writes_no_empty_climate() -> None:
    fake_xl, phpp = _connection()
    phpp.climate.shape = phpp.shape.CLIMATE.model_copy(update={"library_validation_ranges": None})

    phpp.write_climate_data(project.PhxProject(variants=[project.PhxVariant(site=_site_without_climate())]))

    written = fake_xl.written_state()["Climate"]
    assert written["D12"] == "US0055b-New York"
    assert "D67" not in written


def test_peak_loads_alone_are_not_a_climate() -> None:
    site = _site_without_climate()
    site.climate.peak_heating_1.temperature_air = -10.0
    assert site.climate.has_monthly_data is False
    assert _site().climate.has_monthly_data is True
