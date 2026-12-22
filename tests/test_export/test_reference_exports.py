# -*- Python Version: 3.10 -*-

"""Tests that the whole-document reference comparison sees every kind of change."""

import json
from pathlib import Path

import pytest

from tests.reference_exports import assert_same_document, flatten_json, flatten_xml

REFERENCE = Path("reference.xml")


@pytest.mark.parametrize(
    "actual, difference",
    [
        ('<A><B unit="m">1.5</B><C>x</C></A>', "A/0:B: '1.0' -> '1.5'"),
        ('<A><B unit="ft">1.0</B><C>x</C></A>', "A/0:B@unit: 'm' -> 'ft'"),
        ('<A><B unit="m">1.0</B></A>', "A/1:C: removed (was 'x')"),
        ('<A><B unit="m">1.0</B><C>x</C><D>y</D></A>', "A/2:D: added 'y'"),
        ('<A><B unit="m" choice="z">1.0</B><C>x</C></A>', "A/0:B@choice: added 'z'"),
        ('<A><B unit="m">1.0</B><C>x </C></A>', "A/1:C: 'x' -> 'x '"),
        ('<A><B unit="m">1.0</B>stray<C>x</C></A>', "A/0:B+tail: added 'stray'"),
    ],
)
def test_xml_changes_are_reported(actual, difference):
    expected = flatten_xml('<A>\n  <B unit="m">1.0</B>\n  <C>x</C>\n</A>')
    with pytest.raises(AssertionError) as error:
        assert_same_document(flatten_xml(actual), expected, REFERENCE)
    assert difference in str(error.value)
    assert "python -m tests.reference_exports" in str(error.value)


@pytest.mark.parametrize(
    "expected, actual",
    [
        ({"a": 1}, {"a": 1, "b": None}),
        ({"a": 1, "b": None}, {"a": 1}),
        ({"a": [1, 2]}, {"a": [1]}),
        ({"a": []}, {"a": {}}),
        ({"a": []}, {"a": "list of 0"}),
        ({"a": 1}, {"a": True}),
        ({"a": 1}, {"a": 1.0}),
        ({"a": 0.0}, {"a": None}),
        ({"a": float("nan")}, {"a": 0.0}),
        ({"a": "NaN"}, {"a": "nan"}),
        ({"a": "0"}, {"a": "00"}),
        ({"a": 10_000_000_001}, {"a": 10_000_000_002}),
        ({"a": 0.3}, {"a": 0.3001}),
    ],
)
def test_json_changes_are_reported(expected, actual):
    with pytest.raises(AssertionError):
        assert_same_document(flatten_json(json.dumps(actual)), flatten_json(json.dumps(expected)), REFERENCE)


def test_formatting_and_rounding_are_not_changes():
    assert_same_document(
        flatten_xml("<A><B>0.3</B></A>"), flatten_xml("<A>\n <B>0.30000000000000004</B>\n</A>"), REFERENCE
    )
    values = [{"a": 0.1 + 0.2, "n": float("nan")}, {"a": 0.3, "n": float("nan")}]
    assert_same_document(*(flatten_json(json.dumps(v)) for v in values), REFERENCE)
