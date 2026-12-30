from PHX.model import building, components, constructions


def test_default_component_aperture(reset_class_counters) -> None:
    c1 = components.PhxComponentOpaque()
    ap1 = components.PhxComponentAperture(_host=c1)
    ap2 = components.PhxComponentAperture(_host=c1)
    c1.add_aperture(ap1)
    c1.add_aperture(ap2)

    assert c1.id_num == 1
    assert ap1.id_num == 2
    assert ap2.id_num == 3
    assert id(ap1) != id(ap2)

    assert len(ap1.polygon_ids) == 0
    assert len(ap2.polygon_ids) == 0


def test_reset_aperture_construction(reset_class_counters):
    """Since a single Aperture can be in multiple opaque-components,
    resetting the Construction on any one should re-set it for all.
    """

    c1 = components.PhxComponentOpaque()
    c2 = components.PhxComponentOpaque()
    ap1 = components.PhxComponentAperture(_host=c1)
    c1.add_aperture(ap1)
    c2.add_aperture(ap1)

    new_const = constructions.PhxConstructionWindow()
    ap1.window_type = new_const

    for ap in c1.apertures:
        assert ap.window_type == new_const

    for ap in c2.apertures:
        assert ap.window_type == new_const


def test_apertures_with_different_element_psi_do_not_share_unique_key(reset_class_counters):
    """Two apertures, same window-type, different resolved psi -> different unique_key (no merge)."""
    win_type = constructions.PhxConstructionWindow()
    win_type.set_all_frames_psi_install(0.04)

    c = components.PhxComponentOpaque()
    ap1 = components.PhxComponentAperture(_host=c)
    ap1.window_type = win_type
    el1 = components.PhxApertureElement(_host=ap1)
    ap1.add_element(el1)

    ap2 = components.PhxComponentAperture(_host=c)
    ap2.window_type = win_type
    el2 = components.PhxApertureElement(_host=ap2)
    ap2.add_element(el2)

    assert ap1.unique_key == ap2.unique_key

    el2.install_psi = components.PhxApertureElementPsiInstall(top=0.04, right=0.04, bottom=0.04, left=0.0)
    assert ap1.unique_key != ap2.unique_key

    # -- explicit values equal to the type's values keep the same key (no-op invariant)
    el2.install_psi = components.PhxApertureElementPsiInstall(top=0.04, right=0.04, bottom=0.04, left=0.04)
    assert ap1.unique_key == ap2.unique_key


def test_aperture_without_its_own_shade_uses_the_one_of_its_window_type(reset_class_counters) -> None:
    win_type = constructions.PhxConstructionWindow()
    win_type.id_num_shade = 5
    ap1 = components.PhxComponentAperture(_host=components.PhxComponentOpaque())
    ap2 = components.PhxComponentAperture(_host=components.PhxComponentOpaque())
    ap1.window_type = ap2.window_type = win_type

    ap2.shade_type_id_num = -1  # -- No shade

    assert ap1.shade_type_id_num == 5
    assert ap2.shade_type_id_num == -1
    assert win_type.id_num_shade == 5


def test_apertures_with_different_shades_are_not_equal_and_do_not_share_unique_key(reset_class_counters) -> None:
    win_type = constructions.PhxConstructionWindow()
    host = components.PhxComponentOpaque()
    ap1 = components.PhxComponentAperture(_host=host)
    ap2 = components.PhxComponentAperture(_host=host)
    ap1.window_type = ap2.window_type = win_type
    assert ap1 == ap2
    assert ap1.unique_key == ap2.unique_key

    ap2.shade_type_id_num = 1

    assert ap1 != ap2
    assert ap1.unique_key != ap2.unique_key


def test_grouped_apertures_keep_their_own_install_depth(reset_class_counters) -> None:
    host = components.PhxComponentOpaque()
    window_type = constructions.PhxConstructionWindow()
    for depth in (0.08, 0.21, 0.08):
        aperture = components.PhxComponentAperture(_host=host)
        aperture.window_type, aperture.install_depth = window_type, depth
        aperture.add_element(components.PhxApertureElement(_host=aperture))
        host.add_aperture(aperture)
    phx_building = building.PhxBuilding()
    phx_building.add_component(host)

    phx_building.merge_aperture_components_by_assembly()

    assert [(a.install_depth, len(a.elements)) for a in host.apertures] == [(0.08, 2), (0.21, 1)]
