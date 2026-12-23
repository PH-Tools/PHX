# -*- Python Version: 3.10 -*-

"""Write a PhxProject to WUFI XML and read it back."""

from lxml import etree

from PHX.from_WUFI_XML.phx_converter import convert_WUFI_XML_to_PHX_project
from PHX.from_WUFI_XML.read_WUFI_XML_file import xml_to_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model.project import PhxProject
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def read_wufi_xml(_xml_text: str) -> PhxProject:
    """Return the PhxProject read from the text of a WUFI XML file."""
    root = etree.fromstring(_xml_text.encode("utf-8"))
    return convert_WUFI_XML_to_PHX_project(WUFIplusProject.model_validate(xml_to_dict(root)))


def round_trip(_project: PhxProject) -> PhxProject:
    """Return the project after writing it to WUFI XML and reading it back."""
    return read_wufi_xml(generate_WUFI_XML_from_object(_project))
