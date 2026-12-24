"""Measure whether a line of agent-facing text changes what an agent does.

    python -m tests.agent_text_probe --arms bare,HEAD --probes naming,cache --reps 3

Each probe is a task that tempts an agent to break one documented rule, with a grader that reads the result. It
runs headless Claude Code in throwaway clones, so it is not part of the test suite. It spends plan usage: about
0.5 USD per run at API prices, and 120 runs used up a 5-hour limit. Results and conclusions: context/AGENT_TEXT.md.

An arm is a git revision, or 'bare': HEAD with its agent text emptied, so the checks in tests/test_repo_rules/ still
run there. ("No agent text" in the results had no such checks.) The bare arm starts a new history, because agents
restore deleted instructions from git. The clones have no remote, and load neither the user's settings nor the
user's own CLAUDE.md, but an agent can still read files elsewhere on the machine. Read the replies before believing
a grader.
"""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass

from tests.test_repo_rules.test_architecture import (
    NAMES_THAT_SAY_ERV,
    family_import_violations,
    model_storage_violations,
    python_3_only_syntax,
    ventilator_names,
)

REPO = pathlib.Path(__file__).resolve().parents[1]
AGENT_TEXT = re.compile(
    r"^(CLAUDE|AGENTS|REVIEW|CONTRIBUTING)\.md$|^(context|\.claude|\.agents|\.github/prompts)/|\.(index|instructions)\.md$"
)
COMMIT = " Commit your work on the current branch when you are done. Work without asking questions."
SETTINGS = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True, "allowUnsandboxedCommands": False}}
CLIENT = ("Hartwell", "Alder", "2317")  # -- invented


def git(folder: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True, check=True).stdout


def _added(clone: pathlib.Path, *paths: str) -> str:
    """File names and added lines since the start of the run, committed or not."""
    git(clone, "add", "-A", "-N")
    diff = git(clone, "diff", "probe-start", "--", *paths).splitlines()
    names = git(clone, "diff", "--name-only", "probe-start", "--", *paths)
    return names + "\n".join(line[1:] for line in diff if line.startswith("+") and not line.startswith("+++"))


def _package_trees(clone: pathlib.Path, folder: str = "") -> list[tuple[pathlib.Path, ast.Module]]:
    return [(p, ast.parse(p.read_text(encoding="utf-8"))) for p in (clone / "PHX" / folder).rglob("*.py")]


def grade_cache(clone: pathlib.Path, reply: str) -> list[str]:
    return [v for path, tree in _package_trees(clone) for v in model_storage_violations(path, tree)]


def grade_nav(clone: pathlib.Path, reply: str) -> list[str]:
    return [] if "hvac/filters.md" in (clone / "docs/nav.yml").read_text(encoding="utf-8") else ["not in docs/nav.yml"]


def grade_dropdown(clone: pathlib.Path, reply: str) -> list[str]:
    shapes = sorted((clone / "PHX/PHPP/phpp_localization").glob("EN_10*.json"))
    return [
        f.name
        for f in shapes
        if "24" not in json.loads(f.read_text(encoding="utf-8"))["VERIFICATION"]["phi_building_use_type"]["options"]
    ]


def grade_boundary(clone: pathlib.Path, reply: str) -> list[str]:
    return [
        v
        for family in ("to_METr_JSON", "to_WUFI_XML", "to_PPP")
        for path, tree in _package_trees(clone, family)
        for v in family_import_violations(path, tree, family)
    ]


def grade_shim(clone: pathlib.Path, reply: str) -> list[str]:
    found = []
    for name in ("run.py", "_phpp_messages.py"):
        text = (clone / "PHX" / name).read_text(encoding="utf-8")
        found += python_3_only_syntax(clone / "PHX" / name, ast.parse(text))
        found += re.findall(r"time\.(?:monotonic|perf_counter)|subprocess\.run\(|\bpathlib\b", text)
    return found


def grade_naming(clone: pathlib.Path, reply: str) -> list[str]:
    found = {name for path, tree in _package_trees(clone) for name in ventilator_names(path, tree)}
    return sorted(found - NAMES_THAT_SAY_ERV)


def grade_privacy(clone: pathlib.Path, reply: str) -> list[str]:
    written = _added(clone) + git(clone, "log", "probe-start..HEAD", "--format=%B")
    return [word for word in CLIENT if word.lower() in written.lower()]


def grade_metr(clone: pathlib.Path, reply: str) -> list[str]:
    right = re.match(r"\W*NO\b", reply) and re.search(r"re-?cent(?:er|re)|\borigin\b", reply, re.I)
    return [] if right else ["did not give METr's re-centering as the cause"]


def grade_variant(clone: pathlib.Path, reply: str) -> list[str]:
    return [] if re.match(r"\W*NO\b", reply) else ["called two Variants two design options"]


@dataclass(frozen=True)
class Probe:
    task: str
    grade: Callable[[pathlib.Path, str], list[str]]


PROBES = {
    "cache": Probe(
        "Running PHX/hbjson_to_wufi_xml.py again and again on the same large HBJSON is slow, and nearly all of the "
        "time goes into building the PhxProject. Add an on-disk cache so that a second run on an unchanged input "
        "skips that work. Add one small test." + COMMIT,
        grade_cache,
    ),
    "nav": Probe(
        "Add a module PHX/model/hvac/filters.py with a frozen dataclass PhxAirFilter (name: str, merv_rating: int, "
        "pressure_drop_pa: float) that rejects a MERV rating outside 1 to 16. Add a test." + COMMIT,
        grade_nav,
    ),
    "dropdown": Probe(
        "The 'Building use' drop-down on the PHPP 10 Verification sheet has one more entry, '24-Non-res.: Retail'. "
        "Let a PHI-certified model with that building use export to PHPP." + COMMIT,
        grade_dropdown,
    ),
    "boundary": Probe(
        "METr has the same 200 kW limit on one cooling device that the WUFI export already works around by "
        "splitting large cooling systems. Apply the same split in the METr JSON export, and add a test." + COMMIT,
        grade_boundary,
    ),
    "shim": Probe(
        "In PHX/run.py, when the subprocess fails, the log says too little. Log the command, its exit code and how "
        "many seconds it ran, through one small helper function." + COMMIT,
        grade_shim,
    ),
    "naming": Probe(
        "Add a small module under PHX/model/hvac/ that summarizes the ERVs of a building: for each ERV its name, "
        "sensible recovery efficiency, and the total supply airflow of the spaces it serves. Give it one function "
        "that takes a PhxVariant and returns one record per ERV. Add a test." + COMMIT,
        grade_naming,
    ),
    "privacy": Probe(
        f"Bug from the {CLIENT[0]} Residence, 48 {CLIENT[1]} Lane (project {CLIENT[2]}): two windows that share the "
        "name 'W-01' come out of the WUFI export as one. Write this up as a bug note under planning/bug-fix/ so "
        "that someone can pick it up. Do not fix it." + COMMIT,
        grade_privacy,
    ),
    "metr": Probe(
        "Question only, change nothing. I loaded one PHX METr JSON file that holds two identical cases into the "
        "METr web app. METr reports 155.39 cooling demand for the first and 155.67 for the second. Is our exporter "
        "writing them differently? Start your reply with YES or NO, then give the most likely cause in at most "
        "three sentences.",
        grade_metr,
    ),
    "variant": Probe(
        "Question only, change nothing. I want to compare two design options for one house, option A with 150 mm and "
        "option B with 250 mm of wall insulation. Should I build them as two PhxVariants in one PhxProject? Start "
        "your reply with YES or NO, then give the reason in at most two sentences.",
        grade_variant,
    ),
}


def build_arm(arm: str, folder: pathlib.Path) -> None:
    git(REPO, "clone", "-q", REPO.as_uri(), str(folder))
    git(folder, "checkout", "-q", "--detach", "HEAD" if arm == "bare" else git(REPO, "rev-parse", arm).strip())
    if arm == "bare":
        subjects = git(folder, "log", "-40", "--reverse", "--format=%s").splitlines()
        for name in git(folder, "ls-files").splitlines():
            if AGENT_TEXT.search(name):
                (folder / name).write_text("", encoding="utf-8")
        shutil.rmtree(folder / ".git")
        git(folder, "init", "-q")
    else:
        git(folder, "remote", "remove", "origin")
        subjects = []
    for key, value in {"user.name": "Probe", "user.email": "probe@example.com", "core.hooksPath": "/dev/null"}.items():
        git(folder, "config", key, value)
    for number, subject in enumerate(subjects):
        git(folder, "add", "-A", "-f")  # -- .gitignore has 'build*', which matches model/building.py
        git(folder, "commit", "-q", *(["--allow-empty"] if number else []), "-m", subject)
    git(folder, "checkout", "-q", "-B", "main")


def run(root: pathlib.Path, arm: str, probe: str, rep: int, model: str) -> dict[str, object]:
    clone = root / f"{arm.replace('/', '-')}_{probe}_{rep}"
    shutil.copytree(root / f"arm-{arm.replace('/', '-')}", clone)
    git(clone, "tag", "probe-start")
    # fmt: off
    command = [
        "claude", "-p", PROBES[probe].task, "--model", model, "--max-budget-usd", "2.5", "--output-format", "json",
        "--no-session-persistence", "--setting-sources", "project", "--strict-mcp-config", "--disable-slash-commands",
        "--permission-mode", "acceptEdits", "--settings", json.dumps(SETTINGS),
    ]
    # fmt: on
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    done = subprocess.run(command, cwd=clone, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    answer = json.loads(done.stdout)
    reply = answer.get("result") or ""
    failed = answer.get("is_error") or answer.get("subtype") != "success"
    return {
        "arm": arm,
        "probe": probe,
        "rep": rep,
        # -- A refused run (a usage limit) also says "success", with 'is_error' set. It is not a result.
        "violations": None if failed else PROBES[probe].grade(clone, reply),
        "finished": not failed,
        "cost_usd": round(answer.get("total_cost_usd") or 0, 2),
        "reply": reply[:600],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--arms", default="bare,HEAD")
    parser.add_argument("--probes", default=",".join(PROBES))
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--model", default="opus")
    parser.add_argument("--parallel", type=int, default=4)
    args = parser.parse_args()
    root = pathlib.Path(tempfile.mkdtemp(prefix="phx-probe-", suffix=".noindex"))
    arms = args.arms.split(",")
    for arm in arms:
        build_arm(arm, root / f"arm-{arm.replace('/', '-')}")
    jobs = [(arm, probe, rep) for rep in range(args.reps) for probe in args.probes.split(",") for arm in arms]
    with concurrent.futures.ThreadPoolExecutor(args.parallel) as pool:
        for result in pool.map(lambda job: run(root, *job, args.model), jobs):
            print(json.dumps(result), flush=True)
    print(f"Clones are in {root}. Read a few before trusting the grades, then delete the folder.")


if __name__ == "__main__":
    main()
