# -*- Python Version: 3.10 -*-

"""Tests for PHPPConnection ventilation-duct row construction."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PHX.model.hvac import PhxDeviceVentilator
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.ducting import PhxDuctElement
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_addnl_vent import AddnlVent
from PHX.PHPP.sheet_io.io_exceptions import VentilatorCapacityException
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework


def _variant(*collections, serving_ids=None):
    """A Variant stand-in. By default every ventilator serves a Space, so PHPP writes it."""
    ids = {v.id_num for c in collections for v in c.ventilation_devices} if serving_ids is None else serving_ids
    return SimpleNamespace(
        mech_collections=list(collections),
        ventilation_device_ids_serving_spaces=lambda: set(ids),
        building=SimpleNamespace(zones=[]),
    )


def _project(*collections):
    return SimpleNamespace(variants=[_variant(*collections)])


def _collection(ventilator_ids=(), ducts=()):
    collection = PhxMechanicalSystemCollection()
    for index, id_num in enumerate(ventilator_ids):
        ventilator = PhxDeviceVentilator(display_name=f"Ventilator {index:03d}")
        ventilator.id_num = id_num
        collection.add_new_mech_device(f"ventilator-{index}", ventilator)
    for duct in ducts:
        collection.add_vent_ducting(duct)
    return collection


def _duct(identifier: str, vent_unit_id: int) -> PhxDuctElement:
    return PhxDuctElement(identifier, identifier, vent_unit_id)


def _connection(first_entry_row=95, last_entry_row=109):
    connection = object.__new__(PHPPConnection)
    connection.easyPh = False
    connection.shape = load_shape()
    connection.version = SimpleNamespace(number_major="10")
    connection.xl = SimpleNamespace(output=Mock(), warn=Mock())
    connection.addnl_vent = SimpleNamespace(
        write_vent_ducts=Mock(side_effect=lambda rows, **_: len(rows)),
        vent_ducts=SimpleNamespace(
            section_first_entry_row=first_entry_row,
            section_last_entry_row=last_entry_row,
            find_section_first_entry_row=Mock(return_value=first_entry_row),
            find_section_last_entry_row=Mock(return_value=last_entry_row),
        ),
    )
    return connection


def _too_few_messages(connection) -> list[str]:
    messages = [call.args[0] for call in connection.xl.warn.call_args_list]
    return [message for message in messages if "The model has fewer for" in message]


def _duct_messages(connection) -> list[str]:
    """The messages about single ducts and IDs, without the one about ventilators with too few ducts."""
    messages = [call.args[0] for call in connection.xl.warn.call_args_list]
    return [message for message in messages if message not in _too_few_messages(connection)]


def test_duct_assignments_follow_ventilator_write_order(reset_class_counters):
    connection = _connection()
    project = SimpleNamespace(
        variants=[
            _variant(_collection((11, 12), (_duct("d12", 12), _duct("d11", 11)))),
            _variant(_collection((21,), (_duct("d21", 21),))),
        ]
    )

    connection.write_project_vent_ducting(project)

    rows = connection.addnl_vent.write_vent_ducts.call_args.args[0]
    assert [row.phx_duct.vent_unit_id for row in rows] == [12, 11, 21]
    assert [row.phpp_vent_unit_number for row in rows] == [2, 1, 3]


def test_a_duct_for_several_ventilators_is_one_row(reset_class_counters):
    connection = _connection()
    duct = _duct("shared", 12)
    duct.other_vent_unit_ids = [99, 11, 12]

    connection.write_project_vent_ducting(_project(_collection((11, 12), (duct,))))

    (row,) = connection.addnl_vent.write_vent_ducts.call_args.args[0]
    assert row.phpp_vent_unit_numbers == (2, 1)
    [message] = _duct_messages(connection)
    assert "references unknown ventilator ID 99; skipping this assignment" in message


def test_unknown_and_eleventh_ventilator_assignments_warn_and_skip(reset_class_counters):
    connection = _connection(first_entry_row=None, last_entry_row=None)
    project = _project(_collection(range(1, 12), (_duct("unknown", 99), _duct("eleventh", 11))))

    connection.write_project_vent_ducting(project)

    connection.addnl_vent.write_vent_ducts.assert_not_called()
    connection.addnl_vent.vent_ducts.find_section_first_entry_row.assert_not_called()
    connection.addnl_vent.vent_ducts.find_section_last_entry_row.assert_not_called()
    messages = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert any("unknown ventilator ID 99" in message for message in messages)
    assert any("beyond the 10-unit duct limit" in message for message in messages)


def test_duplicate_ventilator_ids_in_separate_collections_keep_distinct_ordinals(reset_class_counters):
    connection = _connection()
    first = _collection((7,), (_duct("first", 7),))
    second = _collection((7,), (_duct("second", 7),))

    connection.write_project_vent_ducting(_project(first, second))

    rows = connection.addnl_vent.write_vent_ducts.call_args.args[0]
    assert [row.phx_duct.identifier for row in rows] == ["first", "second"]
    assert [row.phpp_vent_unit_number for row in rows] == [1, 2]


def test_duplicate_ventilator_ids_in_one_collection_warn_and_skip(reset_class_counters):
    connection = _connection(first_entry_row=None, last_entry_row=None)
    collection = _collection((7, 7), (_duct("ambiguous", 7),))

    connection.write_project_vent_ducting(_project(collection))

    connection.addnl_vent.write_vent_ducts.assert_not_called()
    [message] = _duct_messages(connection)
    assert "occurs more than once" in message


def test_duct_free_project_has_zero_sheet_interaction():
    connection = _connection(first_entry_row=None, last_entry_row=None)

    connection.write_project_vent_ducting(_project(_collection((1,), ())))

    connection.addnl_vent.write_vent_ducts.assert_not_called()
    connection.addnl_vent.vent_ducts.find_section_first_entry_row.assert_not_called()
    connection.addnl_vent.vent_ducts.find_section_last_entry_row.assert_not_called()


def test_duct_free_project_with_clear_stale_still_checks_the_section():
    connection = _connection()

    connection.write_project_vent_ducting(_project(_collection((1,), ())), clear_stale=True)

    connection.addnl_vent.write_vent_ducts.assert_called_once_with([], clear_stale=True, unit_count=1)


def test_duct_rows_are_passed_to_shared_capacity_guard(reset_class_counters):
    connection = _connection(first_entry_row=95, last_entry_row=96)
    ducts = (_duct("one", 1), _duct("two", 1), _duct("three", 1))

    connection.write_project_vent_ducting(_project(_collection((1,), ducts)))

    rows = connection.addnl_vent.write_vent_ducts.call_args.args[0]
    assert [row.phx_duct.identifier for row in rows] == ["one", "two", "three"]
    connection.addnl_vent.vent_ducts.find_section_first_entry_row.assert_not_called()
    connection.addnl_vent.vent_ducts.find_section_last_entry_row.assert_not_called()


def test_easyph_skips_ducts_before_project_access():
    connection = _connection(first_entry_row=None, last_entry_row=None)
    connection.easyPh = True

    connection.write_project_vent_ducting(object())

    connection.addnl_vent.write_vent_ducts.assert_not_called()


def test_ventilator_serving_no_space_is_left_out_and_its_ducts_skipped(reset_class_counters):
    connection = _connection()
    collection = _collection((1, 2), (_duct("unserved", 1), _duct("served", 2)))
    project = SimpleNamespace(variants=[_variant(collection, serving_ids={2})])

    connection.write_project_vent_ducting(project)

    rows = connection.addnl_vent.write_vent_ducts.call_args.args[0]
    assert [(row.phx_duct.vent_unit_id, row.phpp_vent_unit_number) for row in rows] == [(2, 1)]
    messages = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert any("'unserved'" in m and "serves no Space" in m for m in messages)


def test_unit_rows_leave_out_a_same_name_ventilator_that_serves_no_space(reset_class_counters):
    connection = _connection()
    connection.addnl_vent.write_vent_units = Mock()
    connection.components = SimpleNamespace(
        ventilators=object(), get_phpp_ids_in_row_order=lambda _block, names: [f"01ud-{name}" for name in names]
    )
    spare, serving = _collection((1,)), _collection((1,))
    for collection in (spare, serving):
        collection.ventilation_devices[0].display_name = "Same"
    project = SimpleNamespace(variants=[_variant(spare, serving_ids=set()), _variant(serving)])

    connection.write_project_ventilators(project)

    rows = connection.addnl_vent.write_vent_units.call_args.args[0]
    assert [row.phx_vent_sys for row in rows] == serving.ventilation_devices


def test_components_leave_out_a_same_name_ventilator_that_serves_no_space(reset_class_counters):
    connection = _connection()
    connection.components = SimpleNamespace(write_ventilators=Mock())
    connection.shape = SimpleNamespace(COMPONENTS=object(), ADDNL_VENT=object())
    spare, serving = _collection((1,)), _collection((1,))
    for collection in (spare, serving):
        collection.ventilation_devices[0].display_name = "Same"
    project = SimpleNamespace(variants=[_variant(spare, serving_ids=set()), _variant(serving)])

    connection.write_project_ventilation_components(project)

    rows = connection.components.write_ventilators.call_args.args[0]
    assert [row.phx_vent_sys for row in rows] == serving.ventilation_devices


@pytest.mark.parametrize(
    "easy_ph, writers",
    [
        (False, ("write_project_ventilation_components", "write_project_ventilators")),
        (True, ("write_project_ventilation_components", "write_project_ventilators")),
        (False, ("write_project_ventilators",)),
    ],
    ids=["full-export", "full-export-easyph", "addnl-vent-only"],
)
def test_spare_ventilator_warns_exactly_once(reset_class_counters, easy_ph, writers):
    connection = _connection()
    connection.easyPh = easy_ph
    connection.addnl_vent.write_vent_units = Mock()
    connection.components = SimpleNamespace(
        ventilators=object(), write_ventilators=Mock(), get_phpp_ids_in_row_order=Mock(return_value=[])
    )
    connection.shape = SimpleNamespace(COMPONENTS=object(), ADDNL_VENT=object())
    spare = _collection((1,))
    spare.ventilation_devices[0].display_name = "Spare"
    project = SimpleNamespace(variants=[_variant(spare, serving_ids=set())])

    for writer in writers:
        getattr(connection, writer)(project)

    messages = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert sum("'Spare' serves no Space" in m for m in messages) == 1


@pytest.mark.parametrize(
    "easy_ph, component_rows, unit_rows, refused_by",
    [
        (False, 12, 12, None),
        (False, 12, 11, "Addl vent"),
        (False, 11, 12, "Components"),
        (True, 12, 11, None),  # -- easyPH has no 'Addl vent' export
        (True, 11, 12, "Components"),
    ],
)
def test_a_project_with_more_ventilators_than_rows_is_refused(
    reset_class_counters, easy_ph, component_rows, unit_rows, refused_by
):
    connection = _connection()
    connection.easyPh = easy_ph
    connection.shape = SimpleNamespace(
        COMPONENTS=SimpleNamespace(name="Components"), ADDNL_VENT=SimpleNamespace(name="Addl vent")
    )
    connection.components = SimpleNamespace(ventilators=SimpleNamespace(measure_row_capacity=lambda: component_rows))
    connection.addnl_vent.vent_units = SimpleNamespace(count_entry_rows=lambda: unit_rows)
    project = SimpleNamespace(variants=[_variant(_collection(range(1, 14)), serving_ids=set(range(1, 13)))])

    if refused_by is None:
        connection.check_project_ventilators(project)
        return
    with pytest.raises(VentilatorCapacityException, match=rf"12 ventilators.*'{refused_by}'.*11 \(1 too many\)"):
        connection.check_project_ventilators(project)


def test_ventilators_that_fit_in_every_blank_workbook_need_no_check_of_the_rows(reset_class_counters):
    connection = _connection()  # -- has no worksheets to read

    connection.check_project_ventilators(_project(_collection(range(1, 11))))


# -- Too few ducts -------------------------------------------------------------


def test_ventilators_with_fewer_than_two_duct_rows_are_named_in_one_warning(reset_class_counters):
    # -- One row counts for each ventilator it serves, whatever the quantity of the duct is
    shared, double = _duct("shared", 1), _duct("double", 3)
    shared.other_vent_unit_ids = [2]
    double.quantity = 2
    connection = _connection()

    connection.write_project_vent_ducting(
        _project(_collection((1, 2, 3, 4), (shared, _duct("a", 1), double))),
    )

    [message] = _too_few_messages(connection)
    assert "unit 2 'Ventilator 001' (1), unit 3 'Ventilator 002' (1), unit 4 'Ventilator 003' (0). Without" in message
    assert "'Addl vent'" in message and "the whole building without any heat recovery" in message


def test_two_duct_rows_for_each_ventilator_give_no_warning(reset_class_counters):
    connection = _connection()

    connection.write_project_vent_ducting(
        _project(_collection((1, 2), [_duct(f"d{i}", vent_unit_id) for i, vent_unit_id in enumerate((1, 1, 2, 2))]))
    )

    connection.xl.warn.assert_not_called()


def test_phpp_9_calculates_with_a_default_heat_recovery_instead(reset_class_counters):
    connection = _connection()
    connection.version.number_major = "9"

    connection.write_project_vent_ducting(_project(_collection((1,))))

    [message] = _too_few_messages(connection)
    assert "the whole building with a default heat recovery of 75 %" in message


def test_an_extract_air_system_needs_no_duct_rows(reset_class_counters):
    collection = _collection((1,))
    collection.ventilation_devices[0].params.sys_type = 2
    connection = _connection()

    connection.write_project_vent_ducting(_project(collection))

    connection.xl.warn.assert_not_called()


def test_a_duct_row_that_does_not_fit_on_the_worksheet_does_not_count(reset_class_counters):
    connection = _connection()
    seed = {"E86": "Round", "D96": "Additional rows"}  # -- one duct row
    fake_xl = FakeXLFramework(sheet_names=["Addl vent"], seed={"Addl vent": seed})
    connection.addnl_vent = AddnlVent(XLConnection(xl_framework=fake_xl), connection.shape.ADDNL_VENT)

    connection.write_project_vent_ducting(_project(_collection((1,), (_duct("a", 1), _duct("b", 1)))))

    [message] = _too_few_messages(connection)
    assert "unit 1 'Ventilator 000' (1)" in message
