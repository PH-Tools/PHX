import subprocess
import sys
import zipfile

import pytest

from PHX.from_HBJSON import _honeybee_ph_version as version_check


def test_matching_honeybee_ph_is_accepted() -> None:
    assert version_check._installed_format_version() == version_check.SUPPORTED_FORMAT_VERSION
    version_check.check_honeybee_ph_version()


def test_honeybee_ph_1_is_refused_without_importing_it(tmp_path) -> None:
    """honeybee-ph 1.x is a honeybee-ph without 'honeybee_ph_utils/format_version.py'."""
    package = tmp_path / "honeybee_ph_utils"
    package.mkdir()
    (package / "__init__.py").write_text("raise SystemExit('honeybee-ph 1.x was imported')")
    code = f"import sys; sys.path.insert(0, {str(tmp_path)!r}); import PHX.from_HBJSON.create_project"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode != 0
    assert "This PHX needs honeybee-ph 2.x" in result.stderr
    assert "is older" in result.stderr
    assert "pip install --upgrade honeybee-ph PHX" in result.stderr


def test_a_zipped_honeybee_ph_2_is_accepted(tmp_path) -> None:
    """A wheel can be put on sys.path as it is."""
    wheel = tmp_path / "honeybee_ph.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("honeybee_ph_utils/__init__.py", "")
        archive.writestr("honeybee_ph_utils/format_version.py", "FORMAT_VERSION = 2")
    code = (
        f"import sys; sys.path.insert(0, {str(wheel)!r}); import PHX.from_HBJSON, honeybee_ph_utils; "
        "print(honeybee_ph_utils.__file__)"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "honeybee_ph.whl" in result.stdout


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
