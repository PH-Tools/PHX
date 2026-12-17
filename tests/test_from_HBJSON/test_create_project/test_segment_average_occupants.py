"""A Building Segment's average occupants reach METr and WUFI-Passive (PH-Tools/PHX#242).

A non-residential Phius case states the whole building's Occupant Quantity, the 24-hour average
(Phius 2024 Certification Guidebook 1.4.4.9), apart from each Room's design occupancy.
"""

from xml.etree import ElementTree

import pytest
from honeybee.model import Model
from honeybee_ph.bldg_segment import BldgSegment

from PHX.from_HBJSON import read_HBJSON_file
from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from PHX.model.building import PhxZone
from PHX.to_METr_JSON import metr_builder
from PHX.to_WUFI_XML import xml_builder
from tests.test_from_HBJSON.test_create_rooms._occupancy_fixtures import RoomSpec, build_rooms

NON_RESIDENTIAL = 2


def _non_residential_model(_average_occupants: float | None) -> Model:
    """Two Rooms of a non-residential Segment: 75 m2 and 20 m2 at 0.1 people/m2, no number_people."""
    rooms = build_rooms(
        [RoomSpec("Classroom", 75.0, 0.0, None), RoomSpec("Lab", 20.0, 0.0, None)],
        avg_occ_rate=1.0,
        people_per_area=0.1,
        apply_set_occupancy=False,
    )
    segment = BldgSegment()
    segment.display_name = "School"
    segment.phius_certification.building_category_type = NON_RESIDENTIAL
    segment.average_occupants = _average_occupants
    for room in rooms:
        room.properties.ph.ph_bldg_segment = segment
    model = Model("school", rooms=rooms)
    # -- Through HBJSON, as an exported file reaches PHX
    return read_HBJSON_file.convert_hbjson_dict_to_hb_model(model.to_dict())


def _outputs(_average_occupants: float | None) -> tuple[object, list[float], str | None, list[str]]:
    phx_project = convert_hb_model_to_PhxProject(_non_residential_model(_average_occupants))
    zone = phx_project.variants[0].building.zones[0]
    loads = metr_builder.generate_metr_json_dict(phx_project)["lVariant"][0]["building"]["lZone"][0]["loadsZ"]
    wufi_zone = ElementTree.fromstring(xml_builder.generate_WUFI_XML_from_object(phx_project)).find(".//Zones/Zone")
    assert wufi_zone is not None
    wufi_people = [n.text or "" for n in wufi_zone.iter("NumberOccupants")]
    return (
        loads["nOcc"],
        sorted(p["nOcc"] for p in loads["lPersZ"]),
        wufi_zone.findtext("OccupantQuantityUserDef"),
        sorted(wufi_people),
    )


def test_without_average_occupants_the_occupant_quantity_stays_0():
    n_occ, room_people, wufi_n_occ, _ = _outputs(None)

    assert n_occ == 0
    assert wufi_n_occ == "0"
    assert room_people == pytest.approx([2.0, 7.5])


def test_average_occupants_set_the_occupant_quantity_and_keep_each_rooms_people():
    n_occ, room_people, wufi_n_occ, wufi_people = _outputs(6.7)

    assert n_occ == 7
    assert wufi_n_occ == "7"
    # -- The Rooms keep their design occupancy, which carries the people's internal gains
    assert room_people == pytest.approx([2.0, 7.5])
    assert wufi_people == _outputs(None)[3]


def test_occupant_quantity_rounds_the_average_half_up():
    assert PhxZone(average_occupants=6.5).occupant_quantity == 7
    assert PhxZone(average_occupants=6.49).occupant_quantity == 6


def test_an_average_of_0_is_a_value_and_replaces_the_residential_count():
    assert PhxZone(res_occupant_quantity=3.0, average_occupants=0.0).occupant_quantity == 0


def test_without_an_average_the_residential_count_is_truncated_as_before():
    assert PhxZone(res_occupant_quantity=2.6).occupant_quantity == 2
