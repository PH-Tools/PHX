import pytest

from tests.reference_exports import WUFI_XML_CASES, assert_same_document, flatten_xml, wufi_xml_text


@pytest.mark.parametrize("hbjson_file, xml_file", WUFI_XML_CASES, ids=lambda _path: _path.stem)
def test_xml_output(hbjson_file, xml_file) -> None:
    """The whole WUFI XML export matches the reference file."""
    expected = flatten_xml(xml_file.read_text(encoding="utf-8"))
    assert_same_document(flatten_xml(wufi_xml_text(hbjson_file)), expected, xml_file)
