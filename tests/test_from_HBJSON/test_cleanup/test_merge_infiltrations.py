# -*- Python Version: 3.10 -*-

"""Tests that merging Rooms weights airtightness over every Room, with or without an infiltration load (PHX#272)."""

import pytest
from honeybee.model import Model
from honeybee_ph.bldg_segment import BldgSegment

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject
from tests.test_from_HBJSON.test_shared_segment_exposure import _box_room, _wall_construction


def _q50_and_n50(*_infiltration_flows: float | None) -> tuple[float, float]:
    """Return the airtightness of one Building Segment with an equal, separate Room for each flow."""
    segment = BldgSegment()
    construction = _wall_construction()
    rooms = [
        _box_room(f"Room{i}", i * 10, i * 10 + 4, 0, 4, 0, 3, segment, construction, infiltration_flow=flow)
        for i, flow in enumerate(_infiltration_flows)
    ]
    (variant,) = convert_hb_model_to_PhxProject(Model("Test", rooms=rooms), _group_components=False).variants
    ph_building = variant.phius_cert.ph_building_data
    return ph_building.airtightness_q50, ph_building.airtightness_n50


@pytest.mark.parametrize("absent, explicit_zero", [((0.001, None), (0.001, 0.0)), ((None, 0.001), (0.0, 0.001))])
def test_room_without_infiltration_counts_as_zero_airflow(absent, explicit_zero):
    assert _q50_and_n50(*absent) == pytest.approx(_q50_and_n50(*explicit_zero))

    # -- Half of the envelope leaks, so q50 is half that of a Segment where both Rooms do.
    assert _q50_and_n50(*absent)[0] == pytest.approx(_q50_and_n50(0.001, 0.001)[0] / 2)


def test_no_infiltration_on_any_room_stays_zero():
    assert _q50_and_n50(None, None) == (0.0, 0.0)
