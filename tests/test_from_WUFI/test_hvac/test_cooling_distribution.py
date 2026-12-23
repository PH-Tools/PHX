# -*- Python Version: 3.10 -*-

"""Tests that each cooling mode's values survive WUFI XML, which gives two COPs one tag (#301, #311)."""

import itertools
import re
from pathlib import Path

import pytest
from honeybee.model import Model
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_phhvac.heat_pumps import PhHeatPumpAnnual

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_WUFI_XML.read_WUFI_XML_file import string_to_xml_dict
from PHX.model.hvac.cooling_params import PhxCoolingParams
from PHX.model.project import PhxProject
from tests.test_from_HBJSON.test_shared_segment_exposure import _box_room, _wall_construction
from tests.test_from_WUFI._round_trip import read_wufi_xml, round_trip

COPS = {"ventilation": 2.1, "recirculation": 3.2, "dehumidification": 1.7, "panel": 4.9}
WUFI_XML = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml")


def _project(_modes: tuple[str, ...]) -> PhxProject:
    heat_pump = PhHeatPumpAnnual()
    for mode in _modes:
        params = getattr(heat_pump.cooling_params, mode)
        params.used = True
        params.annual_COP = COPS[mode]
    room = _box_room("House", 0, 4, 0, 4, 0, 3, BldgSegment(), _wall_construction())
    room.properties.ph_hvac.add_heat_pump_system(heat_pump)
    return convert_hb_model_to_PhxProject(Model("house", rooms=[room]))


def _cooling(_project: PhxProject) -> PhxCoolingParams:
    return _project.variants[0].default_mech_collection.combined_cooling_params


@pytest.mark.parametrize("modes", [m for n in range(1, 5) for m in itertools.combinations(COPS, n)], ids="+".join)
def test_each_cooling_mode_keeps_its_own_cop(modes):
    cooling = _cooling(round_trip(_project(modes)))
    assert {mode: getattr(cooling, mode).annual_COP for mode in COPS if getattr(cooling, mode).used} == pytest.approx(
        {mode: COPS[mode] for mode in modes}
    )


@pytest.mark.parametrize(
    "panel_cop, expected", [("", 0.0), ("4.9", 4.9)], ids=["blank, as WUFI writes an unused mode", "in use"]
)
def test_wufi_file_with_two_cops_reads_them_in_order(panel_cop, expected):
    """WUFI-Passive always writes both. The second one, blank, used to replace the dehumidification COP."""
    xml_text = (WUFI_XML / "School.xml").read_text(encoding="utf-8")
    xml_text, count = re.subn(
        r'(<DehumdificationCOP unit="-">2</DehumdificationCOP>\s*)<DehumdificationCOP unit="-" />',
        rf'\1<DehumdificationCOP unit="-">{panel_cop}</DehumdificationCOP>',
        xml_text,
    )
    assert count == 1
    if panel_cop:
        xml_text = xml_text.replace("<PanelCooling>false</PanelCooling>", "<PanelCooling>true</PanelCooling>")
    (device,) = read_wufi_xml(xml_text).variants[0].default_mech_collection.cooling_devices
    assert device.params_cooling.dehumidification.annual_COP == 2.0
    assert device.params_cooling.panel.annual_COP == expected
    assert device.params_cooling.panel.used == bool(panel_cop)


def test_xml_text_with_two_cops_keeps_both():
    xml_text = "<A><DehumdificationCOP>2</DehumdificationCOP><DehumdificationCOP>4.9</DehumdificationCOP></A>"
    assert string_to_xml_dict(xml_text) == {"DehumdificationCOP": "2", "PanelCoolingCOP": "4.9"}


def test_wufi_system_without_cooling_keeps_everything_else():
    """WUFI-Passive always writes <DistributionCooling>. With nothing to cool, the whole system used to be dropped (#340)."""
    xml_text = (WUFI_XML / "School.xml").read_text(encoding="utf-8")
    (original,) = read_wufi_xml(xml_text).variants[0].mech_collections

    xml_text, count = re.subn(
        r'(<Cooling_Parameters>\s*<CoverageWithinSystem unit="-">)1<',
        r"\g<1>0<",
        xml_text.replace("<UsedFor_Cooling>true<", "<UsedFor_Cooling>false<"),
    )
    assert count == 1
    (system,) = read_wufi_xml(xml_text).variants[0].mech_collections

    assert system.cooling_devices == []
    assert not any(getattr(d.params_cooling, mode).used for d in system.heat_pump_devices for mode in COPS)
    assert [d.display_name for d in system.heat_pump_devices if d.usage_profile.space_heating]
    assert system.ventilation_devices
    assert [d.display_name for d in system.devices] == [d.display_name for d in original.devices]
    assert len(system.vent_ducting) == len(original.vent_ducting) == 2
    assert len(system.dhw_recirc_piping) == len(original.dhw_recirc_piping) == 1
