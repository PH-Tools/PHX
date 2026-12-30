# -*- Python Version: 3.10 -*-

"""Tests for PHPP 'SummVent' summer heat-recovery mode and window ventilation writes."""

from types import SimpleNamespace

import pytest

from PHX.model import project
from PHX.model.enums.hvac import PhxSummerBypassMode
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.summ_vent_data import SummerHrvMode, SummVentExportError, WindowAirChange
from PHX.PHPP.sheet_io.io_exceptions import FindSectionMarkerException
from PHX.PHPP.sheet_io.io_summ_vent import SummVent
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.private_templates import load_fake_workbook, load_formulas, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeRange, FakeXLFramework, parse_cell

HEADER = "HRV/ERV in summer (check only one field)"


def _connect(_shape_filename: str, _header_cell: str | None):
    shape = load_shape(_shape_filename)
    seed = {_header_cell: HEADER} if _header_cell else {}
    fake_xl = FakeXLFramework(sheet_names=[shape.SUMM_VENT.name], seed={shape.SUMM_VENT.name: seed})
    outputs: list[str] = []
    connection = XLConnection(xl_framework=fake_xl, output=outputs.append)
    return fake_xl, connection, shape, outputs


@pytest.mark.parametrize(
    ("shape_filename", "header_cell", "option_cells"),
    (
        ("EN_10_6.json", "Q14", ("R15", "R16", "R17", "R18")),
        ("EN_9_6A.json", "Q20", ("R21", "R22", "R23", "R24")),
    ),
)
@pytest.mark.parametrize("mode", tuple(PhxSummerBypassMode))
def test_each_mode_writes_one_x_and_clears_its_siblings(
    shape_filename: str,
    header_cell: str,
    option_cells: tuple[str, str, str, str],
    mode: PhxSummerBypassMode,
):
    fake_xl, connection, shape, _ = _connect(shape_filename, header_cell)
    model = SummerHrvMode(shape.SUMM_VENT, mode)

    emitted = model.create_xl_items(shape.SUMM_VENT.name, int(header_cell[1:]))
    assert {item.xl_range: item.write_value for item in emitted} == {
        cell: "x" if index == mode.value - 1 else "" for index, cell in enumerate(option_cells)
    }

    SummVent(connection, shape.SUMM_VENT).write_summer_hrv_mode(model)

    assert fake_xl.written_state()[shape.SUMM_VENT.name] == {
        cell: "x" if index == mode.value - 1 else None for index, cell in enumerate(option_cells)
    }


def test_missing_header_raises():
    _, connection, shape, _ = _connect("EN_10_6.json", None)

    with pytest.raises(FindSectionMarkerException, match="HRV/ERV in summer"):
        SummVent(connection, shape.SUMM_VENT).write_summer_hrv_mode(
            SummerHrvMode(shape.SUMM_VENT, PhxSummerBypassMode.ALWAYS)
        )


def test_unmapped_mode_raises():
    shape = load_shape("EN_10_6.json")

    with pytest.raises(SummVentExportError, match="not mapped"):
        SummerHrvMode(shape.SUMM_VENT, SimpleNamespace(value=5)).create_xl_items("SummVent", 14)


def _phpp_connection(_easy_ph: bool = False):
    fake_xl, connection, shape, outputs = _connect("EN_10_6.json", "Q14")
    phpp = object.__new__(PHPPConnection)
    phpp.easyPh = _easy_ph
    phpp.xl = connection
    phpp.shape = shape
    phpp.version = SimpleNamespace(number_major="10", number_minor="6", language="EN")
    phpp.summ_vent = SummVent(connection, shape.SUMM_VENT)
    return fake_xl, phpp, outputs


def test_write_project_summer_ventilation_writes_the_last_variants_mode_group():
    fake_xl, phpp, _ = _phpp_connection()
    phx_project = project.PhxProject(variants=[project.PhxVariant(), project.PhxVariant()])
    phx_project.variants[0].phius_cert.ph_building_data.summer_ventilation.summer_bypass_mode = PhxSummerBypassMode.NONE
    phx_project.variants[1].phius_cert.ph_building_data.summer_ventilation.summer_bypass_mode = (
        PhxSummerBypassMode.ENTHALPY_CONTROLLED
    )

    phpp.write_project_summer_ventilation(phx_project)

    assert fake_xl.written_state()[phpp.shape.SUMM_VENT.name] == {
        "R15": None,
        "R16": None,
        "R17": "x",
        "R18": None,
    }


def test_write_project_summer_ventilation_skips_easyph():
    fake_xl, phpp, _ = _phpp_connection(_easy_ph=True)

    phpp.write_project_summer_ventilation(project.PhxProject(variants=[project.PhxVariant()]))

    assert fake_xl.written_state() == {}


# -- Window ventilation

WINDOW_LABELS = {
    "J25": "Window ventilation air change rate:",
    "N53": "Night ventilation rate",
    # -- PHPP has these in rows 38 and 72. Moved here, so that only the label can lead to them.
    "Z39": "Result: Air change rate",
    "Z74": "Result: Night ventilation rates",
}
PHPP_10_SHAPE_FILENAMES = [name for name in SHAPE_FILENAMES if name.startswith("EN_10")]


def _export_window_ventilation(
    _day: float | None, _night: float | None, *, _seed=None, _formulas=None, _shape="EN_10_6.json", _clear_stale=False
):
    """Return the cells written beside the heat-recovery mode, and the messages about a leftover entry."""
    fake_xl, connection, shape, outputs = _connect(_shape, "Q14")
    sheet = fake_xl.books.active.sheets[shape.SUMM_VENT.name]
    sheet.cells.update({parse_cell(cell): value for cell, value in {**WINDOW_LABELS, **(_seed or {})}.items()})
    sheet.formulas.update({parse_cell(cell): formula for cell, formula in (_formulas or {}).items()})
    phpp = object.__new__(PHPPConnection)
    phpp.easyPh, phpp.xl, phpp.shape = False, connection, shape
    phpp.summ_vent = SummVent(connection, shape.SUMM_VENT)
    phx_project = project.PhxProject(variants=[project.PhxVariant()])
    summer_ventilation = phx_project.variants[0].phius_cert.ph_building_data.summer_ventilation
    summer_ventilation.daytime_window_ach, summer_ventilation.nighttime_window_ach = _day, _night

    phpp.write_project_summer_ventilation(phx_project, clear_stale=_clear_stale)

    written = fake_xl.written_state()[shape.SUMM_VENT.name]
    heat_recovery = {cell: written.pop(cell) for cell in ("R15", "R16", "R17", "R18")}
    assert heat_recovery == {"R15": None, "R16": None, "R17": None, "R18": "x"}
    return written, [text for text in outputs if "no window ventilation rate" in text]


@pytest.mark.parametrize(
    "day, night, expected",
    [(0.4, 0.2, {"L25": 0.4, "O53": 0.2}), (0.4, 0.0, {"L25": 0.4}), (None, 0.2, {"O53": 0.2})],
)
def test_only_a_modeled_window_air_change_is_written(day, night, expected):
    assert _export_window_ventilation(day, night) == (expected, [])


@pytest.mark.parametrize("clear_stale", (False, True))
@pytest.mark.parametrize(
    "seed, formulas",
    [
        ({"L25": 0.36, "O53": 0.15}, {"L25": "=AI38", "O53": "=E53"}),  # -- calculated by PHPP
        ({"L25": 0.0, "O53": 0.0}, {}),  # -- an empty IP edition
        ({}, {}),
    ],
)
def test_without_a_modeled_window_air_change_phpps_own_cells_stay(seed, formulas, clear_stale: bool):
    result = _export_window_ventilation(0.0, 0.0, _seed=seed, _formulas=formulas, _clear_stale=clear_stale)
    assert result == ({}, [])


@pytest.mark.parametrize(
    "shape_filename, empty",
    [("EN_10_6.json", {"L25": "=AI39", "O53": "=AI74"}), ("EN_10_6IP.json", {"L25": 0, "O53": 0})],
)
def test_a_window_air_change_from_an_earlier_export_is_reported_and_cleared_on_request(shape_filename: str, empty):
    earlier = {"L25": 0.4, "O53": 0.2}

    written, warnings = _export_window_ventilation(0.0, 0.0, _seed=earlier, _shape=shape_filename)
    assert written == {}
    assert ["L25" in warnings[0], "O53" in warnings[1], len(warnings)] == [True, True, 2]

    written, warnings = _export_window_ventilation(0.0, 0.0, _seed=earlier, _shape=shape_filename, _clear_stale=True)
    assert written == empty
    assert len(warnings) == 2


def test_a_window_air_change_stays_with_a_warning_if_formulas_cannot_be_read(monkeypatch):
    read = FakeRange.__getattr__

    def without_formula(self, name):
        if name == "formula":
            raise AttributeError(name)
        return read(self, name)

    monkeypatch.setattr(FakeRange, "__getattr__", without_formula)
    written, warnings = _export_window_ventilation(0.0, 0.0, _seed={"L25": 0.4}, _clear_stale=True)
    assert written == {}
    assert ["L25" in text and "not changed" in text for text in warnings] == [True]


def test_a_modeled_window_air_change_without_its_label_raises():
    _, connection, shape, _ = _connect("EN_10_6.json", None)

    with pytest.raises(FindSectionMarkerException, match="Window ventilation"):
        SummVent(connection, shape.SUMM_VENT).write_window_air_change(
            WindowAirChange(shape.SUMM_VENT.columns.window_ach_day, 0.4)
        )


def test_phpp_9_has_no_window_ventilation_cells():
    for shape_filename in set(SHAPE_FILENAMES) - set(PHPP_10_SHAPE_FILENAMES):
        columns = load_shape(shape_filename).SUMM_VENT.columns
        assert columns.window_ach_day is None and columns.window_ach_night is None


@pytest.mark.parametrize("shape_filename", PHPP_10_SHAPE_FILENAMES)
def test_window_cells_of_the_blank_workbook(shape_filename: str) -> None:
    """The labels lead to the two input cells, and a cleared cell is what the blank workbook has."""
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename).SUMM_VENT
    fake_xl = load_fake_workbook(path, {shape.name})
    sheet = fake_xl.books.active.sheets[shape.name]
    formulas = load_formulas(path, shape.name)
    summ_vent = SummVent(XLConnection(xl_framework=fake_xl), shape)
    inputs = {"L25": shape.columns.window_ach_day, "O53": shape.columns.window_ach_night}
    blank = {cell: f"={formulas[cell]}" if cell in formulas else sheet.range(cell).value for cell in inputs}

    for input_shape in inputs.values():
        summ_vent.write_window_air_change(WindowAirChange(input_shape, 0.4))
    assert fake_xl.written_state()[shape.name] == dict.fromkeys(inputs, 0.4)

    for input_shape in inputs.values():
        summ_vent.write_window_air_change(WindowAirChange(input_shape, 0.0), clear_stale=True)
    assert fake_xl.written_state()[shape.name] == blank
