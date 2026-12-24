# -*- Python Version: 3.10 -*-

"""Copy the PHPP workbook file before an export writes to the open workbook.

PHX never saves the workbook. If the user saves it and only then sees that the export replaced something,
the copy is the way back.
"""

import contextlib
import datetime
import pathlib
import re
import shutil

_KEEP = 3
_LABEL = "before PHX export"


def _find_copies(_workbook: pathlib.Path) -> list[pathlib.Path]:
    """Return the copies that PHX made of this workbook, oldest first. No other file can match."""
    pattern = re.compile(
        rf"{re.escape(_workbook.stem)} \({_LABEL} \d{{4}}-\d\d-\d\d \d\d\.\d\d\.\d\d\){re.escape(_workbook.suffix)}"
    )
    # -- The names differ only in the date and time, so they sort by age.
    return sorted(path for path in _workbook.parent.iterdir() if pattern.fullmatch(path.name) and path.is_file())


def copy_workbook_file(_workbook: pathlib.Path) -> pathlib.Path:
    """Copy the saved workbook file, beside itself, and keep only the newest three of these copies.

    The copy holds what is saved, and not the unsaved changes in Excel. Raises OSError if it cannot be made, and
    then deletes nothing.

    Arguments:
    ----------
        * _workbook (pathlib.Path): The workbook file, such as 'House.xlsx'.

    Returns:
    --------
        * (pathlib.Path): The copy, such as 'House (before PHX export 2026-12-23 14.05.09).xlsx'.
    """
    now = datetime.datetime.now()
    copy = _workbook.with_name(f"{_workbook.stem} ({_LABEL} {now:%Y-%m-%d %H.%M.%S}){_workbook.suffix}")
    try:
        shutil.copy2(_workbook, copy)
    except OSError:
        copy.unlink(missing_ok=True)  # -- Half a workbook must not look like a copy
        raise
    for old_copy in _find_copies(_workbook)[:-_KEEP]:
        with contextlib.suppress(OSError):  # -- One copy too many does no harm
            old_copy.unlink()
    return copy
