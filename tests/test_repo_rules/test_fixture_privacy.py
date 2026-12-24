"""Reference files made from a real model carry no name, address or contact details in their project block.

This checks the block that WUFI-Passive and METr fill in. A project name elsewhere (a Variant name, an
assembly name) is for the reviewer: see REVIEW.md.
"""

import json
import re
from xml.etree import ElementTree

import pytest

from tests.test_repo_rules._source import REPO, tracked_files

FILES = [name for name in tracked_files() if name.startswith("tests/") and name.endswith((".xml", ".json"))]
# -- The fields of the project block that say nothing about who or where.
WUFI_NEUTRAL = {
    "Year_Construction",
    "OwnerIsClient",
    "Year",
    "Month",
    "Day",
    "Hour",
    "Minutes",
    "WhiteBackgroundPictureBuilding",
}
METR_NEUTRAL = {"bYCon", "oIsC", "date", "wBkg"}


def private_fields(name: str, text: str) -> list[str]:
    if name.endswith(".xml"):
        blocks = [ElementTree.fromstring(b) for b in re.findall(r"<ProjectData\b.*?</ProjectData\s*>", text, re.S)]
        fields = [element for block in blocks for element in block.iter()]
        return sorted({e.tag for e in fields if (e.text or "").strip() and e.tag not in WUFI_NEUTRAL})
    data = json.loads(text)
    block = data.get("projD") if isinstance(data, dict) else None
    return sorted(key for key, value in (block or {}).items() if value and key not in METR_NEUTRAL)


@pytest.mark.parametrize("name", FILES)
def test_project_block_is_blank(name):
    filled = private_fields(name, (REPO / name).read_text(encoding="utf-8", errors="replace"))
    assert not filled, f"{name} is public. Blank these project fields before committing it: {filled}"


def test_a_filled_field_is_reported():
    xml = "<ProjectData><Customer_Name>A. Client</Customer_Name><Year>2026</Year></ProjectData>"
    assert private_fields("a.xml", xml) == ["Customer_Name"]
    assert private_fields("a.xml", xml.replace("A. Client", "<![CDATA[A. Client]]>")) == ["Customer_Name"]
    assert private_fields("a.xml", xml.replace("</ProjectData>", "</ProjectData >")) == ["Customer_Name"]
    assert private_fields("a.json", '{"projD": {"cN": "A. Client", "bYCon": "0"}}') == ["cN"]
