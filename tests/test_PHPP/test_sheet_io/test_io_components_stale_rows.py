# -*- Python Version: 3.10 -*-

"""Tests for stale trailing rows in PHPP Components-section writes."""

from collections.abc import Callable
from dataclasses import dataclass
from unittest.mock import Mock

import pytest

from PHX.model import constructions, hvac
from PHX.PHPP.phpp_localization.shape_model import Components as ComponentsShape
from PHX.PHPP.phpp_model.component_frame import FrameRow
from PHX.PHPP.phpp_model.component_glazing import GlazingRow
from PHX.PHPP.phpp_model.component_vent import VentilatorRow
from PHX.PHPP.sheet_io.io_components import Components
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

FIRST_ENTRY_ROW = 13
LAST_ENTRY_ROW = 111


@dataclass(frozen=True)
class SectionCase:
    section_name: str
    write_one_row: Callable[[Components], None]
    write_one_row_clear: Callable[[Components], None]
    stale_seed: dict[str, object]
    clean_seed: dict[str, object]
    expected_clear_ranges: tuple[str, ...]
    untouched_cells: tuple[str, ...]


def _components_shape() -> ComponentsShape:
    return load_shape("EN_10_6.json").COMPONENTS


def _window_type(_name: str) -> constructions.PhxConstructionWindow:
    window_type = constructions.PhxConstructionWindow.from_total_u_value(1.2, _g_value=0.52, _display_name=_name)
    window_type.frame_left.width = 0.08
    window_type.frame_right.width = 0.08
    window_type.frame_bottom.width = 0.1
    window_type.frame_top.width = 0.1
    return window_type


def _ventilator(_name: str) -> hvac.PhxDeviceVentilator:
    ventilator = hvac.PhxDeviceVentilator()
    ventilator.display_name = _name
    ventilator.params.sensible_heat_recovery = 0.75
    ventilator.params.latent_heat_recovery = 0.4
    ventilator.params.electric_efficiency = 0.45
    ventilator.params.frost_protection_reqd = True
    return ventilator


def _base_seed() -> dict[str, object]:
    seed: dict[str, object] = {
        "IO8": "Window and door frames",
        "LQ8": "Ventilation units",
    }
    seed.update(
        {f"IH{row}": f"{row - FIRST_ENTRY_ROW + 1:02d}ud" for row in range(FIRST_ENTRY_ROW, LAST_ENTRY_ROW + 1)}
    )
    seed.update(
        {f"IO{row}": f"{row - FIRST_ENTRY_ROW + 1:02d}ud" for row in range(FIRST_ENTRY_ROW, LAST_ENTRY_ROW + 1)}
    )
    seed.update(
        {f"LQ{row}": f"{row - FIRST_ENTRY_ROW + 1:02d}ud" for row in range(FIRST_ENTRY_ROW, LAST_ENTRY_ROW + 1)}
    )
    return seed


def _connect(
    _seed: dict[str, object],
) -> tuple[FakeXLFramework, XLConnection, Components, list[str]]:
    output: list[str] = []
    fake_xl = FakeXLFramework(sheet_names=["Components"], seed={"Components": _seed})
    connection = XLConnection(xl_framework=fake_xl, output=output.append)
    return fake_xl, connection, Components(connection, _components_shape()), output


def _section_cases() -> tuple[SectionCase, ...]:
    return (
        SectionCase(
            section_name="glazings",
            write_one_row=lambda components: components.write_glazings(
                [GlazingRow(_components_shape(), _window_type("NEW-GLAZING"))]
            ),
            write_one_row_clear=lambda components: components.write_glazings(
                [GlazingRow(_components_shape(), _window_type("NEW-GLAZING"))],
                clear_stale=True,
            ),
            stale_seed={"II14": "OLD-GLAZING-A", "II15": "OLD-GLAZING-B", "IH16": "04ud"},
            clean_seed={},
            expected_clear_ranges=("II14:IK15",),
            untouched_cells=("IH14", "IH15", "IH16"),
        ),
        SectionCase(
            section_name="frames",
            write_one_row=lambda components: components.write_frames(
                [FrameRow(_components_shape(), _window_type("NEW-FRAME"))]
            ),
            write_one_row_clear=lambda components: components.write_frames(
                [FrameRow(_components_shape(), _window_type("NEW-FRAME"))],
                clear_stale=True,
            ),
            stale_seed={
                "IP14": "OLD-FRAME-A",
                "IP15": "OLD-FRAME-B",
                "IQ14": "FORMULA",
                "IS14": "FORMULA",
                "JB14": "FORMULA",
            },
            clean_seed={"IQ14": "FORMULA", "IS14": "FORMULA", "JB14": "FORMULA"},
            expected_clear_ranges=("IP14:IP15", "IR14:IR15", "IT14:JA15", "JZ14:KB15"),
            untouched_cells=("IO14", "IQ14", "IS14", "JB14"),
        ),
        SectionCase(
            section_name="ventilators",
            write_one_row=lambda components: components.write_ventilators(
                [VentilatorRow(_components_shape(), _ventilator("NEW-VENTILATOR"))]
            ),
            write_one_row_clear=lambda components: components.write_ventilators(
                [VentilatorRow(_components_shape(), _ventilator("NEW-VENTILATOR"))],
                clear_stale=True,
            ),
            stale_seed={
                "LR14": "OLD-VENT-A",
                "LR15": "OLD-VENT-B",
                "LU14": "FORMULA",
                "LV14": "FORMULA",
                "LX14": "FORMULA",
            },
            clean_seed={"LU14": "FORMULA", "LV14": "FORMULA", "LX14": "FORMULA"},
            expected_clear_ranges=("LR14:LT15", "LW14:LW15", "MB14:MB15"),
            untouched_cells=("LQ14", "LU14", "LV14", "LX14"),
        ),
    )


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_components_write_warns_on_stale_trailing_rows_by_default(
    reset_class_counters,
    section_case: SectionCase,
) -> None:
    seed = {**_base_seed(), **section_case.stale_seed}
    _, connection, components, output = _connect(seed)
    connection.clear_range_data = Mock(wraps=connection.clear_range_data)  # type: ignore[method-assign]

    section_case.write_one_row(components)

    warnings = [message for message in output if "leftover entries from a previous export" in message]
    assert len(warnings) == 1
    assert "'Components' worksheet" in warnings[0]
    assert section_case.section_name in warnings[0]
    assert "rows 14, 15" in warnings[0]
    assert "should be cleared or verified" in warnings[0]
    connection.clear_range_data.assert_not_called()


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_components_write_can_clear_stale_rows_with_opt_in_flag(
    reset_class_counters,
    section_case: SectionCase,
) -> None:
    seed = {**_base_seed(), **section_case.stale_seed}
    fake_xl, connection, components, _ = _connect(seed)
    connection.clear_range_data = Mock(wraps=connection.clear_range_data)  # type: ignore[method-assign]

    section_case.write_one_row_clear(components)

    assert [call.args for call in connection.clear_range_data.call_args_list] == [
        ("Components", expected_range) for expected_range in section_case.expected_clear_ranges
    ]
    components_sheet = fake_xl._book.sheets["Components"]
    for address in section_case.untouched_cells:
        assert components_sheet.range(address).value is not None


@pytest.mark.parametrize("section_case", _section_cases(), ids=lambda section_case: section_case.section_name)
def test_components_write_on_clean_sheet_does_not_warn_or_clear(
    reset_class_counters,
    section_case: SectionCase,
) -> None:
    seed = {**_base_seed(), **section_case.clean_seed}
    _, connection, components, output = _connect(seed)
    connection.clear_range_data = Mock(wraps=connection.clear_range_data)  # type: ignore[method-assign]

    section_case.write_one_row_clear(components)

    warnings = [message for message in output if "leftover entries from a previous export" in message]
    assert warnings == []
    connection.clear_range_data.assert_not_called()


def test_components_write_empty_input_detects_stale_rows_from_section_start(reset_class_counters) -> None:
    seed = {**_base_seed(), "II13": "OLD-GLAZING"}
    _, connection, components, output = _connect(seed)
    connection.clear_range_data = Mock(wraps=connection.clear_range_data)  # type: ignore[method-assign]

    components.write_glazings([], clear_stale=True)

    warnings = [message for message in output if "leftover entries from a previous export" in message]
    assert len(warnings) == 1
    assert "row 13" in warnings[0]
    assert [call.args for call in connection.clear_range_data.call_args_list] == [("Components", "II13:IK13")]


# -----------------------------------------------------------------------------
# -- PHPP's own entries at the end of each block, for every version

# -- Written out here, not read from the shape files, so that a wrong count in a shape file fails too.
SUPPLIED_ROWS = {
    "EN_9_6A.json": {"glazings": 8, "frames": 49, "ventilators": 3},
    "EN_9_7IP.json": {"glazings": 8, "frames": 49, "ventilators": 3},
    "EN_10_3.json": {"glazings": 10, "frames": 49, "ventilators": 4},
    "EN_10_4A.json": {"glazings": 10, "frames": 49, "ventilators": 4},
    "EN_10_4IP.json": {"glazings": 8, "frames": 49, "ventilators": 4},
    "EN_10_6.json": {"glazings": 10, "frames": 49, "ventilators": 4},
    "EN_10_6IP.json": {"glazings": 8, "frames": 49, "ventilators": 4},
}
BLOCKS = ("glazings", "frames", "ventilators")


@dataclass
class Block:
    """One user-defined block of 'Components', with PHPP's own entries in its last rows."""

    shape_filename: str
    name: str
    user_added_rows: int = 0

    def __post_init__(self) -> None:
        self.shape = load_shape(self.shape_filename).COMPONENTS
        self.block_shape = getattr(self.shape, self.name)
        # -- 'glazings' has its first row in the shape file; the other two are located by their header.
        self.first_row = self.shape.glazings.entry_start_row
        self.last_row = self.first_row + 98 + self.user_added_rows
        self.first_supplied_row = self.last_row - SUPPLIED_ROWS[self.shape_filename][self.name] + 1
        name_field = "display_name" if self.name == "ventilators" else "description"
        self.name_col = getattr(self.block_shape.inputs, name_field).column

        seed: dict[str, object] = {
            f"{self.block_shape.inputs.id.column}{row}": f"{number:02d}ud"
            for number, row in enumerate(range(self.first_row, self.last_row + 1), start=1)
        }
        if self.shape_filename.startswith("EN_10"):  # -- PHPP 10 has a label straight below the last row
            seed[f"{self.block_shape.inputs.id.column}{self.last_row + 1}"] = "Label"
        if self.name != "glazings":
            header_row = self.first_row - 5
            seed[f"{self.block_shape.locator_col_header}{header_row}"] = self.block_shape.locator_string_header
        for row in range(self.first_supplied_row, self.last_row + 1):
            seed[f"{self.name_col}{row}"] = f"SUPPLIED-{row}"
        self.book = FakeXLFramework(sheet_names=[self.shape.name], seed={self.shape.name: seed})

    def export(self, _count: int, *, clear_stale: bool = False) -> list[str]:
        """Write '_count' rows with a new connection, as a new export does. Return the warnings."""
        output: list[str] = []
        components = Components(XLConnection(xl_framework=self.book, output=output.append), self.shape)
        names = [f"NEW-{i}" for i in range(_count)]
        if self.name == "glazings":
            glazings = [GlazingRow(self.shape, _window_type(name)) for name in names]
            components.write_glazings(glazings, clear_stale=clear_stale)
        elif self.name == "frames":
            components.write_frames(
                [FrameRow(self.shape, _window_type(name)) for name in names], clear_stale=clear_stale
            )
        else:
            ventilators = [VentilatorRow(self.shape, _ventilator(name)) for name in names]
            components.write_ventilators(ventilators, clear_stale=clear_stale)
        return [message for message in output if "Warning" in message]

    def cells(self) -> dict[tuple[int, int], object]:
        return self.book.books.active.sheets[self.shape.name].cells

    def set_name(self, _row: int, _name: str) -> None:
        self.book.books.active.sheets[self.shape.name].range(f"{self.name_col}{_row}").value = _name

    def names(self) -> dict[int, object]:
        """The filled rows above PHPP's own entries."""
        sheet = self.book.books.active.sheets[self.shape.name]
        rows = range(self.first_row, self.first_supplied_row)
        return {row: value for row in rows if (value := sheet.range(f"{self.name_col}{row}").value) is not None}


each_shape = pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
each_block = pytest.mark.parametrize("name", BLOCKS)


@each_shape
@each_block
@pytest.mark.parametrize("clear_stale", [False, True])
def test_phpps_own_entries_are_not_stale(shape_filename: str, name: str, clear_stale: bool) -> None:
    block = Block(shape_filename, name)
    supplied = {key: value for key, value in block.cells().items() if key[1] >= block.first_supplied_row}

    assert block.export(2, clear_stale=clear_stale) == []

    assert {key: value for key, value in block.cells().items() if key[1] >= block.first_supplied_row} == supplied


@each_shape
@each_block
@pytest.mark.parametrize("first_count", [6, "full"])
def test_a_shorter_export_with_clear_stale_leaves_what_a_first_export_would(
    shape_filename: str, name: str, first_count: int | str
) -> None:
    reused, new = Block(shape_filename, name), Block(shape_filename, name)
    count = reused.first_supplied_row - reused.first_row if first_count == "full" else int(first_count)

    assert reused.export(count) == []
    assert len(reused.names()) == count
    assert "leftover entries from a previous export" in reused.export(2, clear_stale=True)[0]
    new.export(2)

    assert reused.cells() == new.cells()


@each_block
def test_a_users_own_entries_are_safe_below_an_empty_row(name: str) -> None:
    block = Block("EN_10_6.json", name)
    for row in (20, 21, 40):
        block.set_name(row, "MINE")

    assert block.export(6, clear_stale=True) == []  # -- rows 13 to 18; row 19 is empty

    assert {row for row, value in block.names().items() if value == "MINE"} == {20, 21, 40}


@each_block
def test_only_the_unbroken_run_below_the_new_rows_is_stale(name: str) -> None:
    block = Block("EN_10_6.json", name)
    for row in (15, 16, 18):
        block.set_name(row, "OLD")

    (warning,) = block.export(2, clear_stale=True)

    assert "rows 15, 16." in warning
    assert set(block.names()) == {13, 14, 18}


@each_shape
@each_block
def test_an_export_stops_above_phpps_own_entries(shape_filename: str, name: str) -> None:
    block = Block(shape_filename, name)
    capacity = 99 - SUPPLIED_ROWS[shape_filename][name]
    supplied = {key: value for key, value in block.cells().items() if key[1] >= block.first_supplied_row}

    (warning,) = block.export(capacity + 1, clear_stale=True)

    assert f"PHPPComponentsCapacityWarning: worksheet 'Components' section '{name}'" in warning
    assert f"{capacity + 1} entries but capacity is {capacity}" in warning
    assert len(block.names()) == capacity
    assert {key: value for key, value in block.cells().items() if key[1] >= block.first_supplied_row} == supplied


@each_block
def test_rows_the_user_inserted_add_capacity(name: str) -> None:
    # -- 99 rows + 20 added, so the last IDs are '100ud' and up.
    block = Block("EN_10_6.json", name, user_added_rows=20)
    assert block.export(99 + 20 - SUPPLIED_ROWS["EN_10_6.json"][name], clear_stale=True) == []


@each_block
def test_an_entry_that_moved_up_is_looked_up_again(name: str) -> None:
    block = Block("EN_10_6.json", name)
    components = Components(XLConnection(xl_framework=block.book), block.shape)
    look_up = {
        "glazings": components.glazings.get_glazing_phpp_id_by_name,
        "frames": components.frames.get_frame_phpp_id_by_name,
        "ventilators": components.ventilators.get_ventilator_phpp_id_by_name,
    }[name]
    rows = {
        "glazings": lambda n: GlazingRow(block.shape, _window_type(n)),
        "frames": lambda n: FrameRow(block.shape, _window_type(n)),
        "ventilators": lambda n: VentilatorRow(block.shape, _ventilator(n)),
    }[name]
    write = getattr(components, f"write_{name}")

    write([rows("Removed"), rows("Kept")], clear_stale=True)
    assert look_up("Kept", _use_cache=True) == "02ud-Kept"
    write([rows("Kept")], clear_stale=True)
    assert look_up("Kept", _use_cache=True) == "01ud-Kept"
