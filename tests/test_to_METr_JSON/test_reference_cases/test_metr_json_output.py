# -*- Python Version: 3.10 -*-

"""End-to-end test: HBJSON → PHX → METr JSON, comparing against reference files."""

import json
import os
import pathlib
import subprocess
import sys
import textwrap

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.to_METr_JSON import metr_builder
from PHX.to_WUFI_XML import xml_builder
from tests.reference_exports import METR_JSON_CASES, assert_same_document, flatten_json, metr_json_text


@pytest.mark.parametrize("hbjson_file, metr_json_file", METR_JSON_CASES, ids=lambda _path: _path.stem)
def test_metr_json_output(hbjson_file, metr_json_file) -> None:
    """The whole METr JSON export matches the reference file."""
    expected = flatten_json(metr_json_file.read_text(encoding="utf-8"))
    assert_same_document(flatten_json(metr_json_text(hbjson_file)), expected, metr_json_file)


@pytest.mark.parametrize("hbjson_file, metr_json_file", METR_JSON_CASES, ids=lambda _path: _path.stem)
def test_metr_json_holds_geometry_and_the_materials_its_assemblies_use(hbjson_file, metr_json_file) -> None:
    """Checked apart from the reference file, which is rewritten from the same export."""
    metr = json.loads(metr_json_text(hbjson_file))
    assert metr["lVariant"]
    for variant in metr["lVariant"]:
        assert variant["geom"]["lIDXYZ"] and variant["geom"]["lPoly"]
    material_ids = {m["id"] for m in metr["lMaterial"]}
    assert material_ids
    assert {layer["idMat"] for a in metr["lAssembly"] for layer in a["lLayer"]} <= material_ids


def _device_order(_d: dict) -> list:
    """Return each variant's device (id, name) pairs, supportive devices and exhaust ventilators, in order."""
    return [
        (
            [(dev["id"], dev["n"]) for s in v["HVAC"]["lSystem"] for dev in s["lDevice"]],
            [dev["n"] for s in v["HVAC"]["lSystem"] for dev in s.get("suppDev", {}).get("lSuppDev", [])],
            [vent["n"] for z in v["building"]["lZone"] for vent in z.get("lExhVent", [])],
        )
        for v in _d["lVariant"]
    ]


def _phius_certification_dicts(_node) -> list[dict]:
    """Return every Building Segment's Phius certification dict in an HBJSON dict."""
    if isinstance(_node, list):
        return [d for item in _node for d in _phius_certification_dicts(item)]
    if not isinstance(_node, dict):
        return []
    found = [_node] if "localization_selection_type" in _node else []
    return found + [d for item in _node.values() for d in _phius_certification_dicts(item)]


@pytest.mark.parametrize("hbjson_value, metr_value", [(1, 1), (2, 2), ("missing", 2)])
def test_target_data_selection_is_carried_from_hbjson(hbjson_value, metr_value) -> None:
    repo_root = pathlib.Path(__file__).resolve().parents[3]
    hbjson = (
        repo_root / "tests" / "reference_files" / "from_grasshopper_tests" / "hbjson" / "Multi_Room_Complete.hbjson"
    )
    hb_json_dict = read_HBJSON_file.read_hb_json_from_file(hbjson)
    certifications = _phius_certification_dicts(hb_json_dict)
    assert certifications
    for cert in certifications:
        if hbjson_value == "missing":
            del cert["localization_selection_type"]
        else:
            cert["localization_selection_type"] = hbjson_value

    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)
    phx_project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)
    metr = metr_builder.generate_metr_json_dict(phx_project)

    assert [v["cliLoc"]["selSpCtD"] for v in metr["lVariant"]] == [metr_value] * len(phx_project.variants)
    if hbjson_value != "missing":
        wufi_xml = xml_builder.generate_WUFI_XML_from_object(phx_project)
        assert f"<PH_SelectionTargetData>{hbjson_value}</PH_SelectionTargetData>" in wufi_xml


def test_metr_json_device_order_does_not_depend_on_the_hash_seed() -> None:
    """Two interpreters with different hash seeds write the same device order (#221).

    Honeybee-PH keeps a Room's HVAC systems and devices in sets, so their order follows
    PYTHONHASHSEED. Each export runs in a child interpreter with a fixed seed.
    """
    repo_root = pathlib.Path(__file__).resolve().parents[3]
    hbjson = (
        repo_root / "tests" / "reference_files" / "from_grasshopper_tests" / "hbjson" / "Multi_Room_Complete.hbjson"
    )
    code = f"""
        import json
        from PHX.from_HBJSON import create_project, read_HBJSON_file
        from PHX.to_METr_JSON import metr_builder
        hb_json_dict = read_HBJSON_file.read_hb_json_from_file({str(hbjson)!r})
        hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)
        project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True, _merge_faces=True)
        print(json.dumps(metr_builder.generate_metr_json_dict(project)))
        """

    def _export(_seed: str) -> dict:
        result = subprocess.run(
            [sys.executable, "-c", textwrap.dedent(code)],
            cwd=repo_root,
            env={**os.environ, "PYTHONHASHSEED": _seed},
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout.strip().splitlines()[-1])

    assert _device_order(_export("0")) == _device_order(_export("1"))
