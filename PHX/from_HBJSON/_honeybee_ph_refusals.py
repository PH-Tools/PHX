# -*- Python Version: 3.10 -*-

"""Tell the refusals of honeybee-ph from errors.

Honeybee-PH refuses a model with a plain ValueError, which is also what a real bug can raise. While Honeybee reads or
scales a model, it catches either one and raises its own exception, with the text of the first.
"""

import linecache
import traceback
from collections.abc import Iterator
from contextlib import contextmanager

from PHX.model.refusal import ModelRefusedError

_HONEYBEE_PH_PACKAGES = {"honeybee_ph", "honeybee_energy_ph", "honeybee_phhvac", "honeybee_ph_utils"}
_HONEYBEE_PACKAGES = {"honeybee", "honeybee_energy"}


def _package_that_raised(_error: BaseException) -> str:
    """Return the package whose 'raise' statement raised this, or "" if it came from something that failed."""
    *_, (frame, line_number) = traceback.walk_tb(_error.__traceback__)
    if not linecache.getline(frame.f_code.co_filename, line_number).lstrip().startswith("raise "):
        return ""
    return frame.f_globals.get("__name__", "").partition(".")[0]


def _is_refusal(_error: BaseException | None) -> bool:
    """Return True if honeybee-ph raised this on purpose about its input, or if it only passes on such an error."""
    while _error is not None:
        package = _package_that_raised(_error)
        if package not in _HONEYBEE_PH_PACKAGES | _HONEYBEE_PACKAGES:
            return False
        if package in _HONEYBEE_PH_PACKAGES and (
            isinstance(_error, ValueError)
            # -- Its own classes for a value it does not know, some of which raise a plain Exception themselves.
            or type(_error).__module__.partition(".")[0] in _HONEYBEE_PH_PACKAGES
            or (type(_error) is Exception and _error.__context__ is None)
        ):
            return True
        _error = _error.__cause__ or _error.__context__
    return False


@contextmanager
def honeybee_ph_refusals() -> Iterator[None]:
    """Raise ModelRefusedError if honeybee-ph refuses the model. Leave any other exception as it is.

    Put it around the calls that read, scale or check a model, and not around a whole conversion.
    """
    try:
        yield
    except Exception as e:
        if not _is_refusal(e):
            raise
        raise ModelRefusedError(str(e)) from e
