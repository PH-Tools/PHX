import pytest

from PHX.model import elec_equip
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object
from tests.test_to_WUFI_xml._utils import xml_string_to_list


@pytest.mark.parametrize(
    "comment, display_name, wufi_comment",
    [
        ("Hallways", "Corridor lighting", "<Comment>Hallways</Comment>"),
        ("Hallways", "", "<Comment>Hallways</Comment>"),
        ("", "Corridor lighting", "<Comment>Corridor lighting</Comment>"),
        (None, "Corridor lighting", "<Comment>Corridor lighting</Comment>"),
        ("", "", "<Comment></Comment>"),
        (None, None, "<Comment/>"),
        ("default", "Corridor lighting", "<Comment>Corridor lighting</Comment>"),
        ("default", "", "<Comment></Comment>"),
        ("default", None, "<Comment></Comment>"),
        ("Default", "Corridor lighting", "<Comment>Default</Comment>"),
    ],
)
def test_device_comment_falls_back_to_the_display_name(reset_class_counters, comment, display_name, wufi_comment):
    device = elec_equip.PhxDeviceCustomLighting()
    device.comment = comment
    device.display_name = display_name

    result = generate_WUFI_XML_from_object(device, "", "_PhxElectricalDevice")

    assert xml_string_to_list(result)[0] == wufi_comment
