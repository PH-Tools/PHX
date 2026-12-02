import json
from pathlib import Path

import pytest

from PHX.from_HBJSON import read_HBJSON_file


def test_read_default_single_zone_model():
    file_path = Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "Default_Model_Single_Zone.hbjson")
    d = read_HBJSON_file.read_hb_json_from_file(file_path)
    assert d


def test_read_default_single_zone_room():
    file_path = Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "Default_Room_Single_Zone.json")
    with pytest.raises(read_HBJSON_file.HBJSONModelReadError):
        read_HBJSON_file.read_hb_json_from_file(file_path)


def test_read_not_a_real_file():
    file_path = Path("tests", "reference_files", "from_grasshopper_tests", "hbjson", "This_file_does_not_exist.hbjson")
    with pytest.raises(FileNotFoundError):
        read_HBJSON_file.read_hb_json_from_file(file_path)


def test_read_utf8_hbjson_with_non_ascii_names(tmp_path):
    # -- HBJSON is UTF-8; it must not be read with the OS locale encoding (cp1252, cp936, ...)
    name = "Wohnzimmer 客廳 20°C"
    file_path = tmp_path / "non_ascii.hbjson"
    file_path.write_text(json.dumps({"type": "Model", "display_name": name}, ensure_ascii=False), encoding="utf-8")
    d = read_HBJSON_file.read_hb_json_from_file(file_path)
    assert d["display_name"] == name
