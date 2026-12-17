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


def test_metr_json_output_single_zone(to_metr_json_reference_cases) -> None:
    """Test that HBJSON → PHX → METr JSON produces valid, parseable JSON."""
    hbjson_file, metr_json_file = to_metr_json_reference_cases

    # -- Build the PHX Model from HBJSON
    hb_json_dict = read_HBJSON_file.read_hb_json_from_file(hbjson_file)
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)
    phx_project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True, _merge_faces=True)

    # -- Generate METr JSON
    result_dict = metr_builder.generate_metr_json_dict(phx_project)

    # -- Verify it's a valid dict and can round-trip through JSON
    json_text = json.dumps(result_dict, indent=2)
    parsed = json.loads(json_text)

    # -- Basic structural checks
    assert isinstance(parsed, dict)
    assert "progVers" in parsed
    assert "lMaterial" in parsed
    assert "lAssembly" in parsed
    assert "lVariant" in parsed
    assert "lUtilVentPH" in parsed
    assert "lUtilNResPH" in parsed
    assert "timeProf" in parsed
    assert "projD" in parsed

    # -- Check materials were extracted
    assert len(parsed["lMaterial"]) > 0

    # -- Check assemblies reference valid material IDs
    material_ids = {m["id"] for m in parsed["lMaterial"]}
    for assembly in parsed["lAssembly"]:
        for layer in assembly["lLayer"]:
            assert layer["idMat"] in material_ids, (
                f"Assembly '{assembly['n']}' layer references material ID {layer['idMat']} "
                f"which is not in lMaterial (valid IDs: {material_ids})"
            )

    # -- Check at least one variant with geometry
    assert len(parsed["lVariant"]) > 0
    variant = parsed["lVariant"][0]
    assert "geom" in variant
    assert len(variant["geom"]["lIDXYZ"]) > 0
    assert len(variant["geom"]["lPoly"]) > 0

    # -- Load and compare with reference (structural comparison)
    with open(metr_json_file, encoding="utf-8") as f:
        ref = json.load(f)

    # -- Compare top-level keys (our output should have all keys the reference has,
    # -- though we may be missing some that are in later phases)
    ref_top_keys = set(ref.keys())
    our_top_keys = set(parsed.keys())
    assert our_top_keys == ref_top_keys, (
        f"Top-level key mismatch.\n"
        f"  Missing from output: {ref_top_keys - our_top_keys}\n"
        f"  Extra in output: {our_top_keys - ref_top_keys}"
    )

    # -- Each assembly's METr Assignment (`tAss`) matches the reference
    assert {a["id"]: a["tAss"] for a in parsed["lAssembly"]} == {a["id"]: a["tAss"] for a in ref["lAssembly"]}

    # -- Each variant's climate name (`n`, `nCli`) matches the reference
    def _climate_names(_d: dict) -> list:
        return [(v["cliLoc"]["n"], v["cliLoc"]["nCli"]) for v in _d["lVariant"]]

    assert _climate_names(parsed) == _climate_names(ref)

    # -- Each system's DHW piping method (`cmpW`) and pipe diameter (`pdW`) match the reference
    # -- and its fixture effectiveness selection (`sfeW`) and number (`hwfeW`), and its demand
    # -- recirculation (`drecW`)
    def _piping(_d: dict) -> list:
        return [
            tuple(s["distrib"][k] for k in ("cmpW", "pdW", "sfeW", "hwfeW", "drecW"))
            for v in _d["lVariant"]
            for s in v["HVAC"]["lSystem"]
        ]

    assert _piping(parsed) == _piping(ref)

    # -- Each system's zone coverage (`lZoneCover`) and its ventilators' coverage (`cHWCVHD`)
    # -- match the reference.
    def _coverage(_d: dict) -> list:
        return [
            (
                s["lZoneCover"],
                [dev["cHWCVHD"] for dev in s["lDevice"] if dev["typeDev"] == 1],
            )
            for v in _d["lVariant"]
            for s in v["HVAC"]["lSystem"]
        ]

    assert _coverage(parsed) == _coverage(ref)

    # -- Devices, supportive devices and exhaust ventilators come out in the reference's order
    assert _device_order(parsed) == _device_order(ref)

    # -- Each zone's foundation selector (`typFoundSel`) and foundations (`lFoundPH`) match the reference
    def _foundations(_d: dict) -> list:
        return [(z.get("typFoundSel"), z.get("lFoundPH")) for v in _d["lVariant"] for z in v["building"]["lZone"]]

    assert _foundations(parsed) == _foundations(ref)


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
