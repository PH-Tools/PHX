# -*- Python Version: 3.10 -*-

"""Tests for the METr loader's browser-free parts (no METr, no Playwright)."""

import subprocess

import metr_web
import pytest

LOAD_QUESTION = "''Store & Sync in the cloud'' is not checked. Last changes could not have been saved. Continue?"


@pytest.mark.parametrize(
    "dialog_type, message, expected",
    [
        ("confirm", LOAD_QUESTION, True),
        ("confirm", "Sync is not checked. Delete local copy?", False),
        ("confirm", LOAD_QUESTION + " This deletes the project.", False),
        ("alert", LOAD_QUESTION, False),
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
    assert not metr_web.would_be_committed(tmp_path / "_private")
    assert not metr_web.would_be_committed(tmp_path / "_private" / "results")


def test_folder_outside_git_is_allowed(tmp_path):
    assert not metr_web.would_be_committed(tmp_path / "results")


def test_results_inside_the_checkout_are_refused(tmp_path, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True)
    model = tmp_path / "model.json"
    model.write_text('{"lVariant": []}')
    monkeypatch.setattr(metr_web, "HOME", tmp_path / "home")
    with pytest.raises(SystemExit) as error:
        metr_web.parse_args([str(model), "--out", str(tmp_path / "repo" / "results")])
    assert error.value.code == 2
    assert "git would track the results" in capsys.readouterr().err


def test_file_that_is_not_a_metr_model_is_refused(tmp_path, capsys):
    (tmp_path / "other.json").write_text("{}")
    with pytest.raises(SystemExit):
        metr_web.parse_args([str(tmp_path / "other.json")])
    assert "not a METr JSON file" in capsys.readouterr().err


@pytest.mark.parametrize(
    "body, expected",
    [
        ("Tree\nStatus\nError(s)", "Status\nError(s)"),
        ("Status\nError(s)", "Status\nError(s)"),
        ("Error(s)", "Error(s)"),
    ],
)
def test_panel_text(body, expected):
    assert metr_web.panel_text(body) == expected


def test_server_failure_is_retried_in_a_new_folder(tmp_path, monkeypatch):
    folders = []

    def fake_run_file(_context, _path, _folder, _calculate, _pause_s):
        folders.append(_folder)
        if len(folders) == 1:
            (_folder / "failed.png").touch()
            raise metr_web.MetrServerError("empty reply")

    monkeypatch.setattr(metr_web, "run_file", fake_run_file)
    assert metr_web.run_with_retries(None, tmp_path / "model.json", tmp_path, True)
    assert len(set(folders)) == 2
    assert list(folders[1].iterdir()) == []


def test_model_error_is_not_retried(tmp_path, monkeypatch):
    calls = []

    def fake_run_file(*_args, **_kwargs):
        calls.append(1)
        raise metr_web.MetrError("no latitude")

    monkeypatch.setattr(metr_web, "run_file", fake_run_file)
    assert not metr_web.run_with_retries(None, tmp_path / "model.json", tmp_path, True)
    assert len(calls) == 1


class FakePage:
    """METr after 'Check data', where the shading button appears only on the third look."""

    def __init__(self, selected=1):
        self.looks, self.clicks, self.selected = 0, 0, selected

    @property
    def first(self):
        return self

    def get_by_role(self, *_args, **_kwargs):
        return self

    def get_by_text(self, *_args, **_kwargs):
        return self

    def is_enabled(self):
        return False

    def is_visible(self):
        self.looks += 1
        return self.looks >= 3

    def click(self):
        self.clicks += 1

    def wait_for_timeout(self, _ms):
        pass

    def inner_text(self, _selector):
        return "Status\nOK" if self.clicks else f"Status\n{metr_web.SHADING_MESSAGE}"

    def evaluate(self, _script):
        if _script.endswith("idVar"):
            return self.selected
        return {"r_HD": [1.0]} if self.clicks else None


def test_shading_button_that_appears_late_is_clicked_once(monkeypatch):
    monkeypatch.setattr(metr_web, "CALC_TIMEOUT_S", 5)
    page = FakePage()
    assert metr_web.calculate(page, 1, []) == {"r_HD": [1.0]}
    assert page.clicks == 1


def test_results_are_refused_when_another_case_is_selected_while_calculating():
    with pytest.raises(metr_web.MetrError, match="moved to case 2 while calculating case 1"):
        metr_web.calculate(FakePage(selected=2), 1, [])
