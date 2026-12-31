# -*- Python Version: 3.10 -*-

"""Tests for exhaust devices (hoods, dryers, user-defined) as ventilation units on 'Components' and 'Addl vent'."""

import itertools
import json
from pathlib import Path

import pytest

from PHX.model import hvac, project
from PHX.model.building import PhxZone
from PHX.model.enums.building import ZoneType
from PHX.model.enums.hvac import PhxVentDuctType
from PHX.model.hvac.ducting import PhxDuctElement
from PHX.model.spaces import PhxSpace
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.exhaust_vent import create_exhaust_units
from PHX.PHPP.sheet_io.io_exceptions import ExhaustUnitCapacityException, VentilatorCapacityException
from PHX.xl.xl_app import XLConnection
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework, cell_name

REPLAY_FIXTURE = Path("tests", "test_xl_replay", "fixtures", "single_zone_replay.json")
HALF_AN_HOUR_PER_DAY = 0.5 * 60 * 365


def _workbook(_unit_rows: int = 10, _room_rows: int = 30) -> FakeXLFramework:
    """A workbook with the ventilator, room, unit and duct blocks where a blank PHPP 10.6 has them."""
    fixture = json.loads(REPLAY_FIXTURE.read_text(encoding="utf-8"))
    seed = dict(fixture["seed"])
    seed["Components"] = {"LQ8": "Ventilation units", **{f"LQ{12 + i}": f"{i:02d}ud" for i in range(1, 31)}}
    seed["Addl vent"] = {
        "C28": "Room",
        **{f"C{30 + i}": i for i in range(1, _room_rows + 1)},
        "C65": "Venti-",
        **{f"C{69 + i}": i for i in range(1, _unit_rows + 1)},
        "E86": "Round",
        "D115": "Additional rows",
    }
    return FakeXLFramework(sheet_names=fixture["sheet_names"], seed=seed)


def _device(_class: type, _name: str, _flow: float, _minutes: float = HALF_AN_HOUR_PER_DAY, _quantity: int = 1):
    device = _class(display_name=_name)
    device.quantity = _quantity
    device.params.exhaust_flow_rate_m3h = _flow
    device.params.annual_runtime_minutes = _minutes
    return device


def _hood(_name: str = "Hood", _flow: float = 450.0, **_kwargs):
    return _device(hvac.PhxExhaustVentilatorRangeHood, _name, _flow, **_kwargs)


def _dryer(_name: str = "Dryer", _flow: float = 200.0, **_kwargs):
    return _device(hvac.PhxExhaustVentilatorDryer, _name, _flow, **_kwargs)


def _project(*_devices, ventilators: int = 1, ducts: int = 2, spaces: int = 1) -> project.PhxProject:
    """A project whose ventilators each serve one or more Spaces. All of the ducts are ducts of the first one."""
    phx_project = project.PhxProject()
    variant, zone = project.PhxVariant(), PhxZone()
    [collection] = variant.mech_collections
    for i in range(ventilators):
        ventilator = hvac.PhxDeviceVentilator(display_name=f"ERV {i}")
        ventilator.quantity = 1
        collection.add_new_mech_device(f"erv-{i}", ventilator)
        for _ in range(spaces):
            zone.spaces.append(
                PhxSpace(display_name="Space", weighted_floor_area=10.0, vent_unit_id_num=ventilator.id_num)
            )
    for i in range(ducts):
        collection.add_vent_ducting(PhxDuctElement(f"duct-{i}", "Duct", collection.ventilation_devices[0].id_num))
    for device in _devices:
        zone.exhaust_ventilator_collection.add_new_ventilator(device.identifier, device)
    variant.building.add_zone(zone)
    phx_project.add_new_variant(variant)
    return phx_project


def _export(
    _book: FakeXLFramework, _phx_project: project.PhxProject, *, clear_stale: bool = False, **_attributes
) -> tuple[dict[str, dict], list[str]]:
    """Write the ventilation of the project. Return the cells of each worksheet, and the messages."""
    messages: list[str] = []
    phpp = PHPPConnection(XLConnection(xl_framework=_book, warn=messages.append))
    for name, value in _attributes.items():
        setattr(phpp, name, value)
    phpp.check_project_ventilators(_phx_project)
    phpp.write_project_ventilation_components(_phx_project, clear_stale=clear_stale)
    phpp.write_project_ventilators(_phx_project, clear_stale=clear_stale)
    phpp.write_project_vent_ducting(_phx_project, clear_stale=clear_stale)
    phpp.write_project_spaces(_phx_project, clear_stale=clear_stale)
    return _cells(_book), messages


def _cells(_book: FakeXLFramework) -> dict[str, dict]:
    return {
        name: {
            cell_name(*key): value
            for key, value in _book.books.active.sheets[name].cells.items()
            if value not in (None, "")
        }
        for name in ("Components", "Addl vent")
    }


def _row(_cells: dict[str, object], _columns: str, _row_num: int) -> list[object]:
    return [_cells.get(f"{column}{_row_num}") for column in _columns.split()]


def test_a_hood_and_two_dryers_are_written_as_units_without_heat_recovery(reset_class_counters):
    cells, _ = _export(_workbook(), _project(_hood(), _dryer(_minutes=2 * HALF_AN_HOUR_PER_DAY, _quantity=2)))

    components, addnl_vent = cells["Components"], cells["Addl vent"]
    assert _row(components, "LR LS LT LW MB", 14) == ["Hood", 0.0, 0.0, 0.3, "no"]
    assert _row(components, "LR LS LT LW MB", 15) == ["Dryer", 0.0, 0.0, 0.0, "no"]
    # -- Unit rows: quantity, name, selection
    assert _row(addnl_vent, "D E F", 70) == [1, "ERV 0", "01ud-ERV 0"]
    assert _row(addnl_vent, "D E F AA", 71) == [1, "Hood", "02ud-Hood", -5.0]
    assert _row(addnl_vent, "D E F AA", 72) == [2, "Dryer", "03ud-Dryer", -5.0]
    # -- Room rows: quantity, name, unit, area, height, supply, extract, transfer, h/day, days, holidays, factors
    columns = "D E F G H J K L N O P Q R S T U V"
    factors = [1.0, 1.0, 0.0, 0.0, 0.0, 0.0]
    assert _row(addnl_vent, columns, 32) == [1, "Hood", 2, 0.001, 2.5, 450.0, 450.0, 0.0, 0.5, 7.0, 0.0, *factors]
    assert _row(addnl_vent, columns, 33) == [2, "Dryer", 3, 0.001, 2.5, 200.0, 200.0, 0.0, 1.0, 7.0, 0.0, *factors]
    # -- PHPP needs two duct rows for each unit. Every unit after the ventilator is marked.
    for row in (113, 114):
        assert _row(addnl_vent, "D E F G H I J L M N Q", row) == [0, *[None] * 10]
        assert _row(addnl_vent, "R S T U V W X Y Z", row) == [1] * 9


def test_the_warning_names_the_devices_and_what_is_assumed(reset_class_counters):
    _, messages = _export(_workbook(), _project(_hood(), _dryer(_quantity=2)))

    [warning] = messages
    assert warning.startswith("\nPHPPExhaustVentWarning: ")
    assert "Hood (1 x 450.0 m3/h, 0.50 h/day, 0.30 Wh/m3); Dryer (2 x 200.0 m3/h, 0.50 h/day, 0.00 Wh/m3)" in warning
    assert "airtightness test is run with working dampers installed" in warning
    assert "PHX assumed 0.30 Wh/m3 for hoods and user-defined devices, and 0 for dryers" in warning
    assert "The last two duct rows on 'Addl vent' have no duct, only marks for these units" in warning
    assert "default air change rate" not in warning and "no run time" not in warning


def test_devices_without_a_ventilator_replace_the_default_air_change_rate(reset_class_counters):
    cells, [warning] = _export(_workbook(), _project(_hood(), ventilators=0, ducts=0))

    assert _row(cells["Addl vent"], "E F", 31) == ["Hood", 1]
    assert "PHPP calculates with the airflow of these devices only, and not with its default air change rate" in warning


def _user_defined(_name: str = "Fan", _flow: float = 120.0, **_kwargs):
    return _device(hvac.PhxExhaustVentilatorUserDefined, _name, _flow, **_kwargs)


@pytest.mark.parametrize(
    "device, flow, minutes",
    [(_hood, 0.0, 60.0), (_hood, 0.0, 0.0), (_hood, 450.0, -1.0), (_dryer, 200.0, 0.0), (_user_defined, 120.0, 0.0)],
)
def test_a_device_with_no_airflow_or_run_time_is_left_out_with_a_warning(reset_class_counters, device, flow, minutes):
    # -- With a design airflow and no average airflow, PHPP leaves out the heat recovery of the whole building
    cells, messages = _export(_workbook(), _project(device("Device", flow, _minutes=minutes)))

    assert cells == _export(_workbook(), _project())[0]
    [warning] = messages
    assert (
        "are not written, so PHPP does not count their heat loss: Device. They have no airflow or no yearly" in warning
    )


def test_a_hood_with_no_run_time_gets_half_an_hour_per_day_and_the_warning_names_it(reset_class_counters):
    hoods = _hood("Hood A", _minutes=0.0), _hood("Hood B", _minutes=2 * HALF_AN_HOUR_PER_DAY)

    cells, [warning] = _export(_workbook(), _project(*hoods))

    assert [_row(cells["Addl vent"], "E N", row) for row in (32, 33)] == [["Hood A", 0.5], ["Hood B", 1.0]]
    assert "The model has no run time for these hoods: Hood A. PHX assumed 0.5 h/day" in warning


def test_hoods_with_the_same_run_time_are_one_unit_if_one_of_them_is_assumed(reset_class_counters):
    [unit] = create_exhaust_units([_hood("A", _minutes=0.0), _hood("B")])

    assert (unit.quantity, unit.hours_per_day, unit.names_with_assumed_run_time) == (2, 0.5, ("A",))


def test_a_device_in_an_attached_zone_is_not_written(reset_class_counters):
    phx_project = _project()
    zone = PhxZone(zone_type=ZoneType.ATTACHED)
    zone.exhaust_ventilator_collection.add_new_ventilator("hood", _hood())
    phx_project.variants[0].building.add_zone(zone)

    assert _export(_workbook(), phx_project) == _export(_workbook(), _project())


def test_a_device_that_two_zones_share_is_one_device(reset_class_counters):
    phx_project = _project(_hood())
    [device] = phx_project.variants[0].building.zones[0].exhaust_ventilator_collection.devices
    phx_project.variants[0].building.add_zone(zone := PhxZone())
    zone.exhaust_ventilator_collection.add_new_ventilator("hood", device)

    assert _export(_workbook(), phx_project)[0]["Addl vent"]["D71"] == 1


@pytest.mark.parametrize(
    "attributes, reason",
    [({"easyPh": True}, "enter the kitchen hoods on worksheet 'easyPH'"), ({}, "to PHPP 10 only")],
    ids=["easyPH", "PHPP 9"],
)
def test_easyph_and_phpp_9_get_no_exhaust_units(reset_class_counters, monkeypatch, attributes, reason):
    if not attributes:
        original = PHPPConnection.get_phpp_version

        def version_9(self, *args, **kwargs):
            version = original(self, *args, **kwargs)
            monkeypatch.setattr("PHX.PHPP.phpp_localization.get_phpp_shape", lambda *_: shape)
            version.number_major = "9"
            return version

        shape = PHPPConnection(XLConnection(xl_framework=_workbook())).shape
        monkeypatch.setattr(PHPPConnection, "get_phpp_version", version_9)

    cells, [warning] = _export(_workbook(), _project(_hood()), **attributes)

    assert cells == _export(_workbook(), _project(), **attributes)[0]
    assert "heat loss: Hood. " in warning
    assert reason in warning


# -- Distinct devices ----------------------------------------------------------


def test_devices_of_one_type_airflow_and_run_time_are_one_unit(reset_class_counters):
    units = create_exhaust_units(
        [_hood("A"), _hood("B", _quantity=3), _hood("A", _flow=300.0), _dryer("C", _flow=450.0), _hood("A")]
    )

    assert [(unit.display_name, unit.quantity, unit.flow_m3h) for unit in units] == [
        ("A + 1 more", 5, 450.0),
        ("A", 1, 300.0),
        ("C", 1, 450.0),
    ]


def test_a_user_defined_record_has_the_airflow_of_all_of_its_devices(reset_class_counters):
    [unit] = create_exhaust_units([_device(hvac.PhxExhaustVentilatorUserDefined, "Fan", 120.0, _quantity=4)])

    assert (unit.quantity, unit.flow_m3h, unit.params.electric_efficiency) == (4, 30.0, 0.3)


def test_a_device_without_a_name_gets_the_name_of_its_type(reset_class_counters):
    # -- As in a WUFI import. PHPP leaves out a row without a name.
    devices = [hvac.PhxExhaustVentilatorRangeHood(), hvac.PhxExhaustVentilatorDryer(display_name="")]

    assert [unit.display_name for unit in create_exhaust_units(devices)] == ["Kitchen hood", "Dryer"]


def test_a_device_does_not_run_more_than_24_hours_per_day(reset_class_counters):
    [unit] = create_exhaust_units([_hood(_minutes=8784 * 60)])

    assert unit.hours_per_day == 24.0


# -- Capacity ------------------------------------------------------------------


@pytest.mark.parametrize("unit_rows", [10, 12])
@pytest.mark.parametrize(
    "ventilators, ducts, message",
    [
        (9, 2, "10 units, and this project has 9 ventilators that serve a Space and 2 different exhaust devices"),
        (1, 19, "The worksheet has 20 duct rows, and this project has 19 ducts already"),
    ],
)
def test_exhaust_units_that_do_not_fit_are_refused_before_the_first_write(
    reset_class_counters, unit_rows, ventilators, ducts, message
):
    book = _workbook(_unit_rows=unit_rows)

    with pytest.raises(ExhaustUnitCapacityException, match=message):
        _export(book, _project(_hood(), _dryer(), ventilators=ventilators, ducts=ducts))

    assert book.written_state() == {}


def test_too_many_ventilators_are_refused_as_without_exhaust_devices(reset_class_counters):
    with pytest.raises(VentilatorCapacityException, match=r"11 ventilators.* 10 \(1 too many\)"):
        _export(_workbook(), _project(_hood(), ventilators=11))


def test_as_many_units_and_ducts_as_phpp_has_room_for_are_written(reset_class_counters):
    cells, _ = _export(_workbook(), _project(_hood(), _dryer(), ventilators=8, ducts=18))

    assert _row(cells["Addl vent"], "E", 79) == ["Dryer"]
    assert [_row(cells["Addl vent"], "D Q Y Z", row) for row in (112, 113)] == [[1, 1, None, None], [0, None, 1, 1]]


def test_a_device_without_a_room_row_is_named(reset_class_counters):
    _, messages = _export(_workbook(_room_rows=2), _project(_hood(), _dryer()))

    assert any("no Room row left for these exhaust devices" in m and m.endswith("loss: Dryer.\n") for m in messages)
    assert any("for kitchen hoods: Hood (1 x 450.0" in m and "Dryer (" not in m for m in messages)


# -- A second export -----------------------------------------------------------


@pytest.mark.parametrize("devices", [(), (_hood,)], ids=["no device", "one device"])
def test_fewer_devices_with_clear_stale_leave_what_a_first_export_would(reset_class_counters, devices):
    book = _workbook()
    _export(book, _project(_hood(), _dryer(), ducts=4))

    cells, _ = _export(book, _project(*(device() for device in devices)), clear_stale=True)

    expected, _ = _export(_workbook(), _project(*(device() for device in devices)))
    # -- PHX never clears these two columns, because a blank PHPP has them filled in every row
    assert {k: v for k, v in cells["Addl vent"].items() if k not in ("Q32", "R32", "Q33", "R33")} == {
        k: v for k, v in expected["Addl vent"].items() if k not in ("Q32", "R32", "Q33", "R33")
    }
    assert cells["Components"] == expected["Components"]


def test_fewer_devices_without_clear_stale_warn_about_the_rows_left(reset_class_counters):
    book = _workbook()
    _export(book, _project(_hood(), _dryer()))

    _, messages = _export(book, _project())

    stale = [message for message in messages if "leftover entries from a previous export" in message]
    assert [message.split("contains stale ")[1].split(".")[0] for message in stale] == [
        "rows 14, 15",
        "rows 71, 72",
        "rows 113, 114",
        "rows 32, 33",
    ]


def test_the_same_devices_again_give_no_warning_about_old_rows(reset_class_counters):
    book = _workbook()
    first, _ = _export(book, _project(_hood()))

    second, messages = _export(book, _project(_hood()))

    assert second == first
    assert not [message for message in messages if "leftover" in message]


def test_a_device_left_by_an_earlier_export_keeps_its_marks(reset_class_counters):
    # -- Without its marks, PHPP would leave out the heat recovery of the whole building
    book = _workbook()
    _export(book, _project(_hood(), _dryer()))

    cells, _ = _export(book, _project(_hood()))

    assert _row(cells["Addl vent"], "E", 72) == ["Dryer"]
    assert [_row(cells["Addl vent"], "S", row) for row in (113, 114)] == [[1], [1]]


@pytest.mark.parametrize("ducts", [2, 19, 20])
def test_the_last_device_left_by_an_earlier_export_keeps_its_marks(reset_class_counters, ducts):
    book = _workbook()
    _export(book, _project(_hood()))

    cells, _ = _export(book, _project(ducts=ducts))

    assert _row(cells["Addl vent"], "E", 71) == ["Hood"]
    assert [_row(cells["Addl vent"], "R", row) for row in (113, 114)] == [[1], [1]]


def test_a_hood_does_not_get_the_ducts_of_an_earlier_ventilator_with_its_number(reset_class_counters):
    book = _workbook()
    shared = _project(ventilators=3)
    [collection] = shared.variants[0].mech_collections
    for duct in collection.vent_ducting:
        duct.other_vent_unit_ids = [ventilator.id_num for ventilator in collection.ventilation_devices[1:]]
    assert _row(_export(book, shared)[0]["Addl vent"], "Q R S", 95) == [1, 1, 1]

    cells, _ = _export(book, _project(_hood()))

    # -- The third ventilator is still on the worksheet, with its ducts
    assert [_row(cells["Addl vent"], "Q R S", row) for row in (95, 96)] == [[1, None, 1], [1, None, 1]]


def test_a_duct_in_the_row_of_earlier_marks_belongs_to_its_own_ventilator_only(reset_class_counters):
    book = _workbook()
    _export(book, _project(_hood()))

    cells, _ = _export(book, _project(ventilators=3, ducts=20))

    assert [_row(cells["Addl vent"], "Q R S", row) for row in (112, 113, 114)] == [[1, None, None]] * 3


def _two_ducts_for_each_ventilator(_ventilators: int, _ducts_of_first: int = 2) -> project.PhxProject:
    phx_project = _project(ventilators=_ventilators, ducts=_ducts_of_first)
    [collection] = phx_project.variants[0].mech_collections
    for ventilator in collection.ventilation_devices[1:]:
        for i in range(2):
            collection.add_vent_ducting(PhxDuctElement(f"{ventilator.id_num}-{i}", "Duct", ventilator.id_num))
    return phx_project


def test_a_duct_does_not_get_the_mark_of_the_ventilator_that_had_its_row(reset_class_counters):
    book = _workbook()
    _export(book, _two_ducts_for_each_ventilator(3))

    cells, _ = _export(book, _two_ducts_for_each_ventilator(3, _ducts_of_first=3))

    # -- One more duct for the first ventilator moves the ducts of the others down
    marks = [_row(cells["Addl vent"], "Q R S", row) for row in range(95, 102)]
    assert marks == [[1, None, None]] * 3 + [[None, 1, None]] * 2 + [[None, None, 1]] * 2


def test_a_duct_that_moves_down_a_row_keeps_only_its_own_air_direction(reset_class_counters):
    def supply_and_exhaust(_ducts_of_first: int) -> project.PhxProject:
        phx_project = _two_ducts_for_each_ventilator(2, _ducts_of_first)
        [collection] = phx_project.variants[0].mech_collections
        for i, duct in enumerate(collection.vent_ducting, start=_ducts_of_first % 2):
            duct.duct_type = (PhxVentDuctType.SUPPLY, PhxVentDuctType.EXHAUST)[i % 2]
        return phx_project

    book = _workbook()
    _export(book, supply_and_exhaust(2))

    cells, _ = _export(book, supply_and_exhaust(3))

    assert cells == _export(_workbook(), supply_and_exhaust(3))[0]


def test_ducts_written_through_a_connection_of_their_own_belong_to_their_ventilator_only(reset_class_counters):
    book = _workbook()
    _export(book, _two_ducts_for_each_ventilator(2))

    phpp = PHPPConnection(XLConnection(xl_framework=book))
    phpp.write_project_vent_ducting(_two_ducts_for_each_ventilator(2, _ducts_of_first=4))

    assert [_row(_cells(book)["Addl vent"], "Q R", row) for row in (97, 98)] == [[1, None]] * 2


def test_marks_of_an_earlier_device_do_not_count_for_a_later_ventilator(reset_class_counters):
    book = _workbook()
    _export(book, _project(_hood()))
    _export(book, _project(ducts=20))  # -- the rows of the marks have ducts now

    cells, _ = _export(book, _project(ventilators=3, ducts=20))

    assert [_row(cells["Addl vent"], "Q R S", row) for row in (113, 114)] == [[1, None, None]] * 2


def test_marks_above_rows_that_the_user_added_do_not_count_for_a_ventilator(reset_class_counters):
    book = _workbook()
    _export(book, _project(_hood()))
    sheet = book.books.active.sheets["Addl vent"]
    sheet.range("D115").value, sheet.range("D125").value = None, "Additional rows"

    cells, _ = _export(book, _project(_hood(), ventilators=3, ducts=22))

    assert [_row(cells["Addl vent"], "Q R S T", row) for row in (113, 114)] == [[1, None, None, None]] * 2
    assert [_row(cells["Addl vent"], "D Q T", row) for row in (123, 124)] == [[0, None, 1]] * 2


_CASES = list(itertools.product((1, 3), ((), (_hood,), (_hood, _dryer)), (2, 20)))


@pytest.mark.parametrize("earlier", _CASES)
@pytest.mark.parametrize("ventilators, devices, ducts", _CASES)
def test_a_second_export_keeps_two_marks_for_each_device_and_shares_no_duct(
    reset_class_counters, earlier, ventilators, devices, ducts
):
    def project_of(_ventilators, _devices, _ducts):
        # -- With devices, the last two rows are for their marks
        return _project(*(d() for d in _devices), ventilators=_ventilators, ducts=min(_ducts, 18 if _devices else 20))

    book = _workbook()
    _export(book, project_of(*earlier))
    cells = _export(book, project_of(ventilators, devices, ducts))[0]["Addl vent"]

    marks = {
        number: [r for r in range(95, 115) if cells.get(f"{'QRSTUVWXYZ'[number - 1]}{r}")] for number in range(1, 11)
    }
    rooms_of_devices = [r for r in range(31, 61) if cells.get(f"E{r}") in ("Hood", "Dryer")]
    assert all(len(marks[int(cells[f"F{r}"])]) >= 2 for r in rooms_of_devices)
    # -- Every duct belongs to the first ventilator
    written_ducts = set(range(95, 95 + min(ducts, 18 if devices else 20)))
    assert written_ducts <= set(marks[1])
    for number in range(2, ventilators + len(devices) + 1):
        assert not written_ducts & set(marks[number])


def test_ducts_that_the_marks_replace_are_named(reset_class_counters):
    book = _workbook()
    _export(book, _project(ducts=20))
    sheet = book.books.active.sheets["Addl vent"]
    sheet.range("L113").value = None  # -- Only partly filled in
    sheet.range("D114").value = 0

    _, messages = _export(book, _project(_hood()))

    assert any("PHX replaced the ducts in rows 113, 114 of worksheet 'Addl vent'" in message for message in messages)


# -- Variants ------------------------------------------------------------------


def test_the_only_ventilator_is_linked_to_variants_also_with_exhaust_units(reset_class_counters):
    book, phx_project, messages = _workbook(), _project(_hood()), []
    phpp = PHPPConnection(XLConnection(xl_framework=book, warn=messages.append))
    phpp.write_project_ventilation_components(phx_project)
    phpp.write_project_ventilators(phx_project)

    phpp.addnl_vent.activate_variants("Variants", "E842")

    assert _row(_cells(book)["Addl vent"], "F", 70) + _row(_cells(book)["Addl vent"], "F", 71) == [
        "=Variants!E842",
        "02ud-Hood",
    ]
    assert messages == []


def test_a_unit_left_by_an_earlier_export_is_not_linked_to_variants(reset_class_counters):
    book = _workbook()
    _export(book, _project(_hood(), _dryer(), ventilators=0, ducts=0))
    phx_project = _project(_hood(), ventilators=0, ducts=0)
    phpp = PHPPConnection(XLConnection(xl_framework=book))
    phpp.write_project_ventilation_components(phx_project)
    phpp.write_project_ventilators(phx_project)

    phpp.addnl_vent.activate_variants("Variants", "E842")

    assert _row(_cells(book)["Addl vent"], "F", 71) == ["02ud-Dryer"]
