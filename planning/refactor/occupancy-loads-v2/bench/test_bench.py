"""Check the board, its measured rows and the office walkthrough.

Run it from the repository root:  python -m pytest planning/refactor/occupancy-loads-v2/bench
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys
from typing import Any

BOARD = pathlib.Path(__file__).resolve().parent


def _board():
    spec = importlib.util.spec_from_file_location("design_board", BOARD / "board.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # -- dataclasses look the module up by name
    spec.loader.exec_module(module)
    return module


def test_the_specs_build_and_the_page_is_current():
    assert _board().check() == [], "Fix the spec the message names, then run: python board.py build"


def test_every_drawn_flow_has_a_result_for_each_check():
    board = _board()
    facts = board.load_facts()
    for scenario in board.load_scenarios():
        for flow in ("existing",) + board.VARIANTS:
            if board.flow_spec(scenario, flow) is not None:
                checks = {flag.check for flag in board.find_flags(scenario, flow, facts)}
                assert len(checks) == 2, f"{scenario['id']} {flow} ran only: {sorted(checks)}"


def test_mock_outputs_are_wired_or_static_examples():
    board = _board()
    for scenario in board.load_scenarios():
        for variant in board.VARIANTS:
            if scenario["variants"].get(variant):
                sources = {"rooms": ["hb_rooms_"]}
                for node in board._mock_row(scenario, variant, [0, 0], ["rooms"])["components"]:
                    for pin in node["inputs"]:
                        for source in pin.get("sources", []):
                            assert pin["out"] in sources[source], f"Check the output feeding {node['id']} {pin['name']}"
                    sources[node["id"]] = node["outputs"]
                    if "library" in node:
                        continue
                    outputs = set(node.get("preview", {}))
                    if any(p["name"] == "_hb_rooms" and p.get("sources") for p in node["inputs"]):
                        outputs.add("hb_rooms_")
                    if any(p["name"] == "_room" and p.get("sources") for p in node["inputs"]):
                        outputs.add("room_")
                    assert outputs == set(node["outputs"]), f"Give each {node['id']} output a preview or a Rooms wire."


def _keys(value: Any) -> set[str]:
    """Every key in a spec, at any depth."""
    if isinstance(value, dict):
        return set(value).union(*(_keys(item) for item in value.values()))
    return set().union(*(_keys(item) for item in value)) if isinstance(value, list) else set()


def test_no_decision_is_carried_over():
    for scenario in _board().load_scenarios():
        carried = {key for key in _keys(scenario) if key.startswith("decision")}
        assert not carried, f"{scenario['id']} holds {sorted(carried)}. Delete those keys from the spec."


def test_office_preview_matches_the_inputs_pasted_in_excel():
    """The example is static. Catch stale or scrambled copy text when editing the diagram."""
    office = next(s for s in _board().load_scenarios() if s["id"] == "non-residential")
    nodes = {node["id"]: node for node in office["variants"]["A"]["components"]}
    inputs = {p["name"]: p for p in nodes["people"]["inputs"]}
    assert inputs["_room"]["from"] == "pick_office"
    assert not {"_hb_rooms", "_occupied_room"} & inputs.keys()
    assert "pattern" not in nodes, "Put the pattern name and annual days directly on Create Phius People."
    assert inputs["_max_mon_to_sun"]["list"]
    index = int(next(p["value"] for p in nodes["pick_office"]["inputs"] if p["name"] == "i"))
    rooms = next(n for n in office["existing"]["canvas"]["components"] if n["id"] == "rooms_office")
    names = next(p["value"] for p in rooms["inputs"] if p["name"] == "_name_").splitlines()
    example = nodes["people"]["preview"]
    assert example["names_copy"] == inputs["_pattern_name"]["value"]
    assert example["days_copy"] == inputs["_days_per_year"]["value"] == "250"
    assert inputs["_weeks_per_year"]["value"] == "50"
    fields = [names[index], inputs["_pattern_name"]["value"]]
    fields.extend(inputs[k]["value"] for k in ("_start_hour", "_end_hour", "_weeks_per_year", "_absence"))
    fields.extend(inputs["_max_mon_to_sun"]["value"].splitlines())
    assert len(fields) == 13 and example["spaces_copy"] == "\t".join(
        fields
    ), "Match the static copy panel to the office inputs, including all seven daily maxima in weekday order."
    assert (example["group_people_"], example["building_people_"]) == (
        "16",
        "8",
    ), "Recheck the synthetic example in Excel and update OFFICE.md before changing these results."


def test_office_and_meeting_room_use_separate_honeybee_assignments():
    board = _board()
    office = next(s for s in board.load_scenarios() if s["id"] == "non-residential")
    nodes = {node["id"]: node for node in board._mock_row(office, "A", [0, 0], ["rooms"])["components"]}
    people = nodes["people"]
    assert people["preview"]["person_count_"] == 16
    assert people["preview"]["occupancy_sch_"] == {"sample": "office_staff"}
    assert set(people["show_preview"]) == {
        "group_people_",
        "building_people_",
        "names_copy",
        "days_copy",
        "spaces_copy",
    }
    assert nodes["absolute"]["library"] == "HB Apply Absolute Load Values"
    assert nodes["schedules"]["library"] == "HB Apply Room Schedules"
    assert [(p["name"], p["sources"], p["out"]) for key in ("absolute", "schedules") for p in nodes[key]["inputs"]] == [
        ("_rooms", ["people"], "room_"),
        ("person_count_", ["people"], "person_count_"),
        ("_room_or_program", ["absolute"], "rooms"),
        ("occupancy_sch_", ["people"], "occupancy_sch_"),
    ], "Pass just the open office, count and staff schedule through the two Honeybee components."
    meeting = nodes["meeting_zero"]
    assert meeting["library"] == "HB Apply Absolute Load Values"
    assert next(p["value"] for p in nodes["pick_meeting"]["inputs"] if p["name"] == "i") == "1"
    pins = {p["name"]: p for p in meeting["inputs"]}
    assert pins["_rooms"]["sources"] == ["pick_meeting"]
    assert pins["person_count_"]["value"] == "0", "Explicitly zero the meeting room's own Program People."
    state = board.flow_steps(office, "A")["schedules"].state
    assert state["room:Meeting room"]["people.design"] == 0
    for name in ("Corridor", "Restroom"):
        assert state["room:" + name]["people.source"] == "Program"
    assert state["room:Open office"]["people.hours"] == 2750
    assert state["output:METr / WUFI"]["nonres.occupants_written"] == 5, "Keep the PHX result separate from Excel."
