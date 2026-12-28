# -*- Python Version: 3.10 -*-

"""Functions used to build up an XML file from a Honeybee Object"""

import logging
import re
from typing import Any
from xml.dom.minidom import Document, Element

from PHX.model.identity_validation import IdentityValidationTarget, validate_project_export_readiness
from PHX.model.project import PhxProject
from PHX.model.transforms import fill_gaps_around_scaled_windows, synthesize_window_type_psi_variants
from PHX.to_WUFI_XML import xml_converter, xml_writables

logger = logging.getLogger(__name__)


# -- Every character XML 1.0 forbids: C0 controls other than tab, line feed and carriage
# -- return, the surrogates U+D800-U+DFFF, and U+FFFE / U+FFFF.
_XML_1_0_FORBIDDEN = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _xml_str(_: str | bool | float | int | None) -> str:
    """Util: Return the XML text for a value, without the characters XML 1.0 forbids.

    Booleans are written as "true" / "false". Numbers are written as-is. Any other
    value has its forbidden characters removed, and a warning names the original value.
    """
    if isinstance(_, bool):
        return "true" if _ else "false"
    if isinstance(_, (int, float)):
        return str(_)

    text = str(_)
    cleaned = _XML_1_0_FORBIDDEN.sub("", text)
    if cleaned != text:
        logger.warning("Removed characters XML 1.0 forbids from %r.", text)
    return cleaned


def add_node_attributes(_data: xml_writables.xml_writable, _element: Element) -> None:
    """Sets in any Node Attribute data on the Element, if any is found.

    Arguments:
    ----------
        * _data (xml_writables.xml_writable): The XML Data object to use as the source
        * _element (xml.dom.minidom.Element): The XML Element to set the Attributes for.
    """

    if _data.attr_value is not None:
        _element.setAttributeNS(None, _xml_str(_data.attr_name), _xml_str(_data.attr_value))


def _add_text_node(_doc: Document, _parent_node: Element, _data: xml_writables.XML_Node) -> None:
    """Adds a basic text-node ie: "<node_name>node_value</node_name>" to the XML Parent Node.

    Arguments:
    ----------
        * _doc (xml.dom.minidom.Document): The XML document to operate on.
        * _parent_node (xml.dom.minidom.Element): The XML element to use as the 'parent' node.
        * _data (xml_writables.xml_writable): The new XML_writable object to add to the 'parent' node.
    """

    # -- 1) Create a new Element
    new_element = _doc.createElementNS(None, _xml_str(_data.node_name))

    if _data.node_value is not None:
        # -- 2) Create the new text-node
        new_text_node = _doc.createTextNode(_xml_str(_data.node_value))

        # -- 3) Add the new text-node to the new Element
        new_element.appendChild(new_text_node)

    # ---4) Add the Optional Node Attributes
    add_node_attributes(_data, new_element)

    # --- 5) Add the Element to the parent
    _parent_node.appendChild(new_element)


def add_children(_doc: Document, _parent_node: Element, _item: xml_writables.xml_writable) -> None:
    """Adds 'child' nodes to the XML Document and parent node recursively.

    - If the _item is an Object (xml_writables.XML_Object), the function
    'xml_converter.convert_HB_object_to_xml_writables_list()' will get called on
    the object, and all the returned attributes will be added to the XML document.

    - If _item is a list (xml_writables.XML_List) then each item in the list
    gets added to the XML document in turn.

    - If the _item passed in is a basic type like a string or number (xml_writables.XML_Node),
    it will just get added directly to the XML document.

    Arguments:
    ----------
        * _doc (xml.dom.minidom.doc): The XML Document to operate on.
        * _parent_node (xml.dom.minidom.Element): The XML element to use as the 'parent' node.
        * _item (xml_writables.xml_writable): The XML Data Node/Object/List to add to the parent node.
    """

    if hasattr(_item, "node_object"):
        # isinstance(_item, xml_writables.XML_Object):
        # -- Must be an XML_Object, so try and convert it to
        # -- Add a new node for the object, then try and add all its fields
        new_parent_node = _doc.createElementNS(None, _xml_str(_item.node_name))
        add_node_attributes(_item, new_parent_node)
        _parent_node.appendChild(new_parent_node)

        for item in xml_converter.convert_HB_object_to_xml_writables_list(_item.node_object, _item.schema_name):
            add_children(_doc, new_parent_node, item)

    elif hasattr(_item, "node_items"):
        # isinstance(_item, xml_writables.XML_List):
        # -- It is an XML_List, so iterate over the node_items
        # -- Add a new node for the 'container', and then add each item in the list
        new_parent_node = _doc.createElementNS(None, _xml_str(_item.node_name))
        add_node_attributes(_item, new_parent_node)
        _parent_node.appendChild(new_parent_node)

        for each_item in _item.node_items:
            add_children(_doc, new_parent_node, each_item)

    else:
        # -- Must be a Basic Node, so just write out the value
        _add_text_node(_doc, _parent_node, _item)


def generate_WUFI_XML_from_object(
    _phx_object: Any, _header: str = "WUFIplusProject", _schema_name: str | None = None
) -> str:
    """Create all the XML Nodes as text for the input Honeybee Model

    Arguments:
    ----------
        * _phx_object (Any): The PHX Object to start from. All child objects will
            be included in the output as well.

        * _header (str): Optional header for the XML doc. Default ="WUFIplusProject"

        * _schema_name (str): Optional schema name for lookup. If not provided, will
            try and use the name of the object preceded by an underscore.
            ie: "PhxZone" --> "_PhxZone", etc..

    Returns:
    --------
        * (str) The XML Nodes as text.
    """

    # -- WUFI XML has no per-aperture psi-install: apertures whose elements resolve
    # -- to non-default values get a content-keyed window-type variant instead.
    if isinstance(_phx_object, PhxProject):
        fill_gaps_around_scaled_windows(_phx_object)
        validate_project_export_readiness(_phx_object, IdentityValidationTarget.WUFI)
        synthesize_window_type_psi_variants(_phx_object)

    doc = Document()
    root = doc.createElementNS(None, _header)
    doc.appendChild(root)

    for item in xml_converter.convert_HB_object_to_xml_writables_list(_phx_object, _schema_name):
        add_children(doc, root, item)

    return doc.toprettyxml()
