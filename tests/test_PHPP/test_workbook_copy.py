# -*- Python Version: 3.10 -*-

"""The copy of the PHPP file that PHX makes before it writes.

See: https://github.com/PH-Tools/PHX/issues/68
"""

import errno
import pathlib
import shutil
import sys

import pytest

from PHX import hbjson_to_phpp
from PHX._phpp_messages import ERROR, REMARK, WARNING, parse_messages
from PHX.PHPP import workbook_copy
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.sheet_io.io_exceptions import UValuesCapacityException
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.test_io_u_values_capacity import REPLAY_DIR, _single_zone_export


@pytest.fixture
def workbook(tmp_path) -> pathlib.Path:
    path = tmp_path / "House [v2] + (A).xlsx"
    path.write_bytes(b"saved")
    return path


def _copy_at(_monkeypatch, _workbook: pathlib.Path, _second: int) -> pathlib.Path:
    class _Clock(workbook_copy.datetime.datetime):
        @classmethod
        def now(cls):
            return cls(2026, 12, 23, 14, 5, _second)

    _monkeypatch.setattr(workbook_copy.datetime, "datetime", _Clock)
    return workbook_copy.copy_workbook_file(_workbook)


def test_the_newest_three_copies_are_kept_and_nothing_else_is_deleted(monkeypatch, workbook) -> None:
    others = [
        "House [v2] + (A) (before PHX export 2020-01-01 00.00.00) edited.xlsx",
        "House [v2] + (A) (before PHX export).xlsx",
        "House (before PHX export 2020-01-01 00.00.00).xlsx",
        "House v + (A) (before PHX export 2020-01-01 00.00.00).xlsx",
    ]
    for name in others:
        (workbook.parent / name).write_bytes(b"of the user")

    copies = [_copy_at(monkeypatch, workbook, second) for second in (1, 2, 3, 4, 10)]

    assert copies[0].name == "House [v2] + (A) (before PHX export 2026-12-23 14.05.01).xlsx"
    assert {path.name for path in workbook.parent.iterdir()} == {workbook.name, *others, *(c.name for c in copies[2:])}
    assert copies[-1].read_bytes() == b"saved"


def test_a_failed_copy_leaves_no_file_and_deletes_no_older_copy(monkeypatch, workbook) -> None:
    copies = [_copy_at(monkeypatch, workbook, second) for second in (1, 2, 3)]

    def _disk_full(_source, _target) -> None:
        pathlib.Path(_target).write_bytes(b"sa")
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(shutil, "copy2", _disk_full)

    with pytest.raises(OSError, match="No space left"):
        _copy_at(monkeypatch, workbook, 4)

    assert set(workbook.parent.iterdir()) == {workbook, *copies}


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
    assert _about_the_copy(messages) == [(REMARK, f"The PHPP file as it was before this export: {copy}")]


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
def test_a_workbook_with_no_file_here_is_exported_with_a_warning(export, workbook, fullname: str) -> None:
    fake_xl = sys.modules["xlwings"]
    fake_xl.books.active.fullname = fullname

    exit_code, messages, _ = export()

    [(level, text)] = _about_the_copy(messages)
    assert exit_code == 0 and fake_xl.written_state()
    assert level == WARNING and "no file on this computer" in text
