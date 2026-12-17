# -*- Python Version: 3.10 -*-

"""Tests that a photovoltaic array's location and utilization choices reach METr and WUFI (ph-composer-skp#776)."""

import pathlib
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object

HBPH_KEYS = ("location_type", "onsite_utilization_type", "offsite_utilization_type")


def _metr_choices(_project: PhxProject) -> list[int]:
    """Return the one PV device's METr [location, on-site method, off-site kind]."""
    systems = generate_metr_json_dict(_project)["lVariant"][0]["HVAC"]["lSystem"]
    (device,) = [d for s in systems for d in s["lDevice"] if d["typeDev"] == 10]
    return [device[k] for k in ("sitePV", "suPV", "ouPV")]


def _wufi_choices(_project: PhxProject) -> list[str | None]:
    """Return the one PV device's WUFI [location, on-site method, off-site kind]."""
    root = ET.fromstring(generate_WUFI_XML_from_object(_project))
    (device,) = [d for d in root.iter("Device") if d.findtext("TypeDevice") == "10"]
    tags = ("SelectionLocation", "SelectionOnSiteUtilization", "SelectionUtilization")
    return [device.findtext(f"PH_Parameters/{tag}") for tag in tags]


def _pv_dicts(_node) -> list[dict]:
    """Return every photovoltaic device dict in an HBJSON dict."""
    if isinstance(_node, list):
        return [d for item in _node for d in _pv_dicts(item)]
    if not isinstance(_node, dict):
        return []
    found = [_node] if _node.get("device_typename") == "PhPhotovoltaicDevice" else []
    return found + [d for item in _node.values() for d in _pv_dicts(item)]


@pytest.mark.parametrize(
    "hbjson_values, metr, wufi",
    [
        ((2, 2, 3), [2, 2, 3], ["2", "2", "3"]),
        ((1, 1, None), [1, 1, 2], ["1", "1", "1"]),
        ((1, 2, 4), [1, 2, 4], ["1", "2", "4"]),
        ((None, None, None), [1, 1, 2], ["1", "2", "1"]),
        ("missing", [1, 1, 2], ["1", "2", "1"]),
    ],
    ids=["all set", "on-site only", "each value distinct", "unset", "file without the keys"],
)
def test_photovoltaic_choices_reach_metr_and_wufi_from_hbjson(hbjson_values, metr, wufi):
    device = PhPhotovoltaicDevice()
    device.photovoltaic_renewable_energy = 1_000.0
    room = Room.from_box("Room", 4, 4, 3)
    room.properties.ph_hvac.add_renewable_device(device)
    hb_dict = Model("house", rooms=[room]).to_dict()
    pv_dicts = _pv_dicts(hb_dict)
    assert pv_dicts
    for pv_dict in pv_dicts:
        for i, key in enumerate(HBPH_KEYS):
            if hbjson_values == "missing":
                del pv_dict[key]
            else:
                pv_dict[key] = hbjson_values[i]

    phx_project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hb_dict))

    assert _metr_choices(phx_project) == metr
    assert _wufi_choices(phx_project) == wufi


def test_photovoltaic_choices_from_wufi_xml_match_wufis_own_metr_export():
    """The XML states 1, 2 and 1, and WUFI-Passive's own METr file for it holds the same (from_WUFI/metr_json)."""
    reference_files = pathlib.Path(__file__).resolve().parents[2] / "reference_files"
    wufi_xml = reference_files / "from_grasshopper_tests" / "wufi_xml" / "Multi_Room_Complete.xml"

    phx_project = convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(wufi_xml)))

    assert _metr_choices(phx_project) == [1, 2, 1]
    assert _wufi_choices(phx_project) == ["1", "2", "1"]
