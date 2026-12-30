# -*- Python Version: 3.10 -*-

"""Tests for PPP schema functions."""

import logging
import pathlib

import pytest

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.model.building import PhxZone
from PHX.model.components import (
    PhxApertureElement,
    PhxComponentAperture,
    PhxComponentOpaque,
    PhxComponentThermalBridge,
)
from PHX.model.constructions import PhxConstructionOpaque, PhxConstructionWindow
from PHX.model.enums.building import WindExposureType
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_PPP.ppp_builder import _build_frame_map, _build_glazing_map, build_ppp_file
from PHX.to_PPP.ppp_schemas import (
    _pad_num,
    _pad_num_offset,
    _pad_text,
    overbuilt_sections,
    shading_sections,
    thermal_bridge_sections,
    user_component_sections,
    ventilation_sections,
    window_sections,
)

APERTURE_HBJSON_FILE = pathlib.Path("tests", "test_xl_replay", "fixtures", "Multi_Room_Apertures.hbjson")


def test_pad_text():
    result = _pad_text(["a", "b"], 5)
    assert result == ["a", "b", "-", "-", "-"]


def test_pad_num():
    result = _pad_num(["1", "2"], 4)
    assert result == ["1", "2", "", ""]


def test_pad_num_offset():
    result = _pad_num_offset(["1", "2"], 5)
    assert result == ["", "1", "2", "", ""]
    assert len(result) == 5


def test_overbuilt_sections():
    sections = overbuilt_sections()
    assert len(sections) == 5
    assert all(s.rows == 1 and s.cols == 1 for s in sections)


@pytest.mark.parametrize(
    ("psi_attribute", "frame_row_index", "expected_values"),
    [
        ("psi_install", 43, ("0.002500", "0.005000")),
        ("psi_glazing", 37, ("0.010000", "0.020000")),
    ],
)
def test_distinct_frame_psi_values_create_distinct_rows_and_window_references(
    psi_attribute: str,
    frame_row_index: int,
    expected_values: tuple[str, str],
):
    project = PhxProject()
    variant = PhxVariant()
    project.add_new_variant(variant)

    opaque_component = PhxComponentOpaque()
    variant.building.add_component(opaque_component)

    for index, psi_value in enumerate((0.01, 0.02), start=1):
        window_type = PhxConstructionWindow(display_name=f"Window type {index}")
        window_type.frame_type_display_name = "Shared frame"
        window_type.glazing_type_display_name = "Shared glazing"
        setattr(window_type.frame_left, psi_attribute, psi_value)
        project.add_new_window_type(window_type, f"window-type-{index}")

        aperture = PhxComponentAperture(opaque_component)
        aperture.set_window_type(window_type)
        element = PhxApertureElement(aperture)
        element.display_name = f"Window {index}"
        aperture.add_element(element)
        opaque_component.apertures.append(aperture)

    glazing_map = _build_glazing_map(project)
    frame_map = _build_frame_map(project)

    assert len(frame_map) == 2

    frame_section = next(
        section
        for section in user_component_sections(project, glazing_map, frame_map, {})
        if section.name == "Komponenten_user_Fensterrahmen"
    )
    assert frame_section.values[0] == "Shared frame"
    assert frame_section.values[44] == "Shared frame"
    assert frame_section.values[frame_row_index] == expected_values[0]
    assert frame_section.values[44 + frame_row_index] == expected_values[1]

    window_frame_section = next(
        section for section in window_sections(variant, {}, glazing_map, frame_map) if section.name == "Fenster_Rahmen"
    )
    assert window_frame_section.values[:2] == ["01ud-Shared frame", "02ud-Shared frame"]


def test_a_surface_keeps_its_assembly_when_name_key_and_identifier_all_differ():
    # -- As in a project from an HBJSON: the key is the Honeybee identifier, and PHX makes its own.
    project = PhxProject(variants=[PhxVariant()])
    for key in ("slab_key", "wall_key"):
        project.add_assembly_type(PhxConstructionOpaque(display_name=f"Name of {key}"), key)
    wall = PhxComponentOpaque()
    wall.set_assembly_type(project.assembly_types["wall_key"])
    project.variants[0].building.add_component(wall)

    sections = {section.name: section for section in build_ppp_file(project).sections}

    assert sections["Flaechen_Flaecheneingabe_Bauteilaufbau"].values[0] == "84ud-Name of wall_key"
    assert sections["Flaechen_Flaecheneingabe_Nr_Bausystem"].values[0] == "Name of wall_key"
    # -- '84' is the second row of the Assembly table.
    assert sections["Komponenten_user_Bauteilaufbauten"].values[4] == "Name of wall_key"


@pytest.mark.parametrize(
    ("quantity", "expected_count", "expected_length"),
    [
        (0, "1", "0.000000"),
        (2.5, "1", "7.500000"),
        (3, "3", "3.000000"),
    ],
)
def test_thermal_bridge_quantity_zero_fraction_and_whole(
    quantity: float,
    expected_count: str,
    expected_length: str,
):
    variant = PhxVariant()
    zone = PhxZone()
    variant.building.add_zone(zone)

    tb = PhxComponentThermalBridge()
    tb.display_name = "Test bridge"
    tb.length = 3.0
    tb.quantity = quantity
    zone.add_thermal_bridge(tb)

    sections = {section.name: section for section in thermal_bridge_sections(variant)}
    assert sections["Flaechen_Waermebrueckeneingabe_Anzahl"].values[0] == expected_count
    assert sections["Flaechen_Waermebrueckeneingabe_Ermittlung_Laenge"].values[0] == expected_length


@pytest.mark.parametrize(
    ("exposure", "expected"),
    [
        (WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING, "1-No screening"),
        (WindExposureType.SEVERAL_SIDES_EXPOSED_MODERATE_SCREENING, "2-Moderate screening"),
        (WindExposureType.SEVERAL_SIDES_EXPOSED_HIGH_SCREENING, "3-High screening"),
    ],
)
def test_ventilation_sections_write_n50_and_wind_exposure(exposure, expected):
    variant = PhxVariant()
    variant.phius_cert.ph_building_data.airtightness_n50 = 0.45
    variant.phius_cert.ph_building_data.building_exposure_type = exposure

    sections = {section.name: section for section in ventilation_sections(variant)}

    assert sections["Lueftung_Infiltrationsluftwechsel_Drucktestluftwechsel"].values == ["0.450000"]
    assert sections["Lueftung_Infiltration_Windschutzkoeffizient"].values == [expected, ""]


@pytest.mark.parametrize(
    ("exposure", "expected"),
    [
        (WindExposureType.ONE_SIDE_EXPOSED_NO_SCREENING, "1-No screening"),
        (WindExposureType.ONE_SIDE_EXPOSED_MODERATE_SCREENING, "2-Moderate screening"),
        (WindExposureType.ONE_SIDE_EXPOSED_HIGH_SCREENING, "3-High screening"),
        (WindExposureType.USER_DEFINED, "1-No screening"),
    ],
)
def test_ventilation_sections_warn_on_exposure_the_ppp_cannot_hold(exposure, expected, caplog):
    variant = PhxVariant()
    variant.phius_cert.ph_building_data.building_exposure_type = exposure

    with caplog.at_level(logging.WARNING):
        sections = {section.name: section for section in ventilation_sections(variant)}

    assert sections["Lueftung_Infiltration_Windschutzkoeffizient"].values == [expected, ""]
    assert exposure.name in caplog.text and expected in caplog.text


# -- Shading -------------------------------------------------------------------


def _shading(**_dimensions: float) -> tuple[PhxVariant, PhxApertureElement]:
    """A variant with one window, 0.21 m behind the wall surface, with side frames of 0.05 and 0.09 m."""
    window_type = PhxConstructionWindow()
    window_type.frame_left.width, window_type.frame_right.width = 0.05, 0.09
    variant, wall = PhxVariant(), PhxComponentOpaque()
    aperture = PhxComponentAperture(wall)
    aperture.set_window_type(window_type)
    aperture.install_depth = 0.21
    element = PhxApertureElement(aperture)
    for name, value in _dimensions.items():
        setattr(element.shading_dimensions, name, value)
    aperture.add_element(element)
    wall.apertures.append(aperture)
    variant.building.add_component(wall)
    return variant, element


def _first_values(_variant: PhxVariant) -> dict[str, str]:
    return {section.name.removeprefix("Verschattung_"): section.values[0] for section in shading_sections(_variant)}


def test_each_shading_dimension_is_in_its_own_range(reset_class_counters):
    variant, _ = _shading(h_hori=4.5, d_hori=21.0, o_reveal=0.11, d_reveal=0.07, o_over=0.95, d_over=0.31)

    # -- 'Hoehe' is a height, 'Entfernung' and 'Abstand' are distances, and 'Tiefe' is a depth
    assert _first_values(variant) == {
        "Hoehe_Hori": "4.500000",
        "Entfernung_Hori": "21.000000",
        "Tiefe_Laibung": "0.110000",
        "Abstand_Laibung": "0.070000",
        "Tiefe_Ueberstand": "0.950000",
        "Abstand_Ueberstand": "0.310000",
        "Zusaetzlicher_Faktor": "",
        "S_Zusaetzlicher_Faktor": "",
    }


@pytest.mark.parametrize("factor, reveal", [(None, ("0.210000", "0.070000")), (0.8, ("", ""))])
def test_the_install_depth_is_the_reveal_as_in_the_phpp_export(reset_class_counters, factor, reveal):
    # -- Authored factors can already hold the reveal
    variant, element = _shading()
    element.winter_shading_factor = factor

    values = _first_values(variant)

    assert (values["Tiefe_Laibung"], values["Abstand_Laibung"]) == reveal


def test_the_ppp_of_an_hbjson_file_has_the_shading_of_each_window_in_its_row():
    hb_json_dict = read_HBJSON_file.read_hb_json_from_file(APERTURE_HBJSON_FILE)
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)
    lines = build_ppp_file(create_project.convert_hb_model_to_PhxProject(hb_model)).to_lines()

    def first_five(_name: str) -> list[str]:
        header = lines.index(f'"{_name}",152,1')
        return lines[header + 1 : header + 6]

    # -- B, C and D have authored factors. B has no authored reveal, so it gets none.
    assert first_five("Fenster_Bezeichnung_Pos") == ["Win_A", "Win_B", "Win_C", "Win_D", "Win_E"]
    assert first_five("Verschattung_Tiefe_Laibung") == ["0.101600", "", "0.160000", "0.110000", "0.101600"]
    assert first_five("Verschattung_Abstand_Laibung") == ["0.100000", "", "0.090000", "0.070000", "0.100000"]
    assert first_five("Verschattung_Zusaetzlicher_Faktor") == ["", "0.920000", "0.830000", "0.610000", ""]
