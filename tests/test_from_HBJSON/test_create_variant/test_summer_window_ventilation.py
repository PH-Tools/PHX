# -*- Python Version: 3.10 -*-

"""Tests that the window air change rates of a Building Segment reach their own PHX fields (PHX#66)."""

from honeybee.model import Model
from honeybee.room import Room

from PHX.from_HBJSON.create_project import convert_hb_model_to_PhxProject


def test_day_and_night_window_air_changes_reach_the_variant():
    room = Room.from_box("House", 4, 4, 3)
    segment = room.properties.ph.ph_bldg_segment.duplicate()
    segment.summer_ventilation.daytime_window_ach = 0.4
    segment.summer_ventilation.nighttime_window_ach = 0.2
    room.properties.ph.ph_bldg_segment = segment

    [variant] = convert_hb_model_to_PhxProject(Model.from_dict(Model("house", rooms=[room]).to_dict())).variants

    summer_ventilation = variant.phius_cert.ph_building_data.summer_ventilation
    assert (summer_ventilation.daytime_window_ach, summer_ventilation.nighttime_window_ach) == (0.4, 0.2)
