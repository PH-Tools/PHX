"""A blank required number must stop the import, with or without a unit (#406)."""

import pytest
from pydantic import ValidationError

from PHX.from_WUFI_XML.read_WUFI_XML_file import Tag
from PHX.from_WUFI_XML.wufi_file_schema import WufiLayer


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


@pytest.mark.parametrize("attributes", [{}, {"unit": "m"}], ids=["without unit", "with unit"])
def test_blank_layer_thickness_is_refused(attributes: dict[str, str]) -> None:
    layer = {"Thickness": Tag(None, "Thickness", attributes), "Material": _material()}

    with pytest.raises(ValidationError, match="Thickness"):
        WufiLayer.model_validate(layer)


def test_blank_optional_number_still_reads_as_none() -> None:
    layer = WufiLayer.model_validate(
        {
            "Thickness": Tag("0.1", "Thickness", {"unit": "m"}),
            "Material": _material(
                ReferenceWaterContent=Tag(None, "ReferenceWaterContent", {"unit": "kg/m³"})
            ),
        }
    )

    assert layer.Thickness == 0.1
    assert layer.Material.ReferenceWaterContent is None
