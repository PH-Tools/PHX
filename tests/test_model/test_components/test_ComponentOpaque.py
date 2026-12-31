import pytest

from PHX.model import components


def test_default_component_opaque(reset_class_counters):
    c1 = components.PhxComponentOpaque()
    c2 = components.PhxComponentOpaque()

    assert c1.id_num == 1
    assert c2.id_num == 2
    assert id(c1) != id(c2)

    assert not c1.polygon_ids
    assert not c2.polygon_ids


def test_add_with_empty_poly_ids(reset_class_counters):
    c1 = components.PhxComponentOpaque()
    c2 = components.PhxComponentOpaque()

    c3 = c1 + c2
    assert id(c3) != id(c2) != id(c1)
    assert not c1.polygon_ids
    assert not c2.polygon_ids
    assert not c3.polygon_ids


def test_add_polygons(reset_class_counters, polygon_1x1x0, polygon_2x2x0):
    c1 = components.PhxComponentOpaque()
    c1.add_polygons(polygon_1x1x0)
    c2 = components.PhxComponentOpaque()
    c2.add_polygons(polygon_2x2x0)

    c3 = c1 + c2
    assert id(c3) != id(c2) != id(c1)
    assert len(c3.polygons) == 2
    assert polygon_1x1x0 in c3.polygons
    assert polygon_2x2x0 in c3.polygons


def test_components_with_different_opaque_shading_factors_are_kept_apart(reset_class_counters):
    c1, c2 = components.PhxComponentOpaque(), components.PhxComponentOpaque()
    assert c1.unique_key == "1-1-1--1--1--1-False"  # -- As it was before there was a factor
    c1.opaque_shading_factor = c2.opaque_shading_factor = 0.0
    assert c1 == c2
    assert c1.unique_key == c2.unique_key
    assert (c1 + c2).opaque_shading_factor == 0.0

    c2.opaque_shading_factor = 0.4
    assert c1 != c2
    assert c1.unique_key != c2.unique_key
    with pytest.raises(ValueError, match="opaque shading factors are 0.0 and 0.4"):
        c1 + c2
