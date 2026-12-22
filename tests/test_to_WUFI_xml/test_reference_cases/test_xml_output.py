import pytest

from tests.reference_exports import WUFI_XML_CASES, assert_same_document, flatten_xml, wufi_xml_text


@pytest.mark.parametrize("hbjson_file, xml_file", WUFI_XML_CASES, ids=lambda _path: _path.stem)
def test_xml_output(hbjson_file, xml_file) -> None:
    """The whole WUFI XML export matches the reference file."""
    expected = flatten_xml(xml_file.read_text(encoding="utf-8"))
    assert_same_document(flatten_xml(wufi_xml_text(hbjson_file)), expected, xml_file)


def test_comparison_reports_changed_added_and_removed_values() -> None:
    expected = flatten_xml("<A><B unit='m'>1.0</B><C>x</C></A>")
    actual = flatten_xml("<A><B unit='ft'>1.5</B></A>")
    with pytest.raises(AssertionError) as error:
        assert_same_document(actual, expected, WUFI_XML_CASES[0][1])
    message = str(error.value)
    assert "A/0:B: '1.0' -> '1.5'" in message
    assert "A/0:B@unit: 'm' -> 'ft'" in message
    assert "A/1:C: removed (was 'x')" in message


def test_comparison_accepts_only_rounding_differences() -> None:
    reference = WUFI_XML_CASES[0][1]
    assert_same_document({"a": 0.1 + 0.2, "n": float("nan")}, {"a": 0.3, "n": float("nan")}, reference)
    for actual, expected in ((0.0, float("nan")), (1, True), ("a", "b"), (None, 0.0)):
        with pytest.raises(AssertionError):
            assert_same_document({"a": actual}, {"a": expected}, reference)
