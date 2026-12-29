"""The default ihg_utilization_factor of each PhxElectricalDevice class."""

from PHX.model import elec_equip

# -- Every other device releases all of its energy to the room.
DEFAULTS_BELOW_ONE = {
    "PhxDeviceDishwasher": 0.30,
    "PhxDeviceClothesWasher": 0.30,
    "PhxDeviceClothesDryer": 0.70,
    "PhxDeviceCooktop": 0.50,
}


def test_default_ihg_utilization_factors(reset_class_counters):
    devices = [elec_equip.PhxElectricalDevice] + elec_equip.PhxElectricalDevice.__subclasses__()
    factors = {cls.__name__: cls().ihg_utilization_factor for cls in devices}

    assert {name: factor for name, factor in factors.items() if factor != 1.0} == DEFAULTS_BELOW_ONE
