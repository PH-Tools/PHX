import pytest

from PHX.model import spaces


def test_default_room_ventilation(reset_class_counters):
    rm_vent_1 = spaces.PhxSpace()
    rm_vent_2 = spaces.PhxSpace()

    assert rm_vent_1 != rm_vent_2
    assert rm_vent_1.id_num == 1
    assert rm_vent_2.id_num == 2


def test_space_no_vent(reset_class_counters) -> None:
    rm_vent_1 = spaces.PhxSpace()
    rm_vent_1.ventilation.load.flow_extract = 0
    rm_vent_1.ventilation.load.flow_supply = 0
    rm_vent_1.ventilation.load.flow_transfer = 0
    assert not rm_vent_1.has_ventilation_airflow

    rm_vent_2 = spaces.PhxSpace()
    rm_vent_2.ventilation.load.flow_extract = 1
    rm_vent_2.ventilation.load.flow_supply = 1
    rm_vent_2.ventilation.load.flow_transfer = 1
    assert rm_vent_2.has_ventilation_airflow


def _space_with_flow(_flow: float, _vent_unit_id: int = 1) -> spaces.PhxSpace:
    space = spaces.PhxSpace()
    space.vent_unit_id_num = _vent_unit_id
    space.vent_unit_display_name = "ERV-1"
    space.floor_area = 10.0
    space.weighted_floor_area = 10.0
    space.net_volume = 27.5
    space.ventilation.load.flow_supply = _flow
    space.ventilation.load.flow_extract = _flow
    return space


def test_adding_spaces_sums_the_ventilation_load(reset_class_counters) -> None:
    space_a, space_b = _space_with_flow(53.24), _space_with_flow(53.24)

    merged = space_a + space_b

    assert merged.ventilation.load.flow_supply == pytest.approx(106.48)
    assert merged.ventilation.load.flow_extract == pytest.approx(106.48)


def test_adding_spaces_counts_each_as_often_as_its_quantity(reset_class_counters) -> None:
    space_a, space_b = _space_with_flow(90.0), _space_with_flow(60.0)
    space_a.quantity, space_a.ventilation_reference_height = 3, 2.0
    space_a.ventilation.load.flow_transfer = 5.0

    merged = space_a + space_b

    assert merged.quantity == 1
    assert (merged.floor_area, merged.weighted_floor_area, merged.net_volume) == (40.0, 40.0, 110.0)
    assert merged.ventilation.load.flow_supply == 330.0
    assert merged.ventilation.load.flow_transfer == 15.0
    assert merged.ventilation_reference_height == pytest.approx((3 * 2.0 + 2.5) / 4)


@pytest.mark.parametrize("area_a, area_b, expected", [(None, None, None), (None, 10.0, 10.0), (0.0, None, 0.0)])
def test_the_merged_weighted_floor_area_is_unset_only_if_both_are(
    reset_class_counters, area_a: float | None, area_b: float | None, expected: float | None
) -> None:
    space_a, space_b = _space_with_flow(90.0), _space_with_flow(60.0)
    space_a.weighted_floor_area, space_b.weighted_floor_area = area_a, area_b

    assert (space_a + space_b).weighted_floor_area == expected


def test_adding_spaces_does_not_mutate_either_source(reset_class_counters) -> None:
    """'__add__' must not write the summed load back through a shared reference.

    The ERV merge runs while an exporter is serializing, so a source-mutating
    '__add__' means exporting one project twice compounds the flows.
    """
    space_a, space_b = _space_with_flow(53.24), _space_with_flow(53.24)

    space_a + space_b

    assert space_a.ventilation.load.flow_supply == pytest.approx(53.24)
    assert space_b.ventilation.load.flow_supply == pytest.approx(53.24)


def test_adding_spaces_is_repeatable(reset_class_counters) -> None:
    """Merging the same group twice must give the same answer both times."""
    space_a, space_b = _space_with_flow(53.24), _space_with_flow(53.24)

    # -- read the value out each time: while '__add__' aliases the source program,
    # -- holding the merged Spaces would have both names pointing at one object.
    first = (space_a + space_b).ventilation.load.flow_supply
    second = (space_a + space_b).ventilation.load.flow_supply

    assert first == pytest.approx(second)


def test_merged_space_does_not_share_its_ventilation_program(reset_class_counters) -> None:
    space_a, space_b = _space_with_flow(53.24), _space_with_flow(53.24)

    merged = space_a + space_b

    assert merged.ventilation is not space_a.ventilation
    assert merged.ventilation.load is not space_a.ventilation.load


def test_merged_space_keeps_the_registered_ventilation_schedule(reset_class_counters) -> None:
    """The schedule is a project-registered utilization pattern referenced by id_num.

    It must stay the *same object*, not a copy - a copied schedule is unregistered
    and the exporters would write a dangling 'IdentNrUtilizationPatternVent'.
    """
    space_a, space_b = _space_with_flow(53.24), _space_with_flow(53.24)

    merged = space_a + space_b

    assert merged.ventilation.schedule is space_a.ventilation.schedule


def test_merged_space_keeps_the_default_ventilation_reference_height(reset_class_counters) -> None:
    space_a, space_b = _space_with_flow(10.0), _space_with_flow(10.0)
    space_a.clear_height, space_b.clear_height = 3.0, 4.0

    merged = space_a + space_b

    assert merged.clear_height == pytest.approx(3.5)
    assert merged.ventilation_reference_height == pytest.approx(2.5)


def test_merged_space_area_weights_the_ventilation_reference_height(reset_class_counters) -> None:
    space_a, space_b = _space_with_flow(10.0), _space_with_flow(10.0)
    space_a.floor_area, space_a.ventilation_reference_height = 10.0, 2.0
    space_b.floor_area, space_b.ventilation_reference_height = 30.0, 3.0

    merged = space_a + space_b

    assert merged.ventilation_reference_height == pytest.approx(2.75)
