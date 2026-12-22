# -*- Python Version: 3.10 -*-

"""Refuse a honeybee-ph release that this PHX cannot read, before anything else imports it.

The package metadata already asks for a matching honeybee-ph, but pip can be told to ignore it and a
folder copied into a Rhino installation has none. So this reads the installed code, not its version number.
"""

from importlib import metadata
from importlib.machinery import PathFinder
from importlib.util import find_spec

# -- The Honeybee-PH object and file format this PHX reads ('honeybee_ph_utils.format_version').
SUPPORTED_FORMAT_VERSION = 2


class UnsupportedHoneybeePhVersionError(ImportError):
    """The installed honeybee-ph is older or newer than this PHX can read."""

    def __init__(self, found_format: int) -> None:
        try:
            installed = f"honeybee-ph {metadata.version('honeybee-ph')}"
        except metadata.PackageNotFoundError:
            installed = "the installed honeybee-ph"
        age = "older" if found_format < SUPPORTED_FORMAT_VERSION else "newer"
        super().__init__(
            f"This PHX needs honeybee-ph {SUPPORTED_FORMAT_VERSION}.x, but {installed} is {age}. Nothing was "
            "exported.\nUpdate both packages, then try again:\n"
            "  - Rhino / Grasshopper: download and run the latest hbph_installer.ghx from "
            "https://github.com/PH-Tools/honeybee_grasshopper_ph/releases/latest and restart Rhino.\n"
            "  - Python: pip install --upgrade honeybee-ph PHX"
        )


def _installed_format_version() -> int | None:
    """Return the format of the importable honeybee-ph, or None without honeybee-ph (the bare PHX path)."""
    spec = find_spec("honeybee_ph_utils")
    if spec is None:
        return None
    # -- PathFinder looks without importing the package: honeybee-ph 1.x would register its extensions on Honeybee.
    if PathFinder.find_spec("honeybee_ph_utils.format_version", spec.submodule_search_locations) is None:
        return 1
    from honeybee_ph_utils.format_version import FORMAT_VERSION

    return FORMAT_VERSION


def check_honeybee_ph_version() -> None:
    """Raise UnsupportedHoneybeePhVersionError if honeybee-ph is installed and this PHX cannot read it."""
    found_format = _installed_format_version()
    if found_format is not None and found_format != SUPPORTED_FORMAT_VERSION:
        raise UnsupportedHoneybeePhVersionError(found_format)
