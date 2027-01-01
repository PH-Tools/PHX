"""Run today's Grasshopper component workers on a scenario and record the model after each one.

The "Existing" row of the design board shows these records, so that row is measured and never typed by hand.
The workers are the real ones from honeybee_grasshopper_ph. Only the Rhino boundary is replaced, by the same
stand-ins that repository's tests use.

It measures the sibling checkouts of the PH-Tools repositories, not the packages an environment has installed,
and stamps the commit of each. Any environment with honeybee-energy and pytest will do:

    ../honeybee_grasshopper_ph/.venv/bin/python planning/refactor/occupancy-and-appliances/board/measure_existing.py

It writes one file per scenario into ``measured/``. Run ``board.py build`` afterwards.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

BOARD = Path(__file__).resolve().parent
TOOLS = BOARD.parents[4]
GH_REPO = TOOLS / "honeybee_grasshopper_ph"
# -- The checkouts that are measured, and a package of each. They go first on the path, ahead of installed copies.
CHECKOUTS = {
    "honeybee_grasshopper_ph": "honeybee_ph_rhino",
    "honeybee_ph": "honeybee_ph",
    "PHX": "PHX",
    "PH_units": "ph_units",
    "PH_GH_Component_IO": "ph_gh_component_io",
}
for _repo in CHECKOUTS:
    sys.path.insert(0, str(TOOLS / _repo))

# -- The Rhino stand-ins are installed when the test configuration of honeybee_grasshopper_ph is imported.
_spec = importlib.util.spec_from_file_location("hbph_test_conftest", GH_REPO / "tests" / "conftest.py")
assert _spec and _spec.loader
_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_conftest)

from Grasshopper import DataTree  # type: ignore  # noqa: E402
from Grasshopper.Kernel.Data import GH_Path  # type: ignore  # noqa: E402
from honeybee.model import Model  # noqa: E402
from honeybee.room import Room  # noqa: E402
from honeybee_energy.lib.programtypes import office_program  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.building_segment import GHCompo_BuildingSegment  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.set_dwelling import GHCompo_SetDwelling  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.set_res_occupancy import GHCompo_SetResOccupancy  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.set_res_program import GHCompo_CreatePHProgramSingleFamilyHome  # noqa: E402
from ladybug_geometry.geometry3d.pointvector import Point3D  # noqa: E402

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject  # noqa: E402
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model  # noqa: E402

Rooms = list[Room]


def _round(value: Any) -> Any:
    return round(value, 4) if isinstance(value, float) else value


def _tree(branches: list[list[Any]]) -> Any:
    tree = DataTree[object]()
    for i, branch in enumerate(branches):
        tree.AddRange(branch, GH_Path(i))
    return tree


def _annual_hours(schedule: Any) -> float:
    return float(sum(schedule.values())) if schedule is not None else 0.0


def room_state(room: Room, dwelling_names: dict[str, str]) -> dict[str, Any]:
    """The facts of one Room that the occupancy and appliance components read or write."""
    energy = room.properties.energy
    area = room.floor_area
    state: dict[str, Any] = {"program": energy.program_type.display_name}

    people = energy.people
    if people is None:
        state["people.source"] = "none"
    else:
        hours = _annual_hours(people.occupancy_schedule)
        state["people.source"] = "Room" if energy._people is not None else "Program"
        state["people.per_m2"] = people.people_per_area
        state["people.design"] = people.people_per_area * area
        state["people.mean"] = people.people_per_area * area * hours / 8760
        ph = people.properties.ph
        state["people.ph.bedrooms"] = ph.number_bedrooms
        state["people.ph.residents"] = ph.number_people
        if ph.dwellings is not None and ph.dwellings.identifier in dwelling_names:
            state["people.ph.dwelling"] = dwelling_names[ph.dwellings.identifier]

    lighting = energy.lighting
    if lighting is not None:
        state["lighting.w_m2"] = lighting.watts_per_area
        state["lighting.kwh"] = lighting.watts_per_area * area * _annual_hours(lighting.schedule) / 1000
    equipment = energy.electric_equipment
    if equipment is not None:
        state["equipment.w_m2"] = equipment.watts_per_area
        state["equipment.kwh"] = equipment.watts_per_area * area * _annual_hours(equipment.schedule) / 1000
    processes = energy.process_loads
    if processes:
        state["process.count"] = len(processes)
        state["process.kwh"] = sum(p.watts * _annual_hours(p.schedule) / 1000 for p in processes)
    hot_water = energy.service_hot_water
    if hot_water is not None:
        state["hot_water.l_h"] = hot_water.flow_per_area * area

    segment = room.properties.ph.ph_bldg_segment
    if segment is not None and segment.display_name != "Unnamed_Bldg_Segment":
        state["segment"] = segment.display_name
    return {key: _round(value) for key, value in state.items()}


def snapshot(rooms: Rooms) -> dict[str, dict[str, Any]]:
    """Every holder's facts. Dwelling identifiers change on each run, so they are named D1, D2 in order."""
    dwellings: dict[str, Any] = {}
    for room in rooms:
        people = room.properties.energy.people
        found = people.properties.ph.dwellings if people is not None else None
        if found is not None and found.identifier not in dwellings and found.num_dwellings:
            dwellings[found.identifier] = found
    names = {identifier: f"D{i + 1}" for i, identifier in enumerate(dwellings)}

    holders: dict[str, dict[str, Any]] = {}
    # -- A Room with no Set Dwelling has a default PhDwellings of its own with zero units. That is not a Dwelling.
    for identifier, found in dwellings.items():
        holders["dwelling:" + names[identifier]] = {"units": found.num_dwellings}
    segments: dict[str, Any] = {}
    for room in rooms:
        holders["room:" + room.display_name] = room_state(room, names)
        segment = room.properties.ph.ph_bldg_segment
        if segment is not None and segment.display_name != "Unnamed_Bldg_Segment":
            segments[segment.display_name] = segment
    for name, segment in segments.items():
        holders["segment:" + name] = {"units": segment.num_dwelling_units}
    return holders


def outputs(rooms: Rooms) -> dict[str, dict[str, Any]]:
    """What leaves the canvas: the EnergyPlus loads of the Rooms, and the PHX model that METr and WUFI are written from."""
    energyplus = {
        "people.design": 0.0,
        "people.mean": 0.0,
        "lighting.kwh": 0.0,
        "equipment.kwh": 0.0,
        "process.kwh": 0.0,
    }
    for state in (room_state(room, {}) for room in rooms):
        for key in energyplus:
            energyplus[key] += state.get(key, 0.0)

    hbjson = json.loads(json.dumps(Model("board", rooms).to_dict()))
    project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hbjson))
    zones = [zone for variant in project.variants for zone in variant.building.zones]
    phx: dict[str, Any] = {
        "units": sum(zone.res_number_dwellings for zone in zones),
        "bedrooms": sum(zone.res_number_bedrooms for zone in zones),
        "residents": sum(zone.res_occupant_quantity for zone in zones),
        "devices.count": sum(len(zone.elec_equipment_collection) for zone in zones),
    }
    return {
        "output:EnergyPlus": {key: _round(value) for key, value in energyplus.items()},
        "output:METr / WUFI": {key: _round(value) for key, value in phx.items()},
    }


Step = Callable[[Any, Rooms], Rooms]


def _set_dwelling(igh: Any, rooms: Rooms) -> Rooms:
    return GHCompo_SetDwelling(igh, _tree([[1]]), _tree([rooms])).run().Branches[0]


def _set_res_occupancy(igh: Any, rooms: Rooms) -> Rooms:
    return GHCompo_SetResOccupancy(igh, [0, 0, 3], [0, 0, 4], None, rooms).run()


def _set_res_program(igh: Any, rooms: Rooms) -> Rooms:
    branches = GHCompo_CreatePHProgramSingleFamilyHome(igh, rooms).run().Branches
    return [room for branch in branches for room in branch]


def _bldg_segment(igh: Any, rooms: Rooms) -> Rooms:
    inputs = [igh, "House", 1, 1, None, [], [], None, None, "20C", "25C", "20C", rooms]
    return GHCompo_BuildingSegment(*inputs).run()[0]


# -- One house: one Dwelling with three bedrooms, in three Rooms. Each Room is (name, width, depth) in meters.
SINGLE_FAMILY_ROOMS = [("Kitchen", 4, 5), ("Living", 5, 8), ("Bedrooms", 6, 10)]
SINGLE_FAMILY_CHAIN: list[tuple[str, Step]] = [
    ("set_dwelling", _set_dwelling),
    ("set_res_occupancy", _set_res_occupancy),
    ("set_res_program", _set_res_program),
    ("bldg_segment", _bldg_segment),
]
SCENARIOS = {"single-family": (SINGLE_FAMILY_ROOMS, SINGLE_FAMILY_CHAIN)}


def measure(scenario: str) -> dict[str, Any]:
    boxes, chain = SCENARIOS[scenario]
    rooms = [Room.from_box(name, w, d, 3, origin=Point3D(20 * i, 0, 0)) for i, (name, w, d) in enumerate(boxes)]
    for room in rooms:
        # -- 'HB Room from Solid' gives a Room the generic office Program when none is wired.
        room.properties.energy.program_type = office_program
    steps = [{"component": "hb_rooms", "state": snapshot(rooms), "warnings": [], "errors": []}]
    for component, run in chain:
        igh = _conftest.FakeIGH()
        rooms = run(igh, rooms)
        steps.append({"component": component, "state": snapshot(rooms), "warnings": igh.warnings, "errors": igh.errors})
    steps.append(
        {"component": "hb_model", "state": {**snapshot(rooms), **outputs(rooms)}, "warnings": [], "errors": []}
    )
    return {"scenario": scenario, "versions": versions(), "steps": steps}


def versions() -> dict[str, str]:
    """The commit of each checkout that was measured, and the versions of the Ladybug Tools packages under them."""
    found: dict[str, str] = {}
    for repo, package in CHECKOUTS.items():
        loaded = Path(importlib.import_module(package).__file__ or "").resolve()
        if TOOLS / repo not in loaded.parents:
            raise SystemExit(f"'{package}' was loaded from an installed copy, not from the {repo} checkout.")
        git = ["git", "-C", str(TOOLS / repo)]
        # -- The last commit that changed the package, so a commit to planning files does not move the stamp.
        log = ["log", "-1", "--format=%h", "--", package]
        commit = subprocess.run(git + log, capture_output=True, text=True, check=True)
        dirty = subprocess.run(
            git + ["status", "--porcelain", "--", package], capture_output=True, text=True, check=True
        )
        found[repo] = commit.stdout.strip() + (" with local changes" if dirty.stdout.strip() else "")
    for package in ("honeybee-energy", "honeybee-core"):
        found[package] = importlib.metadata.version(package)
    return found


if __name__ == "__main__":
    for name in sys.argv[1:] or sorted(SCENARIOS):
        target = BOARD / "measured" / (name + ".json")
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(measure(name), indent=2) + "\n")
        print("wrote", target.relative_to(BOARD))
