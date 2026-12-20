# -*- Python Version: 3.10 -*-

"""Tests for cross-Segment Surface exposure based on BldgSegment.is_certified."""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from honeybee import model, room
from honeybee.aperture import Aperture
from honeybee.boundarycondition import Adiabatic, Ground, Outdoors, Surface
from honeybee.face import Face
from honeybee_energy.construction.opaque import OpaqueConstruction
from honeybee_energy.construction.window import WindowConstruction
from honeybee_energy.load.infiltration import Infiltration
from honeybee_energy.material.glazing import EnergyWindowMaterialSimpleGlazSys
from honeybee_energy.material.opaque import EnergyMaterial
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.boundarycondition import PhAdditionalZone
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from PHX.from_HBJSON import create_building, create_project
from PHX.from_WUFI_XML.phx_schemas import as_phx_obj
from PHX.from_WUFI_XML.read_WUFI_XML_file import get_WUFI_XML_file_as_dict
from PHX.from_WUFI_XML.wufi_file_schema import WUFIplusProject
from PHX.model import constructions as phx_constructions
from PHX.model.components import PhxComponentOpaque
from PHX.model.enums.building import ComponentExposureExterior, ComponentFaceType
from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model import areas_surface, version
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
from PHX.to_PPP import ppp_schemas
from PHX.to_WUFI_XML.xml_builder import generate_WUFI_XML_from_object


def _wall_construction(name: str = "TestWall") -> OpaqueConstruction:
    mat = EnergyMaterial(
        identifier=f"{name}_mat",
        thickness=0.2,
        conductivity=0.04,
        density=50.0,
        specific_heat=1000.0,
    )
    return OpaqueConstruction(identifier=name, materials=[mat])


def _box_room(
    identifier: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    segment: BldgSegment,
    construction: OpaqueConstruction,
    infiltration_flow: float | None = None,
) -> room.Room:
    # Build faces with outward normals
    face_specs = [
        ("Floor", [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], Ground()),
        ("Roof", [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], Outdoors()),
        ("West", [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], Outdoors()),
        ("East", [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], Outdoors()),
        ("South", [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], Outdoors()),
        ("North", [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)], Outdoors()),
    ]
    faces = []
    for label, pts, bc in face_specs:
        hb_face = Face(
            identifier=f"{identifier}_{label}",
            geometry=Face3D([Point3D(*p) for p in pts]),
            boundary_condition=bc,
        )
        hb_face.properties.energy.construction = construction
        faces.append(hb_face)
    rm = room.Room(identifier=identifier, faces=faces)
    rm.display_name = identifier
    rm.properties.ph.ph_bldg_segment = segment
    if infiltration_flow is not None:
        sched = ScheduleRuleset.from_constant_value(f"{identifier}_infil_sched", 1.0)
        rm.properties.energy.infiltration = Infiltration(f"{identifier}_infil", infiltration_flow, sched)
    seg = SpaceFloorSegment()
    seg.geometry = Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x0, y1, z0)])
    floor = SpaceFloor()
    floor.add_floor_segment(seg)
    vol = SpaceVolume()
    vol.floor = floor
    vol.avg_ceiling_height = 2.5
    ph_space = Space(_host=rm)
    ph_space.add_new_volumes(vol)
    rm.properties.ph.add_new_space(ph_space)
    return rm


def _pair_faces(face_a: Face, face_b: Face, const: OpaqueConstruction) -> None:
    face_a.set_adjacency(face_b)
    face_a.properties.energy.construction = const
    face_b.properties.energy.construction = const


def _segment(name: str, is_certified: bool | None) -> BldgSegment:
    seg = BldgSegment()
    seg.display_name = name
    seg.identifier = name
    seg.is_certified = is_certified
    return seg


def _two_segment_model(cert_a: bool | None, cert_b: bool | None) -> model.Model:
    const = _wall_construction()
    seg_a = _segment("SegA", cert_a)
    seg_b = _segment("SegB", cert_b)
    # Two adjacent 4m x 4m x 3m cubes sharing the x=4 plane (12 m2 shared wall).
    # Total gross area of each cube = 2*(16) + 4*(12) = 80 m2; excluding shared wall = 68 m2.
    rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const, infiltration_flow=0.001)
    rm_b = _box_room("RoomB", 4, 8, 0, 4, 0, 3, seg_b, const, infiltration_flow=0.001)
    east_a = next(f for f in rm_a.faces if f.identifier == "RoomA_East")
    west_b = next(f for f in rm_b.faces if f.identifier == "RoomB_West")
    _pair_faces(east_a, west_b, const)
    return model.Model("TwoSegModel", rooms=[rm_a, rm_b])


def _wufi_attachments(xml_text: str) -> dict[str, list[tuple[int, int]]]:
    """Return {variant_name: [(InnerAttachment, OuterAttachment), ...]}."""
    result: dict[str, list[tuple[int, int]]] = {}
    for block in re.findall(r'<Variant index="\d+">(.*?)</Variant>', xml_text, re.S):
        name_m = re.search(r"<Name>([^<]*)</Name>", block)
        assert name_m is not None
        pairs = [
            (int(inner), int(outer))
            for inner, outer in re.findall(
                r"<InnerAttachment>(-?\d+)</InnerAttachment>\s*<OuterAttachment>(-?\d+)</OuterAttachment>",
                block,
            )
        ]
        result[name_m.group(1)] = pairs
    return result


def _metr_attachments(metr_dict: dict[str, Any]) -> dict[str, list[tuple[int, int]]]:
    """Return {variant_name: [(idIC, idEC), ...]}."""
    return {
        variant["n"]: [(c["idIC"], c["idEC"]) for c in variant["building"]["lComponent"]]
        for variant in metr_dict["lVariant"]
    }


def test_both_certified_export_zone_1_and_exclude_from_envelope_area() -> None:
    hb_model = _two_segment_model(True, True)
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)
    assert len(phx_proj.variants) == 2

    for variant in phx_proj.variants:
        assert [z.id_num for z in variant.building.zones] == [1]
        assert {c.exposure_interior for c in variant.building.opaque_components} == {1}
        shared = [c for c in variant.building.opaque_components if c.exposure_exterior.value == 1]
        assert len(shared) == 1
        assert shared[0].is_inner_partition is True
        assert shared[0].get_total_gross_component_area() == pytest.approx(12.0)
        assert variant.building.get_total_gross_envelope_area() == pytest.approx(68.0)
        assert variant.building.net_volume == pytest.approx(40.0)
        q50 = variant.phius_cert.ph_building_data.airtightness_q50
        assert variant.phius_cert.ph_building_data.airtightness_n50 == pytest.approx(q50 * 68.0 / 40.0)
        assert not any(
            c.exposure_exterior == ComponentExposureExterior.SURFACE for c in variant.building.opaque_components
        )

        # PPP excludes inner partitions completely
        ppp_surfs = ppp_schemas.surface_sections(variant, {})
        names_section = next(s for s in ppp_surfs if s.name == "Flaechen_Flaecheneingabe_Bauteil_Bezeichnung")
        populated_names = [v for v in names_section.values if v not in ("-", "<End of designPH import!>")]
        assert len(populated_names) == 5

    # Check WUFI XML and METr JSON both carry Zone id 1, InnerAttachment/idIC 1, and (1, 1) in both Variants
    xml_text = generate_WUFI_XML_from_object(phx_proj)
    metr_dict = json.loads(generate_metr_json_text(phx_proj))
    for variant in metr_dict["lVariant"]:
        assert [z["id"] for z in variant["building"]["lZone"]] == [1]
    for attachments in (_wufi_attachments(xml_text), _metr_attachments(metr_dict)):
        assert set(attachments) == {"SegA", "SegB"}
        for name, pairs in attachments.items():
            assert {inner for inner, _outer in pairs} == {1}, (name, pairs)
            assert (1, 1) in pairs, (name, pairs)
            assert (1, -3) not in pairs, (name, pairs)

    # Verify WUFI XML round-trip preserves is_inner_partition and envelope area
    xml_dict = get_WUFI_XML_file_as_dict_from_str(xml_text)
    round_tripped = as_phx_obj(WUFIplusProject.model_validate(xml_dict), "PhxProject")
    for variant in round_tripped.variants:
        assert variant.building.get_total_gross_envelope_area() == pytest.approx(68.0)
        assert sum(1 for c in variant.building.opaque_components if c.is_inner_partition) == 1


def get_WUFI_XML_file_as_dict_from_str(xml_text: str) -> dict[str, Any]:
    import tempfile
    from pathlib import Path

    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as tmp:
        tmp.write(xml_text)
        tmp_path = Path(tmp.name)
    try:
        return get_WUFI_XML_file_as_dict(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


@pytest.mark.parametrize(
    ("cert_a", "cert_b"),
    [
        (True, False),
        (False, True),
        (False, False),
        (None, None),
        (True, None),
    ],
)
def test_non_certified_or_legacy_exports_surface_minus_3_and_includes_area(
    cert_a: bool | None, cert_b: bool | None
) -> None:
    hb_model = _two_segment_model(cert_a, cert_b)
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)

    for variant in phx_proj.variants:
        assert [z.id_num for z in variant.building.zones] == [1]
        assert {c.exposure_interior for c in variant.building.opaque_components} == {1}
        shared = [
            c for c in variant.building.opaque_components if c.exposure_exterior == ComponentExposureExterior.SURFACE
        ]
        assert len(shared) == 1
        assert shared[0].is_inner_partition is False
        assert variant.building.get_total_gross_envelope_area() == pytest.approx(80.0)
        assert variant.building.net_volume == pytest.approx(40.0)
        q50 = variant.phius_cert.ph_building_data.airtightness_q50
        assert variant.phius_cert.ph_building_data.airtightness_n50 == pytest.approx(q50 * 80.0 / 40.0)

    xml_text = generate_WUFI_XML_from_object(phx_proj)
    metr_dict = json.loads(generate_metr_json_text(phx_proj))
    for variant in metr_dict["lVariant"]:
        assert [z["id"] for z in variant["building"]["lZone"]] == [1]
    for attachments in (_wufi_attachments(xml_text), _metr_attachments(metr_dict)):
        for name, pairs in attachments.items():
            assert {inner for inner, _outer in pairs} == {1}, (name, pairs)
            assert (1, -3) in pairs, (name, pairs)
            assert (1, 1) not in pairs, (name, pairs)


def test_merge_faces_does_not_merge_certified_and_non_certified_coplanar_boundaries() -> None:
    const = _wall_construction()
    seg_a = _segment("SegA", True)
    seg_b = _segment("SegB", True)
    seg_c = _segment("SegC", False)

    # RoomA has a split east wall at x=4: south half (y=0..2) borders SegB (certified),
    # north half (y=2..4) borders SegC (not certified).
    rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const)
    east_orig = next(f for f in rm_a.faces if f.identifier == "RoomA_East")
    rm_a._faces = tuple(f for f in rm_a.faces if f is not east_orig)
    east_south = Face(
        "RoomA_East_South",
        Face3D([Point3D(4, 0, 0), Point3D(4, 2, 0), Point3D(4, 2, 3), Point3D(4, 0, 3)]),
        boundary_condition=Outdoors(),
    )
    east_north = Face(
        "RoomA_East_North",
        Face3D([Point3D(4, 2, 0), Point3D(4, 4, 0), Point3D(4, 4, 3), Point3D(4, 2, 3)]),
        boundary_condition=Outdoors(),
    )
    east_south.properties.energy.construction = const
    east_north.properties.energy.construction = const
    east_south._parent = rm_a
    east_north._parent = rm_a
    rm_a._faces = (*rm_a._faces, east_south, east_north)

    rm_b = _box_room("RoomB", 4, 8, 0, 2, 0, 3, seg_b, const)
    rm_c = _box_room("RoomC", 4, 8, 2, 4, 0, 3, seg_c, const)
    _pair_faces(east_south, next(f for f in rm_b.faces if f.identifier == "RoomB_West"), const)
    _pair_faces(east_north, next(f for f in rm_c.faces if f.identifier == "RoomC_West"), const)

    hb_model = model.Model("ThreeSegModel", rooms=[rm_a, rm_b, rm_c])
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False, _merge_faces=True)
    var_a = next(v for v in phx_proj.variants if v.name == "SegA")

    cert_faces = [c for c in var_a.building.opaque_components if c.exposure_exterior.value == 1]
    non_cert_faces = [
        c for c in var_a.building.opaque_components if c.exposure_exterior == ComponentExposureExterior.SURFACE
    ]
    assert len(cert_faces) == 1
    assert len(non_cert_faces) == 1
    assert cert_faces[0].get_total_gross_component_area() == pytest.approx(6.0)
    assert non_cert_faces[0].get_total_gross_component_area() == pytest.approx(6.0)
    # Gross envelope area excludes the 6 m2 certified shared wall, keeps the 6 m2 non-certified shared wall (80 - 6 = 74)
    assert var_a.building.get_total_gross_envelope_area() == pytest.approx(74.0)


def test_adiabatic_and_attached_zone_stay_unchanged_on_certified_segment() -> None:
    const = _wall_construction()
    seg_a = _segment("SegA", True)
    rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const)
    north = next(f for f in rm_a.faces if f.identifier == "RoomA_North")
    south = next(f for f in rm_a.faces if f.identifier == "RoomA_South")
    north.boundary_condition = Adiabatic()
    south.boundary_condition = PhAdditionalZone(
        identifier="atz_1",
        zone_name="Garage",
        zone_type="Unheated space",
        temperature_reduction_factor=0.5,
    )
    hb_model = model.Model("MixedBCModel", rooms=[rm_a])

    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)
    comps = {c.display_name: c for c in phx_proj.variants[0].building.opaque_components}
    assert comps["RoomA_North"].exposure_exterior == ComponentExposureExterior.SURFACE
    assert comps["RoomA_North"].is_inner_partition is False
    assert comps["RoomA_South"].exposure_exterior.value == 2
    assert comps["RoomA_South"].is_inner_partition is False


def test_aperture_on_inner_partition_matches_host_exposure() -> None:
    const = _wall_construction()
    glz = EnergyWindowMaterialSimpleGlazSys("TestGlz", u_factor=1.0, shgc=0.5)
    win_const = WindowConstruction("TestWin", materials=[glz])
    seg_a = _segment("SegA", True)
    rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const)
    rm_a.properties.ph.id_num = 1
    ap_a = Aperture("ApA", Face3D([Point3D(4, 1, 1), Point3D(4, 2, 1), Point3D(4, 2, 2), Point3D(4, 1, 2)]))
    ap_a.properties.energy.construction = win_const

    host_compo = PhxComponentOpaque()
    host_compo.exposure_interior = 1
    host_compo.exposure_exterior = ComponentExposureExterior(1)
    assert host_compo.is_inner_partition is True

    phx_win = phx_constructions.PhxConstructionWindow()
    phx_win.identifier = win_const.identifier
    phx_ap = create_building.create_component_from_hb_aperture(host_compo, ap_a, rm_a, {win_const.identifier: phx_win})
    assert phx_ap.exposure_exterior.value == 1


def test_phpp_and_ppp_defense_in_depth_group_inner_partition_as_18() -> None:
    comp = PhxComponentOpaque()
    comp.face_type = ComponentFaceType.WALL
    comp.exposure_interior = 1
    comp.exposure_exterior = ComponentExposureExterior(1)
    assert comp.is_inner_partition is True
    assert ppp_schemas._group_label(comp) == "18-Partition Wall to Neighbour"

    row = areas_surface.SurfaceRow(
        shape=shape_model.Areas.model_construct(),
        phx_polygon=None,  # type: ignore[arg-type]
        phx_component=comp,
        phpp_assembly_id_name=None,
        phpp_version=version.PHPPVersion("10", "0", "IP"),
    )
    assert row.phpp_group_number_int == 18
