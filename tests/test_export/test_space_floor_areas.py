"""WUFI XML and METr JSON write the same floor areas for each Space's person and lighting rows."""

import xml.etree.ElementTree as ET

import pytest

from PHX.model import building, spaces
from PHX.to_METr_JSON.metr_schemas import _PhxZone, _zone_loads
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _wufi_values(_zone: building.PhxZone, _tag: str) -> list[float]:
    root = ET.fromstring(generate_WUFI_XML_from_object(_zone, _header="Zone"))
    return [float(node.text or "nan") for node in root.iter(_tag)]


def test_lighting_rows_carry_each_space_share_of_the_zone(reset_class_counters) -> None:
    """The target applies a row's lighting power to its fraction of the Zone, so the fractions must sum to 1."""
    # -- Weighted and geometric shares differ, so this fails if either writer takes 'floor_area'.
    zone = building.PhxZone(
        spaces=[
            spaces.PhxSpace(floor_area=50.0, weighted_floor_area=50.0),
            spaces.PhxSpace(floor_area=30.0, weighted_floor_area=30.0),
            spaces.PhxSpace(floor_area=40.0, weighted_floor_area=20.0),
        ]
    )

    fractions = _wufi_values(zone, "FractionTreatedFloorArea")

    assert fractions == pytest.approx([0.5, 0.3, 0.2])
    assert sum(fractions) == pytest.approx(1.0)
    assert fractions == [row["frFloorA"] for row in _zone_loads(zone)["lLight"]]


def test_person_rows_carry_the_weighted_floor_area(reset_class_counters) -> None:
    """The area is weighted (iCFA/TFA); the occupant count still comes from the geometric floor area."""
    space = spaces.PhxSpace(floor_area=8.0, weighted_floor_area=4.0)
    space.occupancy.load.people_per_m2 = 0.25
    zone = building.PhxZone(spaces=[space])
    metr_row = _zone_loads(zone)["lPersZ"][0]

    assert _wufi_values(zone, "FloorAreaUtilizationZone") == [4.0]
    assert metr_row["flAUZone"] == 4.0
    assert _wufi_values(zone, "NumberOccupants") == [2.0]
    assert metr_row["nOcc"] == 2.0


@pytest.mark.parametrize("merge_spaces", [False, True])
def test_an_unset_weighted_floor_area_is_exported_like_an_area_of_zero(reset_class_counters, merge_spaces) -> None:
    zone = building.PhxZone(merge_spaces_by_erv=merge_spaces)
    for area in (30.0, 0.0, 0.0):
        space = spaces.PhxSpace(floor_area=30.0, weighted_floor_area=area)
        space.ventilation.load.flow_supply = 10.0
        zone.spaces.append(space)

    def export() -> tuple:
        return generate_WUFI_XML_from_object(zone, _header="Zone"), _PhxZone(zone)

    with_zero = export()
    for space in zone.spaces[1:]:
        space.weighted_floor_area = None

    assert export() == with_zero


def test_a_space_exported_on_its_own_covers_the_whole_floor_area(reset_class_counters) -> None:
    """Without a Zone there is nothing to take a share of."""
    xml = generate_WUFI_XML_from_object(spaces.PhxSpace(), "LoadsLighting", "_LoadsLighting")

    assert ET.fromstring(xml).findtext("FractionTreatedFloorArea") == "1.0"
