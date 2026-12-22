import subprocess
import sys

import pytest

from PHX.from_HBJSON import _honeybee_ph_version as version_check


def test_matching_honeybee_ph_is_accepted() -> None:
    assert version_check._installed_format_version() == version_check.SUPPORTED_FORMAT_VERSION
    version_check.check_honeybee_ph_version()


def test_honeybee_ph_1_is_refused_before_anything_else_imports_it() -> None:
    """honeybee-ph 1.x is a honeybee-ph without 'honeybee_ph_utils.format_version'."""
    code = (
        "import importlib.util as u; real = u.find_spec\n"
        "u.find_spec = lambda n, *a: None if n == 'honeybee_ph_utils.format_version' else real(n, *a)\n"
        "import PHX.from_HBJSON.create_project"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode != 0
    assert "This PHX needs honeybee-ph 2.x" in result.stderr
    assert "is older" in result.stderr
    assert "pip install --upgrade honeybee-ph PHX" in result.stderr


def test_a_newer_honeybee_ph_is_refused(monkeypatch) -> None:
    monkeypatch.setattr("honeybee_ph_utils.format_version.FORMAT_VERSION", 3)
    with pytest.raises(version_check.UnsupportedHoneybeePhVersionError, match="is newer"):
        version_check.check_honeybee_ph_version()


def test_without_package_metadata_the_message_still_reads(monkeypatch) -> None:
    def _missing(name: str) -> str:
        raise version_check.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(version_check.metadata, "version", _missing)
    assert "the installed honeybee-ph is older" in str(version_check.UnsupportedHoneybeePhVersionError(1))


def test_bare_PHX_without_honeybee_ph_is_accepted(monkeypatch) -> None:
    monkeypatch.setattr(version_check, "find_spec", lambda name: None)
    assert version_check._installed_format_version() is None
    version_check.check_honeybee_ph_version()
