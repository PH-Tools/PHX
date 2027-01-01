"""The design board: the Grasshopper components of a scenario, and the data model after each one.

    python board.py check                               the specs are well formed and board.html is current
    python board.py build                               write board.html from the specs and the measurements
    python board.py flags [scenario]                    what the checks find in each flow
    python board.py show <scenario> <flow> [component]  the data model after a component, as text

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

    # -- 2. Units, bedrooms and residents are held by the Dwelling and nowhere else.
    for household in ("units", "bedrooms", "residents"):
        held: dict[str, list[str]] = {}
        for holder, values in end.items():
            for fact, value in values.items():
                if facts[fact].get("household") == household and kinds.get(holder) != "Output" and value:
                    held.setdefault(kinds[holder], []).append(f"{holder}|{fact}")
        elsewhere = [key for kind, keys in held.items() if kind != "Dwelling" for key in keys]
        label = facts[household]["label"]
        if elsewhere:
            where = _names(sorted({"{} {}".format(kinds[k.split("|")[0]], labels[k.split("|")[0]]) for k in elsewhere}))
            also = " as well as the Dwelling" if "Dwelling" in held else ", and the Dwelling does not hold them"
            found.append(Flag("Household on the Dwelling", "flag", f"{label} are held by {where}{also}.", elsewhere))
        elif "Dwelling" not in held:
            found.append(Flag("Household on the Dwelling", "flag", f"{label} are held nowhere."))
        else:
            found.append(Flag("Household on the Dwelling", "ok", f"{label} are held by the Dwelling only."))

    # -- 3. Every target gets the same household.
    dwellings = [holder for holder in end if kinds.get(holder) == "Dwelling"]
    for household, sources in (
        ("residents", [("output:EnergyPlus", "people.design"), ("output:METr / WUFI", "residents")]),
        ("bedrooms", [("output:METr / WUFI", "bedrooms")]),
        ("units", [("output:METr / WUFI", "units"), ("output:PHPP", "units")]),
    ):
        values: dict[str, float] = {}
        if all(_number(end[d].get(household)) is not None for d in dwellings) and dwellings:
            values["Dwelling"] = sum(float(end[d][household]) for d in dwellings)
        for holder, fact in sources:
            number = _number(end.get(holder, {}).get(fact))
            if number is not None:
                values[labels[holder]] = number
        said = ", ".join(f"{name} {round(value, 2):g}" for name, value in values.items())
        agree = len(values) > 1 and max(values.values()) - min(values.values()) <= 0.01
        level = "ok" if agree else ("flag" if len(values) > 1 else "n/a")
        found.append(
            Flag("Targets agree", level, "{}: {}.".format(facts[household]["label"], said or "no value to compare"))
        )

    # -- 4. The People of a Dwelling's Rooms add up to its residents.
    for dwelling in dwellings:
        name = dwelling.split(":")[1]
        rooms = [h for h, v in end.items() if name in (v.get("dwelling"), v.get("people.ph.dwelling"))]
        people = sum(float(end[room].get("people.design", 0.0)) for room in rooms)
        residents = _number(end[dwelling].get("residents"))
        if residents is None:
            text = f"{labels[dwelling]} holds no resident count to compare with the {round(people, 2):g} design people of its Rooms."
            found.append(Flag("Rooms add up to the Dwelling", "n/a", text))
        else:
            level = "ok" if abs(people - residents) <= 0.01 else "flag"
            text = f"{labels[dwelling]}: {residents:g} residents, and {round(people, 2):g} design people in its {len(rooms)} Rooms."
            found.append(Flag("Rooms add up to the Dwelling", level, text))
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
            lines.append("{} · {}".format(scenario["title"], flow))
            lines += [f"  {f.level:<5} {f.check}: {f.text}" for f in find_flags(scenario, flow, facts)]
    return "\n".join(lines)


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
