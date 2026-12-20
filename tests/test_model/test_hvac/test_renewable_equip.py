import pytest

from PHX.model.hvac import PhxDevicePhotovoltaic, PhxDevicePhotovoltaicParams
from PHX.model.hvac.collection import PhxRenewableDeviceCollection


def test_default_pv_choices_are_unset(reset_class_counters):
    p1 = PhxDevicePhotovoltaicParams()
    assert (p1.location_type, p1.onsite_utilization_type, p1.utilization_type) == (None, None, None)


def test_add_default_PhxDevicePhotovoltaicParams(reset_class_counters):
    p1 = PhxDevicePhotovoltaicParams()
    p1.photovoltaic_renewable_energy = 1_000
    p2 = PhxDevicePhotovoltaicParams()
    p2.photovoltaic_renewable_energy = 2_000

    p3 = p1 + p2
    assert p3.photovoltaic_renewable_energy == 3_000


def test_default_PhxDevicePhotovoltaic(reset_class_counters):
    d1 = PhxDevicePhotovoltaic()
    d2 = PhxDevicePhotovoltaic()

    assert d1.id_num == 1
    assert d2.id_num == 2


def test_add_PhxDevicePhotovoltaic_sums_the_arrays(reset_class_counters):
    d1 = PhxDevicePhotovoltaic()
    d1.params.photovoltaic_renewable_energy = 1_000
    d1.params.array_size = 10
    d2 = PhxDevicePhotovoltaic()
    d2.params.photovoltaic_renewable_energy = 2_000
    d2.params.array_size = 20

    d3 = d1 + d2

    assert isinstance(d3, PhxDevicePhotovoltaic)
    assert d3.params.photovoltaic_renewable_energy == 3_000
    assert d3.params.array_size == 30


@pytest.mark.parametrize("choice", ["location_type", "onsite_utilization_type", "utilization_type"])
def test_add_PhxDevicePhotovoltaic_with_different_choices_raises(reset_class_counters, choice):
    d1 = PhxDevicePhotovoltaic()
    d2 = PhxDevicePhotovoltaic()
    setattr(d1.params, choice, 1)
    setattr(d2.params, choice, 2)

    with pytest.raises(ValueError, match=choice):
        d1 + d2


def test_merge_all_devices_merges_pv_devices_that_share_an_identifier(reset_class_counters):
    collection = PhxRenewableDeviceCollection()
    for key, energy in (("pv-a", 1_000), ("pv-b", 2_000)):
        device = PhxDevicePhotovoltaic()
        device.identifier = "one-array"
        device.params.photovoltaic_renewable_energy = energy
        collection.add_new_device(key, device)

    collection.merge_all_devices()

    pv_devices = collection.pv_devices
    assert len(pv_devices) == 1
    assert pv_devices[0].params.photovoltaic_renewable_energy == 3_000
