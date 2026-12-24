from xml.dom.minidom import Document, parseString

from PHX.model import geometry
from PHX.model.project import PhxProject, PhxVariant
from PHX.to_WUFI_XML import xml_builder, xml_writables


def test_generate_WUFI_XML_from_object(reset_class_counters):
    phx_obj = geometry.PhxVertix()
    txt = xml_builder.generate_WUFI_XML_from_object(phx_obj)
    txt = txt.replace("\n", "").replace("\t", "")

    assert (
        txt
        == '<?xml version="1.0" ?><WUFIplusProject><IdentNr>1</IdentNr><X>0.0</X><Y>0.0</Y><Z>0.0</Z></WUFIplusProject>'
    )


def test_xml_str_strips_characters_xml_1_0_forbids():
    assert xml_builder._xml_str("Wall\x01\x0b\x1f\ufffe\uffff A") == "Wall A"
    assert xml_builder._xml_str("A\tB\nC\rD") == "A\tB\nC\rD"
    assert xml_builder._xml_str("Grüße") == "Grüße"


def test_xml_str_warns_when_it_removes_characters(caplog):
    with caplog.at_level("WARNING", logger=xml_builder.__name__):
        assert xml_builder._xml_str("Wall\x01 A") == "Wall A"

    assert "Wall" in caplog.text


def test_attribute_value_strips_characters_xml_1_0_forbids():
    doc = Document()
    element = doc.createElement("Node")
    data = xml_writables.XML_Node("Node", "value", "unit", "m\x02²")

    xml_builder.add_node_attributes(data, element)

    assert element.getAttribute("unit") == "m²"
    assert parseString(element.toxml()).documentElement.getAttribute("unit") == "m²"


def test_wufi_xml_parses_when_a_name_holds_forbidden_characters(reset_class_counters, caplog):
    # -- One of each kind: NUL, other C0 controls (incl. vertical tab and form feed),
    # -- U+FFFE / U+FFFF, and a lone surrogate.
    project, variant = PhxProject(), PhxVariant()
    variant.name = "Wall\x00\x01\x08\x0b\x0c\x0e\x1f\ufffe\uffff\ud800 A\tB"
    project.add_new_variant(variant)

    with caplog.at_level("WARNING", logger=xml_builder.__name__):
        text = xml_builder.generate_WUFI_XML_from_object(project)

    doc = parseString(text.encode("utf-8"))
    variant_node = doc.getElementsByTagName("Variant")[0]
    name_node = next(n for n in variant_node.childNodes if getattr(n, "tagName", None) == "Name")
    assert name_node.firstChild.data == "Wall A\tB"
    assert "Removed characters XML 1.0 forbids" in caplog.text
