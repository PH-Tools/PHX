# -*- Python Version: 3.10 -*-

"""Tests for the PHPP 'Ground' worksheet controller and 'PHPPConnection.write_project_ground'.

See: https://github.com/PH-Tools/PHX/issues/120
"""

import math
from types import SimpleNamespace

import pytest

from PHX.hbjson_to_phpp import write_phx_project_to_phpp
from PHX.model import ground
from PHX.model.enums.foundations import FoundationType
from PHX.model.phx_site import PhxSite
from PHX.PHPP.phpp_app import PHPPConnection
from PHX.PHPP.phpp_model.ground_data import GroundExportError, GroundFoundationBlock
from PHX.PHPP.sheet_io.io_exceptions import FindSectionMarkerException
from PHX.PHPP.sheet_io.io_ground import Ground
from PHX.xl.xl_app import XLConnection
from tests.test_PHPP.test_sheet_io.conftest import SHAPE_FILENAMES, load_shape
from tests.test_PHPP.test_sheet_io.test_io_u_values_capacity import _single_zone_export
from tests.test_xl_replay.fake_xl_framework import FakeXLFramework

MAPPED_SHAPES = ("EN_10_3.json", "EN_10_4A.json", "EN_10_4IP.json", "EN_10_6.json", "EN_10_6IP.json")


def _connect(_shape_filename: str = "EN_10_6.json", _header_cell: str | None = "C22"):
    shape = load_shape(_shape_filename)
    seed = {_header_cell: shape.GROUND.input_block.locator_string_header} if _header_cell else {}
    fake_xl = FakeXLFramework(sheet_names=[shape.GROUND.name], seed={shape.GROUND.name: seed})
    outputs: list[str] = []
    connection = XLConnection(xl_framework=fake_xl, output=outputs.append)
    return fake_xl, connection, shape, outputs


def _slab() -> ground.PhxSlabOnGrade:
    slab = ground.PhxSlabOnGrade()
    slab.floor_slab_exposed_perimeter_m = 18.0
    return slab


def _written(_fake_xl: FakeXLFramework) -> dict:
    return _fake_xl.written_state().get("Ground", {})


@pytest.mark.parametrize("filename", SHAPE_FILENAMES)
def test_ground_layout_is_mapped_for_every_10x_shape(filename):
    assert (load_shape(filename).GROUND.input_block is not None) == (filename in MAPPED_SHAPES)


def test_writes_are_located_from_the_header_row():
    # -- Header two rows lower than in the blank 10.6: every input moves with it.
    fake_xl, connection, shape, _ = _connect(_header_cell="C24")

    Ground(connection, shape.GROUND).write_foundation(GroundFoundationBlock(shape.GROUND, PhxSite().ground, _slab()))

    written = _written(fake_xl)
    assert written["C26"] == "x"
    assert written["H21"] == 18.0


def test_missing_header_raises():
    _, connection, shape, _ = _connect(_header_cell=None)
    block = GroundFoundationBlock(shape.GROUND, PhxSite().ground, _slab())

    with pytest.raises(FindSectionMarkerException):
        Ground(connection, shape.GROUND).write_foundation(block)


# -----------------------------------------------------------------------------
# -- PHPPConnection.write_project_ground


def _phpp_connection(_shape_filename: str = "EN_10_6.json"):
    fake_xl, connection, shape, outputs = _connect(_shape_filename, _header_cell="C22")
    phpp_conn = object.__new__(PHPPConnection)
    phpp_conn.easyPh = False
    phpp_conn.xl = connection
    phpp_conn.shape = shape
    phpp_conn.version = SimpleNamespace(number_major="10", number_minor="6", language="EN")
    phpp_conn.ground = Ground(connection, shape.GROUND)
    return fake_xl, phpp_conn, outputs


def _project(*_foundations: ground.PhxFoundation):
    building_data = SimpleNamespace(foundations=list(_foundations))
    variant = SimpleNamespace(
        name="Variant", site=PhxSite(), phius_cert=SimpleNamespace(ph_building_data=building_data)
    )
    return SimpleNamespace(variants=[variant])


def test_the_single_foundation_is_written_without_touching_the_areas_links():
    fake_xl, phpp_conn, _ = _phpp_connection()

    phpp_conn.write_project_ground(_project(_slab()))

    written = _written(fake_xl)
    assert (written["C24"], written["C30"], written["C33"], written["C40"]) == ("x", None, None, None)
    assert "H18" not in written and "P18" not in written


def test_no_foundation_writes_nothing():
    fake_xl, phpp_conn, _ = _phpp_connection()

    phpp_conn.write_project_ground(_project())

    assert _written(fake_xl) == {}


def test_more_than_one_foundation_is_refused():
    _, phpp_conn, _ = _phpp_connection()

    with pytest.raises(GroundExportError, match="writes one Foundation"):
        phpp_conn.write_project_ground(_project(_slab(), ground.PhxHeatedBasement()))


def test_two_variants_each_with_a_foundation_are_refused():
    _, phpp_conn, _ = _phpp_connection()
    project = _project(_slab())
    project.variants.append(_project(ground.PhxHeatedBasement()).variants[0])

    with pytest.raises(GroundExportError, match="writes one Foundation"):
        phpp_conn.write_project_ground(project)


@pytest.mark.parametrize("shape_filename", ["EN_10_4IP.json", "EN_10_6IP.json"])
def test_the_ip_editions_get_the_foundation(shape_filename):
    fake_xl, phpp_conn, outputs = _phpp_connection(shape_filename)

    phpp_conn.write_project_ground(_project(_slab()))

    written = _written(fake_xl)
    assert written["C24"] == "x"
    assert written["H19"] == pytest.approx(59.05511811)
    assert not any("not mapped" in _ for _ in outputs)


def _insulated_slab(_thickness_m: float) -> ground.PhxSlabOnGrade:
    slab = _slab()
    slab.perim_insulation_width_or_depth_m = 1.2
    slab.perim_insulation_thickness_m = _thickness_m
    return slab


def _crawlspace_with_an_interior_wall() -> ground.PhxVentedCrawlspace:
    crawlspace = ground.PhxVentedCrawlspace()
    crawlspace.crawlspace_wall_height_above_grade_m = 0.4
    crawlspace.interior_wall_to_heated_area_m2 = 3.0
    return crawlspace


@pytest.mark.parametrize(
    "foundation, cells",
    [
        (_insulated_slab(0.1), "H25 (IN, labelled FT), H26 (IN, labelled FT)"),
        (_insulated_slab(0.0), "H25 (IN, labelled FT)"),
        (_crawlspace_with_an_interior_wall(), "H42 (FT, labelled M), H44 (FT2, labelled M2)"),
    ],
    ids=["slab", "slab-without-thickness", "crawlspace"],
)
def test_a_value_in_another_unit_than_its_label_is_a_warning(foundation, cells):
    _, phpp_10_4, outputs_10_4 = _phpp_connection("EN_10_4IP.json")
    _, phpp_10_6, outputs_10_6 = _phpp_connection("EN_10_6IP.json")

    phpp_10_4.write_project_ground(_project(foundation))
    phpp_10_6.write_project_ground(_project(foundation))

    warnings = [_ for _ in outputs_10_4 if "PHPPGroundUnitWarning" in _]
    assert len(warnings) == 1
    assert f"labels say: {cells}. This" in warnings[0]
    assert not any("PHPPGroundUnitWarning" in _ for _ in outputs_10_6)


@pytest.mark.parametrize("shape_filename", ["EN_9_6A.json", "EN_9_7IP.json"])
@pytest.mark.parametrize("foundation", [_slab(), ground.PhxHeatedBasement()], ids=["valid", "refused-if-mapped"])
def test_unmapped_layout_warns_and_writes_nothing(foundation, shape_filename):
    fake_xl, phpp_conn, outputs = _phpp_connection("EN_10_6.json")
    phpp_conn.shape = load_shape(shape_filename)

    phpp_conn.check_project_ground(_project(foundation))
    phpp_conn.write_project_ground(_project(foundation))

    assert _written(fake_xl) == {}
    assert any("not mapped" in _ for _ in outputs)


def test_easyph_writes_no_foundation_so_it_refuses_none():
    fake_xl, phpp_conn, _ = _phpp_connection()
    phpp_conn.easyPh = True

    phpp_conn.check_project_ground(_project(ground.PhxHeatedBasement()))
    phpp_conn.write_project_ground(_project(ground.PhxHeatedBasement()))

    assert _written(fake_xl) == {}


# -----------------------------------------------------------------------------
# -- The full export


def _slab_marked_as_a_basement() -> ground.PhxSlabOnGrade:
    slab = _slab()
    slab.foundation_type_num = FoundationType.HEATED_BASEMENT
    return slab


def _basement(_wall_u_value: float) -> ground.PhxHeatedBasement:
    basement = ground.PhxHeatedBasement()
    basement.floor_slab_exposed_perimeter_m = 40.0
    basement.basement_wall_u_value = _wall_u_value
    return basement


@pytest.mark.parametrize(
    "foundation, message",
    [
        # -- A new heated basement has no perimeter, so it has no wall area below grade.
        (ground.PhxHeatedBasement(), "Ground!S31"),
        (_basement(0.0), "Ground!S31"),
        (_basement(math.nan), "Ground!S31"),
        (_basement(math.inf), "Ground!S31"),
        (ground.PhxFoundation(), "it is not one of"),
        (_slab_marked_as_a_basement(), "HEATED_BASEMENT"),
    ],
    ids=[
        "basement-without-wall",
        "wall-u-value-zero",
        "wall-u-value-nan",
        "wall-u-value-inf",
        "bare-foundation",
        "type-mismatch",
    ],
)
def test_a_foundation_phpp_cannot_use_stops_before_the_first_write_to_any_worksheet(foundation, message):
    fake_xl, phpp, phx_project = _single_zone_export(1)
    phx_project.variants[0].phius_cert.ph_building_data.foundations.append(foundation)

    with pytest.raises(GroundExportError, match=message):
        write_phx_project_to_phpp(phpp, phx_project)

    assert fake_xl.written_state() == {}
