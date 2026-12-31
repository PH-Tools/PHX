# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright==1.66.1"]
# ///
# -*- Python Version: 3.10 -*-

"""Load METr JSON files into the METr web app, calculate every case, and save what METr reports.

    uv run scripts/metr/metr_web.py model.json                # load, calculate, save
    uv run scripts/metr/metr_web.py model.json --no-calc      # only check that the file loads
    uv run scripts/metr/metr_web.py a.json b.json --out DIR
    uv run scripts/metr/metr_web.py model.json --headed       # manual sign-in or live review

Runs headlessly with a persistent METr profile. If the session expires, only --headed opens a
window for manual sign-in. This script never reads or types credentials.

Exit codes: 0 every file passed, 1 a file failed, 2 bad arguments, 3 nobody signed in.
See 'context/METR.md' section 1 for why this is not done in an agent's own browser.
"""

import argparse
import contextlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time
from collections.abc import Iterator
from typing import Any, Optional, Sequence

URL = "https://metr.c3rro.com"
HOME = pathlib.Path(os.environ.get("PHX_METR_HOME", "~/.phx-metr")).expanduser()
SHADING_BUTTON = "Calculate mean month shading"
SHADING_MESSAGE = "Shading factors are not consistent"
LOAD_QUESTION = re.compile(
    r"\W*store & sync in the cloud\W* is not checked\. last changes could not have been saved\. continue\?\s*", re.I
)
ATTEMPTS = 3
CALC_TIMEOUT_S = 300
KBTU_FT2_PER_KWH_M2 = 0.316998  # -- also Btu/hr-ft2 per W/m2

# -- METr keeps each result in SI, first in a list of chart settings, whatever units the page shows.
RESULTS = {
    "r_HD": ("Heating demand", "kWh/m2yr", "kBtu/ft2yr"),
    "r_CD": ("Cooling demand", "kWh/m2yr", "kBtu/ft2yr"),
    "r_Hl": ("Heating load", "W/m2", "Btu/hr-ft2"),
    "r_Cl": ("Cooling load", "W/m2", "Btu/hr-ft2"),
    "r_Pe": ("Source energy", "kWh/person-yr", None),
    "r_Se": ("Site energy", "kWh/m2yr", "kBtu/ft2yr"),
}


class MetrError(Exception):
    """METr did not do what was asked. Trying again gives the same answer."""


class MetrServerError(MetrError):
    """METr's server did not answer properly. Loading the file again may work."""


class MetrSignInError(MetrError):
    """The profile needs a manual sign-in."""


# -- Pure helpers (tested in 'tests/test_scripts_metr')


def is_load_question(_type: str, _message: str) -> bool:
    """Return True for the one question this script answers OK: METr's 'Store & Sync' prompt on Load."""
    return _type == "confirm" and LOAD_QUESTION.fullmatch(_message) is not None


def signature(_project: dict[str, Any]) -> list[list[Any]]:
    """Return each case's name and polygon count, which METr keeps unchanged on load."""
    return [[case["n"], len(case["geom"]["lPoly"])] for case in _project["lVariant"]]


def headline_results(_record: dict[str, list[float]]) -> dict[str, dict[str, Any]]:
    """Return METr's six main results by name, in SI and (where it differs) IP."""
    results: dict[str, dict[str, Any]] = {}
    for key, (name, si_unit, ip_unit) in RESULTS.items():
        value = _record[key][0]
        results[name] = {"si": value, "si_unit": si_unit}
        if ip_unit:
            ip_value = None if value is None else round(value * KBTU_FT2_PER_KWH_M2, 2)
            results[name].update({"ip": ip_value, "ip_unit": ip_unit})
    return results


def would_be_committed(_path: pathlib.Path) -> bool:
    """Return True unless git says the folder is ignored or outside any checkout."""
    folder = _path
    while not folder.is_dir():
        folder = folder.parent
    # -- The slash lets a folder-only rule such as '_private/' match before the folder exists.
    command = ["git", "-C", str(folder), "check-ignore", "-q", f"{_path}/"]
    done = subprocess.run(command, capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"})
    return not (done.returncode == 0 or "not a git repository" in done.stderr)


def new_folder(_out: pathlib.Path, _name: str) -> pathlib.Path:
    """Create and return a folder that did not exist before, named by time and model."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for suffix in ("", *(f"-{n}" for n in range(2, 100))):
        folder = _out / f"{stamp}{suffix}_{_name}"
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            continue
    raise FileExistsError(f"Could not make a new folder in {_out}")


def panel_text(_body: str) -> str:
    """Return the page text from the Status heading on, or all of it if there is no such heading."""
    heading = re.search(r"^Status\s*$", _body, re.M)
    return _body[heading.start() if heading else 0 :].strip()


# -- Browser steps


def log(*_items: Any) -> None:
    print(time.strftime("%H:%M:%S"), *_items, flush=True)


def find_chromium(_default: str) -> str:
    """Return Playwright's own Chromium, or the newest one another Playwright version installed."""
    if pathlib.Path(_default).exists():
        return _default
    cache = pathlib.Path("~/Library/Caches/ms-playwright").expanduser()
    found = [p for p in cache.glob("chromium-*/chrome-mac*/*.app/Contents/MacOS/*") if p.is_file()]
    if not found:
        raise SystemExit("No Chromium found. Run: uvx playwright@1.66.1 install chromium")
    return str(max(found, key=lambda p: int(p.relative_to(cache).parts[0].split("-")[1])))


def status_text(_page: Any) -> str:
    """Return the text of the Status and Results panels."""
    return panel_text(_page.inner_text("body"))


def wait_for_sign_in(_page: Any, _seconds: int = 0) -> bool:
    log_out = _page.get_by_text(re.compile(r"^\s*log\s*out\s*$", re.I)).first
    try:
        log_out.wait_for(state="visible", timeout=15_000)
        return True
    except Exception:
        if _seconds <= 0:
            return False
        log(f"SIGN IN NEEDED: sign in to METr in the Chromium window that just opened ({_seconds} s).")
    try:
        log_out.wait_for(state="visible", timeout=_seconds * 1000)
        return True
    except Exception:
        return False


def open_file(_page: Any, _path: pathlib.Path, _alerts: list[str]) -> None:
    """Load one file through Project > Locally > Load and check METr holds it."""

    def on_dialog(dialog: Any) -> None:
        if is_load_question(dialog.type, dialog.message):
            dialog.accept()
            return
        _alerts.append(f"{dialog.type}: {dialog.message}")
        dialog.dismiss()

    expected = signature(json.loads(_path.read_text(encoding="utf-8")))
    _page.on("dialog", on_dialog)
    _page.goto(URL)
    _page.wait_for_function("() => window._c3r_ && _c3r_.projectJSON", timeout=60_000)
    _page.wait_for_timeout(4000)
    # -- METr replaces this object when it has read a file, so a new object proves the load happened.
    _page.evaluate("() => { window.phxBeforeLoad = _c3r_.projectJSON }")
    _page.get_by_role("button", name="Project", exact=True).first.click()
    _page.get_by_text("Locally", exact=True).hover()
    with _page.expect_file_chooser(timeout=20_000) as chooser:
        _page.get_by_text(re.compile(r"^\s*Load\s*$")).locator("visible=true").first.click()
    chooser.value.set_files(str(_path))

    loaded = None
    for _ in range(60):
        loaded = _page.evaluate(
            "() => { try { return _c3r_.projectJSON !== window.phxBeforeLoad"
            " && _c3r_.projectJSON.lVariant.map(v => [v.n, v.geom.lPoly.length]) }"
            " catch (e) { return null } }"
        )
        if loaded == expected:
            return
        _page.wait_for_timeout(1000)
    raise MetrError(f"METr did not load the file. Expected cases {expected}, METr holds {loaded}. {_alerts}")


def select_case(_page: Any, _number: int) -> None:
    """Select a case in the 'Cases/Variants' table, by its row position."""
    node = _page.get_by_text(re.compile(r"^Case \d+/\d+")).first.bounding_box()
    _page.mouse.click(node["x"] + 15, node["y"] + node["height"] / 2)
    _page.wait_for_timeout(1500)
    title = _page.get_by_text("Cases/Variants").first.bounding_box()
    _page.mouse.click(title["x"] + 10, title["y"] + title["height"] / 2 + 60 + 24 * (_number - 1))
    _page.wait_for_timeout(4000)
    selected = _page.evaluate("() => _c3r_.projectJSON.idVar")
    if selected != _number:
        raise MetrError(
            f"Could not select case {_number}: METr is on case {selected}. Check 'select_case' row offsets."
        )


def calculate(_page: Any, _number: int, _alerts: list[str]) -> dict[str, list[float]]:
    """Calculate the selected case and return the results record METr writes for it."""
    record = f"_c3r_.projectJSON.lVariant[{_number - 1}].PHIUS.lCase[0]"
    # -- A file saved by METr can carry old results. Without them, a record can only come from this run.
    _page.evaluate(f"() => {{ delete {record}.SR }}")
    _alerts.clear()

    check = _page.get_by_role("button", name="Check data")
    if check.is_enabled():
        check.click()
        _page.wait_for_timeout(12_000)
    button, clicked = _page.get_by_text(SHADING_BUTTON).first, False

    last, unchanged, start = "", 0, time.time()
    while time.time() - start < CALC_TIMEOUT_S:
        if _alerts:
            raise MetrServerError(f"METr showed a message instead of results: {_alerts[0][:200]}")
        # -- On a large model the button can appear late.
        if not clicked and button.is_visible():
            button.click()
            clicked, unchanged = True, 0
            _page.wait_for_timeout(2000)
        selected = _page.evaluate("() => _c3r_.projectJSON.idVar")
        if selected != _number:
            raise MetrError(f"METr moved to case {selected} while calculating case {_number}. Leave its window alone.")
        text = status_text(_page)
        unchanged = unchanged + 1 if text == last else 0
        last = text
        if unchanged >= 6 and SHADING_MESSAGE not in text:
            results = _page.evaluate(f"() => {record}.SR || null")
            if results:
                return results
            if "Error(s)" in text:
                raise MetrError(f"METr reports errors in the model:\n{text.split('Results')[0].strip()}")
        _page.wait_for_timeout(1500)
    raise MetrServerError(f"No results after {CALC_TIMEOUT_S} s. Status panel:\n{last[:800]}")


def save(_page: Any, _folder: pathlib.Path, _name: str) -> None:
    (_folder / f"{_name}_status.txt").write_text(status_text(_page), encoding="utf-8")
    _page.screenshot(path=str(_folder / f"{_name}.png"))


def run_file(_context: Any, _path: pathlib.Path, _folder: pathlib.Path, _calculate: bool, _pause_s: int) -> None:
    """Load one file, calculate each case, and save the status text, screenshots, results and METr's model."""
    alerts: list[str] = []
    page = _context.new_page()
    try:
        open_file(page, _path, alerts)
        cases = [name for name, _ in signature(page.evaluate("() => _c3r_.projectJSON"))]
        log("LOADED", _path.name, "cases:", cases)
        save(page, _folder, "loaded")
        if not _calculate:
            return

        # -- Calculating right after a load sometimes gets an empty answer from the server.
        page.wait_for_timeout(_pause_s * 1000)
        summary = []
        for number, name in enumerate(cases, start=1):
            # -- A file saved by METr opens on the case that was selected then, not always case 1.
            if page.evaluate("() => _c3r_.projectJSON.idVar") != number:
                select_case(page, number)
            results = headline_results(calculate(page, number, alerts))
            save(page, _folder, f"case{number}")
            summary.append({"case": number, "name": name, "results": results})
            log(f"CASE {number} {name}:", ", ".join(f"{k} {v['si']} {v['si_unit']}" for k, v in results.items()))
        (_folder / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        model = page.evaluate("() => JSON.stringify(_c3r_.projectJSON)")
        (_folder / "projectJSON.json").write_text(model, encoding="utf-8")
    except Exception:
        with contextlib.suppress(Exception):  # -- the first error is the one to report
            save(page, _folder, "failed")
        raise
    finally:
        page.close()


def run_with_retries(_context: Any, _path: pathlib.Path, _out: pathlib.Path, _calculate: bool) -> bool:
    """Run one file, again if METr's server fails. Every attempt saves in a new folder, so nothing is overwritten."""
    for attempt in range(1, ATTEMPTS + 1):
        folder = new_folder(_out, _path.stem)
        try:
            run_file(_context, _path, folder, _calculate, _pause_s=12 * attempt)
            log("OK", _path.name, "saved in", folder)
            return True
        except MetrServerError as e:
            log(f"FAILED attempt {attempt} of {ATTEMPTS},", _path.name, "saved in", folder, "\n", e)
        except Exception as e:
            log("FAILED", _path.name, "saved in", folder, "\n", e)
            return False
    return False


def parse_args(_argv: Optional[Sequence[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load METr JSON files into METr, calculate, and save the results.")
    parser.add_argument("files", nargs="+", type=pathlib.Path, help="METr JSON files")
    parser.add_argument("--out", type=pathlib.Path, default=HOME / "results", help="folder for the results")
    parser.add_argument("--no-calc", action="store_true", help="only check that each file loads")
    parser.add_argument("--headed", action="store_true", help="show Chromium for manual sign-in or live review")
    parser.add_argument(
        "--sign-in-wait", type=int, default=300, metavar="S", help="seconds for manual sign-in with --headed"
    )
    args = parser.parse_args(_argv)

    args.files = [f.expanduser().resolve() for f in args.files]
    args.out = args.out.expanduser().resolve()
    for file in args.files:
        if not file.is_file():
            parser.error(f"no such file: {file}")
        try:
            signature(json.loads(file.read_text(encoding="utf-8")))
        except (ValueError, KeyError, TypeError) as e:
            parser.error(f"not a METr JSON file: {file} ({type(e).__name__}: {e})")
    if would_be_committed(HOME.resolve()):
        parser.error(
            f"{HOME} holds a signed-in browser and git would track it. Point PHX_METR_HOME outside the checkout."
        )
    if would_be_committed(args.out):
        parser.error(f"git would track the results in {args.out}. Use a folder outside the checkout, or '_private/'.")
    return args


@contextlib.contextmanager
def browser_session(*, headed: bool = False, sign_in_wait: int = 300) -> Iterator[Any]:
    """Yield a signed-in Playwright context with exclusive use of the METr profile."""
    import fcntl  # -- not on Windows, where the tests still import this module

    from playwright.sync_api import sync_playwright

    if would_be_committed(HOME.resolve()):
        raise MetrError("Point PHX_METR_HOME outside the checkout to protect the signed-in browser profile.")
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(HOME / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise MetrError("Another METr run is using this browser profile. Try again when it has finished.")
        with sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(
                str(HOME / "browser-profile"),
                headless=not headed,
                executable_path=find_chromium(pw.chromium.executable_path),
                viewport={"width": 1500, "height": 950},
            )
            try:
                context.pages[0].goto(URL)
                if not wait_for_sign_in(context.pages[0], sign_in_wait if headed else 0):
                    raise MetrSignInError("SIGN IN NEEDED: confirm with the user before opening --headed for sign-in.")
                yield context
            finally:
                context.close()


def main(_argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(_argv)
    try:
        with browser_session(headed=args.headed, sign_in_wait=args.sign_in_wait) as context:
            passed = [run_with_retries(context, f, args.out, not args.no_calc) for f in args.files]
    except MetrSignInError as e:
        log(e)
        return 3
    except MetrError as e:
        log(e)
        return 1
    return 0 if all(passed) else 1


if __name__ == "__main__":
    sys.exit(main())
