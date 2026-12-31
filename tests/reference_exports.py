# -*- Python Version: 3.10 -*-

"""The whole-document WUFI XML and METr JSON reference exports, and the command that rewrites them.

`test_xml_output.py` and `test_metr_json_output.py` compare a fresh export of each case with its stored
file. When an export changes on purpose, rewrite the files and review their diff with the change:

    python -m tests.reference_exports
"""

from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.model.project import PhxProject, PhxProjectDate
from PHX.to_METr_JSON import metr_builder, metr_schemas
from PHX.to_WUFI_XML import xml_builder

REFERENCE_FILES = Path(__file__).parent / "reference_files"
HBJSON = REFERENCE_FILES / "from_grasshopper_tests" / "hbjson"
WUFI_XML = REFERENCE_FILES / "from_grasshopper_tests" / "wufi_xml"

WUFI_XML_CASES = [
    (HBJSON / f"{name}.hbjson", WUFI_XML / f"{name}.xml")
    for name in ("Default_Model_Single_Zone", "Multi_Room_Complete", "Non_Residential_Office")
]
METR_JSON_CASES = [
    (
        HBJSON / "Default_Model_Single_Zone.hbjson",
        REFERENCE_FILES / "from_hb_json_tests" / "metr_json" / "Default_Model_Single_Zone.json",
    ),
    (
        HBJSON / "Multi_Room_Complete.hbjson",
        REFERENCE_FILES / "from_hb_json_tests" / "metr_json" / "Multi_Room_Complete.json",
    ),
    (
        HBJSON / "Non_Residential_Office.hbjson",
        REFERENCE_FILES / "from_grasshopper_tests" / "metr_json" / "Non_Residential_Office.json",
    ),
    # -- Three walls on one plane, with one construction and a different opaque shading factor each (unset, 0.0, 0.4).
    (
        HBJSON / "Opaque_Shading.hbjson",
        REFERENCE_FILES / "from_hb_json_tests" / "metr_json" / "Opaque_Shading.json",
    ),
]

# -- A decimal number as the WUFI XML holds it. Whole numbers, ids and counts compare exactly.
DECIMAL = re.compile(r"-?\d+\.\d+(e[+-]?\d+)?")

# -- Every export is dated, so the reference files hold this date instead of the day they were written.
FIXED_DATE = datetime(2026, 1, 1)


class _FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_DATE


def _project(_hbjson_file: Path) -> PhxProject:
    hb_dict = read_HBJSON_file.read_hb_json_from_file(_hbjson_file)
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_dict)
    phx_project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True, _merge_faces=True)
    phx_project.project_data.project_date = PhxProjectDate(FIXED_DATE.year, FIXED_DATE.month, FIXED_DATE.day, 0, 0)
    return phx_project


def wufi_xml_text(_hbjson_file: Path) -> str:
    """Return the dated-to-`FIXED_DATE` WUFI XML export of an HBJSON file."""
    return xml_builder.generate_WUFI_XML_from_object(_project(_hbjson_file))


def metr_json_text(_hbjson_file: Path) -> str:
    """Return the dated-to-`FIXED_DATE` METr JSON export of an HBJSON file."""
    with mock.patch.object(metr_schemas, "datetime", _FixedDatetime):
        return metr_builder.generate_metr_json_text(_project(_hbjson_file))


def flatten_xml(_text: str) -> dict[str, str]:
    """Return {path: value} for every element's text and attributes, in document order."""
    values: dict[str, str] = {}

    def _walk(_element: ET.Element, _path: str) -> None:
        text = _element.text or ""
        values[_path] = text.strip() if len(_element) else text  # -- Drop only the indentation
        for name, value in _element.attrib.items():
            values[f"{_path}@{name}"] = value
        for i, child in enumerate(_element):
            _walk(child, f"{_path}/{i}:{child.tag}")
            if child.tail and child.tail.strip():
                values[f"{_path}/{i}:{child.tag}+tail"] = child.tail.strip()

    root = ET.fromstring(_text)
    _walk(root, root.tag)
    return values


def flatten_json(_text: str) -> dict[str, Any]:
    """Return {path: value} for every leaf, with the length of every list and dict."""
    values: dict[str, Any] = {}

    def _walk(_node: Any, _path: str) -> None:
        if isinstance(_node, dict):
            values[_path] = (dict, len(_node))
            for key, value in _node.items():
                _walk(value, f"{_path}.{key}")
        elif isinstance(_node, list):
            values[_path] = (list, len(_node))
            for i, value in enumerate(_node):
                _walk(value, f"{_path}[{i}]")
        else:
            values[_path] = _node

    _walk(json.loads(_text), "$")
    return values


def _same(_a: Any, _b: Any) -> bool:
    """Compare two values: exactly, or decimals within rounding (the last digits differ by platform)."""
    if type(_a) is not type(_b):
        return False
    if _a == _b:
        return True
    if isinstance(_a, str) and DECIMAL.fullmatch(_a) and DECIMAL.fullmatch(_b):
        _a, _b = float(_a), float(_b)
    if not isinstance(_a, float):
        return False
    if math.isnan(_a) or math.isnan(_b):
        return math.isnan(_a) and math.isnan(_b)
    return math.isclose(_a, _b, rel_tol=1e-9, abs_tol=1e-9)


def assert_same_document(_actual: dict[str, Any], _expected: dict[str, Any], _reference_file: Path) -> None:
    """Fail with the first differences between two flattened documents."""
    missing = object()
    differences = []
    for path in list(_expected) + [p for p in _actual if p not in _expected]:
        expected, actual = _expected.get(path, missing), _actual.get(path, missing)
        if expected is missing:
            differences.append(f"{path}: added {actual!r}")
        elif actual is missing:
            differences.append(f"{path}: removed (was {expected!r})")
        elif not _same(expected, actual):
            differences.append(f"{path}: {expected!r} -> {actual!r}")
    assert not differences, (
        f"The export differs from {_reference_file.name} in {len(differences)} places:\n  "
        + "\n  ".join(differences[:20])
        + "\nIf the change is intended, run 'python -m tests.reference_exports' and review the diff."
    )


def main() -> None:
    """Rewrite every reference file from the current exporters."""
    for hbjson_file, xml_file in WUFI_XML_CASES:
        xml_file.write_text(wufi_xml_text(hbjson_file), encoding="utf-8")
    for hbjson_file, json_file in METR_JSON_CASES:
        json_file.write_text(metr_json_text(hbjson_file), encoding="utf-8")


if __name__ == "__main__":
    main()
