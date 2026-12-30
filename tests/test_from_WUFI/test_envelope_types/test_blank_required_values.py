"""A blank required number must stop the import, with or without a unit (#406, #438)."""

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from PHX.from_WUFI_XML import wufi_file_schema
from PHX.from_WUFI_XML import wufi_file_types as wufi_unit
from PHX.from_WUFI_XML.read_WUFI_XML_file import Tag
from PHX.from_WUFI_XML.wufi_file_schema import (
    WufiBaseModel,
    WufiDHW_Parameters,
    WufiHeating_Parameters,
    WufiLayer,
    WufiLoadPerson,
    WufiMaterial,
    WufiPH_ClimateLocation,
    WufiProcessLoad,
    WufiProjectData,
    WufiWindowType,
)


def _required_cast_only_fields() -> list[Any]:
    """Every required schema field whose type only casts the value, as (model, field name) test parameters."""
    return [
        pytest.param(model, name, id=f"{model.__name__}.{name}")
        for model in vars(wufi_file_schema).values()
        if isinstance(model, type) and issubclass(model, WufiBaseModel)
        for name, field in model.model_fields.items()
        if isinstance(field.annotation, type) and issubclass(field.annotation, wufi_unit.BaseCaster)
    ]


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


@pytest.mark.parametrize("attributes", [{}, {"unit": "-"}], ids=["without unit", "with unit"])
@pytest.mark.parametrize(("model", "field"), _required_cast_only_fields())
def test_blank_required_number_that_is_only_cast_is_refused(
    model: type[BaseModel], field: str, attributes: dict[str, str]
) -> None:
    with pytest.raises(ValidationError) as error:
        model.model_validate({field: Tag(None, field, attributes)})

    assert [e["type"] for e in error.value.errors() if e["loc"] == (field,)] == ["value_error"]


@pytest.mark.parametrize("text", ["\n  ", "None", "NONE"], ids=["whitespace", "None", "NONE"])
@pytest.mark.parametrize("attributes", [{}, {"unit": "-"}], ids=["without unit", "with unit"])
def test_whitespace_and_the_text_none_are_blank(attributes: dict[str, str], text: str) -> None:
    # -- 'Hour' only casts the value, 'kWh' converts it.
    for field in ("AnnualUseHoursOpt", "TotalEnergyUse"):
        assert getattr(WufiProcessLoad.model_validate({field: Tag(text, field, attributes)}), field) is None

    for field in ("Porosity", "BulkDensity"):
        with pytest.raises(ValidationError, match=field):
            WufiMaterial.model_validate(_material(**{field: Tag(text, field, attributes)}))


def test_whitespace_in_an_optional_text_field_is_kept() -> None:
    assert WufiProjectData.model_validate({"Customer_Name": Tag("  ", "Customer_Name", {})}).Customer_Name == "  "


@pytest.mark.parametrize(
    ("model", "field", "others"),
    [
        (WufiDHW_Parameters, "CoverageWithinSystem", {"Unit": 0.0, "Selection": 1}),
        (WufiHeating_Parameters, "CoverageWithinSystem", {"Unit": 0.0, "Selection": 1}),
        (
            WufiWindowType,
            "SHGC_Hemispherical",
            {
                "IdentNr": 1,
                "Name": "Window",
                "Uw_Detailed": True,
                "GlazingFrameDetailed": True,
                "FrameFactor": 0.7,
                "U_Value": 1.0,
                "U_Value_Glazing": 1.0,
                "MeanEmissivity": 0.8,
                "g_Value": 0.5,
                "U_Value_Frame": 1.0,
            },
        ),
    ],
)
def test_number_that_wufi_leaves_blank_may_be_blank_but_not_absent(
    model: type[BaseModel], field: str, others: dict[str, object]
) -> None:
    assert getattr(model.model_validate(others | {field: Tag(None, field, {"unit": "-"})}), field) is None
    with pytest.raises(ValidationError, match=field):
        model.model_validate(others)
