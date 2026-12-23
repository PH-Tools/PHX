# -*- Python Version: 3.10 -*-

"""Tests for PHPP 'Electricity' device writes.

A category the model authors replaces PHPP's template rows for that category;
a category it does not author keeps the template.
"""

import pytest

from PHX.model import elec_equip
from PHX.PHPP.phpp_model.electricity_item import ElectricityItemXLWriter
from PHX.PHPP.sheet_io.io_electricity import Electricity
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

STANDARD_DEVICE_QUANTITY_CELLS = {f"E{row}": 0 for row in range(45, 53)}


def _write(_shape_filename: str, *_devices: elec_equip.PhxElectricalDevice) -> tuple[dict, list[str]]:
    shape = load_shape(_shape_filename).ELECTRICITY
    fake_xl = FakeXLFramework(sheet_names=[shape.name])
    outputs: list[str] = []
    connection = XLConnection(xl_framework=fake_xl, output=outputs.append)
    Electricity(connection, shape).write_equipment([ElectricityItemXLWriter(device) for device in _devices])
    return fake_xl.written_state().get(shape.name, {}), outputs


def _annual_device(_cls: type, _name: str, _kwh: float) -> elec_equip.PhxElectricalDevice:
    device = _cls()
    device.display_name = _name
    device.energy_demand = _kwh
    device.quantity = 1
    return device


def test_unauthored_categories_keep_the_template():
    dishwasher = elec_equip.PhxDeviceDishwasher()

    written, _ = _write("EN_10_6.json", dishwasher)

    assert set(written) == {"E24", "E25", "F25", "N25"}


def test_authored_refrigeration_replaces_all_three_template_rows():
    written, _ = _write("EN_10_6.json", elec_equip.PhxDeviceRefrigerator())

    assert (written["E16"], written["E17"], written["E18"]) == (1, 0, 0)


def test_cooktop_and_dryer_write_their_quantity():
    written, _ = _write("EN_10_6.json", elec_equip.PhxDeviceCooktop(), elec_equip.PhxDeviceClothesDryer())

    assert (written["E21"], written["E33"]) == (1, 1)


@pytest.mark.parametrize(
    "dryer_type, selection", [(5, "5-Electric exhaust air dryer"), (7, "4-Condensation dryer")]
)  # -- 7 (METr heat pump) falls back to 4
def test_dryer_type_selection(dryer_type, selection):
    dryer = elec_equip.PhxDeviceClothesDryer()
    dryer.dryer_type = dryer_type

    written, _ = _write("EN_10_6.json", dryer)

    assert selection in written.values()


def test_annual_devices_fill_one_row_per_category_and_replace_their_template_rows():
    lighting = _annual_device(elec_equip.PhxDeviceCustomLighting, "REF-LIGHTING", 400.0)
    mel = _annual_device(elec_equip.PhxDeviceCustomMEL, "REF-MEL", 1200.0)

    written, _ = _write("EN_10_6.json", lighting, mel)

    assert written == {
        "E38": 0,
        **STANDARD_DEVICE_QUANTITY_CELLS,
        "D64": "Lighting: REF-LIGHTING",
        "E64": 1,
        "F64": 1.0,
        "N64": 400.0,
        "D65": "Misc. electric loads: REF-MEL",
        "E65": 1,
        "F65": 1.0,
        "N65": 1200.0,
    }


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_every_version_writes_annual_devices_and_turns_off_their_template_rows(shape_filename):
    lighting = _annual_device(elec_equip.PhxDeviceCustomLighting, "REF-LIGHTING", 400.0)
    mel = _annual_device(elec_equip.PhxDeviceCustomMEL, "REF-MEL", 1200.0)

    written, _ = _write(shape_filename, lighting, mel)

    if shape_filename.startswith("EN_9"):
        assert {cell: value for cell, value in written.items() if value == 0} == {"F26": 0, "F27": 0, "F28": 0}
        assert (written["D31"], written["F31"], written["H31"], written["J31"]) == ("Lighting: REF-LIGHTING", 1, 1, 400)
        assert (written["D32"], written["F32"], written["H32"], written["J32"]) == (
            "Misc. electric loads: REF-MEL",
            1,
            1,
            1200,
        )
    else:
        assert {cell: value for cell, value in written.items() if value == 0} == {
            "E38": 0,
            **STANDARD_DEVICE_QUANTITY_CELLS,
        }
        assert (written["E64"], written["N64"], written["E65"], written["N65"]) == (1, 400, 1, 1200)


@pytest.mark.parametrize("shape_filename, column", [("EN_10_6.json", "F"), ("EN_9_6A.json", "H")])
@pytest.mark.parametrize("in_conditioned_space, flag", [(True, 1), (None, 1), (False, 0)])
@pytest.mark.parametrize(
    "device_class, row_name",
    [
        (elec_equip.PhxDeviceDishwasher, "dishwasher"),
        (elec_equip.PhxDeviceClothesWasher, "clothes_washing"),
        (elec_equip.PhxDeviceClothesDryer, "clothes_drying"),
        (elec_equip.PhxDeviceRefrigerator, "refrigerator"),
        (elec_equip.PhxDeviceFreezer, "freezer"),
        (elec_equip.PhxDeviceFridgeFreezer, "fridge_freezer"),
        (elec_equip.PhxDeviceCooktop, "cooking"),
    ],
)
def test_inside_envelope_flag_is_a_number(shape_filename, column, in_conditioned_space, flag, device_class, row_name):
    device = device_class()
    device.in_conditioned_space = in_conditioned_space

    written, _ = _write(shape_filename, device)

    row = getattr(load_shape(shape_filename).ELECTRICITY.input_rows, row_name).data
    assert written[f"{column}{row}"] == flag
    assert not isinstance(written[f"{column}{row}"], str)


@pytest.mark.parametrize("shape_filename", SHAPE_FILENAMES)
def test_gas_dryer_writes_auxiliary_electricity_and_gas_to_their_own_rows(shape_filename):
    dryer = elec_equip.PhxDeviceClothesDryer()
    dryer.dryer_type = 6
    dryer.energy_demand_per_use = 0.3
    dryer.gas_consumption = 2.5

    written, _ = _write(shape_filename, dryer)

    if shape_filename.startswith("EN_9"):
        assert written == {"D19": "6-Gas exhaust air dryer", "F18": 1, "H18": 1, "J18": 0.3, "J19": 2.5}
    else:
        assert written == {"E32": "6-Gas exhaust air dryer", "E33": 1, "F33": 1, "N33": 0.3, "N34": 2.5}
