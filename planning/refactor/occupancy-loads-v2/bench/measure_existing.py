"""Run today's Grasshopper component workers on a scenario and record the model after each one.

The "Existing" row of the design board shows these records, so that row is measured and never typed by hand.
The workers are the real ones from honeybee_grasshopper_ph. Only the Rhino boundary is replaced, by the same
stand-ins that repository's tests use.

It measures the sibling checkouts of the PH-Tools repositories, not the packages an environment has installed,
and stamps the commit of each. Any environment with honeybee-energy and pytest will do:

    ../honeybee_grasshopper_ph/.venv/bin/python planning/refactor/occupancy-loads-v2/bench/measure_existing.py

It writes one file per scenario into ``measured/``. Run ``board.py build`` afterwards.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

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
from honeybee_ph_rhino.gh_compo_io.cert.Phius import GHCompo_PhiusCertification  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.add_process_equip import GHCompo_AddProcessEquip  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.create_elec_equip import GHCompo_CreateElecEquip  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.find_phius_program import GHCompo_FindPhiusProgram  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.get_phius_mf_nonres_data import (  # noqa: E402
    GHCompo_GetPhiusMFNonResidentialLoadData,
)
from honeybee_ph_rhino.gh_compo_io.program.get_phius_mf_res_data import (  # noqa: E402
    GHCompo_GetPhiusMFResidentialLoadData,
)
from honeybee_ph_rhino.gh_compo_io.program.set_dwelling import GHCompo_SetDwelling  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.set_phius_mf_nonres import (  # noqa: E402
    GHCompo_SetPhiusMFNonResidentialRoomLoads,
)
from honeybee_ph_rhino.gh_compo_io.program.set_phius_mf_res import GHCompo_SetPhiusMFResidentialRoomLoads  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.set_res_occupancy import GHCompo_SetResOccupancy  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.program.set_res_program import GHCompo_CreatePHProgramSingleFamilyHome  # noqa: E402
from honeybee_ph_rhino.gh_compo_io.space_create_from_hb_rooms import GHCompo_CreatePHSpacesFromHBRooms  # noqa: E402
from ladybug_geometry.geometry3d.pointvector import Point3D  # noqa: E402

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject  # noqa: E402
from PHX.from_HBJSON.read_HBJSON_file import convert_hbjson_dict_to_hb_model  # noqa: E402

Rooms = list[Room]
LAST_ROOMS: list = []  # -- the Rooms that 'outputs' was given last, for a script that needs a scenario's final Rooms

# -- In Rhino this is a function that gives the unit of the document. The test stand-in is text, so give the worker
# -- a function: the measured model is in meters.
sys.modules[GHCompo_CreatePHSpacesFromHBRooms.__module__].units_abbreviation = lambda: "m"  # type: ignore[attr-defined]


def _round(value: Any) -> Any:
    return round(value, 4) if isinstance(value, float) else value


class _Tree(DataTree):  # type: ignore[misc, valid-type]
    """The test stand-in for a Grasshopper tree has no 'Branch'. Without it Set Dwelling falls back to one unit."""

    def Branch(self, index: int) -> list[Any]:
        return self.Branches[index]


def _tree(branches: list[list[Any]]) -> Any:
    tree = _Tree()
    for i, branch in enumerate(branches):
        tree.AddRange(branch, GH_Path(i))
    return tree


def _annual_hours(schedule: Any) -> float:
    return float(sum(schedule.values())) if schedule is not None else 0.0


def _pattern(schedule: Any) -> str | None:
    """The PH utilization pattern that a schedule carries beside its hourly values: the window, the days, the factor."""
    ph = getattr(schedule.properties, "ph", None) if schedule is not None else None
    if ph is None or not ph.daily_operating_periods:
        return None
    period, days = ph.first_operating_period, ph.operating_days_year
    return f"{period.start_hour:g}–{period.end_hour:g} h, {days:.0f} d, factor {period.operation_fraction:g}"


def pattern_state(room: Room) -> dict[str, Any]:
    """The hours of a Room's loads, as EnergyPlus reads them and as the PH pattern on the same schedule gives them."""
    energy = room.properties.energy
    state: dict[str, Any] = {}
    loads = (
        ("people", energy.people, lambda load: load.occupancy_schedule),
        ("lighting", energy.lighting, lambda load: load.schedule),
        ("equipment", energy.electric_equipment, lambda load: load.schedule),
    )
    for name, load, schedule_of in loads:
        if load is None:
            continue
        state[name + ".hours"] = _annual_hours(schedule_of(load))
        state[name + ".ph.pattern"] = _pattern(schedule_of(load)) or "none"
    if energy.lighting is not None:
        state["lighting.ph.lux"] = energy.lighting.properties.ph.target_lux
    if energy.process_loads:
        state["process.list"] = "\n".join(_process_text(process) for process in energy.process_loads)
    return state


def _process_text(process: Any) -> str:
    """One Process load of a Room: its own name, the PH equipment it carries, its power and its schedule."""
    hours = _annual_hours(process.schedule)
    item = process.properties.ph.ph_equipment
    held = f" (holds '{item.display_name}')" if item is not None else ""
    load = f"{process.watts:.2f} W × {hours:,.0f} h, '{process.schedule.display_name}'"
    return f"{process.display_name}{held}: {load}"


def room_state(room: Room, dwelling_names: dict[str, str], patterns: bool = False) -> dict[str, Any]:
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

    spaces = room.properties.ph.spaces
    if spaces:
        state["spaces.floor_m2"] = sum(space.weighted_net_floor_area for space in spaces)
    segment = room.properties.ph.ph_bldg_segment
    if segment is not None and segment.display_name != "Unnamed_Bldg_Segment":
        state["segment"] = segment.display_name
    if patterns:
        state.update(pattern_state(room))
    return {key: _round(value) for key, value in state.items()}


def is_dwelling(room: Room) -> bool:
    """A Room that Set Dwelling was used on. Any other Room has a default record of its own with zero units."""
    people = room.properties.energy.people
    found = people.properties.ph.dwellings if people is not None else None
    return found is not None and bool(found.num_dwellings)


def snapshot(rooms: Rooms, patterns: bool = False) -> dict[str, dict[str, Any]]:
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
        holders["room:" + room.display_name] = room_state(room, names, patterns)
        segment = room.properties.ph.ph_bldg_segment
        if segment is not None and segment.display_name != "Unnamed_Bldg_Segment":
            segments[segment.display_name] = segment
    for name, segment in segments.items():
        holders["segment:" + name] = {"units": segment.num_dwelling_units}
        if patterns:
            certification = segment.phius_certification
            holders["segment:" + name]["category"] = certification.building_category_type.value
            holders["segment:" + name]["use"] = certification.building_use_type.value
    return holders


class _LogCatcher(logging.Handler):
    """Keeps what PHX logs as a warning or worse. PHX logs on the root logger, and nothing else would show it."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def outputs(rooms: Rooms) -> dict[str, dict[str, Any]]:
    """What leaves the canvas: the EnergyPlus loads of the Rooms, and the PHX model that METr and WUFI are written from."""
    LAST_ROOMS[:] = rooms
    energyplus = {
        "people.design": 0.0,
        "people.mean": 0.0,
        "lighting.kwh": 0.0,
        "equipment.kwh": 0.0,
        "process.kwh": 0.0,
    }
    no_dwellings = not any(is_dwelling(room) for room in rooms)
    for room in rooms:
        state = room_state(room, {})
        if is_dwelling(room) or no_dwellings:
            energyplus["people.design"] += state.get("people.design", 0.0)
            energyplus["people.mean"] += state.get("people.mean", 0.0)
        else:
            # -- People of a corridor or a laundry are not residents. They are shown on a row of their own.
            energyplus["people.other"] = energyplus.get("people.other", 0.0) + state.get("people.design", 0.0)
        for key in ("lighting.kwh", "equipment.kwh", "process.kwh"):
            energyplus[key] += state.get(key, 0.0)

    hbjson = json.loads(json.dumps(Model("board", rooms).to_dict()))
    log = _LogCatcher()
    logging.getLogger().addHandler(log)
    try:
        project = convert_hb_model_to_PhxProject(convert_hbjson_dict_to_hb_model(hbjson))
    finally:
        logging.getLogger().removeHandler(log)
    zones = [zone for variant in project.variants for zone in variant.building.zones]
    devices: dict[str, int] = {}
    for zone in zones:
        for device in zone.elec_equipment_collection:
            name = type(device).__name__.replace("PhxDevice", "")
            name = f"{name} {device.comment}" if name.startswith("Custom") else name
            devices[name] = devices.get(name, 0) + device.get_quantity()
    phx: dict[str, Any] = {
        "units": sum(zone.res_number_dwellings for zone in zones),
        "bedrooms": sum(zone.res_number_bedrooms for zone in zones),
        "residents": sum(zone.res_occupant_quantity for zone in zones),
        "devices.count": len(devices),
        "devices.list": ", ".join(f"{name} ×{quantity}" for name, quantity in sorted(devices.items())),
    }
    if any(zone.non_res_occupant_quantity is not None for zone in zones):
        phx.update(non_residential_outputs(zones))
        phx["nonres.warnings"] = "\n".join(log.messages) or "none"
    return {
        "output:EnergyPlus": {key: _round(value) for key, value in energyplus.items()},
        "output:METr / WUFI": {key: _round(value) for key, value in phx.items()},
    }


def non_residential_outputs(zones: list[Any]) -> dict[str, Any]:
    """What the PHX model holds for a non-residential Case: the building count, and the rows of each Space.

    The writers take these values as they are. A people row is the design count of a Space with the absence of its
    pattern. A lighting row is the installed power with its full-load hours. Equipment is one process-load row each.
    """
    spaces = [space for zone in zones for space in zone.spaces]
    people_rows, lighting_rows, design_people, lighting_kwh = [], [], 0.0, 0.0
    for space in sorted(spaces, key=lambda space: space.display_name):
        name = space.display_name.strip("-").replace("_default_space", "")
        people = space.load_row_quantity * space.peak_occupancy
        absence = 1.0 - space.occupancy.schedule.relative_utilization_factor
        design_people += people
        people_rows.append(f"{name}: {people:.2f} people, absence {absence:.3f}")
        power, hours = space.lighting.load.installed_w_per_m2, space.lighting.schedule.full_load_lighting_hours
        lighting_kwh += power * space.load_row_quantity * space.floor_area * hours / 1000
        lighting_rows.append(f"{name}: {power:.2f} W/m², {hours:.0f} full-load h")
    process = [load for zone in zones for load in zone.process_loads]
    return {
        "nonres.occupants": sum(zone.non_res_occupant_quantity or 0.0 for zone in zones),
        "nonres.occupants_written": sum(zone.occupant_quantity for zone in zones),
        "nonres.design_people": design_people,
        "nonres.people_rows": "\n".join(people_rows),
        "nonres.lighting_rows": "\n".join(lighting_rows),
        "nonres.lighting_kwh": lighting_kwh,
        "nonres.process_rows": len(process),
        "nonres.process_list": "\n".join(
            f"{load.display_name}: {load.annual_energy_kwh * load.quantity:,.0f} kWh" for load in process
        ),
        "nonres.process_kwh": sum(load.annual_energy_kwh * load.quantity for load in process),
    }


class Recorder:
    """The model after each component, with what the component said."""

    def __init__(self, patterns: bool = False) -> None:
        self.steps: list[dict[str, Any]] = []
        self.extra: dict[str, dict[str, Any]] = {}
        self.patterns = patterns  # -- also record the hours and the PH pattern of each Room's loads

    def add(
        self, component: str, rooms: Rooms, igh: Any = None, extra: dict[str, dict[str, Any]] | None = None
    ) -> None:
        self.extra.update(extra or {})
        state = {**snapshot(rooms, self.patterns), **self.extra}
        said = (igh.warnings, igh.errors) if igh else ([], [])
        self.steps.append({"component": component, "state": state, "warnings": said[0], "errors": said[1]})


def boxes(sizes: list[tuple[str, float, float, str]]) -> Rooms:
    """New Rooms of (name, width, depth, story). 'HB Room from Solid' gives each the generic office Program."""
    rooms = [
        Room.from_box(name.replace(" ", "_"), w, d, 3, origin=Point3D(30 * i, 0, 0))
        for i, (name, w, d, _) in enumerate(sizes)
    ]
    for room, size in zip(rooms, sizes, strict=False):
        room.display_name, room.story = size[0], size[3]
        room.properties.energy.program_type = office_program
    return rooms


def single_family() -> list[dict[str, Any]]:
    """One house: one Dwelling with three bedrooms, in three Rooms."""
    record, new = Recorder(), _conftest.FakeIGH
    rooms = boxes([("Kitchen", 4, 5, "1"), ("Living", 5, 8, "1"), ("Bedrooms", 6, 10, "1")])
    record.add("hb_rooms", rooms)
    igh = new()
    rooms = GHCompo_CreatePHSpacesFromHBRooms(igh, rooms).run()
    record.add("create_spaces", rooms, igh)
    igh = new()
    rooms = GHCompo_SetDwelling(igh, _tree([[1]]), _tree([rooms])).run().Branches[0]
    record.add("set_dwelling", rooms, igh)
    igh = new()
    rooms = GHCompo_SetResOccupancy(igh, [0, 0, 3], [0, 0, 4], None, rooms).run()
    record.add("set_res_occupancy", rooms, igh)
    igh = new()
    rooms = [room for branch in GHCompo_CreatePHProgramSingleFamilyHome(igh, rooms).run().Branches for room in branch]
    record.add("set_res_program", rooms, igh)
    igh = new()
    rooms = GHCompo_BuildingSegment(igh, "House", 1, 1, None, [], [], None, None, "20C", "25C", "20C", rooms).run()[0]
    record.add("bldg_segment", rooms, igh)
    record.add("hb_model", rooms, None, outputs(rooms))
    return record.steps


def apartment() -> list[dict[str, Any]]:
    """Two groups of apartments, each one Room that holds several units, with a corridor and a common laundry."""
    record, new = Recorder(), _conftest.FakeIGH
    rooms = boxes(
        [("Apts L1", 10, 16, "1"), ("Apts L2", 10, 20, "2"), ("Corridor", 4, 10, "1"), ("Laundry", 4, 5, "1")]
    )
    # -- 'Phius Program Finder' gives the Programs of the common Rooms. 'HB Room from Solid' takes them at '_program_'.
    igh = new()
    for room, name in zip(rooms[2:], ("Hallway", "Laundry_Public"), strict=False):
        room.properties.energy.program_type = GHCompo_FindPhiusProgram(igh, name, None, "PHIUS_NonRes", None).run()[0]
    record.add("hb_rooms", rooms, igh)
    igh = new()
    rooms = GHCompo_CreatePHSpacesFromHBRooms(igh, rooms).run()
    record.add("create_spaces", rooms, igh)
    apartments, common = rooms[:2], rooms[2:]
    igh = new()
    tree = GHCompo_SetDwelling(igh, _tree([[2], [3]]), _tree([[room] for room in apartments])).run()
    apartments = [room for branch in tree.Branches for room in branch]
    record.add("set_dwelling", apartments + common, igh)
    igh = new()
    apartments = GHCompo_SetResOccupancy(igh, [3, 4], [5, 7], None, apartments).run()
    record.add("set_res_occupancy", apartments + common, igh)
    igh = new()
    found = GHCompo_GetPhiusMFResidentialLoadData(igh, apartments + common).run()
    names = ("calc.mel_kwh", "calc.lighting_int_kwh", "calc.lighting_ext_kwh", "calc.lighting_garage_kwh")
    totals = dict(zip(names, (_round(float(value)) for value in found[2:6]), strict=False))
    record.add("get_mf_res", apartments + common, igh, {"calc:MF residential": totals})
    igh = new()
    apartments = GHCompo_SetPhiusMFResidentialRoomLoads(igh, [], *found[2:6], found[6]).run()
    record.add("set_mf_res", apartments + common, igh)
    igh = new()
    found = GHCompo_GetPhiusMFNonResidentialLoadData(igh, apartments + common).run()
    totals = dict(
        zip(("calc.mel_kwh", "calc.lighting_kwh"), (_round(float(value)) for value in found[3:5]), strict=False)
    )
    record.add("get_mf_nonres", apartments + common, igh, {"calc:MF non-residential": totals})
    igh = new()
    common = GHCompo_SetPhiusMFNonResidentialRoomLoads(igh, [], *found[3:5], found[5]).run()
    record.add("set_mf_nonres", apartments + common, igh)
    igh = new()
    inputs = [igh, "Apartments", 2, 5, None, [], [], None, None, "20C", "25C", "20C", apartments + common]
    rooms = GHCompo_BuildingSegment(*inputs).run()[0]
    record.add("bldg_segment", rooms, igh)
    record.add("hb_model", rooms, None, outputs(rooms))
    return record.steps


def non_residential() -> list[dict[str, Any]]:
    """A small office with no Dwelling: four Rooms with library Programs, and one item of counted equipment."""
    record, new = Recorder(patterns=True), _conftest.FakeIGH
    rooms = boxes(
        [("Open office", 10, 20, "1"), ("Meeting room", 5, 8, "1"), ("Corridor", 4, 10, "1"), ("Restroom", 4, 5, "1")]
    )
    # -- 'Phius Program Finder' gives each Room's Program. 'HB Room from Solid' takes them at '_program_'.
    igh = new()
    for room, name in zip(
        rooms, ("Office_Workspace_Open", "Office_Meeting", "Hallway", "Restroom_Public"), strict=True
    ):
        found = GHCompo_FindPhiusProgram(igh, name, None, "PHIUS_NonRes", None).run()
        assert len(found) == 1, f"'{name}' finds {len(found)} Programs. The finder matches parts of names."
        room.properties.energy.program_type = found[0]
    record.add("hb_rooms", rooms, igh)
    igh = new()
    rooms = GHCompo_CreatePHSpacesFromHBRooms(igh, rooms).run()
    record.add("create_spaces", rooms, igh)
    # -- The component script passes the typed values by the name of the attribute that each pin sets.
    igh = new()
    typed = {"display_name": "Workstations", "energy_demand": 1000.0}
    equipment = GHCompo_CreateElecEquip(igh, "11-Custom_Electric_per_Year", typed).run()
    record.add("create_ph_equipment", rooms, igh)
    # -- No count may be left empty: the worker then warns and adds nothing. This type reads none of the three. The
    # -- component's help text asks for 1 dwelling in a non-residential building.
    igh = new()
    bedrooms, occupants, dwellings = 0, 0, 1
    rooms = GHCompo_AddProcessEquip(igh, equipment, bedrooms, occupants, dwellings, rooms).run()
    record.add("add_process_equipment", rooms, igh)
    # -- Category 2 is non-residential and use 4 is office. Without the category PHX converts the Rooms as a home.
    igh = new()
    certification = GHCompo_PhiusCertification(igh, None, 2, 4, None, None, None, None, None, None, None).run()
    record.add("phius_certification", rooms, igh)
    igh = new()
    inputs = [igh, "Office", 1, None, None, [], [], certification, None, "20C", "25C", "20C", rooms]
    rooms = GHCompo_BuildingSegment(*inputs).run()[0]
    record.add("bldg_segment", rooms, igh)
    record.add("hb_model", rooms, None, outputs(rooms))
    return record.steps


SCENARIOS = {"single-family": single_family, "apartment": apartment, "non-residential": non_residential}


def measure(scenario: str) -> dict[str, Any]:
    return {"scenario": scenario, "versions": versions(), "steps": SCENARIOS[scenario]()}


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
