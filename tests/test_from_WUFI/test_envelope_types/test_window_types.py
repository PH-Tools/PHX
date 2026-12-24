import json
from pathlib import Path

import pytest

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.phx_schemas import _PhxConstructionWindow
from PHX.from_WUFI_XML.read_WUFI_XML_file import Tag, get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject, WufiWindowType
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from tests.test_from_WUFI._round_trip import round_trip


def test_window_type_reads_distinct_frame_sides() -> None:
    wufi_window_type = WufiWindowType(
        IdentNr=1,
        Name="Asymmetric frame",
        Uw_Detailed=True,
        GlazingFrameDetailed=True,
        FrameFactor=0.3,
        U_Value=0.8,
        U_Value_Glazing=0.7,
        MeanEmissivity=0.04,
        g_Value=0.5,
        SHGC_Hemispherical=0.45,
        U_Value_Frame=1.0,
        Frame_Width_Left=0.11,
        Frame_U_Left=1.1,
        Glazing_Psi_Left=0.011,
        Frame_Psi_Left=0.021,
        Frame_Width_Right=0.12,
        Frame_U_Right=1.2,
        Glazing_Psi_Right=0.012,
        Frame_Psi_Right=0.022,
        Frame_Width_Top=0.13,
        Frame_U_Top=1.3,
        Glazing_Psi_Top=0.013,
        Frame_Psi_Top=0.023,
        Frame_Width_Bottom=0.14,
        Frame_U_Bottom=1.4,
        Glazing_Psi_Bottom=0.014,
        Frame_Psi_Bottom=0.024,
    )

    phx_window_type = _PhxConstructionWindow(wufi_window_type)

    assert (
        phx_window_type.frame_left.width,
        phx_window_type.frame_left.u_value,
        phx_window_type.frame_left.psi_glazing,
        phx_window_type.frame_left.psi_install,
    ) == (0.11, 1.1, 0.011, 0.021)
    assert (
        phx_window_type.frame_right.width,
        phx_window_type.frame_right.u_value,
        phx_window_type.frame_right.psi_glazing,
        phx_window_type.frame_right.psi_install,
    ) == (0.12, 1.2, 0.012, 0.022)
    assert (
        phx_window_type.frame_top.width,
        phx_window_type.frame_top.u_value,
        phx_window_type.frame_top.psi_glazing,
        phx_window_type.frame_top.psi_install,
    ) == (0.13, 1.3, 0.013, 0.023)
    assert (
        phx_window_type.frame_bottom.width,
        phx_window_type.frame_bottom.u_value,
        phx_window_type.frame_bottom.psi_glazing,
        phx_window_type.frame_bottom.psi_install,
    ) == (0.14, 1.4, 0.014, 0.024)


def test_window_type_explicit_zero_psi_install_is_kept() -> None:
    """An explicit 0.0 psi-install (eg. a mulled edge) must NOT fall back to the previous side."""
    wufi_window_type = WufiWindowType(
        IdentNr=1,
        Name="Mulled right edge",
        Uw_Detailed=True,
        GlazingFrameDetailed=True,
        FrameFactor=0.3,
        U_Value=0.8,
        U_Value_Glazing=0.7,
        MeanEmissivity=0.04,
        g_Value=0.5,
        SHGC_Hemispherical=0.45,
        U_Value_Frame=1.0,
        Frame_Width_Left=0.11,
        Frame_U_Left=1.1,
        Glazing_Psi_Left=0.011,
        Frame_Psi_Left=0.10,
        Frame_Width_Right=0.11,
        Frame_U_Right=1.1,
        Glazing_Psi_Right=0.0,
        Frame_Psi_Right=0.0,
        Frame_Width_Top=0.11,
        Frame_U_Top=1.1,
        Glazing_Psi_Top=0.011,
        Frame_Psi_Top=0.10,
        Frame_Width_Bottom=0.11,
        Frame_U_Bottom=1.1,
        Glazing_Psi_Bottom=0.011,
        Frame_Psi_Bottom=0.10,
    )

    phx_window_type = _PhxConstructionWindow(wufi_window_type)

    assert phx_window_type.frame_left.psi_install == 0.10
    assert phx_window_type.frame_right.psi_install == 0.0  # NOT 0.10
    assert phx_window_type.frame_right.psi_glazing == 0.0  # NOT 0.011
    assert phx_window_type.frame_top.psi_install == 0.10
    assert phx_window_type.frame_bottom.psi_install == 0.10


def test_window_type_missing_side_falls_back_to_previous() -> None:
    """A side with no data (None) still inherits from the previously-parsed side."""
    wufi_window_type = WufiWindowType(
        IdentNr=1,
        Name="Left only",
        Uw_Detailed=True,
        GlazingFrameDetailed=True,
        FrameFactor=0.3,
        U_Value=0.8,
        U_Value_Glazing=0.7,
        MeanEmissivity=0.04,
        g_Value=0.5,
        SHGC_Hemispherical=0.45,
        U_Value_Frame=1.0,
        Frame_Width_Left=0.11,
        Frame_U_Left=1.1,
        Glazing_Psi_Left=0.011,
        Frame_Psi_Left=0.021,
    )

    phx_window_type = _PhxConstructionWindow(wufi_window_type)

    for frame_element in (
        phx_window_type.frame_right,
        phx_window_type.frame_top,
        phx_window_type.frame_bottom,
    ):
        assert frame_element.width == 0.11
        assert frame_element.u_value == 1.1
        assert frame_element.psi_glazing == 0.011
        assert frame_element.psi_install == 0.021


def _window_type_with_blank_frame_u_value(**_sides) -> WufiWindowType:
    values = {
        "IdentNr": 1,
        "Name": "Type A",
        "Uw_Detailed": True,
        "GlazingFrameDetailed": False,
        "FrameFactor": 0.75,
        "U_Value": 0.8,
        "U_Value_Glazing": 0.7,
        "MeanEmissivity": 0.8,
        "g_Value": 0.5,
        "SHGC_Hemispherical": 0.5,
        "U_Value_Frame": Tag(None, "U_Value_Frame", {}),
    }
    return WufiWindowType.model_validate(values | _sides)


def test_blank_frame_u_value_is_the_mean_of_the_four_sides() -> None:
    """The overall value is blank, so it comes from the sides, and the sides stay as they are (#344)."""
    window_type = _PhxConstructionWindow(
        _window_type_with_blank_frame_u_value(Frame_U_Left=1.0, Frame_U_Right=2.0, Frame_U_Top=0.0, Frame_U_Bottom=5.0)
    )
    assert window_type.u_value_frame == 2.0
    sides = (window_type.frame_left, window_type.frame_right, window_type.frame_top, window_type.frame_bottom)
    assert [side.u_value for side in sides] == [1.0, 2.0, 0.0, 5.0]


def test_blank_frame_u_value_with_a_left_out_side_uses_the_side_before_it() -> None:
    """WUFI leaves out a side which is the same as the one before it."""
    window_type = _PhxConstructionWindow(_window_type_with_blank_frame_u_value(Frame_U_Left=1.0, Frame_U_Top=2.0))
    assert [frame.u_value for frame in window_type.frames] == [2.0, 1.0, 2.0, 1.0]
    assert window_type.u_value_frame == 1.5


@pytest.mark.parametrize(
    "sides, blank_field",
    [
        ({"Frame_U_Left": 1.0, "Frame_U_Right": 1.0, "Frame_U_Top": None, "Frame_U_Bottom": 1.0}, "Frame_U_Top"),
        ({"Frame_U_Right": 1.0, "Frame_U_Top": 1.0, "Frame_U_Bottom": 1.0}, "Frame_U_Left"),
    ],
    ids=["a blank side", "no first side"],
)
@pytest.mark.parametrize("attributes", [{}, {"unit": "W/m²K"}], ids=["without units", "with units"])
def test_blank_frame_u_value_with_a_missing_side_is_refused(sides, blank_field, attributes) -> None:
    tags = {name: Tag(None if value is None else str(value), name, attributes) for name, value in sides.items()}
    with pytest.raises(ValueError, match=rf"'Type A' .*'U_Value_Frame' is blank, and so is {blank_field}\."):
        _PhxConstructionWindow(_window_type_with_blank_frame_u_value(**tags))


def test_wufi_saved_file_with_a_blank_frame_u_value_imports_and_exports() -> None:
    """The WUFI-saved School.xml leaves the overall frame U-value of window type 7 blank (#344)."""
    source = Path("tests", "reference_files", "from_WUFI", "wufi_xml", "School.xml")
    project = convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(source)))

    for window_type in (project.window_types["7"], round_trip(project).window_types["7"]):
        assert [frame.u_value for frame in window_type.frames] == [0.7382] * 4
        assert [frame.width for frame in window_type.frames] == [0.0762, 0.0762, 1.4478, 0.0762]
        assert window_type.u_value_frame == pytest.approx(0.7382)

    (metr_window,) = [w for w in json.loads(generate_metr_json_text(project))["lWindow"] if w["id"] == 7]
    assert metr_window["Ufr"] == pytest.approx(0.7382)
    assert metr_window["lrtbFrU"] == [0.7382] * 4


# -- Check the number of window types
def test_window_types_loaded_MF_LOWRISE(
    phx_project_from_wufi_xml_MF_LOWRISE: PhxProject,
) -> None:
    win_types = phx_project_from_wufi_xml_MF_LOWRISE.window_types
    assert len(win_types) == 5


def test_window_types_loaded_MF_MIDRISE(
    phx_project_from_wufi_xml_MF_MIDRISE: PhxProject,
) -> None:
    win_types = phx_project_from_wufi_xml_MF_MIDRISE.window_types
    assert len(win_types) == 77


def test_window_types_loaded_MF_10_STORY_NO_WIN(
    phx_project_from_wufi_xml_MF_10_STORY_NO_WIN: PhxProject,
) -> None:
    win_types = phx_project_from_wufi_xml_MF_10_STORY_NO_WIN.window_types
    assert len(win_types) == 0


# --- Check the actual window types
def test_got_all_win_types_MF_LOWRISE(phx_project_from_wufi_xml_MF_LOWRISE: PhxProject) -> None:
    assert len(phx_project_from_wufi_xml_MF_LOWRISE.window_types) == 5

    type_1 = phx_project_from_wufi_xml_MF_LOWRISE.get_window_types_by_name("MF_YKK_YES 45 XT")
    assert len(type_1) == 1

    type_2 = phx_project_from_wufi_xml_MF_LOWRISE.get_window_types_by_name("MF_YKK_YES 45 XT_spandrel")
    assert len(type_2) == 1

    type_3 = phx_project_from_wufi_xml_MF_LOWRISE.get_window_types_by_name("MF_YKK_YES 35 XT_medium entrance")
    assert len(type_3) == 1

    type_4 = phx_project_from_wufi_xml_MF_LOWRISE.get_window_types_by_name("Wythe_76 MD_Triple pane_SHGC .34_Fixed")
    assert len(type_4) == 1

    type_5 = phx_project_from_wufi_xml_MF_LOWRISE.get_window_types_by_name("Wythe_76 MD_Triple pane_SHGC .34_Awning")
    assert len(type_5) == 1
