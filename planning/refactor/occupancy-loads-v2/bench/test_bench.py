"""The design board builds from its specs, its page is current, and it starts with no variant.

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


def test_every_mock_on_the_canvas_passes_its_rooms_on():
    """A mock with no wired Rooms input gives nothing to the next one, and the row goes empty."""
    board = _board()
    for scenario in board.load_scenarios():
        for variant in board.VARIANTS:
            if scenario["variants"].get(variant):
                for mock in board._mock_row(scenario, variant, [0, 0], ["rooms"])["components"]:
                    wired = [pin for pin in mock["inputs"] if pin.get("sources") and not pin.get("out")]
                    assert wired, f"{scenario['id']} {variant} '{mock['id']}' has no input that is wired from Rooms."


def _keys(value: Any) -> set[str]:
    """Every key in a spec, at any depth."""
    if isinstance(value, dict):
        return set(value).union(*(_keys(item) for item in value.values()))
    return set().union(*(_keys(item) for item in value)) if isinstance(value, list) else set()


def test_no_variant_is_carried_over():
    """The specs hold today's components only. Remove this test when the first variant is written."""
    for scenario in _board().load_scenarios():
        assert scenario["variants"] == {"A": None, "B": None, "C": None}, f"{scenario['id']} holds a variant."
        carried = {key for key in _keys(scenario) if key.startswith("decision")}
        assert not carried, f"{scenario['id']} holds {sorted(carried)}. Delete those keys from the spec."
