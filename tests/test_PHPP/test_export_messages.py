# -*- Python Version: 3.10 -*-

"""Messages of the PHPP export, from the export process to 'PHX.run'.

See: https://github.com/PH-Tools/PHX/issues/62
"""

import io
import json
import logging
import os
import signal
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest
from honeybee_ph.bldg_segment import BldgSegment

from PHX import hbjson_to_phpp, run
from PHX._phpp_messages import CHECK_CALCULATION, ERROR, WARNING, format_message, parse_messages
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_exceptions import UValuesCapacityException, VentilatorCapacityException
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.test_io_u_values_capacity import REPLAY_DIR, _single_zone_export
from tests.test_xl_replay.fake_xl_framework import FakeApp, FakeXLFramework

# -----------------------------------------------------------------------------
# -- The marked lines


def test_a_message_is_one_ascii_line_and_reads_back_the_same() -> None:
    text = "First line: 0.15 W/m²K\nSecond 'line' {with} \"marks\"\r\n\u2028third"

    line = format_message(WARNING, f"\n{text}\n")

    assert line.isascii() and len(line.splitlines()) == 1
    assert parse_messages(f"Reading: A1\r\n{line}\r\nWriting: B2") == [(WARNING, text)]


def test_only_marked_lines_are_messages_and_a_damaged_one_is_kept() -> None:
    stdout = 'Reading: Areas PHX-MESSAGE {}\nPHX-MESSAGE {"level": "warn\n' + format_message(ERROR, "Stop.")

    assert parse_messages(stdout) == [(WARNING, '{"level": "warn'), (ERROR, "Stop.")]


@pytest.mark.parametrize("with_sink", [False, True])
def test_a_warning_goes_to_its_own_sink_or_else_to_output(with_sink: bool) -> None:
    output: list[str] = []
    warnings: list[str] = []
    connection = XLConnection(
        FakeXLFramework(["Areas"], {}), output.append, warn=warnings.append if with_sink else None
    )
    output.clear()

    connection.warn("\nLook here.\n")

    assert (output, warnings) == (([], ["\nLook here.\n"]) if with_sink else (["\nLook here.\n"], []))


# -----------------------------------------------------------------------------
# -- 'PHX.run', with a real child process


def _run_child(_code: str) -> tuple[str, str]:
    return run._run_phpp_export([sys.executable, "-c", _code])


def test_text_on_stderr_is_not_a_failure() -> None:
    stdout, stderr = _run_child("import logging; print('done'); logging.warning('No people found on any rooms.')")

    assert stdout.strip() == "done"
    assert "No people found" in stderr


def test_a_failed_export_raises_its_own_message_and_keeps_the_output() -> None:
    lines = [format_message(WARNING, "Too long."), format_message(ERROR, "61 Assemblies, room for 60.")]

    with pytest.raises(run.PHPPExportError) as error:
        _run_child(f"import sys; print({chr(10).join(lines)!r}); print('Traceback', file=sys.stderr); sys.exit(1)")

    assert str(error.value) == "61 Assemblies, room for 60."
    assert parse_messages(error.value.stdout) == [(WARNING, "Too long."), (ERROR, "61 Assemblies, room for 60.")]
    assert run.read_phpp_messages(error.value.stdout) == parse_messages(error.value.stdout)


def test_text_that_a_windows_console_cannot_print_does_not_fail_the_export(monkeypatch) -> None:
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))

    stdout, _ = _run_child("print('Writing: \\u03bb = 0.035 W/mK \\u2192 A1')")

    assert stdout.strip() == "Writing: \u03bb = 0.035 W/mK \u2192 A1"


def test_an_export_that_dies_without_a_message_raises_the_end_of_stderr() -> None:
    with pytest.raises(
        run.PHPPExportError, match=r"exit code 3\. Please check the workbook(.|\n)*Formulas(.|\n)*disk is full"
    ):
        _run_child("import sys; print('disk is full', file=sys.stderr); sys.exit(3)")


def test_the_exit_code_is_read_as_ironpython_gives_it_on_macos(monkeypatch) -> None:
    # -- There 'returncode' is always None, and only 'wait' returns the exit code. Output is text, not bytes.
    process = SimpleNamespace(returncode=None, communicate=lambda: ("done\n", ""), wait=lambda: 0)
    monkeypatch.setattr(run.subprocess, "Popen", lambda *_, **__: process)

    assert run._run_phpp_export(["python"]) == ("done\n", "")

    process.wait = lambda: 1
    with pytest.raises(run.PHPPExportError, match="exit code 1"):
        run._run_phpp_export(["python"])


# -----------------------------------------------------------------------------
# -- The command-line export


@pytest.fixture
def export(monkeypatch, capsys):
    """Run the command-line export of the replay model. Returns (exit code, messages, stderr, workbook)."""
    fake_xl, _, _ = _single_zone_export(1)
    monkeypatch.setitem(sys.modules, "xlwings", fake_xl)

    def _export():
        handlers = list(logging.getLogger().handlers)
        exit_code = hbjson_to_phpp.main(["hbjson_to_phpp.py", str(REPLAY_DIR / "Single_Zone.hbjson"), "False"])
        assert logging.getLogger().handlers == handlers
        captured = capsys.readouterr()
        return exit_code, parse_messages(captured.out), captured.err, fake_xl

    return _export


def _raise(_error: Exception):
    def _raiser(*_, **__) -> None:
        raise _error

    return _raiser


def _is_protected(_fake_xl: FakeXLFramework) -> set[bool]:
    return {sheet.protected for sheet in _fake_xl.books.active.sheets}


def test_a_complete_export_passes_on_the_warnings_of_both_kinds(monkeypatch, export) -> None:
    convert = hbjson_to_phpp.create_project.convert_hb_model_to_PhxProject

    def _convert(*args, **kwargs):
        logging.getLogger("PHX.from_HBJSON.cleanup").warning("No people found on any rooms.")
        return convert(*args, **kwargs)

    monkeypatch.setattr(hbjson_to_phpp.create_project, "convert_hb_model_to_PhxProject", _convert)
    monkeypatch.setattr(PHPPConnection, "write_project_volume", lambda self, _: self.xl.warn("\nToo long.\n"))

    exit_code, messages, stderr, fake_xl = export()

    assert exit_code == 0
    assert (WARNING, "No people found on any rooms.") in messages and (WARNING, "Too long.") in messages
    assert ERROR not in {level for level, _ in messages}
    assert stderr == ""
    assert fake_xl.written_state() and _is_protected(fake_xl) == {False}
    # -- Older components look for this name on stdout.
    assert any(text.startswith("PHPPVersionWarning:") for _, text in messages)


def test_a_refused_project_leaves_the_values_and_the_sheet_protection(monkeypatch, export) -> None:
    monkeypatch.setattr(
        PHPPConnection, "check_project_constructions", _raise(UValuesCapacityException("U-Values", 61, 60))
    )

    exit_code, messages, stderr, fake_xl = export()

    [text] = [text for level, text in messages if level == ERROR]
    assert exit_code == 1
    assert text.startswith("This project has 61 Assemblies")
    assert text.endswith("Nothing was written to the workbook.")
    assert stderr == ""
    assert fake_xl.written_state() == {} and _is_protected(fake_xl) == {True}


@pytest.fixture
def calculation_log(monkeypatch) -> list[str]:
    """Every calculation setting made and every recalculation, in a workbook that starts in manual mode."""
    log: list[str] = []
    init, calculate = FakeApp.__init__, FakeApp.calculate

    def _init(self, _book) -> None:
        init(self, _book)
        self.calculation = "manual"
        log.clear()

    def _setattr(self, _name, _value) -> None:
        object.__setattr__(self, _name, _value)
        if _name == "calculation":
            log.append(_value)

    def _calculate(self) -> None:
        log.append("calculate")
        calculate(self)

    monkeypatch.setattr(FakeApp, "__init__", _init)
    monkeypatch.setattr(FakeApp, "__setattr__", _setattr)
    monkeypatch.setattr(FakeApp, "calculate", _calculate)
    return log


def test_a_refused_project_never_touches_the_calculation_setting(monkeypatch, calculation_log, export) -> None:
    # -- Not even to put it back: in automatic mode, that alone can make Excel recalculate.
    monkeypatch.setattr(
        PHPPConnection, "check_project_constructions", _raise(UValuesCapacityException("U-Values", 61, 60))
    )

    exit_code, _, _, fake_xl = export()

    assert exit_code == 1
    assert calculation_log == []
    assert fake_xl.books.active.app.screen_updating


@pytest.mark.parametrize("stops_part_way", [False, True])
def test_an_export_that_writes_leaves_manual_mode_on_and_recalculates(
    monkeypatch, calculation_log, export, stops_part_way
) -> None:
    if stops_part_way:
        monkeypatch.setattr(PHPPConnection, "write_project_ventilators", _raise(ValueError("Stop.")))

    exit_code, _, _, fake_xl = export()

    assert exit_code == int(stops_part_way)
    assert calculation_log[0] == "manual" and calculation_log[-2:] == ["manual", "calculate"]
    assert fake_xl.books.active.app.screen_updating


def test_an_unexpected_error_before_the_first_write_keeps_its_traceback(monkeypatch, export) -> None:
    monkeypatch.setattr(hbjson_to_phpp.read_HBJSON_file, "read_hb_json_from_file", _raise(KeyError("rooms")))

    exit_code, messages, stderr, fake_xl = export()

    assert (exit_code, messages) == (1, [(ERROR, "KeyError: 'rooms'\nNothing was written to the workbook.")])
    assert "Traceback" in stderr
    assert fake_xl.written_state() == {}


def _not_certified(_hbjson: dict) -> None:
    _hbjson["properties"]["ph"]["bldg_segments"][0]["is_certified"] = False


def _newer_format(_hbjson: dict) -> None:
    _hbjson["properties"]["ph"]["format_version"] = 99


def _missing_segment(_hbjson: dict) -> None:
    _hbjson["rooms"][0]["properties"]["ph"]["ph_bldg_segment_id"] = "gone"


def _unknown_choice(_hbjson: dict) -> None:
    _hbjson["properties"]["ph"]["bldg_segments"][0]["wind_exposure_type"]["value"] = "windy"


def _space_without_a_face(_hbjson: dict) -> None:
    # -- Honeybee-PH builds the face when it is scaled to metres.
    _hbjson["units"] = "Feet"
    _hbjson["rooms"][0]["properties"]["ph"]["spaces"][0]["volumes"][0]["geometry"][0]["boundary"] = []


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_not_certified, "no certified Building Segments"),  # -- by PHX
        (_newer_format, "saved by a newer version of Honeybee-PH"),  # -- by honeybee-ph
        (_missing_segment, "links to Building Segment 'gone'"),  # -- by honeybee-ph, and passed on by Honeybee
        (_unknown_choice, "Value: windy not allowed"),  # -- the same, with a class of honeybee-ph
        (_space_without_a_face, "The geometry of SpaceVolume"),
    ],
)
def test_a_refused_model_gives_one_message_and_no_traceback(monkeypatch, export, change, reason: str) -> None:
    hbjson = json.loads((REPLAY_DIR / "Multi_Room_Apertures.hbjson").read_text(encoding="utf-8"))
    change(hbjson)
    monkeypatch.setattr(hbjson_to_phpp.read_HBJSON_file, "read_hb_json_from_file", lambda _: hbjson)

    exit_code, messages, stderr, fake_xl = export()

    [text] = [text for level, text in messages if level == ERROR]
    assert exit_code == 1 and stderr == ""
    assert reason in text and text.endswith("Nothing was written to the workbook.")
    assert fake_xl.written_state() == {}


@pytest.mark.parametrize(
    ("owner", "step"),
    [(BldgSegment, "from_dict"), (hbjson_to_phpp.create_project, "get_project_data_from_hb_model")],
    ids=["reading", "converting"],
)
def test_a_bug_that_raises_a_value_error_keeps_its_traceback(monkeypatch, export, owner, step: str) -> None:
    monkeypatch.setattr(owner, step, lambda _: int("not a number"))

    exit_code, messages, stderr, _ = export()

    assert exit_code == 1 and messages[-1][0] == ERROR
    assert "Traceback" in stderr and 'int("not a number")' in stderr


def test_a_file_that_is_no_model_is_reported_once(monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setitem(sys.modules, "xlwings", SimpleNamespace())
    (tmp_path / "room.hbjson").write_text('{"type": "Room"}')

    assert hbjson_to_phpp.main(["", str(tmp_path / "room.hbjson")]) == 1

    [(level, text)] = parse_messages(capsys.readouterr().out)
    assert level == ERROR and "Got a Honeybee object of type: Room" in text


def test_a_name_from_the_model_cannot_pose_as_a_message(capsys) -> None:
    hbjson_to_phpp._print_progress("Writing: A1=Wall\n" + format_message(ERROR, "Not real."))

    assert parse_messages(capsys.readouterr().out) == []


def test_an_export_that_stops_part_way_never_says_that_nothing_was_written(monkeypatch, export) -> None:
    # -- This exception says so itself, because it is normally raised before the first write.
    monkeypatch.setattr(
        PHPPConnection, "write_project_ventilators", _raise(VentilatorCapacityException("Addl vent", 11, 10))
    )

    exit_code, messages, stderr, fake_xl = export()

    [text] = [text for level, text in messages if level == ERROR]
    assert exit_code == 1
    assert text.startswith("The PHPP export stopped part-way")
    assert "Close it without saving" in text and "This project has 11 ventilators" in text
    assert CHECK_CALCULATION in text  # -- the setting belongs to Excel, so closing the workbook does not change it
    assert "Nothing was written" not in text
    assert "Traceback" in stderr
    assert fake_xl.written_state()


# -----------------------------------------------------------------------------
# -- An export that is told to stop. See: https://github.com/PH-Tools/PHX/issues/419

STOP_SIGNALS = [name for name in ("SIGHUP", "SIGTERM", "SIGINT") if hasattr(signal, name)]


def _send(*_names: str):
    def _sender(*_, **__) -> None:
        for name in _names:
            os.kill(os.getpid(), getattr(signal, name))

    return _sender


@pytest.fixture
def signal_handlers() -> dict[str, object]:
    """The handlers from before the export. A test must not end the test run if the export does not set its own."""
    handlers = {name: signal.signal(getattr(signal, name), lambda *_: None) for name in STOP_SIGNALS}
    yield {name: signal.getsignal(getattr(signal, name)) for name in STOP_SIGNALS}
    for name, handler in handlers.items():
        signal.signal(getattr(signal, name), handler)


@pytest.mark.skipif(os.name == "nt", reason="'os.kill' ends the process on Windows")
@pytest.mark.parametrize("name", STOP_SIGNALS)
@pytest.mark.parametrize(
    ("owner", "step"), [(PHPPConnection, "write_project_ventilators"), (XLConnection, "unprotect_all_sheets")]
)
def test_a_signal_during_the_write_puts_back_excels_settings(
    monkeypatch, export, signal_handlers, owner, step: str, name: str
) -> None:
    monkeypatch.setattr(owner, step, _send(name))

    exit_code, messages, stderr, fake_xl = export()

    app = fake_xl.books.active.app
    assert (app.calculation, app.screen_updating, app.display_alerts) == ("automatic", True, True)
    [text] = [text for level, text in messages if level == ERROR]
    assert exit_code == 1 and stderr == ""
    assert text.startswith("The PHPP export stopped part-way") and name in text
    assert {name: signal.getsignal(getattr(signal, name)) for name in STOP_SIGNALS} == signal_handlers


@pytest.mark.skipif(os.name == "nt", reason="'os.kill' ends the process on Windows")
def test_more_signals_do_not_interrupt_the_restore(monkeypatch, export, signal_handlers) -> None:
    # -- A closed window can send more than one, and Excel may need seconds to answer.
    monkeypatch.setattr(PHPPConnection, "write_project_ventilators", _send("SIGHUP"))
    set_attribute = FakeApp.__setattr__

    def _setattr(self, _name, _value) -> None:
        if getattr(self, "calculation", "") == "manual":
            _send("SIGHUP", "SIGTERM")()
        set_attribute(self, _name, _value)

    monkeypatch.setattr(FakeApp, "__setattr__", _setattr)

    exit_code, _, _, fake_xl = export()

    app = fake_xl.books.active.app
    assert exit_code == 1
    assert (app.calculation, app.screen_updating, app.display_alerts) == ("automatic", True, True)


@pytest.mark.skipif(os.name == "nt", reason="'os.kill' ends the process on Windows")
def test_a_signal_before_the_first_write_leaves_the_workbook_alone(monkeypatch, export, signal_handlers) -> None:
    monkeypatch.setattr(PHPPConnection, "check_project_ventilators", _send("SIGTERM"))

    exit_code, messages, stderr, fake_xl = export()

    [text] = [text for level, text in messages if level == ERROR]
    assert exit_code == 1 and stderr == ""
    assert "SIGTERM" in text and text.endswith("Nothing was written to the workbook.")
    assert fake_xl.written_state() == {} and _is_protected(fake_xl) == {True}


@pytest.mark.skipif(os.name != "nt", reason="Only Windows has this signal")
def test_a_break_in_a_windows_console_stops_the_export() -> None:
    code = """
import time
from PHX import hbjson_to_phpp
try:
    with hbjson_to_phpp._stop_signals_raise():
        print("ready", flush=True)
        for _ in range(600):
            time.sleep(0.1)
except hbjson_to_phpp._ExportStopped as e:
    print(e)
"""
    child = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP
    )
    assert child.stdout.readline().strip() == b"ready"

    child.send_signal(signal.CTRL_BREAK_EVENT)

    assert b"told to stop (SIGBREAK)" in child.communicate(timeout=30)[0]


def test_an_export_outside_the_main_thread_still_runs(export) -> None:
    # -- Python sets signal handlers only in the main thread.
    results = []
    thread = threading.Thread(target=lambda: results.append(export()))
    thread.start()
    thread.join()

    [(exit_code, _, _, _)] = results
    assert exit_code == 0
