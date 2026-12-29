from PHX.model import building, spaces
from PHX.model.hvac import ventilation


def test_default_zone(reset_class_counters):
    z1 = building.PhxZone()
    z2 = building.PhxZone()

    assert z1.id_num == 1
    assert z2.id_num == 2
    assert z1 != z2

    assert not z1.spaces
    assert not z2.spaces
    assert not z1.elec_equipment_collection
    assert not z2.elec_equipment_collection
    assert not z1.exhaust_ventilator_collection
    assert not z2.exhaust_ventilator_collection


def test_add_exhaust_device(reset_class_counters):
    z1 = building.PhxZone()
    d1 = ventilation.PhxExhaustVentilatorDryer()

    z1.exhaust_ventilator_collection.add_new_ventilator(d1.identifier, d1)
    assert z1.exhaust_ventilator_collection.device_in_collection(d1.identifier)
    assert len(z1.exhaust_ventilator_collection) == 1


def _zone_with_weighted_areas(*_areas: float) -> building.PhxZone:
    return building.PhxZone(spaces=[spaces.PhxSpace(weighted_floor_area=area) for area in _areas])


def test_space_floor_area_fraction_is_the_share_of_the_zone_weighted_floor_area(reset_class_counters):
    zone = _zone_with_weighted_areas(30.0, 10.0, 0.0)

    assert [zone.space_floor_area_fraction(sp) for sp in zone.spaces] == [0.75, 0.25, 0.0]


def test_space_floor_area_fraction_counts_a_quantity_of_0_as_one_room(reset_class_counters):
    zone = _zone_with_weighted_areas(30.0, 10.0)
    for space in zone.spaces:
        space.quantity = 0

    assert [zone.space_floor_area_fraction(sp) for sp in zone.spaces] == [0.75, 0.25]


def test_space_floor_area_fraction_is_1_when_the_zone_has_no_weighted_floor_area(reset_class_counters):
    zone = _zone_with_weighted_areas(0.0)

    assert zone.space_floor_area_fraction(zone.spaces[0]) == 1.0
