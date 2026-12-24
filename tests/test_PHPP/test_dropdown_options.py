"""Each PHPP drop-down needs an enum member and its label in every shape file of that PHPP version.

A member without a label in one of the files fails only when a model that uses it is exported to that
version. PHPP also rejects a label that differs from its own list, so copy the label out of the workbook.
"""

import json
import pathlib
from enum import Enum
from functools import reduce
from operator import getitem

import pytest

from PHX.model.certification import WIND_COEFFICIENTS_E
from PHX.model.enums import hvac
from PHX.model.enums import phi_certification_phpp_9 as phpp_9
from PHX.model.enums import phi_certification_phpp_10 as phpp_10

SHAPE_FILES = sorted((pathlib.Path(__file__).parents[2] / "PHX/PHPP/phpp_localization").glob("EN_*.json"))

ALL_VERSIONS = {
    "SUMM_VENT.columns.hrv_summer_mode": hvac.PhxSummerBypassMode,
    "DHW.tanks.tank_type": hvac.PhxHotWaterTankType,
}
BY_MAJOR_VERSION = {
    "9": {
        "VERIFICATION.phi_building_category_type": phpp_9.PhiCertBuildingCategoryType,
        "VERIFICATION.phi_building_use_type": phpp_9.PhiCertBuildingUseType,
        "VERIFICATION.phi_building_ihg_type": phpp_9.PhiCertIHGType,
        "VERIFICATION.phi_building_occupancy_type": phpp_9.PhiCertOccupancyType,
        "VERIFICATION.phi_certification_type": phpp_9.PhiCertType,
        "VERIFICATION.phi_certification_class": phpp_9.PhiCertClass,
        "VERIFICATION.phi_pe_type": phpp_9.PhiCertificationPEType,
        "VERIFICATION.phi_enerphit_type": phpp_9.PhiCertEnerPHitType,
        "VERIFICATION.phi_retrofit_type": phpp_9.PhiCertRetrofitType,
    },
    "10": {
        "VERIFICATION.phi_building_use_type": phpp_10.PhiCertBuildingUseType,
        "VERIFICATION.phi_building_ihg_type": phpp_10.PhiCertIHGType,
        "VERIFICATION.phi_certification_type": phpp_10.PhiCertType,
        "VERIFICATION.phi_certification_class": phpp_10.PhiCertClass,
        "VERIFICATION.phi_pe_type": phpp_10.PhiCertificationPEType,
        "VERIFICATION.phi_retrofit_type": phpp_10.PhiCertRetrofitType,
    },
}


# -- Selections that the model holds as a plain number or a Boolean.
WITHOUT_AN_ENUM = {
    "VENTILATION.vent_type.options": range(1, 4),
    "DHW.tanks.tank_location.options": range(2),
    "ELECTRICITY.input_rows.dishwasher.selection_options": range(1, 3),
    "ELECTRICITY.input_rows.clothes_washing.selection_options": range(1, 3),
    "ELECTRICITY.input_rows.clothes_drying.selection_options": range(1, 7),
    "ELECTRICITY.input_rows.cooking.selection_options": range(1, 4),
}


def _cases():
    for file in SHAPE_FILES:
        for name, enum in {**ALL_VERSIONS, **BY_MAJOR_VERSION[file.stem.split("_")[1]]}.items():
            yield pytest.param(file, name, enum, id=f"{file.stem}-{name}")


def _has_label(options: dict, value: object) -> bool:
    label = options.get(str(value))
    return label is not None and bool(str(label).strip())


def unlabelled_members(shape: dict, name: str, enum: type[Enum]) -> list[str]:
    options = reduce(getitem, name.split("."), shape)["options"]
    return [f"{enum.__name__}.{m.name} = {m.value}" for m in enum if not _has_label(options, m.value)]


@pytest.mark.parametrize("file, name, enum", _cases())
def test_every_enum_member_has_a_label(file, name, enum):
    missing = unlabelled_members(json.loads(file.read_text(encoding="utf-8")), name, enum)
    assert not missing, f"Add these to '{name}.options' in {file.name}, with the label as PHPP spells it: {missing}"


@pytest.mark.parametrize("file", SHAPE_FILES, ids=lambda f: f.stem)
@pytest.mark.parametrize("name, values", WITHOUT_AN_ENUM.items())
def test_every_other_selection_has_a_label(file, name, values):
    options = reduce(getitem, name.split("."), json.loads(file.read_text(encoding="utf-8")))
    missing = [value for value in values if not _has_label(options, value)]
    assert not missing, f"Add these to '{name}' in {file.name}, with the label as PHPP spells it: {missing}"


@pytest.mark.parametrize("file", [f for f in SHAPE_FILES if f.stem.startswith("EN_10")], ids=lambda f: f.stem)
def test_every_wind_protection_class_has_a_label(file):
    options = json.loads(file.read_text(encoding="utf-8"))["VENTILATION"]["wind_protection_class"]["options"]
    assert all(
        _has_label(options, value) for value in WIND_COEFFICIENTS_E.values()
    ), f"Add the missing class in {file.name}."


def test_a_missing_label_is_reported():
    shape = {"DHW": {"tanks": {"tank_type": {"options": {"0": "0-No storage tank", "1": " ", "2": None}}}}}
    assert len(unlabelled_members(shape, "DHW.tanks.tank_type", hvac.PhxHotWaterTankType)) == 2
