# -*- Python Version: 3.10 -*-

"""One PHPP export at a time, and a record of Excel's calculation setting in case an export is killed.

Both concern Excel and not one workbook, so they are files in a folder of the user:

    export.lock         Locked by the operating system while an export runs. The lock ends with its process, so
                        the file itself says nothing, and stays.
    excel-<pid>.json    The calculation setting to put back in the Excel with this process number. Deleted once
                        Excel has it again.

Only the command-line export uses this module. A problem with either file never stops an export: only another
export does. The imports that not every platform has are inside the functions, because 'hbjson_to_phpp' is also
imported where there are no processes (Pyodide).
"""

import contextlib
import json
import os
import pathlib
import sys
from collections.abc import Callable, Iterator
from typing import Any

_CALCULATION_SETTINGS = ("automatic", "semiautomatic", "manual")


class ExportRunningError(Exception):
    """Raised when another PHPP export is still running."""

    def __init__(self) -> None:
        super().__init__(
            "Another PHPP export is still running, so this one did not start. An export goes on after Rhino is closed. "
            "Please wait until it has ended, or close its Terminal window if it has one, then try again."
        )


def _folder() -> pathlib.Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or pathlib.Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = pathlib.Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_STATE_HOME") or pathlib.Path.home() / ".local" / "state"
    return pathlib.Path(base) / "PHX"


# -----------------------------------------------------------------------------
# -- One export at a time


def _lock(_file) -> None:
    """Lock the open file until it is closed. Raises ExportRunningError if another process has locked it."""
    try:
        import fcntl
    except ImportError:
        import msvcrt

        try:
            msvcrt.locking(_file.fileno(), msvcrt.LK_NBLCK, 1)  # type: ignore[attr-defined]
        except PermissionError as e:
            raise ExportRunningError from e
        return
    try:
        fcntl.flock(_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as e:
        raise ExportRunningError from e


@contextlib.contextmanager
def one_export_at_a_time(_warn: Callable[[str], None]) -> Iterator[None]:
    """Hold the lock of this user's PHPP exports. Raises ExportRunningError if another export holds it."""
    with contextlib.ExitStack() as stack:
        try:
            folder = _folder()
            folder.mkdir(parents=True, exist_ok=True)
            _lock(stack.enter_context(open(folder / "export.lock", "ab")))
        except ExportRunningError:
            raise
        except Exception as e:
            _warn(f"PHX could not check if another PHPP export is running. Please run only one at a time. ({e})")
        yield


# -----------------------------------------------------------------------------
# -- The calculation setting


def _start_time(_pid: int) -> float:
    """Return when the process started. xlwings installs 'psutil' on macOS, and 'pywin32' on Windows."""
    try:
        import psutil
    except ImportError:
        import win32api  # type: ignore[import-not-found]
        import win32process  # type: ignore[import-not-found]

        query_limited_information = 0x1000
        handle = win32api.OpenProcess(query_limited_information, False, _pid)
        return win32process.GetProcessTimes(handle)["CreationTime"].timestamp()
    return psutil.Process(_pid).create_time()


def _read_record(_path: pathlib.Path, _pid: int, _started: float) -> str | None:
    """Return the recorded setting, or None if there is none for this very Excel. Process numbers are used again."""
    try:
        record = json.loads(_path.read_text(encoding="utf-8"))
        is_this_excel = record["pid"] == _pid and abs(record["started"] - _started) < 1
        setting = record["calculation"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return setting if is_this_excel and setting in _CALCULATION_SETTINGS else None


def _write_record(_path: pathlib.Path, _pid: int, _started: float, _setting: str) -> None:
    """Write the record in one step, so that a killed export cannot leave half of one."""
    new = _path.with_suffix(".new")
    new.write_text(json.dumps({"pid": _pid, "started": _started, "calculation": _setting}), encoding="utf-8")
    new.replace(_path)


@contextlib.contextmanager
def calculation_on_record(_app: Any) -> Iterator[str]:
    """Give the calculation setting to put back after an export, and keep it on record until Excel has it again.

    That is the setting Excel has now. But if Excel is in manual mode, and an earlier export in this same Excel
    never got to put its setting back, it is the one from that export's record. In any other mode, somebody has
    changed the setting since, and the record no longer counts.
    """
    found = _app.calculation
    try:
        pid = int(_app.pid)
        started = _start_time(pid)
        path = _folder() / f"excel-{pid}.json"
    except Exception:  # -- Not known which Excel this is, so a record could end up in another one
        yield found
        return

    setting = (_read_record(path, pid, started) if found == "manual" else None) or found
    with contextlib.suppress(OSError):
        _write_record(path, pid, started, setting)
    try:
        yield setting
    finally:
        with contextlib.suppress(Exception):  # -- Also what Excel raises. The record then stays for the next export.
            if _app.calculation == setting:
                path.unlink()
