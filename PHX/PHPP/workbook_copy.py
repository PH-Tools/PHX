# -*- Python Version: 3.10 -*-

"""Copy the PHPP workbook file before an export writes to the open workbook.

PHX never saves the workbook. If the user saves it and only then sees that the export replaced something,
the copy is the way back.
"""

import contextlib
import datetime
import pathlib
import shutil

_KEEP = 3
_TIME_FORMAT = "%Y-%m-%d %H.%M.%S"


def _name_copy(_workbook: pathlib.Path, _time: str) -> str:
    return f"{_workbook.stem} (before PHX export {_time}){_workbook.suffix}"


def _is_unedited_copy(_path: pathlib.Path, _workbook: pathlib.Path) -> bool:
    """Return True if PHX made this file as a copy of the workbook, and nobody has saved it since.

    A copy keeps the modification time of the workbook, which is before the time in the name. Saving it in Excel
    gives it a later one.
    """
    before, after = _name_copy(_workbook, "|").split("|")
    if not (_path.name.startswith(before) and _path.name.endswith(after)):
        return False
    try:
        copied_at = datetime.datetime.strptime(_path.name[len(before) : -len(after)], _TIME_FORMAT)
    except ValueError:
        return False
    return _path.is_file() and not _path.is_symlink() and _path.stat().st_mtime <= copied_at.timestamp()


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
    time = datetime.datetime.now()
    while (copy := _workbook.with_name(_name_copy(_workbook, time.strftime(_TIME_FORMAT)))).exists():
        time += datetime.timedelta(seconds=1)

    with open(_workbook, "rb") as source, open(copy, "xb") as target:  # -- 'x' fails if the file exists
        try:
            shutil.copyfileobj(source, target)
        except OSError:
            copy.unlink()  # -- Half a workbook must not look like a copy
            raise
    shutil.copystat(_workbook, copy)

    with contextlib.suppress(OSError):  # -- The copy is made, and one too many does no harm
        _delete_old_copies(_workbook, copy)
    return copy
