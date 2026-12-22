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


def test_add_PhxDevicePhotovoltaic_sums_the_arrays():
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
@pytest.mark.parametrize(("val1", "val2"), [(1, 2), (None, 1)])
def test_add_PhxDevicePhotovoltaicParams_with_different_choices_raises(choice, val1, val2):
    p1 = PhxDevicePhotovoltaicParams()
    p2 = PhxDevicePhotovoltaicParams()
    setattr(p1, choice, val1)
    setattr(p2, choice, val2)

    with pytest.raises(ValueError, match=choice):
        p1 + p2


@pytest.mark.parametrize("choice", ["location_type", "onsite_utilization_type", "utilization_type"])
def test_add_PhxDevicePhotovoltaic_with_different_choices_raises(choice):
    d1 = PhxDevicePhotovoltaic()
    d2 = PhxDevicePhotovoltaic()
    setattr(d1.params, choice, 1)
    setattr(d2.params, choice, 2)

    with pytest.raises(ValueError, match=choice):
        d1 + d2


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        (False, False, False),
        (True, False, True),
        (False, True, True),
        (True, True, True),
    ],
)
def test_add_PhxDevicePhotovoltaicParams_preserves_in_conditioned_space(a, b, expected):
    p1 = PhxDevicePhotovoltaicParams()
    p1.in_conditioned_space = a
    p2 = PhxDevicePhotovoltaicParams()
    p2.in_conditioned_space = b

    assert (p1 + p2).in_conditioned_space is expected


def test_merge_all_devices_merges_pv_devices_that_share_an_identifier():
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


def test_add_PhxDevicePhotovoltaic_preserves_identifier():
    d1 = PhxDevicePhotovoltaic()
    d1.identifier = "one-array"
    d2 = PhxDevicePhotovoltaic()
    d2.identifier = "one-array"

    merged = d1 + d2

    assert merged.identifier == "one-array"


def test_merge_all_devices_preserves_identifier_and_remerges():
    collection = PhxRenewableDeviceCollection()
    for key, energy in (("pv-a", 1_000.0), ("pv-b", 2_000.0)):
        device = PhxDevicePhotovoltaic()
        device.identifier = "one-array"
        device.params.photovoltaic_renewable_energy = energy
        collection.add_new_device(key, device)

    collection.merge_all_devices()

    assert len(collection.pv_devices) == 1
    merged = collection.pv_devices[0]
    assert merged.identifier == "one-array"
    assert collection.get_device_by_key("one-array") is merged

    extra = PhxDevicePhotovoltaic()
    extra.identifier = "one-array"
    extra.params.photovoltaic_renewable_energy = 500.0
    collection.add_new_device("pv-c", extra)

    collection.merge_all_devices()

    assert len(collection.pv_devices) == 1
    assert collection.pv_devices[0].identifier == "one-array"
    assert collection.pv_devices[0].params.photovoltaic_renewable_energy == 3_500.0


def test_merge_all_devices_that_raises_leaves_the_collection_unchanged():
    collection = PhxRenewableDeviceCollection()
    for key, location_type in (("pv-a", 1), ("pv-b", 2), ("pv-c", 1)):
        device = PhxDevicePhotovoltaic()
        device.identifier = "one-array" if key != "pv-c" else "other-array"
        device.params.location_type = location_type
        collection.add_new_device(key, device)
    before = collection.pv_devices

    with pytest.raises(ValueError, match="location_type"):
        collection.merge_all_devices()

    assert collection.pv_devices == before
