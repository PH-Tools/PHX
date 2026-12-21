# -*- Python Version: 3.10 -*-

"""Foundations: one record per ground interface per certified Variant, from every source HB Room."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee_ph import foundations
from honeybee_ph.bldg_segment import BldgSegment
from ladybug_geometry.geometry3d import Point3D

from PHX import hbjson_to_phpp
from PHX.from_HBJSON import create_project
from PHX.model import ground
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.ground_data import GroundExportError
from PHX.to_METr_JSON.metr_builder import generate_metr_json_dict
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_PHPP.test_sheet_io.conftest import load_shape


def _segment(name: str, is_certified: bool = True) -> BldgSegment:
    seg = BldgSegment()
    seg.identifier = name
    seg.display_name = name
    seg.is_certified = is_certified
    return seg.as_read_only()


def _rooms(segment: BldgSegment, count: int, x0: float = 0) -> list[Room]:
    rooms = [
        Room.from_box(f"{segment.identifier}_R{i}", 4, 4, 3, origin=Point3D(x0 + 5 * i, 0, 0)) for i in range(count)
    ]
    for rm in rooms:
        rm.properties.ph.ph_bldg_segment = segment
    return rooms


def _slab(identifier: str = "slab", area: float = 100.0) -> foundations.PhSlabOnGrade:
    slab = foundations.PhSlabOnGrade()
    slab.identifier = identifier
    slab.display_name = f"Slab {identifier}"
    slab.floor_slab_area_m2 = area
    slab.floor_slab_exposed_perimeter_m = 40.0
    slab.floor_slab_u_value = 0.12
    return slab


def _convert(model: Model, reload: bool = False):
    if reload:
        model = Model.from_dict(json.loads(json.dumps(model.to_dict())))
    return create_project.convert_hb_model_to_PhxProject(model)


def _variant_foundations(project) -> list[list[tuple[str, float]]]:
    return [
        [(f.identifier, f.floor_slab_area_m2) for f in v.phius_cert.ph_building_data.foundations]
        for v in project.variants
    ]


# ---------------------------------------------------------------------------------------------------------------------
# -- One record per ground interface


@pytest.mark.parametrize("reload", [False, True])
def test_one_slab_on_one_or_two_hb_rooms_is_one_record(reload):
    a, b, c = _rooms(_segment("S"), 3)
    a.properties.ph.add_foundation(_slab())
    model = Model("m", [a, b, c])
    assert _variant_foundations(_convert(model, reload)) == [[("slab", 100.0)]]

    b.properties.ph.add_foundation(a.properties.ph.ph_foundations[0])
    assert _variant_foundations(_convert(model, reload)) == [[("slab", 100.0)]]
    assert _variant_foundations(_convert(Model("m", [c, b, a]), reload)) == [[("slab", 100.0)]]

    for rm in (a, b):
        rm.properties.ph.remove_foundation("slab")
    assert _variant_foundations(_convert(model, reload)) == [[]]


@pytest.mark.parametrize("reload", [False, True])
def test_two_identical_slabs_with_their_own_identifiers_are_two_records(reload):
    a, b = _rooms(_segment("S"), 2)
    a.properties.ph.add_foundation(_slab("slab_1"))
    b.properties.ph.add_foundation(_slab("slab_2"))
    assert _variant_foundations(_convert(Model("m", [a, b]), reload)) == [[("slab_1", 100.0), ("slab_2", 100.0)]]


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("second_is_certified", [True, False])
def test_different_foundations_under_one_identifier_are_refused_before_conversion(order, second_is_certified):
    rooms = _rooms(_segment("S"), 1) + _rooms(_segment("N", second_is_certified), 1, x0=10)
    rooms[order[0]].properties.ph.add_foundation(_slab(area=100.0))
    rooms[order[1]].properties.ph.add_foundation(_slab(area=90.0))
    with pytest.raises(ValueError, match="Two different Foundations share the identifier 'slab'"):
        _convert(Model("m", rooms))


def test_one_foundation_claimed_by_two_certified_segments_is_refused():
    rooms = _rooms(_segment("A"), 1) + _rooms(_segment("B"), 1, x0=10)
    slab = _slab().as_read_only()
    for rm in rooms:
        rm.properties.ph.add_foundation(slab)
    with pytest.raises(ValueError, match=r"two certified Building Segments, 'A' \(A\) and 'B' \(B\)"):
        _convert(Model("m", rooms))

    # -- A non-certified neighbor is no Variant, so it claims nothing.
    rooms = _rooms(_segment("A"), 1) + _rooms(_segment("N", is_certified=False), 1, x0=10)
    for rm in rooms:
        rm.properties.ph.add_foundation(slab)
    assert _variant_foundations(_convert(Model("m", rooms))) == [[("slab", 100.0)]]


# ---------------------------------------------------------------------------------------------------------------------
# -- Values


def _all_zero(cls):
    foundation = cls()
    foundation.identifier = cls.__name__
    for key, value in vars(foundation).items():
        if isinstance(value, float) or key == "floor_slab_u_value":
            setattr(foundation, key, 0.0)
    return foundation


def _authored(cls):
    foundation = cls()
    foundation.identifier = cls.__name__
    for i, (key, value) in enumerate(sorted(vars(foundation).items())):
        if isinstance(value, float) or key == "floor_slab_u_value":
            setattr(foundation, key, 10.25 + i)
    if isinstance(foundation, foundations.PhSlabOnGrade):
        foundation.perim_insulation_position = "2-HORIZONTAL"
    return foundation


SUBTYPES = [
    foundations.PhHeatedBasement,
    foundations.PhUnheatedBasement,
    foundations.PhSlabOnGrade,
    foundations.PhVentedCrawlspace,
]


def _source_values(foundation) -> dict:
    """The subtype's own fields, by their public name, with enums by number."""
    values = {k.lstrip("_"): getattr(v, "number", v) for k, v in vars(foundation).items()}
    return {k: v for k, v in values.items() if k not in ("identifier", "display_name", "user_data", "foundation_type")}


@pytest.mark.parametrize("cls", SUBTYPES)
@pytest.mark.parametrize("make", [lambda c: c(), _all_zero, _authored], ids=["defaults", "zero", "authored"])
def test_every_value_reaches_the_phx_foundation_after_units_conversion_and_reload(cls, make):
    source = make(cls)
    source.identifier = "f"
    room = _rooms(_segment("S"), 1)[0]
    room.properties.ph.add_foundation(source)
    model = Model("m", [room], units="Meters")
    model.convert_to_units("Feet")

    for reload in (False, True):
        (phx,) = _convert(model, reload).variants[0].phius_cert.ph_building_data.foundations
        assert phx.identifier == "f" and phx.display_name == source.display_name
        assert phx.foundation_type_num.value == source.foundation_type.number
        expected = _source_values(source)
        actual = {k: getattr(getattr(phx, k), "value", getattr(phx, k)) for k in expected}
        assert actual == pytest.approx(expected)


# ---------------------------------------------------------------------------------------------------------------------
# -- Targets


def _two_interface_project():
    a, b = _rooms(_segment("S"), 2)
    a.properties.ph.add_foundation(_slab("slab_1", 60.0))
    b.properties.ph.add_foundation(_slab("slab_2", 40.0))
    return _convert(Model("m", [a, b]))


def test_wufi_and_metr_write_every_interface_once():
    project = _two_interface_project()

    root = ET.fromstring(generate_WUFI_XML_from_object(project))
    areas = [
        float(n.text) for n in root.findall(".//PH_Building/FoundationInterfaces/FoundationInterface/FloorSlabArea")
    ]
    assert areas == [60.0, 40.0]

    zone = generate_metr_json_dict(project)["lVariant"][0]["building"]["lZone"][0]
    assert [f["n"] for f in zone["lFoundPH"]] == ["Slab slab_1", "Slab slab_2"]


def test_phpp_refuses_more_than_one_foundation_before_writing_anything():
    phpp_conn = object.__new__(PHPPConnection)
    phpp_conn.easyPh = False
    phpp_conn.shape = load_shape("EN_10_6.json")
    calls = []
    for name in dir(PHPPConnection):
        if name.startswith(("write_", "activate_")) or name == "calculate":
            setattr(phpp_conn, name, lambda *_, _name=name, **__: calls.append(_name))

    with pytest.raises(GroundExportError, match=r"has 2: Variant 1 '.*': 'Slab slab_1' \(slab_1\); .*\(slab_2\)"):
        hbjson_to_phpp.write_phx_project_to_phpp(phpp_conn, _two_interface_project())
    assert calls == []


def test_the_source_identifier_is_not_part_of_a_phx_foundations_equality():
    a, b = ground.PhxSlabOnGrade(), ground.PhxSlabOnGrade()
    b.identifier = "x"
    assert a == b
