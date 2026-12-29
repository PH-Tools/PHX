from PHX.model import building, spaces
from PHX.model.enums.building import SpecificHeatCapacityType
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


def test_zone_specific_heat_capacity_defaults(reset_class_counters):
    """Test that PhxZone has correct defaults for specific heat capacity."""
    zone = building.PhxZone()

    # Test default specific heat capacity type
    assert zone.specific_heat_capacity == SpecificHeatCapacityType.LIGHTWEIGHT

    # Test default specific heat capacity value in Wh/m²K
    assert zone.specific_heat_capacity_wh_m2k == 60


def test_zone_specific_heat_capacity_custom_values(reset_class_counters):
    """Test that PhxZone can be created with custom specific heat capacity values."""
    # Test MIXED type
    zone_mixed = building.PhxZone(
        specific_heat_capacity=SpecificHeatCapacityType.MIXED, specific_heat_capacity_wh_m2k=132
    )
    assert zone_mixed.specific_heat_capacity == SpecificHeatCapacityType.MIXED
    assert zone_mixed.specific_heat_capacity_wh_m2k == 132

    # Test MASSIVE type
    zone_massive = building.PhxZone(
        specific_heat_capacity=SpecificHeatCapacityType.MASSIVE, specific_heat_capacity_wh_m2k=204
    )
    assert zone_massive.specific_heat_capacity == SpecificHeatCapacityType.MASSIVE
    assert zone_massive.specific_heat_capacity_wh_m2k == 204

    # Test USER_DEFINED type with custom value
    zone_custom = building.PhxZone(
        specific_heat_capacity=SpecificHeatCapacityType.USER_DEFINED, specific_heat_capacity_wh_m2k=150
    )
    assert zone_custom.specific_heat_capacity == SpecificHeatCapacityType.USER_DEFINED
    assert zone_custom.specific_heat_capacity_wh_m2k == 150


def test_zone_specific_heat_capacity_modification(reset_class_counters):
    """Test that PhxZone specific heat capacity attributes can be modified after creation."""
    zone = building.PhxZone()

    # Verify defaults
    assert zone.specific_heat_capacity == SpecificHeatCapacityType.LIGHTWEIGHT
    assert zone.specific_heat_capacity_wh_m2k == 60

    # Modify the values
    zone.specific_heat_capacity = SpecificHeatCapacityType.MASSIVE
    zone.specific_heat_capacity_wh_m2k = 204

    # Verify changes
    assert zone.specific_heat_capacity == SpecificHeatCapacityType.MASSIVE
    assert zone.specific_heat_capacity_wh_m2k == 204


def _zone_with_weighted_areas(*_areas: float) -> building.PhxZone:
    return building.PhxZone(spaces=[spaces.PhxSpace(weighted_floor_area=area) for area in _areas])


def test_space_floor_area_fraction_is_the_share_of_the_zone_weighted_floor_area(reset_class_counters):
    zone = _zone_with_weighted_areas(30.0, 10.0, 0.0)

    assert [zone.space_floor_area_fraction(sp) for sp in zone.spaces] == [0.75, 0.25, 0.0]


def test_space_floor_area_fraction_is_0_when_every_space_has_a_quantity_of_0(reset_class_counters):
    zone = _zone_with_weighted_areas(30.0, 10.0)
    for space in zone.spaces:
        space.quantity = 0

    assert [zone.space_floor_area_fraction(sp) for sp in zone.spaces] == [0.0, 0.0]


def test_space_floor_area_fraction_is_1_when_the_zone_has_no_weighted_floor_area(reset_class_counters):
    zone = _zone_with_weighted_areas(0.0)

    assert zone.space_floor_area_fraction(zone.spaces[0]) == 1.0
