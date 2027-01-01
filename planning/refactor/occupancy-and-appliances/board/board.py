"""The design board: the Grasshopper components of a scenario, and the data model after each one.

    python board.py check                               the specs are well formed and board.html is current
    python board.py build                               write board.html from the specs and the measurements
    python board.py flags [scenario]                    what the checks find in each flow
    python board.py show <scenario> <flow> [component]  the data model after a component, as text
    python board.py canvas <scenario> <variant> [id]    a script that draws the scenario on a Grasshopper canvas: today's
                                                        real components, and the variant as mock components. With the
                                                        [id] of a canvas object that holds Rooms, the variant only.

A flow is "existing" or a variant letter. The Existing flow is measured by ``measure_existing.py``. A variant is
written by hand in ``scenarios/<scenario>.json``. Read ``README.md`` first.
"""

from __future__ import annotations

import copy
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

BOARD = Path(__file__).resolve().parent
PLACEHOLDER = "/*__BOARD_DATA__*/null"
VARIANTS = ("A", "B", "C")

State = dict[str, dict[str, Any]]


class SpecError(Exception):
    """A spec that the board cannot build. The message says which file and what to change."""


@dataclass
class Step:
    """The data model after one component."""

    state: State
    changed: list[str]  # -- "holder|fact" keys this component wrote
    typed: list[str]  # -- keys whose value is written in the spec, and so is not measured
    warnings: list[str] = field(default_factory=list)


@dataclass
class Flag:
    check: str
    level: str  # -- "ok", "flag" or "n/a"
    text: str
    cells: list[str] = field(default_factory=list)


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SpecError(f"{path.relative_to(BOARD)} is missing.") from None
    except json.JSONDecodeError as error:
        raise SpecError(f"{path.relative_to(BOARD)} is not valid JSON: {error}") from None


def load_facts() -> dict[str, dict[str, Any]]:
    return read_json(BOARD / "facts.json")


def load_scenarios() -> list[dict[str, Any]]:
    scenarios = [read_json(path) for path in sorted((BOARD / "scenarios").glob("*.json"))]
    return sorted(scenarios, key=lambda scenario: scenario["order"])


def load_measured(name: str) -> dict[str, Any]:
    measured = read_json(BOARD / "measured" / (name + ".json"))
    measured["by_component"] = {step["component"]: step for step in measured["steps"]}
    return measured


def _measured_step(measured: dict[str, Any], component: str, where: str) -> dict[str, Any]:
    if component not in measured["by_component"]:
        raise SpecError(
            "{} names the measured step '{}', which measured/{}.json does not have. Add the component to "
            "measure_existing.py and run it, or correct the name.".format(where, component, measured["scenario"])
        )
    return measured["by_component"][component]


def _diff(before: State, after: State) -> list[str]:
    return [
        f"{holder}|{fact}"
        for holder, facts in after.items()
        for fact, value in facts.items()
        if before.get(holder, {}).get(fact, None) != value or fact not in before.get(holder, {})
    ]


def _holders_for(scenario: dict[str, Any], key: str) -> list[str]:
    """'room:*' is every holder whose id starts with 'room:'."""
    ids = [holder["id"] for holder in scenario["holders"]]
    if key.endswith(":*"):
        return [holder for holder in ids if holder.startswith(key[:-1])]
    return [key]


def _apply(scenario: dict[str, Any], state: State, writes: dict[str, dict[str, Any]], typed: set[str]) -> None:
    for key, facts in writes.items():
        for holder in _holders_for(scenario, key):
            for fact, value in facts.items():
                state.setdefault(holder, {})[fact] = value
                typed.add(f"{holder}|{fact}")


def existing_steps(scenario: dict[str, Any]) -> dict[str, Step]:
    """Each measured snapshot, plus the values the spec adds from reading code."""
    flow = scenario["existing"]
    measured = load_measured(flow["measured"])
    steps: dict[str, Step] = {}
    added: dict[str, dict[str, Any]] = {}
    typed: set[str] = set()
    before: State = {}
    for component in flow["components"]:
        where = "scenarios/{}.json existing '{}'".format(scenario["id"], component["id"])
        record = _measured_step(measured, component["id"], where)
        state: State = copy.deepcopy(record["state"])
        for key, facts in component.get("writes", {}).items():
            added.setdefault(key, {}).update(facts)
        _apply(scenario, state, added, typed)
        steps[component["id"]] = Step(state, _diff(before, state), sorted(typed), record["warnings"] + record["errors"])
        before = state
    return steps


def variant_steps(scenario: dict[str, Any], letter: str) -> dict[str, Step]:
    """A variant starts from a measured snapshot and then applies what each of its components writes."""
    flow = scenario["variants"][letter]
    where = "scenarios/{}.json variant {}".format(scenario["id"], letter)
    state: State = {}
    measured: dict[str, Any] | None = None
    if flow.get("start"):
        measured = load_measured(flow["start"]["measured"])
        state = copy.deepcopy(_measured_step(measured, flow["start"]["step"], where)["state"])
        for facts in state.values():
            for fact in flow["start"].get("drop", []):
                facts.pop(fact, None)
    steps: dict[str, Step] = {}
    typed: set[str] = set()
    before: State = {}
    for component in flow["components"]:
        state = copy.deepcopy(state)
        for borrowed in component.get("as_today", []):
            if measured is None:
                raise SpecError("{} '{}' uses as_today, so the variant needs a start.".format(where, component["id"]))
            today: State = _measured_step(measured, borrowed["step"], where)["state"]
            for holder in borrowed.get("holders", list(today)):
                for fact in borrowed["facts"]:
                    if fact in today.get(holder, {}):
                        state.setdefault(holder, {})[fact] = today[holder][fact]
                        typed.discard(f"{holder}|{fact}")
        _apply(scenario, state, component.get("writes", {}), typed)
        steps[component["id"]] = Step(state, _diff(before, state), sorted(typed))
        before = state
    return steps


def flow_steps(scenario: dict[str, Any], flow: str) -> dict[str, Step]:
    return existing_steps(scenario) if flow == "existing" else variant_steps(scenario, flow)


def flow_spec(scenario: dict[str, Any], flow: str) -> dict[str, Any] | None:
    return scenario["existing"] if flow == "existing" else scenario["variants"].get(flow)


# -- Checks ------------------------------------------------------------------------------------------------------------


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _names(items: list[str]) -> str:
    return items[0] if len(items) == 1 else "{} and {}".format(", ".join(items[:-1]), items[-1])


def find_flags(scenario: dict[str, Any], flow: str, facts: dict[str, dict[str, Any]]) -> list[Flag]:
    """What the four checks find in the end state of a flow. A flag is a finding to look at, not an error."""
    components = flow_spec(scenario, flow)["components"]  # type: ignore[index]
    steps = flow_steps(scenario, flow)
    end = steps[components[-1]["id"]].state
    labels = {holder["id"]: holder["label"] for holder in scenario["holders"]}
    kinds = {holder["id"]: holder["kind"] for holder in scenario["holders"]}
    found: list[Flag] = []

    # -- 1. One component writes each fact. The first component only brings the Rooms in.
    writers: dict[str, dict[str, list[str]]] = {}
    for component in components[1:]:
        for key in steps[component["id"]].changed:
            holder, fact = key.split("|")
            if not facts[fact].get("derived") and kinds.get(holder) != "Output":
                writers.setdefault(fact, {}).setdefault(holder, []).append(component["name"])
    twice = {fact: by_holder for fact, by_holder in writers.items() if any(len(w) > 1 for w in by_holder.values())}
    for fact, by_holder in twice.items():
        several = {holder: names for holder, names in by_holder.items() if len(names) > 1}
        names = next(iter(several.values()))
        text = "{} · {} is written by {}.".format(
            facts[fact]["section"] or "Dwelling", facts[fact]["label"], _names(names)
        )
        found.append(Flag("One writer per fact", "flag", text, [f"{holder}|{fact}" for holder in several]))
    if not twice:
        found.append(Flag("One writer per fact", "ok", "Each fact is written by one component."))

    # -- 2. Units, bedrooms and residents have one holder for each Dwelling. Where that is, is the variant's choice.
    dwellings = [holder for holder in end if kinds.get(holder) == "Dwelling"]

    def rooms_of(dwelling: str) -> list[str]:
        name = dwelling.split(":")[1]
        return [h for h, v in end.items() if name in (v.get("dwelling"), v.get("people.ph.dwelling"))]

    def held_in(household: str, holders: list[str]) -> dict[str, list[str]]:
        found_in = {h: [f for f in end.get(h, {}) if facts[f].get("household") == household] for h in holders}
        return {holder: names for holder, names in found_in.items() if names}

    def model_value(household: str, dwelling: str) -> float | None:
        """The count the model holds for one Dwelling: its own if it has one, else added up over its Rooms."""
        held = held_in(household, [dwelling]) or held_in(household, rooms_of(dwelling))
        numbers = [_number(end[holder][fact]) for holder, names in held.items() for fact in names]
        return sum(n for n in numbers if n is not None) if any(n is not None for n in numbers) else None

    segments = [holder for holder in end if kinds.get(holder) == "Segment"]
    for household in ("units", "bedrooms", "residents"):
        label = facts[household]["label"]
        problems, cells = [], []
        for dwelling in dwellings:
            held = held_in(household, [dwelling] + rooms_of(dwelling))
            if len(held) != 1:
                places = _names([f"{kinds[h]} {labels[h]}" for h in held]) if held else "nowhere"
                problems.append(
                    f"for {labels[dwelling]} in {len(held)} places: {places}"
                    if held
                    else f"nowhere for {labels[dwelling]}"
                )
                cells += [f"{holder}|{fact}" for holder, names in held.items() for fact in names]
        also = held_in(household, segments)
        if also and dwellings:
            problems.append("by " + _names([f"{kinds[h]} {labels[h]}" for h in also]) + " as well as by the Dwellings")
            cells += [f"{holder}|{fact}" for holder, names in also.items() for fact in names]
        if not dwellings:
            found.append(Flag("One holder per fact", "n/a", f"{label}: there is no Dwelling."))
        elif problems:
            found.append(Flag("One holder per fact", "flag", f"{label} are held {'; '.join(problems)}.", cells))
        else:
            found.append(Flag("One holder per fact", "ok", f"{label} have one holder for each Dwelling."))

    # -- 3. Every target gets the household that the model holds. EnergyPlus has people at the peak and on average.
    def close(one: float | None, other: float | None) -> bool:
        return one is not None and other is not None and abs(one - other) <= 0.01

    def people_text(peak: float, mean: float, residents: float | None) -> tuple[str, bool]:
        match = "the peak" if close(peak, residents) else "the average" if close(mean, residents) else ""
        text = f"{round(peak, 2):g} at the peak and {round(mean, 2):g} on average"
        return text + (f", so {match} equals the residents" if match else ", and neither equals the residents"), bool(
            match
        )

    for household, sources in (
        ("residents", [("output:METr / WUFI", "residents")]),
        ("bedrooms", [("output:METr / WUFI", "bedrooms")]),
        ("units", [("output:METr / WUFI", "units"), ("output:PHPP", "units")]),
    ):
        values: dict[str, float] = {}
        in_model = [model_value(household, dwelling) for dwelling in dwellings]
        if in_model and all(value is not None for value in in_model):
            values["model"] = sum(value for value in in_model if value is not None)
        for holder, fact in sources:
            number = _number(end.get(holder, {}).get(fact))
            if number is not None:
                values[labels[holder]] = number
        said = ", ".join(f"{name} {round(value, 2):g}" for name, value in values.items()) or "no value to compare"
        agree = len(values) > 1 and max(values.values()) - min(values.values()) <= 0.01
        energyplus = end.get("output:EnergyPlus", {})
        if household == "residents" and _number(energyplus.get("people.design")) is not None:
            text, match = people_text(energyplus["people.design"], energyplus["people.mean"], values.get("model"))
            said, agree = f"{said}. EnergyPlus has {text}", agree and match
        level = "ok" if agree else ("flag" if len(values) > 1 else "n/a")
        found.append(Flag("Targets agree", level, f"{facts[household]['label']}: {said}."))

    # -- 4. The People of a Dwelling's Rooms add up to its residents, at the peak or on average.
    if not dwellings:
        found.append(Flag("People add up to the residents", "n/a", "There is no Dwelling."))
    for dwelling in dwellings:
        rooms = rooms_of(dwelling)
        peak = sum(_number(end[room].get("people.design")) or 0.0 for room in rooms)
        mean = sum(_number(end[room].get("people.mean")) or 0.0 for room in rooms)
        residents = model_value("residents", dwelling)
        text, match = people_text(peak, mean, residents)
        if residents is None:
            found.append(
                Flag("People add up to the residents", "n/a", f"Dwelling {labels[dwelling]} has no resident count.")
            )
        else:
            cells = [] if match else [f"{room}|people.design" for room in rooms]
            text = f"Dwelling {labels[dwelling]}: {residents:g} residents. Its Rooms hold {text}."
            found.append(Flag("People add up to the residents", "ok" if match else "flag", text, cells))
    return found


# -- Build and validate ----------------------------------------------------------------------------------------------------


def validate(scenario: dict[str, Any], facts: dict[str, dict[str, Any]]) -> None:
    """Raise SpecError for a spec the page cannot show."""
    holders = {holder["id"] for holder in scenario["holders"]}
    for flow in ("existing",) + VARIANTS:
        spec = flow_spec(scenario, flow)
        if spec is None:
            continue
        where = "scenarios/{}.json {}".format(scenario["id"], flow)
        seen: list[str] = []
        for component in spec["components"]:
            for pin in component["inputs"]:
                if "from" in pin and pin["from"] not in seen:
                    raise SpecError(
                        "{} '{}' is wired from '{}', which is not an earlier component of this flow. List the "
                        "components from left to right.".format(where, component["id"], pin["from"])
                    )
            seen.append(component["id"])
        for component_id, step in flow_steps(scenario, flow).items():
            for holder, values in step.state.items():
                if holder not in holders:
                    raise SpecError(f"{where} '{component_id}' writes to '{holder}'. Add it to the scenario's holders.")
                for fact in values:
                    if fact not in facts:
                        raise SpecError(f"{where} '{component_id}' writes the fact '{fact}'. Add it to facts.json.")


def build_data() -> dict[str, Any]:
    facts = load_facts()
    scenarios = []
    for scenario in load_scenarios():
        validate(scenario, facts)
        flows: dict[str, Any] = {}
        for flow in ("existing",) + VARIANTS:
            spec = flow_spec(scenario, flow)
            if spec is None:
                flows[flow] = None
                continue
            flows[flow] = {
                "measured": flow == "existing",
                "title": spec.get("title", ""),
                "note": spec.get("note", ""),
                "components": [
                    {key: value for key, value in component.items() if key not in ("writes", "as_today")}
                    for component in spec["components"]
                ],
                "steps": {name: asdict(step) for name, step in flow_steps(scenario, flow).items()},
                "flags": [asdict(flag) for flag in find_flags(scenario, flow, facts)],
            }
        versions = load_measured(scenario["existing"]["measured"])["versions"] if scenario["existing"] else {}
        kept = {key: scenario[key] for key in ("id", "title", "summary", "holders")}
        scenarios.append({**kept, "versions": versions, "flows": flows})
    return {"facts": facts, "scenarios": scenarios}


def build_html() -> str:
    template = (BOARD / "template.html").read_text(encoding="utf-8")
    if template.count(PLACEHOLDER) != 1:
        raise SpecError(f"template.html must hold {PLACEHOLDER} exactly once.")
    data = json.dumps(build_data(), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return template.replace(PLACEHOLDER, data)


def check() -> list[str]:
    """Every problem that stops the board from being trusted. Empty when all is well."""
    try:
        html = build_html()
    except SpecError as error:
        return [str(error)]
    built = BOARD / "board.html"
    if not built.exists() or built.read_text(encoding="utf-8") != html:
        return ["board.html is not current with the specs. Run: python board.py build"]
    return []


# -- Text views ----------------------------------------------------------------------------------------------------------


def show(scenario_id: str, flow: str, component_id: str | None) -> str:
    facts = load_facts()
    scenario = next((s for s in load_scenarios() if s["id"] == scenario_id), None)
    if scenario is None or flow_spec(scenario, flow) is None:
        raise SpecError(f"There is no flow '{flow}' in scenario '{scenario_id}'.")
    components = flow_spec(scenario, flow)["components"]  # type: ignore[index]
    steps = flow_steps(scenario, flow)
    component_id = component_id or components[-1]["id"]
    if component_id not in steps:
        raise SpecError("Flow '{}' has the components: {}.".format(flow, ", ".join(steps)))
    step = steps[component_id]
    name = next(c["name"] for c in components if c["id"] == component_id)
    lines = [
        "{} · {} · after {}".format(scenario["title"], flow, name),
        "* written by this component   ~ typed in the spec",
    ]
    for holder in scenario["holders"]:
        for fact, value in step.state.get(holder["id"], {}).items():
            key = "{}|{}".format(holder["id"], fact)
            marks = ("*" if key in step.changed else " ") + ("~" if key in step.typed else " ")
            section = facts[fact]["section"] or holder["kind"]
            lines.append(
                "{} {:<12} {:<24} {:<20} {}".format(marks, holder["label"], section, facts[fact]["label"], value)
            )
    lines += ["! " + warning for warning in step.warnings]
    return "\n".join(lines)


def flags_text(scenario_id: str | None) -> str:
    facts = load_facts()
    lines: list[str] = []
    for scenario in load_scenarios():
        if scenario_id not in (None, scenario["id"]):
            continue
        for flow in ("existing",) + VARIANTS:
            if flow_spec(scenario, flow) is None:
                continue
            basis = "measured" if flow == "existing" else "as typed, not measured"
            lines.append(f"{scenario['title']} · {flow} · {basis}")
            lines += [f"  {f.level:<5} {f.check}: {f.text}" for f in find_flags(scenario, flow, facts)]
    return "\n".join(lines)


# -- The components of Ladybug Tools that every row shares. They are real on the canvas, so they get no mock.
NOT_MOCKED = ("hb_rooms", "hb_model")


def _mock_row(
    scenario: dict[str, Any], variant: str, origin: list[int], rooms: list[str], prefix: str = ""
) -> dict[str, Any]:
    """A variant as mock components. Pins that come from the Rooms are wired from the 'rooms' objects.

    A component with 'drawn' is not mocked: it names a real component of the row's front, which the variant leaves
    as it is today, and pins wired from it go to that real component.
    """
    spec = scenario["variants"][variant]
    real = {component["id"]: prefix + component["drawn"] for component in spec["components"] if "drawn" in component}
    components = []
    for component in spec["components"]:
        if component["id"] in NOT_MOCKED or component["id"] in real:
            continue
        kept = {
            k: component[k] for k in ("id", "name", "outputs", "note", "decisions", "col", "lane") if k in component
        }
        pins: dict[str, dict[str, Any]] = {}
        for pin in component["inputs"]:
            merged = pins.setdefault(pin["name"], {k: v for k, v in pin.items() if k != "from"})
            if "from" in pin:
                source = [real.get(pin["from"], pin["from"])]
                merged.setdefault("sources", []).extend(rooms if pin["from"] == NOT_MOCKED[0] else source)
        components.append({**kept, "inputs": list(pins.values())})
    tag = f"MOCK {variant} {scenario['id']} · "
    return {"mock": True, "tag": tag, "title": spec["title"], "origin": origin, "components": components}


def _front(drawn: dict[str, Any], prefix: str) -> list[dict[str, Any]]:
    """Copies of the Existing row's 'front', the real components a variant leaves as they are, under new ids.

    With them a variant row stands alone: it has its own solids, Programs and Rooms, and no wire to the Existing row.
    """
    ids = set(drawn["front"])

    def renamed(pin: dict[str, Any]) -> dict[str, Any]:
        pin = dict(pin)
        if pin.get("from") in ids:
            pin["from"] = prefix + pin["from"]
        if "sources" in pin:
            pin["sources"] = [prefix + source if source in ids else source for source in pin["sources"]]
        return pin

    copies = []
    for component in drawn["components"]:
        if component["id"] in ids:
            copy_ = {**component, "id": prefix + component["id"]}
            if "inputs" in component:
                copy_["inputs"] = [renamed(pin) for pin in component["inputs"]]
            copies.append(copy_)
    return copies


def canvas_script(scenario_id: str, variant: str, rooms_from: str | None) -> str:
    """The script for the Rhino MCP tool 'run_python' that draws a scenario on a Grasshopper canvas. See gh_canvas.py.

    With 'rooms_from' (an object id on the canvas) only the variant is drawn, fed by that object. Without it the
    scenario's own Existing row is drawn too, from 'existing.canvas' in its spec.
    """
    scenario = next((s for s in load_scenarios() if s["id"] == scenario_id), None)
    if scenario is None or not scenario["variants"].get(variant):
        raise SpecError(f"There is no variant '{variant}' in scenario '{scenario_id}'.")
    drawn = (scenario["existing"] or {}).get("canvas")
    top = 1600 * (scenario["order"] - 1)
    label = (drawn or {}).get("label")  # -- a title in large text at the top of each row, as the maintainer adds
    if rooms_from:
        plan = {
            "existing_objects": {"rooms": rooms_from},
            "rows": [_mock_row(scenario, variant, [500, top + 900], ["rooms"])],
        }
    elif drawn:
        tag = f"EXISTING {scenario['id']} · "
        left, top = drawn.get("origin", [0, top])
        existing = {
            "mock": False,
            "tag": tag,
            "title": scenario["title"],
            "origin": [left, top],
            "components": drawn["components"],
        }
        below = top + drawn.get("row_height", 1250) + drawn.get("variant_height", 900) * VARIANTS.index(variant)
        if drawn.get("front"):
            prefix = variant.lower() + "_"
            mocks = _mock_row(scenario, variant, [left, below], [prefix + room for room in drawn["rooms"]], prefix)
            mocks["components"] = _front(drawn, prefix) + mocks["components"]
        else:
            mocks = _mock_row(scenario, variant, [left + 500, below], drawn["rooms"])
        if label:
            existing["label"], mocks["label"] = label + " | EXISTING", label + " | PROPOSED " + variant
        plan = {"rows": [existing, mocks]}
    else:
        raise SpecError(
            f"Scenario '{scenario_id}' has no 'existing.canvas'. Give the id of the object that holds the Rooms."
        )
    template = (BOARD / "gh_canvas.py").read_text(encoding="utf-8")
    return template.replace("__PLAN__", json.dumps(plan, ensure_ascii=False))


def main(arguments: list[str]) -> int:
    command = arguments[0] if arguments else "check"
    try:
        if command == "build":
            (BOARD / "board.html").write_text(build_html(), encoding="utf-8")
            print("wrote board.html")
        elif command == "check":
            problems = check()
            print("\n".join(problems) if problems else "ok")
            return 1 if problems else 0
        elif command == "flags":
            print(flags_text(arguments[1] if len(arguments) > 1 else None))
        elif command == "canvas" and len(arguments) in (3, 4):
            print(canvas_script(arguments[1], arguments[2], arguments[3] if len(arguments) == 4 else None))
        elif command == "show" and len(arguments) >= 3:
            print(show(arguments[1], arguments[2], arguments[3] if len(arguments) > 3 else None))
        else:
            print(__doc__)
            return 2
    except SpecError as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
