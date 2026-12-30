# -*- Python Version: 3.10 -*-

"""A Space with a quantity over 1 stands for that many rooms in every total that is made from the Spaces.

https://github.com/PH-Tools/PHX/issues/512
"""

import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model
from honeybee_energy.load.infiltration import Infiltration
from honeybee_energy.load.people import People
from honeybee_energy.schedule.ruleset import ScheduleRuleset

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_schemas import _PhxZone as metr_zone
from PHX.to_PPP.ppp_schemas import ebf_sections, ventilation_sections
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_HBJSON.test_ventilation_sharing import _room, _segment
from tests.test_PHPP.test_sheet_io.test_io_ventilation_wind import _phpp_connection


def _project(*_spaces: tuple[int, float], _merge: bool = False) -> PhxProject:
    """Return a project with one 4 x 4 m Space for 1.6 people per (quantity, ceiling height)."""
    always = ScheduleRuleset.from_constant_value("Always", 1.0)
    segment, rooms = _segment("Building"), []
    for i, (quantity, height) in enumerate(_spaces):
        room = _room(f"Room_{i}", 4 * i, segment)
        (space,) = room.properties.ph.spaces
        space.quantity, space.volumes[0].avg_ceiling_height = quantity, height
        room.properties.energy.people = People(f"People_{i}", 0.1, always)
        room.properties.energy.infiltration = Infiltration(f"Infiltration_{i}", 0.0003, always)
        rooms.append(room)
    return convert_hb_model_to_PhxProject(Model("model", rooms), _merge_spaces_by_erv=_merge)


@pytest.mark.parametrize("merge", [False, True])
@pytest.mark.parametrize(("quantities", "floor_area"), [((1, 1), 32), ((3, 1), 64), ((1, 3), 64)])
def test_the_zone_totals_are_those_of_the_room_rows(quantities, floor_area, merge):
    project = _project(*((quantity, 3.0) for quantity in quantities), _merge=merge)
    (zone,) = project.variants[0].building.zones

    wufi = ET.fromstring(generate_WUFI_XML_from_object(zone, _header="Zone"))
    metr = metr_zone(zone)

    wufi_rows = [row for row in wufi.iter() if row.find("AreaRoom") is not None]
    wufi_rows_area = sum(float(r.findtext("Quantity") or 0) * float(r.findtext("AreaRoom") or 0) for r in wufi_rows)
    assert wufi_rows_area == pytest.approx(floor_area)
    assert float(wufi.findtext("FloorArea") or 0) == pytest.approx(floor_area)
    assert float(wufi.findtext("NetVolume") or 0) == pytest.approx(floor_area * 3)

    assert sum(row["quantity"] * row["area"] for row in metr["lRoom"]) == pytest.approx(floor_area)
    assert metr["flAreaZ"]["val"] == pytest.approx([floor_area] * 3)
    assert metr["netVolZ"]["val"] == pytest.approx([floor_area * 3] * 4)


def test_the_lighting_rows_count_every_room_a_space_stands_for():
    (zone,) = _project((3, 3.0), (1, 3.0)).variants[0].building.zones

    wufi = ET.fromstring(generate_WUFI_XML_from_object(zone, _header="Zone"))

    assert [float(e.text or 0) for e in wufi.iter("FractionTreatedFloorArea")] == [0.75, 0.25]
    assert [row["frFloorA"] for row in metr_zone(zone)["loadsZ"]["lLight"]] == [0.75, 0.25]


def test_the_person_rows_have_the_occupants_and_area_of_every_room_a_space_stands_for():
    """The row has no quantity of its own."""
    (zone,) = _project((3, 3.0), (1, 3.0)).variants[0].building.zones

    wufi = ET.fromstring(generate_WUFI_XML_from_object(zone, _header="Zone"))
    metr_rows = metr_zone(zone)["loadsZ"]["lPersZ"]

    assert [float(e.text or 0) for e in wufi.iter("NumberOccupants")] == pytest.approx([4.8, 1.6])
    assert [float(e.text or 0) for e in wufi.iter("FloorAreaUtilizationZone")] == pytest.approx([48, 16])
    assert [(row["nOcc"], row["flAUZone"]) for row in metr_rows] == [pytest.approx((4.8, 48)), pytest.approx((1.6, 16))]


def test_the_n50_from_the_infiltration_follows_the_net_volume():
    single, triple = (_project((quantity, 3.0)).variants[0] for quantity in (1, 3))

    n50 = [variant.phius_cert.ph_building_data.airtightness_n50 for variant in (single, triple)]
    assert n50[0] > 0
    assert n50[1] == pytest.approx(n50[0] / 3)


def test_the_ppp_and_phpp_totals_count_every_room_a_space_stands_for():
    project = _project((3, 3.0), (1, 5.0))
    fake_xl, phpp, _ = _phpp_connection("EN_10_6.json")

    variant = project.variants[0]
    ppp = {section.name: section.values for section in ebf_sections(variant) + ventilation_sections(variant)}
    phpp.write_project_volume(project)

    # -- 3 rooms of 16 m2 x 3 m and 1 of 16 m2 x 5 m
    assert ppp["Flaechen_Flaecheneingabe_Eigene_Ermittlung_EBF"] == ["64.000000"]
    assert ppp["Lueftung_Infiltrationsluftwechsel_Netto_Volumenstrom"] == ["224.000000"]
    assert ppp["Lueftung_Raumhoehe"] == ["3.500000"]
    assert fake_xl.written_state()["Ventilation"]["M23"] == pytest.approx(224.0)


def test_a_quantity_over_1_warns_that_the_values_of_the_honeybee_rooms_do_not_count_it(caplog):
    _project((3, 3.0), (1, 3.0), (2, 3.0), (2, 3.0), (4, 3.0))

    (message,) = [r.getMessage() for r in caplog.records if "quantity over 1" in r.getMessage()]
    assert "'-Room_0' (3), '-Room_2' (2), '-Room_3' (2), '-Room_4' (4)." in message
    assert "Room_1" not in message
    assert all(value in message for value in ("gross volume", "Zone occupants", "equipment", "envelope"))


@pytest.mark.parametrize(("quantities", "is_certified"), [((0, 1), True), ((1, 1), True), ((3, 1), False)])
def test_no_warning_without_an_exported_space_of_a_quantity_over_1(quantities, is_certified, caplog):
    segments = _segment("Certified"), _segment("Other", is_certified)
    rooms = [_room(f"Room_{i}", 4 * i, segment) for i, segment in enumerate(segments[::-1])]
    for room, quantity in zip(rooms, quantities, strict=True):
        room.properties.ph.spaces[0].quantity = quantity

    convert_hb_model_to_PhxProject(Model("model", rooms))

    assert "quantity over 1" not in caplog.text
