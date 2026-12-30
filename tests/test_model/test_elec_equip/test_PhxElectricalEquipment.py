from PHX.model import elec_equip


def test_every_device_class_has_a_display_name(reset_class_counters):
    for device_class in elec_equip.PhxElectricalDevice.__subclasses__():
        assert device_class().display_name != "_unnamed_equipment_"
