"""The warnings of the export of the Spaces to the PHPP 'Addl vent' worksheet."""

from types import SimpleNamespace
from unittest.mock import Mock

from PHX.model.building import PhxZone
from PHX.model.project import PhxVariant
from PHX.model.spaces import PhxSpace
from PHX.PHPP.phpp_app import PHPPConnection
from tests.test_PHPP.test_sheet_io.conftest import load_shape


def test_the_user_is_told_which_spaces_get_an_area_in_place_of_zero(reset_class_counters):
    connection = object.__new__(PHPPConnection)
    connection.shape = load_shape("EN_10_6.json")
    connection.easyPh = False
    connection.addnl_vent = Mock()
    connection.xl = Mock()
    connection.check_project_ventilators = Mock()
    connection._unit_numbers_by_ventilator = Mock(return_value={})
    zone = PhxZone()
    variant = PhxVariant()
    variant.building.zones = [zone]
    for name, area, flow in (("Living", 20.0, 50.0), ("Shaft", 0.0, 50.0), ("Closet", 0.0, 0.0)):
        space = PhxSpace(display_name=name, floor_area=20.0, weighted_floor_area=area)
        space.ventilation.load.flow_extract = flow
        zone.spaces.append(space)

    connection.write_project_spaces(SimpleNamespace(variants=[variant]))

    [warning] = [call.args[0] for call in connection.xl.warn.call_args_list]
    assert "no floor area (TFA): Shaft. " in warning
    assert "worksheet 'Addl vent' is 0.001 m2" in warning
