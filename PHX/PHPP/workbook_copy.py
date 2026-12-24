# -*- Python Version: 3.10 -*-

"""Copy the PHPP workbook file before an export writes to the open workbook.

PHX never saves the workbook. If the user saves it and only then sees that the export replaced something,
the copy is the way back.
"""

import contextlib
import datetime
import pathlib
import shutil
import time

_KEEP = 3
_TIME_FORMAT = "%Y-%m-%d %H.%M.%S"


def _name_parts(_workbook: pathlib.Path) -> tuple[str, str]:
    """Return what comes before and after the time in the name of a copy."""
    return f"{_workbook.stem} (before PHX export ", f"){_workbook.suffix}"


def _is_unedited_copy(_path: pathlib.Path, _workbook: pathlib.Path) -> bool:
    """Return True if PHX made this file as a copy of the workbook, and nobody has saved it since.

    A copy keeps the modification time of the workbook, which is before the time in the name. Saving it in Excel
    gives it a later one.
    """
    before, after = _name_parts(_workbook)
    if not (_path.name.startswith(before) and _path.name.endswith(after)):
        return False
    stamp = _path.name[len(before) : -len(after)]
    try:
        copied_at = datetime.datetime.strptime(stamp, _TIME_FORMAT)
    except ValueError:
        return False
    if copied_at.strftime(_TIME_FORMAT) != stamp:
        return False  # -- 'strptime' also takes '2026-1-2 3.4.5', which PHX never writes
    # -- The time in the name has whole seconds
    return _path.is_file() and not _path.is_symlink() and int(_path.stat().st_mtime) <= copied_at.timestamp()


def _delete_old_copies(_workbook: pathlib.Path, _new_copy: pathlib.Path) -> None:
    """Keep the new copy and the newest two of the others. Never deletes a copy that somebody has edited."""
    # -- The names differ only in the time, so they sort by age. The new copy is not always the last one: the
    # -- clock goes back when summer time ends.
    old_copies = sorted(
        path for path in _workbook.parent.iterdir() if path != _new_copy and _is_unedited_copy(path, _workbook)
    )
    for path in old_copies[: -(_KEEP - 1)]:
        path.unlink()


def copy_workbook_file(_workbook: pathlib.Path) -> pathlib.Path:
    """Copy the saved workbook file, beside itself, and keep only the newest three of these copies.

    The copy holds what is saved, and not the unsaved changes in Excel. Never overwrites a file. Raises OSError
    if the copy cannot be made, and then deletes nothing.

    Arguments:
    ----------
        * _workbook (pathlib.Path): The workbook file, such as 'House.xlsx'.

    Returns:
    --------
        * (pathlib.Path): The copy, such as 'House (before PHX export 2026-12-23 14.05.09).xlsx'.
    """
    before, after = _name_parts(_workbook)
    while (copy := _workbook.with_name(f"{before}{datetime.datetime.now():{_TIME_FORMAT}}{after}")).exists():
        time.sleep(0.1)  # -- Until the next second, so that the time in the name is always true

    with open(_workbook, "rb") as source:
        target = open(copy, "xb")  # -- 'x' fails if the file exists  # noqa: SIM115
        try:
            with target:  # -- Closing it can fail too, if the disk is full
                shutil.copyfileobj(source, target)
        except OSError:
            copy.unlink()  # -- Half a workbook must not look like a copy
            raise

    with contextlib.suppress(OSError):  # -- The copy is made, and one too many does no harm
        shutil.copystat(_workbook, copy)
        _delete_old_copies(_workbook, copy)
    return copy
