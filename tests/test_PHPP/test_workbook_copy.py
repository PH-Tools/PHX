# -*- Python Version: 3.10 -*-

"""The copy of the PHPP file that PHX makes before it writes.

See: https://github.com/PH-Tools/PHX/issues/68
"""

import datetime
import errno
import io
import itertools
import os
import pathlib
import shutil
import sys
from types import SimpleNamespace

import pytest

from PHX import hbjson_to_phpp
from PHX._phpp_messages import ERROR, REMARK, WARNING, parse_messages
from PHX.PHPP import workbook_copy
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_exceptions import UValuesCapacityException
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.test_io_u_values_capacity import REPLAY_DIR, _single_zone_export

REAL_DATETIME = datetime.datetime
SAVED_AT = datetime.datetime(2026, 12, 1).timestamp()


@pytest.fixture
def workbook(tmp_path, request) -> pathlib.Path:
    path = tmp_path / getattr(request, "param", "House [v2] + (A).xlsx")
    path.write_bytes(b"saved")
    os.utime(path, (SAVED_AT, SAVED_AT))
    return path


def _copy_at(_monkeypatch, _workbook: pathlib.Path, _second: int) -> pathlib.Path:
    seconds = itertools.count(_second)

    class _Clock(REAL_DATETIME):
        @classmethod
        def now(cls):
            return cls(2026, 12, 23, 14, 5, next(seconds))

    _monkeypatch.setattr(workbook_copy.datetime, "datetime", _Clock)
    return workbook_copy.copy_workbook_file(_workbook)


def test_the_newest_three_copies_are_kept_and_nothing_else_is_deleted(monkeypatch, workbook) -> None:
    others = [
        "House [v2] + (A) (before PHX export 2020-01-01 00.00.00) edited.xlsx",
        "House [v2] + (A) (before PHX export).xlsx",
        "House (before PHX export 2020-01-01 00.00.00).xlsx",
        "House v + (A) (before PHX export 2020-01-01 00.00.00).xlsx",
        "House [v2] + (A) (before PHX export 2020-1-1 0.0.0).xlsx",
    ]
    for name in others:
        (workbook.parent / name).write_bytes(b"of the user")
        os.utime(workbook.parent / name, (0, 0))

    copies = [_copy_at(monkeypatch, workbook, second) for second in (1, 2, 3, 4, 10)]

    assert copies[0].name == "House [v2] + (A) (before PHX export 2026-12-23 14.05.01).xlsx"
    assert {path.name for path in workbook.parent.iterdir()} == {workbook.name, *others, *(c.name for c in copies[2:])}
    assert copies[-1].read_bytes() == b"saved"


@pytest.mark.skipif(os.name == "nt", reason="Windows allows no '|' in a file name")
@pytest.mark.parametrize("workbook", ["House | Barn.xlsx"], indirect=True)
def test_any_file_name_works(monkeypatch, workbook) -> None:
    copies = [_copy_at(monkeypatch, workbook, second) for second in (1, 2, 3, 4)]

    assert set(workbook.parent.iterdir()) == {workbook, *copies[1:]}


def test_a_workbook_saved_in_the_second_of_its_copy_is_not_an_edited_copy(monkeypatch, workbook) -> None:
    saved_at = REAL_DATETIME(2026, 12, 23, 14, 5, 1, 900_000).timestamp()
    os.utime(workbook, (saved_at, saved_at))

    copies = [_copy_at(monkeypatch, workbook, second) for second in (1, 2, 3, 4)]

    assert set(workbook.parent.iterdir()) == {workbook, *copies[1:]}


@pytest.mark.parametrize("fails_on", ["write", "close"])
def test_a_failed_copy_leaves_no_file_and_deletes_no_older_copy(monkeypatch, workbook, fails_on: str) -> None:
    copies = [_copy_at(monkeypatch, workbook, second) for second in (1, 2, 3)]

    error = OSError(errno.ENOSPC, "No space left on device")

    class _FullDisk(io.FileIO):
        def close(self) -> None:
            is_first = not self.closed
            super().close()
            if is_first and fails_on == "close":
                raise error

    def _open(path, mode):
        return _FullDisk(path, mode.replace("b", "")) if "x" in mode else open(path, mode)

    def _copy(_source, _target) -> None:
        _target.write(b"sa")
        if fails_on == "write":
            raise error

    monkeypatch.setattr(workbook_copy, "open", _open, raising=False)
    monkeypatch.setattr(shutil, "copyfileobj", _copy)

    with pytest.raises(OSError, match="No space left"):
        _copy_at(monkeypatch, workbook, 4)

    assert set(workbook.parent.iterdir()) == {workbook, *copies}


def test_a_copy_that_somebody_edited_is_never_deleted(monkeypatch, workbook) -> None:
    edited = _copy_at(monkeypatch, workbook, 1)
    edited.write_bytes(b"edited")  # -- now, which is later than SAVED_AT ...
    os.utime(edited, (SAVED_AT * 2, SAVED_AT * 2))  # -- ... and than the time in the name

    copies = [_copy_at(monkeypatch, workbook, second) for second in (2, 3, 4, 5)]

    assert set(workbook.parent.iterdir()) == {workbook, edited, *copies[1:]}


def test_the_new_copy_stays_when_the_clock_has_gone_back(monkeypatch, workbook) -> None:
    later = [_copy_at(monkeypatch, workbook, second) for second in (41, 42, 43)]

    new = _copy_at(monkeypatch, workbook, 5)

    assert set(workbook.parent.iterdir()) == {workbook, new, *later[1:]}


def test_two_copies_in_one_second_get_their_own_files(monkeypatch, workbook) -> None:
    first = _copy_at(monkeypatch, workbook, 1)
    workbook.write_bytes(b"saved again")

    second = _copy_at(monkeypatch, workbook, 1)

    assert (first.read_bytes(), second.read_bytes()) == (b"saved", b"saved again")


def test_a_file_that_cannot_be_read_deletes_nothing(monkeypatch, workbook) -> None:
    copies = {_copy_at(monkeypatch, workbook, second) for second in (1, 2, 3)}
    workbook.unlink()

    with pytest.raises(FileNotFoundError):
        _copy_at(monkeypatch, workbook, 4)

    assert set(workbook.parent.iterdir()) == copies


def test_old_copies_that_cannot_be_deleted_do_not_hide_the_new_one(monkeypatch, workbook) -> None:
    def _no_access(*_) -> None:
        raise PermissionError("Operation not permitted")

    monkeypatch.setattr(workbook_copy, "_delete_old_copies", _no_access)

    assert _copy_at(monkeypatch, workbook, 1).read_bytes() == b"saved"


# -----------------------------------------------------------------------------
# -- The command-line export


@pytest.fixture
def export(monkeypatch, capsys, workbook):
    """Run the command-line export with 'workbook' open. Returns (exit code, messages, fake Excel)."""
    fake_xl, _, _ = _single_zone_export(1)
    fake_xl.books.active.fullname = str(workbook)
    monkeypatch.setitem(sys.modules, "xlwings", fake_xl)

    def _export(*_flags: str):
        exit_code = hbjson_to_phpp.main(["", str(REPLAY_DIR / "Single_Zone.hbjson"), "False", *_flags])
        return exit_code, parse_messages(capsys.readouterr().out), fake_xl

    return _export


class _Get:
    """A property as appscript gives it."""

    def __init__(self, _value):
        self.get = lambda: _value


def _raise_xlwings_error(_book) -> str:
    raise RuntimeError("Couldn't find the local OneDrive folder")


def _about_the_copy(_messages: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Without the model's own warnings."""
    return [(level, text) for level, text in _messages if "PHPP file" in text]


def _copies(_workbook: pathlib.Path) -> list[pathlib.Path]:
    return [path for path in _workbook.parent.iterdir() if path != _workbook]


def test_the_copy_is_made_before_the_sheets_are_unprotected_and_is_reported(monkeypatch, export, workbook) -> None:
    copies_when_unprotected: list[int] = []
    monkeypatch.setattr(
        XLConnection, "unprotect_all_sheets", lambda _: copies_when_unprotected.append(len(_copies(workbook)))
    )

    exit_code, messages, _ = export()

    [copy] = _copies(workbook)
    assert exit_code == 0 and copies_when_unprotected == [1]
    assert _about_the_copy(messages) == [(REMARK, f"The PHPP file as last saved, before this export: {copy}")]


def test_the_message_says_if_unsaved_changes_are_not_in_the_copy(export) -> None:
    sys.modules["xlwings"].books.active.saved = False

    _, messages, _ = export()

    [(level, text)] = _about_the_copy(messages)
    assert level == REMARK and text.endswith("those changes are not in the copy.")


def test_no_copy_turns_it_off(export, workbook) -> None:
    exit_code, messages, fake_xl = export("--no-copy")

    assert exit_code == 0 and fake_xl.written_state()
    assert _copies(workbook) == [] and _about_the_copy(messages) == []


def test_a_refused_project_makes_no_copy(monkeypatch, export, workbook) -> None:
    def _refuse(*_) -> None:
        raise UValuesCapacityException("U-Values", 61, 60)

    monkeypatch.setattr(PHPPConnection, "check_project_constructions", _refuse)

    _, messages, _ = export()

    assert _copies(workbook) == [] and [level for level, _ in messages] == [ERROR]


@pytest.mark.parametrize("fullname", ["Workbook1", "https://example.sharepoint.com/House.xlsx"])
def test_a_workbook_with_no_file_here_is_exported_with_a_warning(monkeypatch, export, fullname: str) -> None:
    fake_xl = sys.modules["xlwings"]
    # -- xlwings raises if it finds no synced file, and otherwise can return one of another workbook.
    book = type(fake_xl.books.active)
    monkeypatch.setattr(book, "fullname", property(_raise_xlwings_error), raising=False)
    monkeypatch.setattr(
        book, "api", SimpleNamespace(saved=_Get(True), full_name=_Get(fullname), Saved=True, FullName=fullname)
    )

    exit_code, messages, _ = export()

    [(level, text)] = _about_the_copy(messages)
    assert exit_code == 0 and fake_xl.written_state()
    assert level == WARNING and "was never saved, or is open from OneDrive" in text


def test_a_file_that_is_gone_is_named_in_the_warning(export, workbook) -> None:
    workbook.unlink()

    exit_code, messages, fake_xl = export()

    [(level, text)] = _about_the_copy(messages)
    assert exit_code == 0 and fake_xl.written_state()
    assert level == WARNING and f"'{workbook}' was moved or deleted" in text
