import pytest

from PHX.model.geometry import PhxLineSegment, PhxVertix
from PHX.model.hvac.piping import PhxHotWaterPipingMaterial, PhxPipeElement, PhxPipeSegment


def test_empty_PhxPipeElement():
    o1 = PhxPipeElement(
        "test_identifier",
        "test_display_name",
    )

    assert not o1.segments


def test_add_single_segment_to_PhxPipeElement():
    # -- Segment
    geom = PhxLineSegment(PhxVertix(0, 0, 0), PhxVertix(0, 0, 1))

    seg = PhxPipeSegment(
        identifier="test",
        display_name="test-segment",
        geometry=geom,
        pipe_material=PhxHotWaterPipingMaterial.COPPER_K,
        diameter_m=0.0254,
        insulation_thickness_m=0.0254,
        insulation_conductivity=0.04,
        insulation_reflective=True,
        insulation_quality=None,
        daily_period=24,
    )

    # -- Element
    ele = PhxPipeElement("test_id", "test_name")
    ele.add_segment(seg)

    # --
    assert seg in ele.segments
    assert ele.length_m == 1
    assert ele.weighted_pipe_heat_loss_coefficient == pytest.approx(0.18920200481210636)
    assert ele.weighted_diameter_mm == 25.4


def test_add_multiple_segment_to_PhxPipeElement():
    # -- Segments
    geom1 = PhxLineSegment(PhxVertix(0, 0, 0), PhxVertix(0, 0, 1))

    seg1 = PhxPipeSegment(
        identifier="test1",
        display_name="test1",
        geometry=geom1,
        pipe_material=PhxHotWaterPipingMaterial.COPPER_K,
        diameter_m=0.0254,
        insulation_thickness_m=0.0100,
        insulation_conductivity=0.04,
        insulation_reflective=True,
        insulation_quality=None,
        daily_period=24,
    )
    seg2 = PhxPipeSegment(
        identifier="test2",
        display_name="test2",
        geometry=geom1,
        pipe_material=PhxHotWaterPipingMaterial.COPPER_K,
        diameter_m=0.0254,
        insulation_thickness_m=0.0200,
        insulation_conductivity=0.04,
        insulation_reflective=True,
        insulation_quality=None,
        daily_period=24,
    )
    seg3 = PhxPipeSegment(
        identifier="test3",
        display_name="test3",
        geometry=geom1,
        pipe_material=PhxHotWaterPipingMaterial.COPPER_K,
        diameter_m=0.0254,
        insulation_thickness_m=0.0400,
        insulation_conductivity=0.04,
        insulation_reflective=True,
        insulation_quality=None,
        daily_period=24,
    )

    # -- Element
    ele = PhxPipeElement("test_id", "test_name")
    ele.add_segment(seg1)
    ele.add_segment(seg2)
    ele.add_segment(seg3)

    # --
    assert seg1 in ele.segments
    assert seg2 in ele.segments
    assert seg3 in ele.segments
    assert ele.length_m == 3
    assert ele.weighted_pipe_heat_loss_coefficient == pytest.approx(0.21131471364804555)
    assert ele.weighted_diameter_mm == pytest.approx(25.399999999999995)


@pytest.mark.parametrize("target", [0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 1.0])
def test_reverse_solve_round_trip_no_drift(target):
    seg = PhxPipeSegment.from_length(
        "Recirculation Pipe",
        10.0,
        PhxHotWaterPipingMaterial.COPPER_K,
        0.0254,
    )
    seg.insulation_thickness_m = 25.4 / 1_000
    seg.insulation_conductivity = 0.04

    current = target
    for _ in range(4):
        lam = seg.reverse_solve_for_insulation_conductivity(
            target_result=current,
            starting_conductivity=0.1,
        )
        assert isinstance(lam, float)
        assert lam > 0.0
        seg.insulation_conductivity = lam
        current = seg.pipe_heat_loss_coefficient
        assert current == pytest.approx(target, abs=1e-4)


@pytest.mark.parametrize("target", [0.1, 0.18920200481210636, 0.3])
def test_reverse_solve_round_trip_reflective(target):
    seg = PhxPipeSegment.from_length(
        "Recirculation Pipe",
        10.0,
        PhxHotWaterPipingMaterial.COPPER_K,
        0.0254,
    )
    seg.insulation_thickness_m = 25.4 / 1_000
    seg.insulation_conductivity = 0.04
    seg.insulation_reflective = True

    lam = seg.reverse_solve_for_insulation_conductivity(
        target_result=target,
        starting_conductivity=0.1,
    )
    seg.insulation_conductivity = lam
    assert seg.pipe_heat_loss_coefficient == pytest.approx(target, abs=1e-4)


@pytest.mark.parametrize(("target", "nearest"), [(0.0, 0.0), (-0.1, 0.0), (5.0, 2.243), (1e20, 2.243), (-1e20, 0.0)])
def test_reverse_solve_unreachable_target_returns_the_nearest(target, nearest):
    seg = PhxPipeSegment.from_length(
        "Recirculation Pipe",
        10.0,
        PhxHotWaterPipingMaterial.COPPER_K,
        0.0254,
    )
    seg.insulation_thickness_m = 25.4 / 1_000
    seg.insulation_conductivity = 0.04

    lam = seg.reverse_solve_for_insulation_conductivity(
        target_result=target,
        starting_conductivity=0.1,
    )
    # Must not mutate segment conductivity
    assert seg.insulation_conductivity == 0.04

    assert lam > 0.0
    seg.insulation_conductivity = lam
    assert seg.pipe_heat_loss_coefficient == pytest.approx(nearest, abs=0.001)


def test_reverse_solve_returns_the_nearer_side_of_a_step():
    seg = PhxPipeSegment.from_length("Pipe", 10.0, PhxHotWaterPipingMaterial.COPPER_K, 0.0254)
    seg.insulation_thickness_m = 0.0254
    seg.insulation_reflective = True

    # -- The result steps from about 0.02708 to 0.02741 here
    for target, nearest in [(0.02715, 0.02708), (0.02735, 0.02741)]:
        seg.insulation_conductivity = seg.reverse_solve_for_insulation_conductivity(target)
        assert seg.pipe_heat_loss_coefficient == pytest.approx(nearest, abs=2e-5)


# -- Each expected value is the same calculation after 300 rounds
@pytest.mark.parametrize(
    ("diameter_m", "insulation_m", "expected"),
    [(0.0254, 0.0254, 0.2100), (0.1016, 0.0254, 0.5300), (0.1524, 0.0127, 1.1841), (0.0508, 0.001, 1.2409)],
)
def test_heat_loss_coefficient_is_converged_for_small_and_large_losses(diameter_m, insulation_m, expected):
    seg = PhxPipeSegment.from_length("Pipe", 10.0, PhxHotWaterPipingMaterial.COPPER_K, diameter_m)
    seg.insulation_thickness_m = insulation_m
    seg.insulation_conductivity = 0.04

    assert seg.pipe_heat_loss_coefficient == pytest.approx(expected, rel=0.005)


def test_reverse_solve_finds_a_result_above_1_w_mk():
    seg = PhxPipeSegment.from_length("Pipe", 10.0, PhxHotWaterPipingMaterial.COPPER_K, 0.0127)
    seg.insulation_thickness_m = 0.0127
    seg.insulation_conductivity = 10.5
    target = seg.pipe_heat_loss_coefficient

    seg.insulation_conductivity = seg.reverse_solve_for_insulation_conductivity(target)

    assert seg.pipe_heat_loss_coefficient == pytest.approx(target, abs=1e-4)


def test_a_bare_pipe_has_the_same_heat_loss_for_any_insulation_conductivity():
    seg = PhxPipeSegment.from_length("Bare Pipe", 10.0, PhxHotWaterPipingMaterial.COPPER_K, 0.0508)
    assert (seg.insulation_thickness_m, seg.insulation_conductivity) == (0.0, 0.0)
    coefficient = seg.pipe_heat_loss_coefficient

    seg.insulation_conductivity = 0.04

    assert coefficient == seg.pipe_heat_loss_coefficient == pytest.approx(1.5176, abs=0.001)


def test_an_insulated_pipe_with_a_conductivity_of_zero_raises():
    seg = PhxPipeSegment.from_length("Pipe", 10.0, PhxHotWaterPipingMaterial.COPPER_K, 0.0254)
    seg.insulation_thickness_m = 0.0254

    with pytest.raises(ZeroDivisionError):
        _ = seg.pipe_heat_loss_coefficient
