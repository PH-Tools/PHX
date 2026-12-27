"""A blank required number must stop the import, with or without a unit (#406)."""

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from PHX.from_WUFI_XML import wufi_file_types as wufi_unit
from PHX.from_WUFI_XML.read_WUFI_XML_file import Tag
from PHX.from_WUFI_XML.wufi_file_schema import WufiLayer, WufiLoadPerson, WufiMaterial, WufiPH_ClimateLocation


def _material(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "Name": "Insulation",
        "ThermalConductivity": 0.04,
        "BulkDensity": 100.0,
        "Porosity": 0.9,
        "HeatCapacity": 1000.0,
        "WaterVaporResistance": 1.0,
    }
    return values | overrides


@pytest.mark.parametrize("text", [None, "\n  "], ids=["empty", "whitespace"])
@pytest.mark.parametrize("attributes", [{}, {"unit": "m"}], ids=["without unit", "with unit"])
def test_blank_layer_thickness_is_refused(attributes: dict[str, str], text: str | None) -> None:
    layer = {"Thickness": Tag(text, "Thickness", attributes), "Material": _material()}

    with pytest.raises(ValidationError, match="Thickness"):
        WufiLayer.model_validate(layer)


@pytest.mark.parametrize("text", [None, "\n  "], ids=["empty", "whitespace"])
@pytest.mark.parametrize("with_unit", [False, True], ids=["without unit", "with unit"])
@pytest.mark.parametrize(
    ("model", "field", "unit"),
    [
        (WufiMaterial, "WaterVaporResistance", "perm in"),
        (WufiPH_ClimateLocation, "DailyTemperatureSwingSummer", "K"),
    ],
)
def test_error_for_a_blank_required_number_names_the_field(
    model: type[BaseModel], field: str, unit: str, with_unit: bool, text: str | None
) -> None:
    with pytest.raises(ValidationError) as error:
        model.model_validate({field: Tag(text, field, {"unit": unit} if with_unit else {})})

    # -- The other required fields are 'missing'; this one was given, so it has its own error.
    assert [e["type"] for e in error.value.errors() if e["loc"] == (field,)] == ["value_error"]


@pytest.mark.parametrize("converter", [wufi_unit.Liter, wufi_unit.kWh_per_kWh])
@pytest.mark.parametrize("blank", [None, {"value": None, "unit_type": "-"}], ids=["without unit", "with unit"])
def test_converters_used_only_by_optional_fields_refuse_a_blank(converter: Any, blank: Any) -> None:
    with pytest.raises(ValueError, match="Blank value"):
        converter.validate(blank)


@pytest.mark.parametrize("text", [None, "\n  "], ids=["empty", "whitespace"])
def test_blank_optional_number_still_reads_as_none(text: str | None) -> None:
    layer = WufiLayer.model_validate(
        {
            "Thickness": Tag("0.1", "Thickness", {"unit": "m"}),
            "Material": _material(ReferenceWaterContent=Tag(text, "ReferenceWaterContent", {"unit": "kg/m³"})),
        }
    )

    assert layer.Thickness == 0.1
    assert layer.Material.ReferenceWaterContent is None


def test_floor_area_utilization_zone_may_be_blank_but_not_absent() -> None:
    person = {"Name": "Office", "IdentNrUtilizationPattern": 1, "ChoiceActivityPersons": 1, "NumberOccupants": 2.0}
    blank = Tag(None, "FloorAreaUtilizationZone", {"unit": "m²"})

    assert WufiLoadPerson.model_validate(person | {"FloorAreaUtilizationZone": blank}).FloorAreaUtilizationZone is None
    with pytest.raises(ValidationError, match="FloorAreaUtilizationZone"):
        WufiLoadPerson.model_validate(person)
