# -*- Python Version: 3.10 -*-

"""The optional-dependency split: the lean path loads no extra, and each guard names its extra.

Every check runs in a child interpreter: this test session has already imported the
optional libraries, so 'sys.modules' here proves nothing. A library is hidden in the
child with 'sys.modules[name] = None'; PHX modules are never reloaded in this process.
"""

import json
import pathlib
import subprocess
import sys
import textwrap

from PHX._phpp_messages import ERROR, parse_messages

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
HBJSON = REPO_ROOT / "tests" / "reference_files" / "from_grasshopper_tests" / "hbjson" / "Multi_Room_Complete.hbjson"
OPTIONAL_LIBRARIES = ("xlwings", "openpyxl", "lxml", "pydantic", "rich")


def _run_child(_code: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(_code)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _guard_message(_hidden: str, _statement: str) -> str:
    """Hide one library in a child, run the statement, and return the ImportError message."""
    result = _run_child(f"""
        import sys
        sys.modules[{_hidden!r}] = None
        try:
            {_statement}
        except ImportError as e:
            print(e)
        else:
            print("NO IMPORT ERROR")
        """)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_lean_conversion_path_loads_no_optional_library() -> None:
    result = _run_child(f"""
        import json, sys
        import PHX.conversion
        from PHX.from_HBJSON import create_project, read_HBJSON_file
        from PHX.to_METr_JSON import metr_builder, metr_json_to_file
        from PHX.to_PPP import ppp_builder, ppp_txt_to_file
        from PHX.to_WUFI_XML import _bug_fixes, xml_builder, xml_txt_to_file

        hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(
            read_HBJSON_file.read_hb_json_from_file({str(HBJSON)!r})
        )
        project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)
        assert metr_builder.generate_metr_json_text(project)
        assert ppp_builder.build_ppp_file(project)
        assert xml_builder.generate_WUFI_XML_from_object(_bug_fixes.split_cooling_into_multiple_systems(project))
        print(json.dumps(sorted({{name.split(".")[0] for name in sys.modules}})))
        """)
    assert result.returncode == 0, result.stderr
    loaded = set(json.loads(result.stdout.strip().splitlines()[-1]))
    assert loaded.isdisjoint(OPTIONAL_LIBRARIES), loaded & set(OPTIONAL_LIBRARIES)


def test_from_PHPP_without_openpyxl_names_the_phpp_extra() -> None:
    message = _guard_message("openpyxl", "import PHX.from_PHPP")
    assert "pip install 'PHX[phpp]'" in message


def test_from_WUFI_XML_reader_without_lxml_names_the_wufi_extra() -> None:
    message = _guard_message("lxml", "import PHX.from_WUFI_XML.read_WUFI_XML_file")
    assert "pip install 'PHX[wufi]'" in message


def test_hbjson_to_phpp_script_without_xlwings_names_the_phpp_extra() -> None:
    script = REPO_ROOT / "PHX" / "hbjson_to_phpp.py"
    code = f"import runpy, sys; sys.modules['xlwings'] = None; runpy.run_path({str(script)!r}, run_name='__main__')"
    result = _run_child(code)

    # -- The script reports a failure as a message for 'PHX.run', and its exit code.
    [(level, message)] = parse_messages(result.stdout)
    assert (result.returncode, level) == (1, ERROR), result.stderr
    assert "pip install 'PHX[phpp]'" in message
    assert "re-run the current Honeybee-PH installer" in message
