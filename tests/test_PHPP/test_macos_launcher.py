# -*- Python Version: 3.10 -*-

"""The macOS launcher of the PHPP export, with a stand-in for Terminal.

The launcher asks Terminal to run a job, through 'osascript'. A fake 'osascript' on the PATH takes its place.
See: https://github.com/PH-Tools/PHX/issues/62
"""

import os
import pathlib
import subprocess
import sys
import time

import pytest

from PHX import run
from PHX._phpp_messages import CHECK_CALCULATION, ERROR, WARNING, format_message, parse_messages

pytestmark = pytest.mark.skipif(os.name == "nt", reason="Windows does not use the launcher")

LAUNCHER = pathlib.Path(run.__file__).parent / "_hbjson_to_phpp.sh"

# -- '$command' is what Terminal would type into the shell of its new window.
# -- The window is a file here, and the job writes to it from two 'tee' processes at once. It needs '>>': with '>'
# -- they share one file position, and the 'tee' of Ubuntu 26.04 then sometimes overwrites a line of the other.
OPENS_A_WINDOW = 'bash -c "$command" >>"$OUT/window" 2>&1 &'
OPENS_TOO_LATE = '(while [ ! -f "$OUT/gave_up" ]; do sleep 0.05; done; bash -c "$command") >>"$OUT/window" 2>&1 &'
# -- A window whose shell has read the job already, while the launcher is removing its files.
RESUMES_TOO_LATE = """
job_dir=$(dirname "$(eval "set -- $command"; echo "$2")")
cp "$job_dir/job.sh" "$OUT/job.sh"
(while [ ! -f "$OUT/gave_up" ]; do sleep 0.05; done; mkdir "$job_dir"; bash "$OUT/job.sh") >>"$OUT/window" 2>&1 &
"""
OPENS_NOTHING = ":"
STALLS = "sleep 20"  # -- As when nobody answers the question for permission
IS_REFUSED = "echo 'Not authorized to send Apple events to Terminal. (-1743)' >&2; exit 1"


def _wait_for(_path: pathlib.Path) -> None:
    """Wait until the file is there and is not empty."""
    deadline = time.monotonic() + 10
    while not (_path.exists() and _path.read_text()):
        assert time.monotonic() < deadline, f"'{_path.name}' was never written"
        time.sleep(0.05)


@pytest.fixture(scope="session")
def fake_terminal(tmp_path_factory) -> pathlib.Path:
    """The folder of an 'osascript' that runs $TERMINAL_DOES with $command."""
    folder = tmp_path_factory.mktemp("bin")
    fake = folder / "osascript"
    fake.write_text('#!/bin/bash\ncommand="${@: -1}"\neval "$TERMINAL_DOES"\n')
    fake.chmod(0o755)
    # -- macOS checks a new script the first time it runs. On a busy computer that takes over a second,
    # -- which is longer than some of the waits below.
    subprocess.run([str(fake), ""], env={**os.environ, "TERMINAL_DOES": ":"}, check=True)
    return folder


@pytest.fixture
def launch(tmp_path, monkeypatch, fake_terminal):
    """Run the launcher on an export script with the given code, in a folder with an awkward name."""
    folder = tmp_path / 'Ed\'s "new" $HOME & café'
    jobs, out = folder / "jobs", tmp_path / "out"
    for path in (jobs, out):
        path.mkdir(parents=True)
    monkeypatch.setenv("TMPDIR", str(jobs))
    monkeypatch.setenv("OUT", str(out))
    monkeypatch.setenv("PATH", f"{fake_terminal}:{os.environ['PATH']}")

    def _launch(
        _terminal: str, _code: str = "", *, start_timeout: int | str = 30, terminate_when: str = ""
    ) -> tuple[str, str]:
        monkeypatch.setenv("PHX_TERMINAL_START_TIMEOUT", str(start_timeout))
        monkeypatch.setenv("TERMINAL_DOES", _terminal)
        script = folder / "export.py"
        script.write_text(f"import os, pathlib, sys, time\nOUT = pathlib.Path(os.environ['OUT'])\n{_code}\n")
        commands = [str(LAUNCHER), str(folder), sys.executable, str(script), str(folder / "a model.hbjson"), "True", ""]
        if terminate_when:
            process = subprocess.Popen(commands, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            _wait_for(out / terminate_when)
            process.terminate()
            process.communicate(timeout=10)
        try:
            return ("", "") if terminate_when else run._run_subprocess_from_shell(commands)
        finally:
            assert list(jobs.iterdir()) == [], "the launcher left its temporary files"

    _launch.out = out
    return _launch


def test_the_launcher_waits_and_returns_what_the_export_printed(launch) -> None:
    warning = format_message(WARNING, "Too long.")

    stdout, _ = launch(OPENS_A_WINDOW, f"time.sleep(0.5); print(sys.argv[1:], os.getcwd()); print({warning!r})")

    folder = 'Ed\'s "new" $HOME & café'
    assert parse_messages(stdout) == [(WARNING, "Too long.")]
    [arguments] = [line for line in stdout.splitlines() if line.startswith("[")]
    assert "a model.hbjson" in arguments and arguments.count(folder.split('"')[1]) == 2
    assert arguments.split("] ")[0].endswith("'True'")  # -- an empty flag is not passed on
    # -- The user sees the same in the window.
    assert warning in (launch.out / "window").read_text()


def test_a_refused_export_raises_its_message(launch) -> None:
    refusal = format_message(ERROR, "61 Assemblies, room for 60.")

    with pytest.raises(run.PHPPExportError, match="^61 Assemblies, room for 60.$"):
        launch(OPENS_A_WINDOW, f"print({refusal!r}); sys.exit(1)")


def test_stdout_and_stderr_stay_apart(launch) -> None:
    stdout, stderr = launch(OPENS_A_WINDOW, "print('done'); print('a note', file=sys.stderr)")

    assert "done" in stdout and "a note" not in stdout
    assert stderr.strip() == "a note"
    assert "a note" in (launch.out / "window").read_text()

    with pytest.raises(run.PHPPExportError, match=r"exit code 3(.|\n)*disk is full"):
        launch(OPENS_A_WINDOW, "print('disk is full', file=sys.stderr); sys.exit(3)")


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_an_export_whose_output_is_lost_is_not_reported_as_good(launch, stream: str) -> None:
    code = f"[log] = pathlib.Path(os.environ['TMPDIR']).glob('phx-phpp.*/{stream}'); log.unlink()"
    with pytest.raises(run.PHPPExportError, match="could not read its messages. Please check the workbook"):
        launch(OPENS_A_WINDOW, code)


def test_closing_the_window_ends_the_wait(launch) -> None:
    # -- Closing a window sends SIGHUP to everything that runs in it.
    code = """
import signal
print('Writing: Areas')
[log] = pathlib.Path(os.environ['TMPDIR']).glob('phx-phpp.*/stdout')
while 'Writing: Areas' not in log.read_text():
    time.sleep(0.02)
print('Writing: half a li', end='')
print('a note', file=sys.stderr)
[errors] = pathlib.Path(os.environ['TMPDIR']).glob('phx-phpp.*/stderr')
while 'a note' not in errors.read_text():
    time.sleep(0.02)
os.killpg(0, signal.SIGHUP)
time.sleep(60)
"""
    window = f'{sys.executable} -c \'import os, sys; os.setsid(); os.execvp("bash", ["bash", "-c", sys.argv[1]])\''

    with pytest.raises(run.PHPPExportError, match="window was closed.*Close it without saving") as error:
        launch(f'{window} "$command" >>"$OUT/window" 2>&1 &', code)

    assert "Writing: Areas" in error.value.stdout
    assert CHECK_CALCULATION in str(error.value)


def test_a_window_that_never_starts_the_export_ends_the_wait(launch) -> None:
    with pytest.raises(run.PHPPExportError, match="did not start in Terminal within 1 seconds. Nothing was written"):
        launch(OPENS_NOTHING, start_timeout=1)


@pytest.mark.parametrize("timeout", ["08", "1.5", "soon"])
def test_an_odd_time_limit_still_ends_the_wait(launch, capsys, timeout: str) -> None:
    # -- '08' is 8 seconds, and the others mean the default. The permission error ends each wait at once.
    with pytest.raises(run.PHPPExportError, match="Nothing was written"):
        launch(IS_REFUSED, start_timeout=timeout)

    # -- 'run' prints the launcher's stderr, where the shell would complain about the number.
    assert "line " not in capsys.readouterr().out


def test_a_stalled_request_to_terminal_ends_the_wait(launch) -> None:
    start = time.monotonic()

    with pytest.raises(run.PHPPExportError, match="did not start in Terminal within 1 seconds"):
        launch(STALLS, start_timeout="01")

    assert time.monotonic() - start < 15


@pytest.mark.parametrize("window", [OPENS_TOO_LATE, RESUMES_TOO_LATE], ids=["opens", "resumes"])
def test_an_export_that_starts_after_the_wait_does_nothing(launch, window: str) -> None:
    with pytest.raises(run.PHPPExportError, match="did not start"):
        launch(window, "(OUT / 'exported').touch()", start_timeout=1)

    (launch.out / "gave_up").touch()
    _wait_for(launch.out / "window")
    time.sleep(0.3)
    assert not (launch.out / "exported").exists()
    if window == RESUMES_TOO_LATE:
        assert "so it was not started" in (launch.out / "window").read_text()


def test_an_export_does_not_start_once_the_launcher_is_terminated(launch) -> None:
    # -- As when Rhino quits while the window is opening.
    launch(RESUMES_TOO_LATE, "(OUT / 'exported').touch()", terminate_when="job.sh")

    (launch.out / "gave_up").touch()
    _wait_for(launch.out / "window")
    time.sleep(0.3)
    assert not (launch.out / "exported").exists()


def test_a_refused_permission_says_where_to_allow_it(launch) -> None:
    with pytest.raises(run.PHPPExportError, match="Nothing was written.*Please allow Rhino to control Terminal"):
        launch(IS_REFUSED)
