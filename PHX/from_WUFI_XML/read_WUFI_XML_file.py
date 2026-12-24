# -*- Python Version: 3.10 -*-

"""Functions for importing WUFI XML file data."""

import pathlib
from dataclasses import dataclass
from typing import Any

try:
    from lxml import etree
except ModuleNotFoundError as e:
    if e.name != "lxml":
        raise
    raise ImportError(
        "Reading a WUFI-Passive XML file needs 'lxml', which is not installed. "
        "Install it with: pip install 'PHX[wufi]'",
        name=e.name,
    ) from e


@dataclass
class Tag:
    """A parsed XML element with its text content, tag name, and attributes.

    Attributes:
        text (str | None): The text content of the XML element.
        tag (str): The XML tag name.
        attrib (dict[str, str] | None): The XML element's attributes (e.g. unit="M").
    """

    text: str | None
    tag: str
    attrib: dict[str, str] | None


_FACTOR_SET_TAGS = ("PEFactorsUserDef", "CO2FactorsUserDef")


def _is_list_element(_child) -> bool:
    return bool("count" in getattr(_child, "attrib", "") or _child.tag in _FACTOR_SET_TAGS)


def _check_factor_set(_factor_set: etree._Element) -> None:
    """Raise a ValueError if a factor set holds anything except flat factor elements.

    This has to run on the XML: once converted to a dict, nested tags and stray text are lost.
    """
    if any(len(factor) for factor in _factor_set):
        raise ValueError(f"<{_factor_set.tag}> must hold a flat list of factors, but found nested elements.")
    if any((text or "").strip() for text in (_factor_set.text, *(factor.tail for factor in _factor_set))):
        raise ValueError(f"<{_factor_set.tag}> must hold only factor elements, but found text.")


# -- WUFI-Passive writes two different values under one tag: the first is the dehumidification
# -- COP and the second the panel cooling COP. {tag: the key for the second one}
_SECOND_VALUE_KEYS = {"DehumdificationCOP": "PanelCoolingCOP"}


def _unique_key(_tag: str, _found: dict) -> str:
    """Return the dict key for an element: its tag, or the second key of a tag which holds two values."""
    return _SECOND_VALUE_KEYS.get(_tag, _tag) if _tag in _found else _tag


def xml_to_dict(element: etree._Element, _level: int = 0) -> dict[list | str, Any]:
    """Recursively convert an lxml Element tree into a nested dict of Tag objects and lists."""
    d = {}

    if len(element) == 0:
        # -- If its a bare element with no children, just return the text
        # -- Debug
        f"{_level * '  '} {element.tag :<35}"
        getattr(element, "attrib", "")
        len(element)

        return {element.tag: Tag(element.text, element.tag, element.attrib)}

    for child in element:  # type: ignore
        # -- Debug
        f"{_level * '  '} {child.tag :<35}"
        getattr(child, "attrib", "")
        len(child)
        # ---

        if child.tag in _FACTOR_SET_TAGS:
            if child.tag in d:
                raise ValueError(f"Expected one <{child.tag}> in <{element.tag}>, but found more than one.")
            _check_factor_set(child)

        if len(child) == 0:
            # At the end of the a branch
            if _is_list_element(child):
                # It is just an empty container
                d[child.tag] = []
            else:
                # It is finally an actual data item
                d[_unique_key(child.tag, d)] = Tag(child.text, child.tag, child.attrib)  # .text
        elif _is_list_element(child):
            # -- Oy... WUFI... sometimes the unit data is up at the parent
            if "unit" in getattr(child, "attrib", ""):
                for _ in child:
                    _.attrib["unit"] = child.attrib.get("unit", "")

            # -- The children of this node should be in a list
            d[child.tag] = []
            for sub_child in child:
                d[child.tag].append(xml_to_dict(sub_child, _level + 1))

        else:
            d[child.tag] = xml_to_dict(child, _level + 1)
    return d


def get_WUFI_XML_file_as_dict(_file_address: pathlib.Path) -> dict[str | list, Any]:
    """Read in a WUFI-XML file and return the data as a nested dictionary of Tag objects.

    Arguments:
    ----------
        * _file_address (pathlib.Path): Path to the WUFI-XML file.

    Returns:
    --------
        * (dict): Nested dictionary representing the XML structure.
    """

    parser = etree.XMLPullParser(recover=True, encoding="utf-8")
    with open(_file_address, encoding="utf-8") as xml_file:
        # -- Read in chunks in case the file is large
        while True:
            chunk = xml_file.read(1024)
            if not chunk:
                break
            parser.feed(chunk)

    # Get the root element of the parsed XML
    root: etree._Element = parser.close()

    # Convert the root element and all children to a Python Dictionary
    return xml_to_dict(root)


def get_WUFI_xml_file_as_str(_file_address: pathlib.Path) -> str:
    """Read in the WUFI-XML file and return it as a string.

    Arguments:
    ----------
        _file_address (pathlib.Path): A valid file path for the WUFI-XML file to read.

    Returns:
    --------
        str: The WUFI XML text, read in from the WUFI-XML file.
    """

    with open(_file_address, encoding="utf-8") as xml_file:
        data = xml_file.read()
    return data


def string_to_xml_dict(xml_str: str) -> dict:
    """Take a string, and convert it to a dict of XML elements."""
    parser = etree.XMLParser(remove_comments=True)
    root = etree.fromstring(xml_str, parser=parser)
    found: dict = {}
    for child in root:
        found[_unique_key(child.tag, found)] = child.text
    return found
