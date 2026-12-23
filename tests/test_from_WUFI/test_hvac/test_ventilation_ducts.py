"""WUFI import reads duct sizes and insulation in meters, and the WUFI export writes them back in mm (PHX#321)."""

import re
from pathlib import Path

import pytest
from lxml import etree

from PHX.from_WUFI_XML import phx_schemas
from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WufiDuct, WUFIplusProject
from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.ducting import PhxDuctElement
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML import xml_builder, xml_schemas, xml_txt_to_file
from tests.test_from_WUFI._round_trip import read_wufi_xml

WUFI_XML = Path("tests", "reference_files", "from_grasshopper_tests", "wufi_xml")


def _imported_duct(_shape: int, **_sizes_inch: str) -> PhxDuctElement:
    wufi_duct = WufiDuct.model_validate(
        {
            "Name": "Supply",
            "IdentNr": 1,
            "DuctLength": 5.0,
            "ThermalConductivity": 0.04,
            "DuctType": 1,
            "DuctShape": _shape,
            "IsReflective": True,
            "AssignedVentUnits": [{"IdentNrVentUnit": 1}],
            **{name: {"value": value, "unit_type": "IN"} for name, value in _sizes_inch.items()},
        }
    )
    return phx_schemas._PhxDuctElement(wufi_duct)


def _written_sizes(_duct: PhxDuctElement) -> dict[str, float]:
    names = ("DuctDiameter", "DuctShapeHeight", "DuctShapeWidth", "InsulationThickness")
    nodes = {getattr(n, "node_name", None): n for n in xml_schemas._PhxDuctElement(_duct)}
    assert all(nodes[name].attr_value == "mm" for name in names)
    return {name: nodes[name].node_value for name in names}


def test_round_insulated_duct_round_trips(reset_class_counters):
    duct = _imported_duct(1, DuctDiameter="12", InsulationThickness="2")
    (segment,) = duct.segments

    assert segment.diameter_m == pytest.approx(0.3048)
    assert segment.height_m is None
    assert segment.width_m is None
    assert segment.insulation_thickness_m == pytest.approx(0.0508)
    assert _written_sizes(duct) == pytest.approx(
        {"DuctDiameter": 304.8, "DuctShapeHeight": 0.0, "DuctShapeWidth": 0.0, "InsulationThickness": 50.8}
    )


def test_rectangular_insulated_duct_round_trips(reset_class_counters):
    duct = _imported_duct(2, DuctShapeHeight="10", DuctShapeWidth="20", InsulationThickness="1")
    (segment,) = duct.segments

    assert segment.diameter_m == 0.0
    assert segment.height_m == pytest.approx(0.254)
    assert segment.width_m == pytest.approx(0.508)
    assert segment.insulation_thickness_m == pytest.approx(0.0254)
    assert _written_sizes(duct) == pytest.approx(
        {"DuctDiameter": 0.0, "DuctShapeHeight": 254.0, "DuctShapeWidth": 508.0, "InsulationThickness": 25.4}
    )


def _read_file(_path: Path) -> WUFIplusProject:
    return WUFIplusProject.model_validate(get_WUFI_XML_file_as_dict(_path))


def _duct_sizes_mm(_wufi_project: WUFIplusProject) -> set[tuple[float, ...]]:
    """Return the (shape, diameter, height, width, insulation) of every duct in the file."""
    return {
        (
            duct.DuctShape,
            *(
                round(size or 0.0, 3)
                for size in (duct.DuctDiameter, duct.DuctShapeHeight, duct.DuctShapeWidth, duct.InsulationThickness)
            ),
        )
        for variant in _wufi_project.Variants
        for system in variant.HVAC.Systems
        for duct in system.PHDistribution.DistributionVentilation or []
    }


@pytest.mark.parametrize("unit_ids", [[5], [5, 6]], ids=["one unit", "two units"])
def test_duct_quantity_and_units_round_trip(unit_ids, reset_class_counters):
    """A duct for two units stays one duct, so neither its quantity nor its length is counted twice (#324)."""
    xml_text = (WUFI_XML / "School.xml").read_text(encoding="utf-8")
    one_unit = '<AssignedVentUnits count="1">\n                    <IdentNrVentUnit index="0">5</IdentNrVentUnit>\n'
    assert xml_text.count(one_unit) == 2
    units = "".join(f'<IdentNrVentUnit index="{i}">{unit}</IdentNrVentUnit>' for i, unit in enumerate(unit_ids))
    source = xml_text.replace(one_unit, f'<AssignedVentUnits count="{len(unit_ids)}">{units}')
    if len(unit_ids) == 2:
        ventilator = re.search(
            r"<Device index=\"\d+\">\s*<Name[^\n]*\n\s*<IdentNr>5</IdentNr>.*?</Device>", source, re.S
        )
        assert ventilator
        source = source.replace(
            ventilator[0], ventilator[0] + ventilator[0].replace("<IdentNr>5</IdentNr>", "<IdentNr>6</IdentNr>", 1), 1
        )

    phx_project = read_wufi_xml(source)
    ducts = [d for v in phx_project.variants for c in v.mech_collections for d in c.vent_ducting]
    assert [(d.quantity, d.length_m, d.assigned_vent_unit_ids) for d in ducts] == [(2, 3.048, unit_ids)] * 2

    written = etree.fromstring(xml_builder.generate_WUFI_XML_from_object(phx_project).encode("utf-8"))
    assert [
        (
            int(d.findtext("Quantity")),
            float(d.findtext("DuctLength")),
            [int(u.text) for u in d.find("AssignedVentUnits")],
        )
        for d in written.iter("Duct")
    ] == [(2, pytest.approx(3.048), unit_ids)] * 2

    systems = [s for v in generate_metr_json_dict(phx_project)["lVariant"] for s in v["HVAC"]["lSystem"]]
    metr_ducts = [d for s in systems for d in s["distrib"]["lVentDuct"]]
    assert [(d["quantity"], d["lDuct"], d["lassVU"]) for d in metr_ducts] == [(2, pytest.approx(3.048), unit_ids)] * 2


@pytest.mark.parametrize("units", [([5, 6], [6]), ([6, 5], [6]), ([6], [5, 6])])
def test_two_ducts_with_one_identifier_on_one_unit_are_refused(units):
    collection = PhxMechanicalSystemCollection()
    collection.add_vent_ducting(PhxDuctElement("d", "First", units[0][0], other_vent_unit_ids=units[0][1:]))
    with pytest.raises(ValueError, match="on ventilation unit 6 share the identifier 'd'"):
        collection.add_vent_ducting(PhxDuctElement("d", "Second", units[1][0], other_vent_unit_ids=units[1][1:]))


def test_duct_with_no_quantity_reads_as_one():
    assert _imported_duct(1, DuctDiameter="12").quantity == 1


def test_file_with_round_and_rectangular_ducts_round_trips(reset_class_counters, tmp_path: Path):
    source = _read_file(WUFI_XML / "_multifamily_10_story_no_win.xml")
    sizes = _duct_sizes_mm(source)
    assert {shape for shape, *_ in sizes} == {1, 2}

    target_file = tmp_path / "round_trip.xml"
    xml_text = xml_builder.generate_WUFI_XML_from_object(convert_WUFI_XML_to_PHX_project(source))
    xml_txt_to_file.write_XML_text_file(target_file, xml_text, False)

    assert _duct_sizes_mm(_read_file(target_file)) == sizes
