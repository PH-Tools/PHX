# -*- Python Version: 3.10 -*-

"""One PHPP export at a time, and Excel's calculation setting after an export that was killed.

See: https://github.com/PH-Tools/PHX/issues/419
"""

import json
import os
import subprocess
import sys

import pytest

from PHX import _phpp_export_guard, hbjson_to_phpp
from PHX._phpp_messages import ERROR, REMARK, WARNING, parse_messages
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.test_io_u_values_capacity import REPLAY_DIR, _single_zone_export
from tests.test_xl_replay.fake_xl_framework import FakeApp

STARTED = 1_800_000_000.25


@pytest.fixture
def folder(monkeypatch, tmp_path):
    monkeypatch.setattr(_phpp_export_guard, "_folder", lambda: tmp_path / "PHX")
    return tmp_path / "PHX"


@pytest.fixture
def excel(monkeypatch) -> FakeApp:
    """The settings of one Excel, which outlive each export and its workbook."""
    monkeypatch.setattr(FakeApp, "pid", 4711, raising=False)
    monkeypatch.setattr(_phpp_export_guard, "_start_time", lambda _: STARTED)
    settings = {"calculation": "automatic", "screen_updating": True, "display_alerts": True}
    for name in settings:
        monkeypatch.setattr(
            FakeApp,
            name,
            property(lambda _, n=name: settings[n], lambda _, value, n=name: settings.update({n: value})),
            raising=False,
        )
    fake_app = FakeApp.__new__(FakeApp)
    return fake_app


@pytest.fixture
def export(monkeypatch, capsys, folder, excel):
    """Run the command-line export into a new workbook of that Excel. Returns (exit code, messages, stderr, written)."""

    def _export(kill: bool = False):
        found = excel.calculation, excel.screen_updating, excel.display_alerts
        fake_xl, _, _ = _single_zone_export(1)  # -- A new 'FakeApp' sets its own defaults
        excel.calculation, excel.screen_updating, excel.display_alerts = found
        monkeypatch.setitem(sys.modules, "xlwings", fake_xl)
        with monkeypatch.context() as patch:
            if kill:  # -- Nothing puts the settings back
                patch.setattr(PHPPConnection, "write_project_ventilators", lambda *_, **__: 1 / 0)
                patch.setattr(XLConnection, "_leave_silent_mode", lambda *_: {})
            exit_code = hbjson_to_phpp.main(["hbjson_to_phpp.py", str(REPLAY_DIR / "Single_Zone.hbjson"), "False"])
        captured = capsys.readouterr()
        return exit_code, parse_messages(captured.out), captured.err, fake_xl.written_state()

    return _export


def _texts(_messages, _level: str) -> list[str]:
    return [text for level, text in _messages if level == _level]


# -----------------------------------------------------------------------------
# -- One export at a time


def test_a_second_export_is_refused_until_the_process_of_the_first_has_ended(monkeypatch, export, folder) -> None:
    code = (
        "import pathlib, sys, time; from PHX import _phpp_export_guard as guard\n"
        "guard._folder = lambda: pathlib.Path(sys.argv[1])\n"
        "with guard.one_export_at_a_time(print): print('locked', flush=True); time.sleep(60)"
    )
    first = subprocess.Popen([sys.executable, "-c", code, str(folder)], stdout=subprocess.PIPE)
    try:
        assert first.stdout.readline().strip() == b"locked"

        with monkeypatch.context() as patch:  # -- Refused at once, and not after the conversion of the model
            patch.setattr(hbjson_to_phpp.read_HBJSON_file, "read_hb_json_from_file", lambda _: pytest.fail("Read."))
            exit_code, messages, stderr, written = export()

        [text] = _texts(messages, ERROR)
        assert exit_code == 1 and stderr == "" and written == {}
        assert text.startswith("Another PHPP export is still running")
        assert text.endswith("Nothing was written to the workbook.")
    finally:
        first.kill()
        first.communicate()

    # -- The file is still there, but its lock ended with the process.
    assert (folder / "export.lock").exists()
    assert export()[0] == 0


def test_an_export_without_a_place_for_the_lock_goes_on_with_a_warning(export, folder) -> None:
    folder.write_text("A file where the folder should be.")

    exit_code, messages, _, written = export()

    assert exit_code == 0 and written
    assert any("could not check if another PHPP export is running" in text for text in _texts(messages, WARNING))


def test_the_export_can_be_imported_and_used_without_processes_or_locks(tmp_path) -> None:
    # -- As in Pyodide, which has none of these modules.
    code = """
import pathlib, subprocess, sys  # -- 'subprocess' needs 'msvcrt' on Windows
for name in ("fcntl", "msvcrt", "psutil", "win32api", "win32process"):
    sys.modules[name] = None
from types import SimpleNamespace
from PHX import _phpp_export_guard as guard, hbjson_to_phpp
guard._folder = lambda: pathlib.Path(sys.argv[1])
warnings = []
with guard.one_export_at_a_time(warnings.append):
    with guard.calculation_on_record(SimpleNamespace(pid=1, calculation="manual")) as settings:
        print(len(warnings), *settings)
"""
    result = subprocess.run([sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True)

    assert result.stdout.strip().endswith("1 manual manual"), result.stderr


# -----------------------------------------------------------------------------
# -- The calculation setting


@pytest.mark.parametrize("chosen", ["automatic", "semiautomatic", "manual"])
def test_the_next_export_puts_back_what_a_killed_one_had_found(export, excel, folder, chosen: str) -> None:
    excel.calculation = chosen
    assert export(kill=True)[0] == 1
    assert export(kill=True)[0] == 1  # -- Also after a second one is killed
    assert (excel.calculation, excel.screen_updating) == ("manual", False)

    exit_code, messages, _, _ = export()

    assert exit_code == 0
    assert (excel.calculation, excel.screen_updating, excel.display_alerts) == (chosen, True, True)
    remarks = [text for text in _texts(messages, REMARK) if "an earlier PHPP export" in text]
    assert len(remarks) == (0 if chosen == "manual" else 1)
    assert [path.name for path in folder.iterdir()] == ["export.lock"]


def test_a_setting_that_somebody_changed_since_is_kept(export, excel) -> None:
    export(kill=True)
    excel.calculation = "semiautomatic"

    export()

    assert excel.calculation == "semiautomatic"


@pytest.mark.parametrize(
    "record",
    [
        json.dumps({"pid": 4711, "started": STARTED - 60, "calculation": "automatic"}),
        json.dumps({"pid": 4712, "started": STARTED, "calculation": "automatic"}),
        json.dumps({"pid": 4711, "started": STARTED, "calculation": "fast"}),
        json.dumps({"pid": 4711, "started": "today", "calculation": "automatic"}),
        json.dumps({"pid": 4711, "started": STARTED, "calculation": ["automatic"]}),
        json.dumps({"pid": 4711, "started": 10**350, "calculation": "automatic"}),
        "[" * 2000 + "]" * 2000,
        "[]",
        '{"pid": 47',
        b"\xff\xfe",
    ],
    ids=[
        "another_start",
        "another_process",
        "unknown",
        "no_time",
        "no_text",
        "too_large",
        "too_deep",
        "no_record",
        "half",
        "no_utf8",
    ],
)
def test_a_record_of_another_excel_or_a_damaged_one_changes_nothing(export, excel, folder, record) -> None:
    folder.mkdir()
    (folder / "excel-4711.json").write_bytes(record if isinstance(record, bytes) else record.encode())
    excel.calculation = "manual"

    exit_code, messages, _, _ = export()

    assert exit_code == 0 and excel.calculation == "manual"
    assert not any("earlier PHPP export" in text for _, text in messages)
    assert not (folder / "excel-4711.json").exists()


def test_the_record_stays_if_excel_does_not_take_its_setting_back(export, excel, folder, monkeypatch) -> None:
    monkeypatch.setattr(XLConnection, "_leave_silent_mode", lambda *_: {"calculation": OSError("Excel is busy.")})

    export()

    assert json.loads((folder / "excel-4711.json").read_text())["calculation"] == "automatic"


def test_a_finished_export_leaves_no_usable_record(export, excel, folder, monkeypatch) -> None:
    # -- As when a virus scanner on Windows holds the file.
    monkeypatch.setattr(_phpp_export_guard.pathlib.Path, "unlink", lambda *_, **__: (_ for _ in ()).throw(OSError()))
    export()
    excel.calculation = "manual"

    export()

    assert excel.calculation == "manual"


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="xlwings installs nothing to read it with")
def test_a_process_has_a_start_time() -> None:
    assert _phpp_export_guard._start_time(os.getpid()) == _phpp_export_guard._start_time(os.getpid()) > 0
