import pytest
from honeybee.room import Room
from honeybee_energy.construction.window import WindowConstruction
from honeybee_energy.construction.windowshade import WindowConstructionShade
from honeybee_energy.material.glazing import EnergyWindowMaterialSimpleGlazSys
from honeybee_energy.material.shade import EnergyWindowMaterialShade
from honeybee_energy_ph.construction.window import PhApertureInstallType, PhWindowFrame, PhWindowGlazing
from honeybee_ph.properties.aperture import ShadingDimensions

from PHX.from_HBJSON.create_building import create_component_from_hb_aperture
from PHX.model import components, constructions


def _build_hb_room_with_aperture(_with_ph_frame: bool = True):
    """Return (hb_room, hb_aperture, window_type_dict) for a simple room with one window."""
    glazing_material = EnergyWindowMaterialSimpleGlazSys("test_mat", u_factor=1.0, shgc=0.4)
    construction = WindowConstruction("test_construction", [glazing_material])

    if _with_ph_frame:
        ph_frame = PhWindowFrame("test_frame")
        for frame_element in ph_frame.elements:
            frame_element.psi_install = 0.04
        construction.properties.ph.ph_frame = ph_frame
        construction.properties.ph.ph_glazing = PhWindowGlazing("test_glazing")

    hb_room = Room.from_box("test_room", 5, 5, 3)
    wall_face = hb_room[1]
    wall_face.apertures_by_ratio(0.4)
    hb_aperture = wall_face.apertures[0]
    hb_aperture.properties.energy.construction = construction

    phx_window_type = constructions.PhxConstructionWindow()
    phx_window_type.identifier = construction.identifier
    if _with_ph_frame:
        phx_window_type.set_all_frames_psi_install(0.04)
    window_type_dict = {construction.identifier: phx_window_type}

    return hb_room, hb_aperture, window_type_dict


def _install_type(_name: str, _psi: float) -> PhApertureInstallType:
    install_type = PhApertureInstallType(_name)
    install_type.psi_install = _psi
    return install_type


def test_aperture_component_element_psi_matches_type_when_no_assignments(reset_class_counters) -> None:
    hb_room, hb_aperture, window_type_dict = _build_hb_room_with_aperture()
    host = components.PhxComponentOpaque()

    phx_ap = create_component_from_hb_aperture(host, hb_aperture, hb_room, window_type_dict)

    (element,) = phx_ap.elements
    assert element.install_psi is not None
    assert element.resolved_psi_install.values == (0.04, 0.04, 0.04, 0.04)
    # -- equal to the window-type's own values: no-op for grouping / variants
    assert element.resolved_psi_install.unique_key == "psi(0.0400,0.0400,0.0400,0.0400)"


def test_aperture_component_element_psi_carries_install_type_overrides(reset_class_counters) -> None:
    hb_room, hb_aperture, window_type_dict = _build_hb_room_with_aperture()
    hb_aperture.properties.ph.install_types.left = _install_type("Party Wall", 0.0)
    hb_aperture.properties.ph.install_types.top = _install_type("Buried Head", 0.085)
    host = components.PhxComponentOpaque()

    phx_ap = create_component_from_hb_aperture(host, hb_aperture, hb_room, window_type_dict)

    (element,) = phx_ap.elements
    assert element.install_psi is not None
    assert element.install_psi.top == 0.085
    assert element.install_psi.right == 0.04
    assert element.install_psi.bottom == 0.04
    assert element.install_psi.left == 0.0
    # -- the shared window type is never mutated
    assert phx_ap.window_type.frame_left.psi_install == 0.04


def test_aperture_component_without_ph_frame_falls_back_to_type_values(reset_class_counters) -> None:
    hb_room, hb_aperture, window_type_dict = _build_hb_room_with_aperture(_with_ph_frame=False)
    host = components.PhxComponentOpaque()

    phx_ap = create_component_from_hb_aperture(host, hb_aperture, hb_room, window_type_dict)

    (element,) = phx_ap.elements
    assert element.install_psi is None
    # -- resolved values fall back to the (default 0.0) window-type values
    assert element.resolved_psi_install.values == (0.0, 0.0, 0.0, 0.0)


def test_two_apertures_one_construction_different_conditions(reset_class_counters) -> None:
    """The headline invariant: per-instance conditions, one window type, distinct unique_keys."""
    hb_room, hb_aperture_1, window_type_dict = _build_hb_room_with_aperture()

    wall_face_2 = hb_room[2]
    wall_face_2.apertures_by_ratio(0.4)
    hb_aperture_2 = wall_face_2.apertures[0]
    hb_aperture_2.properties.energy.construction = hb_aperture_1.properties.energy.construction
    hb_aperture_2.properties.ph.install_types.left = _install_type("Party Wall", 0.0)

    host = components.PhxComponentOpaque()
    phx_ap_1 = create_component_from_hb_aperture(host, hb_aperture_1, hb_room, window_type_dict)
    phx_ap_2 = create_component_from_hb_aperture(host, hb_aperture_2, hb_room, window_type_dict)

    # -- one shared window type object; no extra types anywhere
    assert phx_ap_1.window_type is phx_ap_2.window_type
    assert len(window_type_dict) == 1

    # -- but the components must not merge (different resolved psi)
    assert phx_ap_1.unique_key != phx_ap_2.unique_key
    assert phx_ap_1.elements[0].resolved_psi_install.values == (0.04, 0.04, 0.04, 0.04)
    assert phx_ap_2.elements[0].resolved_psi_install.values == (0.04, 0.04, 0.04, 0.0)


@pytest.mark.parametrize(
    "authored, expected",
    [
        ((0.75, 0.75), (None, None)),  # -- honeybee-ph's default for both seasons: nobody set them
        ((None, None), (None, None)),  # -- the Grasshopper shading-dimensions solver
        ((0.75, 0.6), (0.75, 0.6)),
        ((0.6, 0.75), (0.6, 0.75)),
        ((0.0, 1.0), (0.0, 1.0)),
    ],
)
def test_aperture_component_shading_factors(authored, expected) -> None:
    hb_room, hb_aperture, window_type_dict = _build_hb_room_with_aperture()
    hb_ph = hb_aperture.properties.ph
    assert (hb_ph.winter_shading_factor, hb_ph.summer_shading_factor) == (0.75, 0.75)
    hb_ph.winter_shading_factor, hb_ph.summer_shading_factor = authored

    phx_ap = create_component_from_hb_aperture(components.PhxComponentOpaque(), hb_aperture, hb_room, window_type_dict)

    (element,) = phx_ap.elements
    assert (element.winter_shading_factor, element.summer_shading_factor) == expected


def test_aperture_component_keeps_shading_dimensions_without_factors() -> None:
    hb_room, hb_aperture, window_type_dict = _build_hb_room_with_aperture()
    dimensions = ShadingDimensions()
    dimensions.o_reveal, dimensions.d_reveal = 0.13, 0.08
    hb_aperture.properties.ph.shading_dimensions = dimensions

    phx_ap = create_component_from_hb_aperture(components.PhxComponentOpaque(), hb_aperture, hb_room, window_type_dict)

    (element,) = phx_ap.elements
    assert (element.shading_dimensions.o_reveal, element.shading_dimensions.d_reveal) == (0.13, 0.08)
    assert (element.winter_shading_factor, element.summer_shading_factor) == (None, None)


def test_elements_with_and_without_a_shading_factor_are_not_equivalent() -> None:
    hb_room, hb_aperture, window_type_dict = _build_hb_room_with_aperture()
    host = components.PhxComponentOpaque()
    (first,), (second,) = (
        create_component_from_hb_aperture(host, hb_aperture, hb_room, window_type_dict).elements for _ in range(2)
    )
    second.polygon = first.polygon
    assert first.is_equivalent(second)

    second.summer_shading_factor = 0.75

    assert not first.is_equivalent(second)
    assert not second.is_equivalent(first)


def test_shaded_aperture_without_a_shade_type_dict_uses_the_shade_of_its_window_type(reset_class_counters) -> None:
    hb_room, hb_aperture, window_type_dict = _build_hb_room_with_aperture()
    base = hb_aperture.properties.energy.construction
    shade = EnergyWindowMaterialShade("test_shade")
    hb_aperture.properties.energy.construction = WindowConstructionShade("test_shaded", base, shade)
    window_type_dict[base.identifier].id_num_shade = 7

    phx_ap = create_component_from_hb_aperture(components.PhxComponentOpaque(), hb_aperture, hb_room, window_type_dict)

    assert phx_ap.shade_type_id_num == 7
