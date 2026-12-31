# -*- Python Version: 3.10 -*-

"""Export twice into the blank PHPP of every supported version, without Excel.

A long export, then a shorter one with 'clear_stale=True', must leave the same cells as the shorter
export alone. The workbooks are licensed, so each case skips when its file is absent (see
'private_templates.py'); run them locally after any change to a shape file or a writer.
"""

import copy
import pathlib
import re
from functools import lru_cache
from typing import Any

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model.components import PhxComponentAperture, PhxComponentOpaque
from PHX.model.constructions import PhxConstructionOpaque, PhxConstructionWindow, PhxWindowFrameElement
from PHX.model.enums.hvac import PhxVentDuctType
from PHX.model.hvac import PhxDeviceVentilator
from PHX.model.project import PhxProject
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_localization.shape_model import PhppShape
from PHX.PHPP.sheet_io.io_exceptions import VentilatorCapacityException, WindowTypeCapacityException
from PHX.xl.xl_app import XLConnection
from PHX.xl.xl_data import col_offset
from tests.test_PHPP.private_templates import load_fake_workbook, template_path
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, cell_name

HBJSON_FILE = pathlib.Path("tests", "test_xl_replay", "fixtures", "Multi_Room_Apertures.hbjson")


def _project() -> PhxProject:
    """5 windows of one type, 10 surfaces, 7 thermal bridges, 2 spaces, 1 ventilator and 2 ducts."""
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(HBJSON_FILE))
    return create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)


def _apertures(_phx_project: PhxProject) -> list[PhxComponentAperture]:
    components = _phx_project.variants[0].building.opaque_components
    return [aperture for component in components for aperture in component.apertures]


def _add_window_type(_phx_project: PhxProject, _number: int) -> PhxConstructionWindow:
    window_type = copy.copy(next(iter(_phx_project.window_types.values())))
    window_type.id_num, window_type._identifier = 100 + _number, f"type-{_number}"
    window_type._glazing_type_display_name = f"Glazing {_number}"
    window_type._frame_type_display_name = f"Frame {_number}"
    _phx_project.window_types[f"type-{_number}"] = window_type
    return window_type


def _long_project() -> PhxProject:
    """Every window has a type of its own, and a second ventilator shares the first duct."""
    phx_project = _project()
    [variant] = phx_project.variants
    for i, aperture in enumerate(_apertures(phx_project)):
        aperture.window_type = _add_window_type(phx_project, i)

    [collection] = variant.mech_collections
    ventilator = PhxDeviceVentilator(display_name="Second Unit")
    ventilator.id_num = 2
    collection.add_new_mech_device("second-unit", ventilator)
    [space, *_] = [space for zone in variant.building.zones for space in zone.spaces]
    space.vent_unit_id_num = ventilator.id_num
    collection.vent_ducting[0].other_vent_unit_ids = [ventilator.id_num]
    return phx_project


def _keep_apertures(_component: PhxComponentOpaque, _count: int) -> None:
    removed = {e.polygon.id_num for aperture in _component.apertures[_count:] for e in aperture.elements}
    del _component.apertures[_count:]
    for polygon in _component.polygons:
        polygon.child_polygon_ids = [id_num for id_num in polygon.child_polygon_ids if id_num not in removed]


def _short_project() -> PhxProject:
    phx_project = _project()
    [variant] = phx_project.variants
    components = variant.building.opaque_components
    del components[-1].polygons[2:]
    _keep_apertures(components[-2], 1)
    for zone in variant.building.zones:
        del zone.spaces[1:]
        for key in list(zone._thermal_bridges)[2:]:
            del zone._thermal_bridges[key]
    [collection] = variant.mech_collections
    for key, duct in list(collection._distribution_ducting.items()):
        if duct.duct_type.name == "SUPPLY":
            del collection._distribution_ducting[key]
    return phx_project


def _project_without_lists() -> PhxProject:
    """No windows, thermal bridges, spaces, ventilators or ducts."""
    phx_project = _short_project()
    phx_project.window_types.clear()
    for component in phx_project.variants[0].building.opaque_components:
        _keep_apertures(component, 0)
    for zone in phx_project.variants[0].building.zones:
        zone.spaces.clear()
        zone._thermal_bridges.clear()
    phx_project.variants[0].mech_collections[0]._distribution_ducting.clear()
    return phx_project


@lru_cache(maxsize=1)
def _blank(_shape_filename: str) -> FakeXLFramework:
    shape = load_shape(_shape_filename)
    return load_fake_workbook(template_path(_shape_filename), {"Data"} | {worksheet.name for _, worksheet in shape})


def _export(_book: FakeXLFramework, _phx_project: PhxProject, *, clear_stale: bool) -> list[str]:
    """Run a full export with a new connection, as a new export does. Return the stale-row warnings."""
    messages: list[str] = []
    phpp = PHPPConnection(XLConnection(xl_framework=_book, output=messages.append))
    write_phx_project_to_phpp(phpp, _phx_project, clear_stale=clear_stale)
    return [message for message in messages if "leftover entries from a previous export" in message]


def _cells(_book: FakeXLFramework) -> dict[str, Any]:
    return {
        f"{sheet.name}!{cell_name(*key)}": value
        for sheet in _book.books.active.sheets
        for key, value in sheet.cells.items()
    }


def _is_known_difference(_shape: PhppShape, _cell: str, _after: dict[str, Any], _expected: dict[str, Any]) -> bool:
    """Two differences that 'clear_stale' leaves behind, both in rows that no window uses."""
    sheet, address = _cell.split("!")
    column = address.rstrip("0123456789")
    if sheet == _shape.VARIANTS.name:
        # -- A leftover window type name. Neither it nor the name it should be is used by a window ('a-<name>').
        type_column = _shape.WINDOWS.window_rows.inputs.variant_input.column
        type_cell = re.compile(rf"{re.escape(_shape.WINDOWS.name)}!{type_column}\d+")
        used = {str(value).split("-", 1)[-1] for cell, value in _after.items() if type_cell.fullmatch(cell)}
        return (
            column == _shape.VARIANTS.windows.input_col
            and _after.get(_cell) is not None
            and used.isdisjoint({_after.get(_cell), _expected.get(_cell)})
        )
    # -- The 10.4 IP and 10.6 IP blanks hold psi-install values on some frame rows with no name. A clear empties them.
    inputs = _shape.COMPONENTS.frames.inputs
    psi_install = (inputs.psi_i_left, inputs.psi_i_right, inputs.psi_i_bottom, inputs.psi_i_top)
    name_cell = f"{sheet}!{inputs.description.column}{address[len(column) :]}"
    return (
        sheet == _shape.COMPONENTS.name
        and column in {item.column for item in psi_install}
        and _after.get(_cell) is None
        and name_cell not in _after
        and name_cell not in _expected
    )


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_a_shorter_export_with_clear_stale_leaves_what_a_first_export_would(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename)
    blank = _blank(shape_filename)
    for build_project in (_short_project, _project_without_lists):
        reused, new = copy.deepcopy(blank), copy.deepcopy(blank)
        assert _export(reused, _long_project(), clear_stale=False) == [], "a blank workbook has no stale rows"
        warnings = _export(reused, build_project(), clear_stale=True)
        assert _export(new, build_project(), clear_stale=True) == [], "a blank workbook has no stale rows"

        # -- Every list got shorter: 3 in Components, 2 in Areas, 3 in Addl vent, Windows and Shading.
        assert len(warnings) == 10, warnings

        after, expected = _cells(reused), _cells(new)
        assert {
            cell: (after.get(cell), expected.get(cell))
            for cell in after.keys() | expected.keys()
            if after.get(cell) != expected.get(cell) and not _is_known_difference(shape, cell, after, expected)
        } == {}


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_ducts_that_change_direction_and_shape_leave_what_a_first_export_would(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    phx_project = _project()
    for duct in phx_project.variants[0].mech_collections[0].vent_ducting:
        duct.duct_type = {
            PhxVentDuctType.SUPPLY: PhxVentDuctType.EXHAUST,
            PhxVentDuctType.EXHAUST: PhxVentDuctType.SUPPLY,
        }[duct.duct_type]
        for segment in duct.segments:
            segment.height_m, segment.width_m = 0.2, 0.3
    reused, new = copy.deepcopy(_blank(shape_filename)), copy.deepcopy(_blank(shape_filename))

    _export(reused, _project(), clear_stale=False)
    _export(reused, phx_project, clear_stale=False)
    _export(new, phx_project, clear_stale=False)

    name = load_shape(shape_filename).ADDNL_VENT.name
    assert reused.books.active.sheets[name].cells == new.books.active.sheets[name].cells


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_each_window_uses_the_component_rows_of_its_own_type(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    phx_project = _project()
    window_types = [_add_window_type(phx_project, i) for i in range(2)]
    phx_project.window_types = {window_type.identifier: window_type for window_type in window_types}
    for u_value, window_type in zip((0.8, 9.9), window_types, strict=True):
        window_type.display_name = window_type._glazing_type_display_name = window_type._frame_type_display_name = (
            "Same"
        )
        window_type.u_value_glass = u_value
        for side in ("frame_top", "frame_right", "frame_bottom", "frame_left"):
            # -- '_add_window_type' makes a shallow copy, so the two types would share these objects
            setattr(window_type, side, PhxWindowFrameElement(u_value=u_value))
    apertures = _apertures(phx_project)
    for i, aperture in enumerate(apertures):
        aperture.window_type = window_types[i % 2]

    book = copy.deepcopy(_blank(shape_filename))
    phpp = PHPPConnection(XLConnection(xl_framework=book, output=lambda _: None))
    write_phx_project_to_phpp(phpp, phx_project)

    shape = load_shape(shape_filename)
    cells = _cells(book)
    window_inputs, components = shape.WINDOWS.window_rows.inputs, shape.COMPONENTS
    type_by_window = {e.polygon.display_name: a.window_type for a in apertures for e in a.elements}
    assert len(type_by_window) == 5
    for block, inputs, u_value_column, window_column in (
        (phpp.components.frames, components.frames.inputs, components.frames.inputs.u_value_left, "frame_id"),
        (phpp.components.glazings, components.glazings.inputs, components.glazings.inputs.u_value, "glazing_id"),
    ):
        first_row = block.section_first_entry_row
        written = [cells[f"{components.name}!{u_value_column.column}{first_row + i}"] for i in range(2)]
        assert written[0] != written[1]
        for row in range(phpp.windows.first_entry_row, phpp.windows.first_entry_row + 5):
            window_type = type_by_window[cells[f"{shape.WINDOWS.name}!{window_inputs.description.column}{row}"]]
            row_id = cells[f"{components.name}!{inputs.id.column}{first_row + window_types.index(window_type)}"]
            component_id = cells[f"{shape.WINDOWS.name}!{getattr(window_inputs, window_column).column}{row}"]
            assert component_id == f"{row_id}-Same"


def _project_with_window_types(_count: int) -> PhxProject:
    """A window uses the last type."""
    phx_project = _project()
    window_types = [_add_window_type(phx_project, i) for i in range(_count - 1)]  # -- the model has one of its own
    _apertures(phx_project)[-1].window_type = window_types[-1]
    return phx_project


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_more_window_types_than_frame_rows_is_refused_before_the_first_write(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    book = copy.deepcopy(_blank(shape_filename))
    messages: list[str] = []
    phpp = PHPPConnection(XLConnection(xl_framework=book, output=messages.append))
    with pytest.raises(WindowTypeCapacityException, match=r"51 window types.* frame list .* room for 50"):
        write_phx_project_to_phpp(phpp, _project_with_window_types(51))
    assert book.written_state() == {}

    write_phx_project_to_phpp(phpp, _project_with_window_types(50))
    assert [message for message in messages if "CapacityWarning" in message] == []
    inputs, first_row = load_shape(shape_filename).WINDOWS.window_rows.inputs, phpp.windows.first_entry_row
    for column in (inputs.frame_id.column, inputs.glazing_id.column):
        ids = book.books.active.sheets["Windows"].range(f"{column}{first_row}:{column}{first_row + 4}").value
        assert None not in ids


def _project_with_ventilators(_count: int) -> PhxProject:
    """Each ventilator serves one Space of its own. There are no exhaust devices, which PHPP gets as units too."""
    phx_project = _project()
    [variant] = phx_project.variants
    [collection] = variant.mech_collections
    [zone] = variant.building.zones
    zone.exhaust_ventilator_collection.clear_all_devices()
    [first_ventilator] = collection.ventilation_devices
    space = zone.spaces[0]
    space.display_name, space.vent_unit_id_num = "Space 01", first_ventilator.id_num
    zone.spaces = [space]
    for number in range(2, _count + 1):
        ventilator = PhxDeviceVentilator(display_name=f"Unit {number:02d}")
        ventilator.id_num = 100 + number
        collection.add_new_mech_device(f"unit-{number}", ventilator)
        new_space = copy.copy(space)
        new_space.display_name, new_space.vent_unit_id_num = f"Space {number:02d}", ventilator.id_num
        new_space.id_num = 100 + number
        zone.spaces.append(new_space)
    return phx_project


def _unit_numbers_of_rooms(_book: FakeXLFramework, _phpp: PHPPConnection, _count: int) -> list:
    shape = _phpp.shape.ADDNL_VENT
    column, first_row = shape.rooms.inputs.vent_unit_assigned.column, _phpp.addnl_vent.spaces.section_first_entry_row
    return _book.books.active.sheets[shape.name].range(f"{column}{first_row}:{column}{first_row + _count - 1}").value


def _add_unit_rows(_book: FakeXLFramework, _shape: PhppShape, _count: int) -> None:
    """Insert numbered rows at the end of the 'Addl vent' unit block, as PHPP's Tools workbook does."""
    last_row = PHPPConnection(XLConnection(xl_framework=_book)).addnl_vent.vent_units.section_last_entry_row
    sheet = _book.books.active.sheets[_shape.ADDNL_VENT.name]
    sheet.cells = {(col, row + _count if row > last_row else row): value for (col, row), value in sheet.cells.items()}
    column = _shape.ADDNL_VENT.units.locator_col_entry
    last_number = sheet.range(f"{column}{last_row}").value
    for i in range(1, _count + 1):
        sheet.range(f"{column}{last_row + i}").value = last_number + i


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_ventilators_that_share_a_name_keep_their_own_values_and_spaces(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    phx_project = _project_with_ventilators(3)
    [collection] = phx_project.variants[0].mech_collections
    heat_recovery = {}
    for ventilator, value in zip(collection.ventilation_devices, (0.9, 0.6, 0.3), strict=True):
        ventilator.display_name = "Same"
        ventilator.params = copy.copy(ventilator.params)
        ventilator.params.sensible_heat_recovery = heat_recovery[ventilator.id_num] = value

    book = copy.deepcopy(_blank(shape_filename))
    phpp = PHPPConnection(XLConnection(xl_framework=book, output=lambda _: None))
    write_phx_project_to_phpp(phpp, phx_project)

    # -- Follow each Space to its unit row, and from there to the row on 'Components', as PHPP does.
    shape = load_shape(shape_filename)
    cells = _cells(book)
    units, ventilators = shape.ADDNL_VENT.units, shape.COMPONENTS.ventilators.inputs
    unit_row = phpp.addnl_vent.vent_units.section_first_entry_row
    id_by_number = {
        cells[f"{shape.ADDNL_VENT.name}!{units.locator_col_entry}{row}"]: cells[
            f"{shape.ADDNL_VENT.name}!{units.inputs.unit_selected.column}{row}"
        ]
        for row in range(unit_row, unit_row + 3)
    }
    component_row = phpp.components.ventilators.section_first_entry_row
    value_by_prefix = {
        cells[f"{shape.COMPONENTS.name}!{ventilators.id.column}{row}"]: cells[
            f"{shape.COMPONENTS.name}!{ventilators.sensible_heat_recovery.column}{row}"
        ]
        for row in range(component_row, component_row + 3)
    }
    spaces = phx_project.variants[0].building.zones[0].spaces
    assert [
        value_by_prefix[id_by_number[number].split("-")[0]] for number in _unit_numbers_of_rooms(book, phpp, 3)
    ] == [heat_recovery[space.vent_unit_id_num] for space in spaces]


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_activating_variants_links_a_single_ventilation_unit_only(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename)
    column = shape.ADDNL_VENT.units.inputs.unit_selected.column
    for count in (1, 3):
        phx_project = _project_with_ventilators(count)
        messages: list[str] = []
        book = copy.deepcopy(_blank(shape_filename))
        phpp = PHPPConnection(XLConnection(xl_framework=book, output=messages.append))
        write_phx_project_to_phpp(phpp, phx_project, activate_variants=True)

        first_row = phpp.addnl_vent.vent_units.section_first_entry_row
        sheet = book.books.active.sheets[shape.ADDNL_VENT.name]
        selected = sheet.range(f"{column}{first_row}:{column}{first_row + 9}").value
        assert selected[count:] == [None] * (10 - count)
        if count == 1:
            assert selected[0].startswith(f"={shape.VARIANTS.name}!")
        else:
            names = [ventilator.display_name for ventilator in phpp._iter_project_ventilators(phx_project)]
            assert selected[:count] == [f"{i:02d}ud-{name}" for i, name in enumerate(names, start=1)]
        assert len([message for message in messages if "PHPPVariantsWarning" in message]) == (count > 1)


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_more_ventilators_than_unit_rows_is_refused_before_the_first_write(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    book = copy.deepcopy(_blank(shape_filename))
    phpp = PHPPConnection(XLConnection(xl_framework=book, output=lambda _: None))
    with pytest.raises(VentilatorCapacityException, match=r"11 ventilators.* 10 \(1 too many\)"):
        write_phx_project_to_phpp(phpp, _project_with_ventilators(11))
    assert book.written_state() == {}

    write_phx_project_to_phpp(phpp, _project_with_ventilators(10))
    assert _unit_numbers_of_rooms(book, phpp, 10) == list(range(1, 11))


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_every_unit_row_of_an_extended_workbook_can_be_used(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename)
    book = copy.deepcopy(_blank(shape_filename))
    _add_unit_rows(book, shape, 18)  # -- 28 unit rows
    messages: list[str] = []
    phpp = PHPPConnection(XLConnection(xl_framework=book, output=messages.append))
    write_phx_project_to_phpp(phpp, _project_with_ventilators(28))

    assert [message for message in messages if "CapacityWarning" in message] == []
    assert _unit_numbers_of_rooms(book, phpp, 28) == list(range(1, 29))


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_shading_typed_by_hand_survives_a_second_export_of_the_same_model(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename)
    book = copy.deepcopy(_blank(shape_filename))
    _export(book, _project(), clear_stale=False)
    first_row = PHPPConnection(XLConnection(xl_framework=book)).shading.entry_row_start
    sheet, inputs = book.books.active.sheets[shape.SHADING.name], shape.SHADING.shading_rows.inputs
    # -- 'Win_A', in the first row, has no horizon in the model.
    for item, value in ((inputs.h_hori, 9.0), (inputs.d_hori, 30.0), (inputs.temp_z, 0.3)):
        sheet.range(f"{item.column}{first_row}").value = value
    before = dict(sheet.cells)

    _export(book, _project(), clear_stale=False)

    assert sheet.cells == before


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_a_second_export_keeps_each_assembly_and_window_type_linked_to_the_same_slot(shape_filename: str) -> None:
    path = template_path(shape_filename)
    if not path.exists():
        pytest.skip(f"licensed workbook absent: {path}")

    shape = load_shape(shape_filename)
    book = copy.deepcopy(_blank(shape_filename))
    sheets = book.books.active.sheets
    variants_sheet = sheets[shape.VARIANTS.name]
    value_column = col_offset(shape.VARIANTS.active_value_column, 2)
    type_column = shape.WINDOWS.window_rows.inputs.variant_input.column
    link_column = shape.UVALUES.constructor.inputs.variants_layer_name

    def export(_names: list[str], _window_types: list[str], **_options: bool) -> tuple[list[str], list[str], list[str]]:
        """Return the Assembly links, the types of the windows, and the warnings about Variants."""
        phx_project = _project()
        with phx_project.identity_scope():
            for name in _names:
                assembly = PhxConstructionOpaque()
                assembly.display_name = assembly.identifier = name
                phx_project.assembly_types[name] = assembly
        for aperture, name in zip(_apertures(phx_project), _window_types, strict=True):
            aperture.variant_type_name = name
        messages: list[str] = []
        phpp = PHPPConnection(XLConnection(xl_framework=book, output=messages.append))
        write_phx_project_to_phpp(phpp, phx_project, **_options)

        links = sheets[shape.UVALUES.name].range(f"{link_column}1:{link_column}1730").value
        first_row = phpp.windows.first_entry_row
        types = sheets[shape.WINDOWS.name].range(f"{type_column}{first_row}:{type_column}{first_row + 4}").value
        return (
            [link for link in links if re.match("[a-z]-", str(link))],
            sorted(types),
            [message for message in messages if "PHPPVariants" in message],
        )

    links, types, warnings = export(["M wall"], ["Fixed"] * 2 + ["Casement"] * 3, activate_variants=True)
    assert len(links) > 2 and types == ["a-Casement"] * 3 + ["b-Fixed"] * 2 and warnings == []

    # -- The user types a value in every slot that has a name.
    variants = PHPPConnection(XLConnection(xl_framework=book)).variants
    assemblies = len(variants.get_assembly_layer_phpp_ids())
    rows = [variants.start_assembly_layers + 1 + 2 * i for i in range(assemblies)]
    rows += [row + 1 for _, row in variants.get_window_type_slots()[:2]]
    for row in rows:
        variants_sheet.range(f"{value_column}{row}").value = 1

    links_after, types, warnings = export(
        ["A wall", "M wall"], ["Fixed"] * 2 + ["Casement"] * 2 + ["Awning"], activate_variants=True
    )
    assert set(links) < set(links_after) and len(links_after) == len(links) + 1
    assert types == ["a-Casement"] * 2 + ["b-Fixed"] * 2 + ["c-Awning"] and warnings == []

    # -- With Variants off and 'clear_stale' on, the values of a removed type stay under its name.
    cells = dict(variants_sheet.cells)
    _, types, [warning] = export(["M wall"], ["Fixed"] * 4 + ["Awning"], clear_stale=True)
    assert types == ["b-Fixed"] * 4 + ["c-Awning"] and "'Casement' (slot a)" in warning
    assert variants_sheet.cells == cells


def test_a_lost_window_type_name_that_a_window_uses_is_not_a_known_difference() -> None:
    shape = load_shape("EN_10_6.json")
    name_cell = f"{shape.VARIANTS.name}!{shape.VARIANTS.windows.input_col}600"
    windows = {f"{shape.WINDOWS.name}!{shape.WINDOWS.window_rows.inputs.variant_input.column}23": "a-Casement"}
    expected = windows | {name_cell: "Casement"}

    assert not _is_known_difference(shape, name_cell, windows, expected)
    assert not _is_known_difference(shape, name_cell, windows | {name_cell: "Other"}, expected)
    assert _is_known_difference(shape, name_cell, windows | {name_cell: "Other"}, windows)
