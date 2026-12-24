# -*- Python Version: 3.10 -*-

"""The PPP export refuses a project with more than one Variant.

See: https://github.com/PH-Tools/PHX/issues/394
"""

import json
import pathlib
import sys

import pytest

from PHX import hbjson_to_ppp, run
from PHX.model.components import PhxComponentOpaque
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_PPP.ppp_builder import PppSeveralVariantsError, build_ppp_file
from tests.test_from_HBJSON.test_shared_segment_exposure import _two_segment_model

REPO_ROOT = pathlib.Path(__file__).parents[2]
MESSAGE = r"A PPP file describes one building, but this project has 2 Variants.*Variant 1 '.*'; Variant 2 '.*'\."


def test_two_variants_are_refused_by_name_before_the_size_limits() -> None:
    project = PhxProject(variants=[PhxVariant(name="Tower"), PhxVariant(name="Podium")])
    for _ in range(100):
        project.variants[0].building.add_component(PhxComponentOpaque())

    with pytest.raises(PppSeveralVariantsError) as error:
        build_ppp_file(project)

    assert "has 2 Variants" in str(error.value)
    assert "Variant 1 'Tower'; Variant 2 'Podium'." in str(error.value)
    assert "'is_certified' to False on every Building Segment except one" in str(error.value)


@pytest.fixture
def two_segment_hbjson(tmp_path) -> pathlib.Path:
    """A model with two certified Building Segments."""
    path = tmp_path / "two_segments.hbjson"
    path.write_text(json.dumps(_two_segment_model(True, True).to_dict()))
    return path


def test_a_refused_export_writes_no_file_and_exits_with_the_message(two_segment_hbjson, tmp_path) -> None:
    with pytest.raises(SystemExit, match=f"^{MESSAGE}"):
        hbjson_to_ppp.main(["hbjson_to_ppp.py", str(two_segment_hbjson), "refused", str(tmp_path)])

    assert not (tmp_path / "refused.ppp").exists()


def test_the_grasshopper_component_gets_the_message_without_a_traceback(
    two_segment_hbjson, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("PYTHONPATH", str(REPO_ROOT))
    script = str(REPO_ROOT / "PHX" / "hbjson_to_ppp.py")

    with pytest.raises(Exception, match=MESSAGE) as error:
        run._run_subprocess([sys.executable, script, str(two_segment_hbjson), "refused", str(tmp_path)])

    assert "Traceback" not in str(error.value)
    assert not (tmp_path / "refused.ppp").exists()
