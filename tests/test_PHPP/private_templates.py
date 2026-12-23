# -*- Python Version: 3.10 -*-

"""Load a blank PHPP workbook into the in-memory fake, so an export can run against it without Excel.

The workbooks are licensed PHI products. They stay in the gitignored
'_private/phpp-templates/' folder, one per shape file, named '<shape>__<kind>.xlsx'.
Nothing read from them may be written to a tracked file.

The fake does not recalculate: reads return the values Excel last saved. That is enough
to check WHERE the export writes, not what PHPP calculates from it.
"""

import pathlib
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from typing import Any

from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

TEMPLATE_DIR = pathlib.Path("_private", "phpp-templates")

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_SINGLE_CELL_NAME = re.compile(r"^'?([^'!]+)'?!(\$?[A-Z]{1,3}\$?\d+)$")


def template_path(_shape_filename: str, _kind: str = "empty") -> pathlib.Path:
    """Return the path a template would have, whether or not it is present."""
    return TEMPLATE_DIR / f"{pathlib.Path(_shape_filename).stem}__{_kind}.xlsx"


def _shared_strings(_zip: zipfile.ZipFile) -> list[str]:
    strings = []
    for _, element in ET.iterparse(_zip.open("xl/sharedStrings.xml")):
        if element.tag == f"{_MAIN}si":
            strings.append("".join(text.text or "" for text in element.iter(f"{_MAIN}t")))
            element.clear()
    return strings


def _cell_value(_cell: ET.Element, _strings: list[str]) -> Any:
    value = _cell.find(f"{_MAIN}v")
    if value is None or value.text is None:
        return None
    cell_type = _cell.get("t")
    if cell_type == "s":
        return _strings[int(value.text)]
    if cell_type == "b":
        return value.text == "1"
    if cell_type in ("str", "e"):
        return value.text
    return float(value.text)


def load_fake_workbook(_path: pathlib.Path, _sheet_names: set[str]) -> FakeXLFramework:
    """Return a FakeXLFramework seeded with the saved cell values and single-cell names of a workbook.

    Every worksheet exists in the fake, but only '_sheet_names' are read: the IP editions carry an
    SI copy of most worksheets, which PHX never touches and which doubles the loading time.
    """
    sheets_to_read = {name.upper() for name in _sheet_names}
    with zipfile.ZipFile(_path) as archive:
        strings = _shared_strings(archive)
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {relation.get("Id"): str(relation.get("Target")) for relation in relations}

        seed: dict[str, dict[str, Any]] = {}
        for sheet in workbook.iter(f"{_MAIN}sheet"):
            cells: dict[str, Any] = {}
            seed[str(sheet.get("name"))] = cells
            if str(sheet.get("name")).upper() not in sheets_to_read:
                continue
            target = targets[sheet.get(_REL_ID)]
            for _, element in ET.iterparse(archive.open(f"xl/{target}")):
                if element.tag == f"{_MAIN}c":
                    if (value := _cell_value(element, strings)) is not None:
                        cells[str(element.get("r"))] = value
                elif element.tag == f"{_MAIN}row":
                    element.clear()

    named_ranges: dict[str, dict[str, str]] = defaultdict(dict)
    for name in workbook.iter(f"{_MAIN}definedName"):
        if match := _SINGLE_CELL_NAME.match(name.text or ""):
            named_ranges[match[1]][str(name.get("name"))] = match[2].replace("$", "")

    return FakeXLFramework(sheet_names=list(seed), seed=seed, named_ranges=named_ranges)


def load_formulas(_path: pathlib.Path, _sheet_name: str) -> dict[str, str]:
    """Return {cell: formula} for one worksheet of a workbook."""
    with zipfile.ZipFile(_path) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {relation.get("Id"): str(relation.get("Target")) for relation in relations}
        [target] = [
            targets[sheet.get(_REL_ID)] for sheet in workbook.iter(f"{_MAIN}sheet") if sheet.get("name") == _sheet_name
        ]
        cells = ET.fromstring(archive.read(f"xl/{target}")).iter(f"{_MAIN}c")
        return {
            str(cell.get("r")): formula.text or "" for cell in cells if (formula := cell.find(f"{_MAIN}f")) is not None
        }
