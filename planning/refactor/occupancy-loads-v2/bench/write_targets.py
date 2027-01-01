"""Write the WUFI-Passive XML and the METr JSON that PHX makes from a scenario, built by today's component workers.

It needs the same environment as ``measure_existing.py``:

    python write_targets.py <scenario> <output-folder>

The output folder must be outside the repository.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import measure_existing  # -- first: it puts the sibling checkouts on the path, and the imports below come from them
from honeybee.model import Model

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from PHX.to_METr_JSON.metr_json_to_file import write_metr_json_file
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from PHX.to_WUFI_XML.xml_txt_to_file import write_XML_text_file

REPO = Path(__file__).resolve().parents[4]


def output_folder(text: str) -> Path:
    """The folder to write in, made if it is missing. A folder inside the repository is refused."""
    folder = Path(text).expanduser().resolve()
    if any(parent.exists() and parent.samefile(REPO) for parent in (folder, *folder.parents)):
        raise SystemExit(f"{folder} is inside the repository. Give a folder outside {REPO}.")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_targets(scenario: str, folder: Path) -> tuple[Path, Path]:
    """Build the scenario, convert its final Rooms as 'measure_existing.outputs' does, and write both files."""
    measure_existing.SCENARIOS[scenario]()
    hbjson = json.loads(json.dumps(Model("board", measure_existing.LAST_ROOMS).to_dict()))
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hbjson))
    xml_file, json_file = folder / f"{scenario}.xml", folder / f"{scenario}.json"
    write_XML_text_file(xml_file, generate_WUFI_XML_from_object(project), False)
    write_metr_json_file(json_file, generate_metr_json_text(project))
    return xml_file, json_file


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in measure_existing.SCENARIOS:
        raise SystemExit(f"{__doc__}\nScenarios: {', '.join(measure_existing.SCENARIOS)}")
    for written in write_targets(sys.argv[1], output_folder(sys.argv[2])):
        print(written)
