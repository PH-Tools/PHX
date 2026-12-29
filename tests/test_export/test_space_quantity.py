# -*- Python Version: 3.10 -*-

"""A Space with a quantity over 1 stands for that many rooms in every total that is made from the Spaces.

https://github.com/PH-Tools/PHX/issues/512
"""

import xml.etree.ElementTree as ET

import pytest
from honeybee.model import Model

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.project import PhxProject
from PHX.to_METr_JSON.metr_schemas import _PhxZone as metr_zone
from PHX.to_PPP.ppp_schemas import ebf_sections, ventilation_sections
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_from_HBJSON.test_ventilation_sharing import _room, _segment
from tests.test_PHPP.test_sheet_io.test_io_ventilation_wind import _phpp_connection


def _project(*_spaces: tuple[int, float], _merge: bool = False) -> PhxProject:
    """Return a project with one 4 x 4 m Space per (quantity, ceiling height)."""
    segment, rooms = _segment("Building"), []
    for i, (quantity, height) in enumerate(_spaces):
        room = _room(f"Room_{i}", 4 * i, segment)
        (space,) = room.properties.ph.spaces
        space.quantity, space.volumes[0].avg_ceiling_height = quantity, height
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
