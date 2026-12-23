# -*- Python Version: 3.10 -*-

"""Tests for the METr loader's browser-free parts (no METr, no Playwright)."""

import subprocess

import metr_web
import pytest


@pytest.mark.parametrize(
    "dialog_type, message, expected",
    [
        ("confirm", "''Store & Sync in the cloud'' is not checked. Last changes could not have been saved.", True),
        ("confirm", "Delete the category?", False),
        ("alert", "Store & Sync is not checked", False),
        ("beforeunload", "", False),
    ],
)
def test_only_the_load_question_is_accepted(dialog_type, message, expected):
    assert metr_web.is_load_question(dialog_type, message) is expected


def test_headline_results_in_si_and_ip():
    record = {key: [100.0, 15, 40] for key in metr_web.RESULTS}
    record["r_CD"] = [485.8339, 15, 40]
    results = metr_web.headline_results(record)
    assert results["Cooling demand"] == {
        "si": 485.8339,
        "si_unit": "kWh/m2yr",
        "ip": 154.01,
        "ip_unit": "kBtu/ft2yr",
    }
    assert results["Source energy"] == {"si": 100.0, "si_unit": "kWh/person-yr"}


def test_folder_git_would_track_is_refused(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("_private/\n")
    assert metr_web.would_be_committed(tmp_path / "results" / "new")
    assert not metr_web.would_be_committed(tmp_path / "_private" / "results")


def test_folder_outside_git_is_allowed(tmp_path):
    assert not metr_web.would_be_committed(tmp_path / "results")


def test_results_inside_the_checkout_are_refused(tmp_path, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True)
    model = tmp_path / "model.json"
    model.write_text("{}")
    monkeypatch.setattr(metr_web, "HOME", tmp_path / "home")
    with pytest.raises(SystemExit) as error:
        metr_web.parse_args([str(model), "--out", str(tmp_path / "repo" / "results")])
    assert error.value.code == 2
    assert "git would track the results" in capsys.readouterr().err
