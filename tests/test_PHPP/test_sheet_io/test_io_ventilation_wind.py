# -*- Python Version: 3.10 -*-

"""Tests for PHPP ventilation wind-protection writes."""

import pytest

from PHX.model import building, project
from PHX.model.enums.building import WindExposureType
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model import ventilation_data
from PHX.PHPP.sheet_io.io_ventilation import Ventilation
from PHX.to_PPP.ppp_schemas import ventilation_sections
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import load_shape
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework


def _phpp_connection(_shape_filename: str) -> tuple[FakeXLFramework, PHPPConnection, list[str]]:
    shape = load_shape(_shape_filename)
    ventilation_shape = shape.VENTILATION
    if ventilation_shape.wind_protection_class:
        seed = {
            "I12": ventilation_shape.vent_type.locator_string,
            "I15": ventilation_shape.multi_unit_on.locator_string,
            "I19": ventilation_shape.wind_protection_class.locator_string,
            "I22": ventilation_shape.airtightness_n50.locator_string,
            "I23": ventilation_shape.airtightness_Vn50.locator_string,
        }
    else:
        assert ventilation_shape.wind_coeff_e is not None
        assert ventilation_shape.wind_coeff_f is not None
        seed = {
            "I25": ventilation_shape.wind_coeff_e.locator_string,
            "I26": ventilation_shape.wind_coeff_f.locator_string,
            "I29": ventilation_shape.airtightness_n50.locator_string,
        }

    fake_xl = FakeXLFramework(sheet_names=[ventilation_shape.name], seed={ventilation_shape.name: seed})
    outputs: list[str] = []
    xl = XLConnection(xl_framework=fake_xl, output=outputs.append)
    phpp = object.__new__(PHPPConnection)
    phpp.easyPh = False
    phpp.xl = xl
    phpp.shape = shape
    phpp.ventilation = Ventilation(xl, ventilation_shape)
    return fake_xl, phpp, outputs


def _project(_exposure: WindExposureType, _wind_coefficient_f: float = 15) -> project.PhxProject:
    variant = project.PhxVariant()
    variant.phius_cert.ph_building_data.building_exposure_type = _exposure
    variant.phius_cert.ph_building_data.wind_coefficient_f = _wind_coefficient_f
    variant.phius_cert.ph_building_data.airtightness_n50 = 0.6
    variant.building.zones.append(building.PhxZone(volume_net=150))
    return project.PhxProject(variants=[variant])


# -- (exposure, class number, coefficient e, is a stand-in). A stand-in has the same screening level.
WIND_EXPOSURES = (
    (WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING, 1, 0.10, False),
    (WindExposureType.SEVERAL_SIDES_EXPOSED_MODERATE_SCREENING, 2, 0.07, False),
    (WindExposureType.SEVERAL_SIDES_EXPOSED_HIGH_SCREENING, 3, 0.04, False),
    (WindExposureType.ONE_SIDE_EXPOSED_NO_SCREENING, 1, 0.10, True),
    (WindExposureType.ONE_SIDE_EXPOSED_MODERATE_SCREENING, 2, 0.07, True),
    (WindExposureType.ONE_SIDE_EXPOSED_HIGH_SCREENING, 3, 0.04, True),
    (WindExposureType.USER_DEFINED, 1, 0.10, True),
)
PHPP_CLASSES = {1: "1-No protection", 2: "2-Moderate protection", 3: "3-High protection"}
PPP_CLASSES = {1: "1-No screening", 2: "2-Moderate screening", 3: "3-High screening"}


def test_every_wind_exposure_is_covered():
    assert {exposure for exposure, *_ in WIND_EXPOSURES} == set(WindExposureType)


@pytest.mark.parametrize(("exposure", "class_number", "coefficient_e", "is_stand_in"), WIND_EXPOSURES)
def test_ppp_and_phpp_write_the_same_wind_protection_class(
    exposure: WindExposureType, class_number: int, coefficient_e: float, is_stand_in: bool, caplog
):
    phx_project = _project(exposure)

    ppp_sections = {section.name: section for section in ventilation_sections(phx_project.variants[0])}
    fake_xl_10, phpp_10, outputs_10 = _phpp_connection("EN_10_6.json")
    phpp_10.write_project_airtightness(phx_project)
    fake_xl_9, phpp_9, outputs_9 = _phpp_connection("EN_9_6A.json")
    phpp_9.write_project_airtightness(phx_project)

    ppp_class, phpp_class = PPP_CLASSES[class_number], PHPP_CLASSES[class_number]
    assert ppp_sections["Lueftung_Infiltration_Windschutzkoeffizient"].values == [ppp_class, ""]
    assert fake_xl_10.written_state()["Ventilation"]["K19"] == phpp_class
    assert fake_xl_9.written_state()["Ventilation"]["N25"] == coefficient_e

    # -- Each warning names the modeled exposure and the class that was written.
    ppp_warnings = [record.getMessage() for record in caplog.records]
    phpp_10_warnings = [text for text in outputs_10 if "PHPPWindExposureWarning" in text]
    phpp_9_warnings = [text for text in outputs_9 if "PHPPWindExposureWarning" in text]
    assert [len(w) for w in (ppp_warnings, phpp_10_warnings, phpp_9_warnings)] == [int(is_stand_in)] * 3
    if is_stand_in:
        assert exposure.name in ppp_warnings[0] and ppp_class in ppp_warnings[0]
        assert exposure.name in phpp_10_warnings[0] and phpp_class in phpp_10_warnings[0]
        assert exposure.name in phpp_9_warnings[0] and f"e = {coefficient_e:g}" in phpp_9_warnings[0]


def test_the_stand_in_warning_uses_the_warning_channel_once_per_exposure():
    _, phpp, outputs = _phpp_connection("EN_10_6.json")
    warnings: list[str] = []
    phpp.xl._warn = warnings.append
    phx_project = _project(WindExposureType.ONE_SIDE_EXPOSED_HIGH_SCREENING)
    phx_project.variants.append(_project(WindExposureType.ONE_SIDE_EXPOSED_HIGH_SCREENING).variants[0])

    phpp.write_project_airtightness(phx_project)

    assert [text.strip().split(":")[0] for text in warnings] == ["PHPPWindExposureWarning"]
    assert not any("PHPPWindExposureWarning" in text for text in outputs)


def test_unknown_wind_coefficient_raises_instead_of_falling_back():
    shape = load_shape("EN_10_6.json").VENTILATION

    with pytest.raises(KeyError):
        ventilation_data.VentilationInputItem.wind_protection_class(shape, 0.08)


@pytest.mark.parametrize(("wind_coefficient_f", "warning_expected"), ((20, True), (15, False)))
def test_phpp_10_does_not_write_coefficients_and_warns_for_nondefault_f(
    wind_coefficient_f: float, warning_expected: bool
):
    fake_xl, phpp, outputs = _phpp_connection("EN_10_6.json")

    phpp.write_project_airtightness(_project(WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING, wind_coefficient_f))

    written = fake_xl.written_state()["Ventilation"]
    assert not {"J19", "J20", "M20"}.intersection(written)
    warnings = [message for message in outputs if "PHPPVentilationWarning" in message]
    assert bool(warnings) is warning_expected
    if warning_expected:
        assert len(warnings) == 1
        assert "fixes wind coefficient f at 15" in warnings[0]
        assert "model value 20" in warnings[0]


def test_phpp_9_writes_both_wind_coefficients_without_a_class_write():
    fake_xl, phpp, _ = _phpp_connection("EN_9_6A.json")

    phpp.write_project_airtightness(_project(WindExposureType.SEVERAL_SIDES_EXPOSED_HIGH_SCREENING, 20))

    written = fake_xl.written_state()["Ventilation"]
    assert written["N25"] == 0.04
    assert written["N26"] == 20.0
    assert "K25" not in written


def test_phpp_10_keeps_other_ventilation_writes_unchanged():
    fake_xl, phpp, _ = _phpp_connection("EN_10_6.json")
    phx_project = _project(WindExposureType.SEVERAL_SIDES_EXPOSED_NO_SCREENING)

    phpp.write_project_ventilation_type(phx_project)
    phpp.write_project_airtightness(phx_project)
    phpp.write_project_volume(phx_project)

    written = fake_xl.written_state()["Ventilation"]
    assert written["K12"] == "1-Balanced PH ventilation with HR"
    assert written["K15"] == "x"
    assert written["M22"] == 0.6
    assert written["M23"] == 150.0
