# -*- Python Version: 3.10 -*-

"""Tests for the optional inter-Building-Segment shading derived in from_HBJSON."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from typing import Any

import pytest
from honeybee import model, room
from honeybee.aperture import Aperture
from honeybee.boundarycondition import Adiabatic, Ground, Outdoors, Surface
from honeybee.face import Face
from honeybee.facetype import AirBoundary
from honeybee.shade import Shade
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

from PHX import run
from PHX.conversion import from_honeybee
from PHX.from_HBJSON import cleanup_merge_faces, create_project
from PHX.model.components import PhxComponentOpaque
from PHX.model.enums.building import (
    ComponentExposureExterior,
    ComponentFaceOpacity,
    ComponentFaceType,
)
from PHX.to_METr_JSON.metr_builder import generate_metr_json_text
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


def _window_construction(name: str = "TestWin") -> WindowConstruction:
    glz = EnergyWindowMaterialSimpleGlazSys(f"{name}_glz", u_factor=1.0, shgc=0.5)
    return WindowConstruction(identifier=name, materials=[glz])


def _segment(name: str, is_certified: bool | None = True, identifier: str | None = None) -> BldgSegment:
    seg = BldgSegment()
    seg.display_name = name
    seg.identifier = identifier if identifier is not None else name
    seg.is_certified = is_certified
    return seg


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
    *,
    floor_bc: Any = None,
    infiltration_flow: float | None = 0.001,
) -> room.Room:
    face_specs = [
        ("Floor", [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], floor_bc or Ground()),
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


def _wufi_shades(xml_text: str) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for block in re.findall(r'<Variant index="\d+">(.*?)</Variant>', xml_text, re.S):
        name_m = re.search(r"<Name>([^<]*)</Name>", block)
        assert name_m is not None
        shades = []
        for comp in re.findall(r"<Component index=\"\d+\">(.*?)</Component>", block, re.S):
            inner_m = re.search(r"<InnerAttachment>(-?\d+)</InnerAttachment>", comp)
            if inner_m and int(inner_m.group(1)) == -1:
                cname = re.search(r"<Name>([^<]*)</Name>", comp)
                outer = re.search(r"<OuterAttachment>(-?\d+)</OuterAttachment>", comp)
                ass = re.search(r"<IdentNrAssembly>(-?\d+)</IdentNrAssembly>", comp)
                assert cname and outer and ass
                shades.append(
                    {
                        "name": cname.group(1),
                        "inner": int(inner_m.group(1)),
                        "outer": int(outer.group(1)),
                        "assembly": int(ass.group(1)),
                    }
                )
        result[name_m.group(1)] = shades
    return result


def _metr_shades(metr_dict: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        variant["n"]: [
            {
                "name": comp["n"],
                "inner": comp["idIC"],
                "outer": comp["idEC"],
                "assembly": comp["idAssC"],
                "area": comp["areaC"],
            }
            for comp in variant["building"]["lComponent"]
            if comp["idIC"] == -1
        ]
        for variant in metr_dict["lVariant"]
    }


def test_two_segment_overhanging_model_exports_other_segment_exterior_faces_only() -> None:
    const = _wall_construction()
    win_const = _window_construction()
    seg_retail = _segment("Retail", True)
    seg_house = _segment("House", True)

    # Retail: x=0..6, y=0..6, z=0..3 (Ground floor 36, shared Roof 36, 4 walls 18 each).
    # Give Retail an Adiabatic north wall and a PhAdditionalZone east wall to confirm both are excluded from shading.
    rm_retail = _box_room("RetailRoom", 0, 6, 0, 6, 0, 3, seg_retail, const)
    retail_north = next(f for f in rm_retail.faces if f.identifier == "RetailRoom_North")
    retail_north.boundary_condition = Adiabatic()
    retail_east = next(f for f in rm_retail.faces if f.identifier == "RetailRoom_East")
    retail_east.boundary_condition = PhAdditionalZone(
        identifier="atz_garage",
        zone_name="Garage",
        zone_type="Unheated space",
        temperature_reduction_factor=0.5,
    )
    retail_south = next(f for f in rm_retail.faces if f.identifier == "RetailRoom_South")
    retail_win = Aperture(
        "RetailSouthWin", Face3D([Point3D(2, 0, 1), Point3D(4, 0, 1), Point3D(4, 0, 2), Point3D(2, 0, 2)])
    )
    retail_win.properties.energy.construction = win_const
    retail_south.add_aperture(retail_win)

    # House: x=0..6, y=-3..6, z=3..6 (cantilevered 3 m south over Retail).
    # Split House floor into shared Surface (y=0..6, 36 m2) and Outdoors soffit (y=-3..0, 18 m2).
    # Mark House's east wall as AirBoundary to verify AirBoundary faces are excluded from shading.
    rm_house = _box_room("HouseRoom", 0, 6, -3, 6, 3, 6, seg_house, const, floor_bc=Outdoors())
    house_floor_orig = next(f for f in rm_house.faces if f.identifier == "HouseRoom_Floor")
    rm_house._faces = tuple(f for f in rm_house.faces if f is not house_floor_orig)
    floor_shared = Face(
        "HouseRoom_Floor_Shared",
        Face3D([Point3D(0, 0, 3), Point3D(0, 6, 3), Point3D(6, 6, 3), Point3D(6, 0, 3)]),
        boundary_condition=Outdoors(),
    )
    floor_soffit = Face(
        "HouseRoom_Floor_Soffit",
        Face3D([Point3D(0, -3, 3), Point3D(0, 0, 3), Point3D(6, 0, 3), Point3D(6, -3, 3)]),
        boundary_condition=Outdoors(),
    )
    for new_face in (floor_shared, floor_soffit):
        new_face.properties.energy.construction = const
        new_face._parent = rm_house
    rm_house._faces = (*rm_house._faces, floor_shared, floor_soffit)
    house_east = next(f for f in rm_house.faces if f.identifier == "HouseRoom_East")
    house_east.type = AirBoundary()

    retail_roof = next(f for f in rm_retail.faces if f.identifier == "RetailRoom_Roof")
    _pair_faces(retail_roof, floor_shared, const)

    hb_model = model.Model("MixedUseModel", rooms=[rm_retail, rm_house])
    phx_proj = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _shade_between_segments=True
    )
    by_name = {v.name: v for v in phx_proj.variants}
    assert set(by_name) == {"Retail", "House"}

    # Expected Retail exterior (Outdoors, non-AirBoundary) faces: South (18 unpunched) + West (18) = 36 m2.
    # Excluded from Retail Shading: Ground floor (36), Surface roof (36), Adiabatic north (18), PhAdditionalZone east (18).
    house_var = by_name["House"]
    assert [c.display_name for c in house_var.building.shading_components] == ["Retail Shading"]
    retail_shade = house_var.building.shading_components[0]
    assert retail_shade.is_shade is True
    assert retail_shade.exposure_interior == -1
    assert retail_shade.exposure_exterior == ComponentExposureExterior.EXTERIOR
    assert retail_shade.assembly_type_id_num == -1
    assert retail_shade.get_total_gross_component_area() == pytest.approx(36.0)
    assert len(retail_shade.polygons) == 2

    # Expected House exterior (Outdoors, non-AirBoundary) faces:
    # Roof (54) + West (27) + South (18) + North (18) + Floor soffit (18) = 135 m2.
    # Excluded from House Shading: Surface floor (36) + AirBoundary east (27).
    retail_var = by_name["Retail"]
    assert [c.display_name for c in retail_var.building.shading_components] == ["House Shading"]
    house_shade = retail_var.building.shading_components[0]
    assert house_shade.get_total_gross_component_area() == pytest.approx(135.0)
    assert len(house_shade.polygons) == 5

    # Shading components are excluded from envelope area, wall area, and airtightness n50.
    # Retail non-partition envelope: Ground floor (36) + 4 walls (72) = 108 m2 (shared roof excluded because both certified).
    assert retail_var.building.get_total_gross_envelope_area() == pytest.approx(108.0)
    assert retail_var.building.get_total_gross_wall_area() == pytest.approx(36.0)  # South + West Outdoors walls only
    q50_retail = retail_var.phius_cert.ph_building_data.airtightness_q50
    assert retail_var.phius_cert.ph_building_data.airtightness_n50 == pytest.approx(
        q50_retail * 108.0 / retail_var.building.net_volume
    )
    # House non-partition envelope: Roof (54) + soffit (18) + 4 walls (27+27+18+18=90) = 162 m2.
    assert house_var.building.get_total_gross_envelope_area() == pytest.approx(162.0)
    assert house_var.building.get_total_gross_wall_area() == pytest.approx(63.0)  # West (27) + South (18) + North (18)

    # Round-trip through WUFI XML and METr JSON.
    xml_shades = _wufi_shades(generate_WUFI_XML_from_object(phx_proj))
    metr_shades = _metr_shades(json.loads(generate_metr_json_text(phx_proj)))
    assert xml_shades == {
        "Retail": [{"name": "House Shading", "inner": -1, "outer": -1, "assembly": -1}],
        "House": [{"name": "Retail Shading", "inner": -1, "outer": -1, "assembly": -1}],
    }
    assert metr_shades == {
        "Retail": [{"name": "House Shading", "inner": -1, "outer": -1, "assembly": -1, "area": pytest.approx(135.0)}],
        "House": [{"name": "Retail Shading", "inner": -1, "outer": -1, "assembly": -1, "area": pytest.approx(36.0)}],
    }


def test_face_with_geometric_hole_preserves_net_area_in_segment_shade() -> None:
    const = _wall_construction()
    seg_a = _segment("SegA", True)
    seg_b = _segment("SegB", True)
    rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const)
    rm_b = _box_room("RoomB", 10, 14, 0, 4, 0, 3, seg_b, const)

    south_a = next(f for f in rm_a.faces if f.identifier == "RoomA_South")
    rm_a._faces = tuple(f for f in rm_a.faces if f is not south_a)
    holed_south = Face(
        "RoomA_South_Holed",
        Face3D(
            boundary=[Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 0, 3), Point3D(0, 0, 3)],
            holes=[[Point3D(1, 0, 1), Point3D(3, 0, 1), Point3D(3, 0, 2), Point3D(1, 0, 2)]],
        ),
        boundary_condition=Outdoors(),
    )
    holed_south.properties.energy.construction = const
    holed_south._parent = rm_a
    rm_a._faces = (*rm_a._faces, holed_south)

    hb_model = model.Model("HoledModel", rooms=[rm_a, rm_b])
    phx_proj = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _shade_between_segments=True
    )
    var_b = next(v for v in phx_proj.variants if v.name == "SegB")
    (shade,) = var_b.building.shading_components
    # Roof (16) + 3 solid walls (36) + holed south wall (12 - 2 = 10) = 62 m2.
    assert shade.get_total_gross_component_area() == pytest.approx(62.0)


def test_single_segment_model_adds_no_inter_segment_shading() -> None:
    const = _wall_construction()
    seg = _segment("OnlySeg", True)
    rm_1 = _box_room("Room1", 0, 4, 0, 4, 0, 3, seg, const)
    rm_2 = _box_room("Room2", 4, 8, 0, 4, 0, 3, seg, const)
    _pair_faces(
        next(f for f in rm_1.faces if f.identifier == "Room1_East"),
        next(f for f in rm_2.faces if f.identifier == "Room2_West"),
        const,
    )
    hb_plain = model.Model("SinglePlain", rooms=[rm_1, rm_2])
    proj_plain = create_project.convert_hb_model_to_PhxProject(hb_plain, _shade_between_segments=True)
    assert proj_plain.variants[0].building.shading_components == []

    tree = Shade(
        "SiteTree",
        Face3D([Point3D(-5, 0, 0), Point3D(-4, 0, 0), Point3D(-4, 0, 5), Point3D(-5, 0, 5)]),
        is_detached=True,
    )
    tree.display_name = "Tree"
    hb_with_shade = model.Model("SingleWithShade", rooms=[rm_1, rm_2], orphaned_shades=[tree])
    proj_with_shade = create_project.convert_hb_model_to_PhxProject(hb_with_shade, _shade_between_segments=True)
    assert [c.display_name for c in proj_with_shade.variants[0].building.shading_components] == ["Tree"]


def test_underground_segment_emits_no_empty_shade_and_still_receives_above_grade_shading() -> None:
    const = _wall_construction()
    seg_base = _segment("Basement", True)
    seg_a = _segment("TowerA", True)
    seg_b = _segment("TowerB", True)

    rm_base = _box_room("BaseRoom", 0, 4, 0, 4, -3, 0, seg_base, const)
    for f in rm_base.faces:
        if f.identifier != "BaseRoom_Roof":
            f.boundary_condition = Ground()
    rm_a = _box_room("TowerARoom", 0, 4, 0, 4, 0, 3, seg_a, const, floor_bc=Outdoors())
    rm_b = _box_room("TowerBRoom", 10, 14, 0, 4, 0, 3, seg_b, const)
    _pair_faces(
        next(f for f in rm_base.faces if f.identifier == "BaseRoom_Roof"),
        next(f for f in rm_a.faces if f.identifier == "TowerARoom_Floor"),
        const,
    )

    hb_model = model.Model("ThreeSegModel", rooms=[rm_base, rm_a, rm_b])
    phx_proj = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _shade_between_segments=True
    )
    by_name = {v.name: v for v in phx_proj.variants}
    assert [c.display_name for c in by_name["TowerA"].building.shading_components] == ["TowerB Shading"]
    assert [c.display_name for c in by_name["TowerB"].building.shading_components] == ["TowerA Shading"]
    assert sorted(c.display_name for c in by_name["Basement"].building.shading_components) == [
        "TowerA Shading",
        "TowerB Shading",
    ]
    # Shared Surface between Basement and TowerA (16 m2 floor/roof) is absent from TowerB's shading of TowerA.
    tower_a_on_b = by_name["TowerB"].building.shading_components[0]
    assert tower_a_on_b.get_total_gross_component_area() == pytest.approx(64.0)
    assert len(tower_a_on_b.polygons) == 5


def test_orphaned_shades_and_inter_segment_shading_stay_separate_even_with_matching_name() -> None:
    const = _wall_construction()
    seg_a = _segment("SegA", True)
    seg_b = _segment("SegB", True)
    rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const)
    rm_b = _box_room("RoomB", 10, 14, 0, 4, 0, 3, seg_b, const)
    user_shade = Shade(
        "UserShade",
        Face3D([Point3D(20, 0, 0), Point3D(22, 0, 0), Point3D(22, 0, 4), Point3D(20, 0, 4)]),
        is_detached=True,
    )
    user_shade.display_name = "SegB Shading"
    hb_model = model.Model("BothShades", rooms=[rm_a, rm_b], orphaned_shades=[user_shade])
    phx_proj = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _shade_between_segments=True
    )
    by_name = {v.name: v for v in phx_proj.variants}

    # SegA gets both the inter-Segment "SegB Shading" (64 m2) and the orphaned "SegB Shading" (8 m2) as distinct components.
    seg_a_shades = sorted(c.get_total_gross_component_area() for c in by_name["SegA"].building.shading_components)
    assert seg_a_shades == pytest.approx([8.0, 64.0])
    seg_b_shades = sorted(c.get_total_gross_component_area() for c in by_name["SegB"].building.shading_components)
    assert seg_b_shades == pytest.approx([8.0, 64.0])


def test_merge_faces_merges_touching_and_preserves_disjoint_coplanar_shades() -> None:
    const = _wall_construction()
    seg_a = _segment("SegA", True)
    seg_b = _segment("SegB", True)
    rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const)
    # Two separate rooms in SegB on the same south plane y=0:
    # touching pair (x=0..4 and x=4..8) and a disjoint room (x=12..16).
    rm_b1 = _box_room("RoomB1", 0, 4, 0, 4, 3, 6, seg_b, const, floor_bc=Outdoors())
    rm_b2 = _box_room("RoomB2", 4, 8, 0, 4, 3, 6, seg_b, const, floor_bc=Outdoors())
    rm_b3 = _box_room("RoomB3", 12, 16, 0, 4, 3, 6, seg_b, const, floor_bc=Outdoors())
    _pair_faces(
        next(f for f in rm_b1.faces if f.identifier == "RoomB1_East"),
        next(f for f in rm_b2.faces if f.identifier == "RoomB2_West"),
        const,
    )
    hb_model = model.Model("MergeShadeModel", rooms=[rm_a, rm_b1, rm_b2, rm_b3])
    proj_merged = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _merge_faces=True, _shade_between_segments=True
    )
    proj_unmerged = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _merge_faces=False, _shade_between_segments=True
    )
    (shade_merged,) = next(v for v in proj_merged.variants if v.name == "SegA").building.shading_components
    (shade_unmerged,) = next(v for v in proj_unmerged.variants if v.name == "SegA").building.shading_components

    # Expected SegB Outdoors area: 3 * (Roof 16 + Floor 16 + South 12 + North 12) + West(B1) 12 + East(B2) 12 + West(B3) 12 + East(B3) 12 = 216 m2.
    assert shade_merged.get_total_gross_component_area() == pytest.approx(216.0)
    assert shade_unmerged.get_total_gross_component_area() == pytest.approx(216.0)
    # Four touching coplanar face pairs (Roof, Floor, South, North of B1+B2) merge: 16 -> 12 polygons.
    assert len(shade_unmerged.polygons) == 16
    assert len(shade_merged.polygons) == 12

    # Direct unit test of merge_hb_shades fallback for disjoint coplanar shades (no duplicate ref_face).
    s1 = Shade("s1", Face3D([Point3D(0, 0, 0), Point3D(2, 0, 0), Point3D(2, 2, 0), Point3D(0, 2, 0)]), is_detached=True)
    s2 = Shade("s2", Face3D([Point3D(5, 0, 0), Point3D(7, 0, 0), Point3D(7, 2, 0), Point3D(5, 2, 0)]), is_detached=True)
    input_shades = [s1, s2]
    merged = cleanup_merge_faces.merge_hb_shades(input_shades, 0.001, 1.0)
    assert [s.identifier for s in merged] == ["s1", "s2"]
    assert len(input_shades) == 2


def test_merge_hb_shades_courtyard_with_corner_touching_roof_does_not_subtract_area() -> None:
    coords = [(0, 0), (2, 0), (4, 0), (0, 2), (4, 2), (0, 4), (2, 4), (4, 4), (6, 6)]
    shades = [
        Shade(
            f"roof_{i}",
            Face3D([Point3D(x, y, 3), Point3D(x + 2, y, 3), Point3D(x + 2, y + 2, 3), Point3D(x, y + 2, 3)]),
            is_detached=True,
        )
        for i, (x, y) in enumerate(coords)
    ]
    ring_only = shades[:8]
    merged_ring = cleanup_merge_faces.merge_hb_shades(ring_only, 0.001, 1.0)
    assert len(merged_ring) == 1
    assert merged_ring[0].area == pytest.approx(32.0)

    merged_with_extra = cleanup_merge_faces.merge_hb_shades(shades, 0.001, 1.0)
    assert sum(s.area for s in merged_with_extra) == pytest.approx(36.0)
    # -- The ring, with its hole, and the roof at its corner
    assert len(merged_with_extra) == 2


def test_merge_faces_explicit_tolerance_applies_to_inter_segment_shading() -> None:
    const = _wall_construction()
    seg_a = _segment("SegA", True)
    seg_b = _segment("SegB", True)
    rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const)
    # Two SegB rooms separated by a 5 mm gap, with model tolerance 10 mm and requested merge tolerance 1 mm.
    rm_b1 = _box_room("RoomB1", 10, 14, 0, 4, 0, 3, seg_b, const)
    rm_b2 = _box_room("RoomB2", 14.005, 18.005, 0, 4, 0, 3, seg_b, const)
    hb_model = model.Model("ToleranceModel", rooms=[rm_a, rm_b1, rm_b2], tolerance=0.01)

    proj = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _merge_faces=0.001, _shade_between_segments=True
    )
    (shade_b,) = next(v for v in proj.variants if v.name == "SegA").building.shading_components
    # Ground floors excluded; 5 Outdoors faces per SegB room = 10 polygons totaling 2 * (16 + 4*12) = 128 m2.
    assert len(shade_b.polygons) == 10
    assert shade_b.get_total_gross_component_area() == pytest.approx(128.0)


@pytest.mark.parametrize(
    ("face_type", "exposure"),
    [
        (ComponentFaceType.WALL, ComponentExposureExterior.EXTERIOR),
        (ComponentFaceType.WALL, ComponentExposureExterior.GROUND),
        (ComponentFaceType.FLOOR, ComponentExposureExterior.EXTERIOR),
        (ComponentFaceType.FLOOR, ComponentExposureExterior.GROUND),
        (ComponentFaceType.ROOF_CEILING, ComponentExposureExterior.EXTERIOR),
    ],
)
def test_shade_component_returns_false_for_envelope_type_properties(
    face_type: ComponentFaceType, exposure: ComponentExposureExterior
) -> None:
    comp = PhxComponentOpaque()
    comp.face_opacity = ComponentFaceOpacity.OPAQUE
    comp.exposure_interior = -1
    comp.face_type = face_type
    comp.exposure_exterior = exposure

    assert comp.is_shade is True
    assert comp.is_above_grade_wall is False
    assert comp.is_below_grade_wall is False
    assert comp.is_above_grade_floor is False
    assert comp.is_below_grade_floor is False
    assert comp.is_roof is False


def test_sequential_two_segment_conversions_are_identity_isolated() -> None:
    def _build_and_snapshot() -> tuple[dict[str, Any], list[list[int]]]:
        const = _wall_construction()
        seg_a = _segment("SegA", True)
        seg_b = _segment("SegB", True)
        rm_a = _box_room("RoomA", 0, 4, 0, 4, 0, 3, seg_a, const)
        rm_b = _box_room("RoomB", 4, 8, 0, 4, 0, 3, seg_b, const)
        _pair_faces(
            next(f for f in rm_a.faces if f.identifier == "RoomA_East"),
            next(f for f in rm_b.faces if f.identifier == "RoomB_West"),
            const,
        )
        hb_model = model.Model("IsoModel", rooms=[rm_a, rm_b])
        proj = create_project.convert_hb_model_to_PhxProject(
            hb_model, _group_components=False, _shade_between_segments=True
        )
        metr = json.loads(generate_metr_json_text(proj))
        shade_ids = [[c.id_num for c in v.building.shading_components] for v in proj.variants]
        return metr, shade_ids

    first = _build_and_snapshot()
    second = _build_and_snapshot()
    assert second[1] == first[1]
    assert _metr_shades(second[0]) == _metr_shades(first[0])


@pytest.mark.parametrize("retail_first", [False, True])
def test_non_certified_segment_omitted_as_variant_but_casts_shading_and_minus_3_exposure(
    retail_first: bool,
) -> None:
    const = _wall_construction()
    seg_house = _segment("House", True)
    seg_retail = _segment("Retail", False)

    rm_house = _box_room("HouseRoom", 0, 4, 0, 4, 0, 3, seg_house, const)
    rm_retail = _box_room("RetailRoom", 4, 8, 0, 4, 0, 3, seg_retail, const)
    _pair_faces(
        next(f for f in rm_house.faces if f.identifier == "HouseRoom_East"),
        next(f for f in rm_retail.faces if f.identifier == "RetailRoom_West"),
        const,
    )
    rooms = [rm_retail, rm_house] if retail_first else [rm_house, rm_retail]
    hb_model = model.Model("HouseAndNonCertRetail", rooms=rooms)

    phx_proj = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _shade_between_segments=True
    )
    assert [v.name for v in phx_proj.variants] == ["House"]
    assert [v.id_num for v in phx_proj.variants] == [1]

    house_var = phx_proj.variants[0]
    shared = [
        c for c in house_var.building.opaque_components if c.exposure_exterior == ComponentExposureExterior.SURFACE
    ]
    assert len(shared) == 1
    assert shared[0].is_inner_partition is False
    # Gross envelope area includes the 12 m2 shared wall to non-certified Retail (2*16 + 4*12 = 80 m2).
    assert house_var.building.get_total_gross_envelope_area() == pytest.approx(80.0)
    q50 = house_var.phius_cert.ph_building_data.airtightness_q50
    assert house_var.phius_cert.ph_building_data.airtightness_n50 == pytest.approx(q50 * 80.0 / 40.0)

    # Retail contributes 4 Outdoors faces: Roof (16) + East/South/North walls (3*12 = 36) = 52 m2.
    # Ground floor (16) and shared Surface west wall (12) are excluded.
    assert [c.display_name for c in house_var.building.shading_components] == ["Retail Shading"]
    retail_shade = house_var.building.shading_components[0]
    assert retail_shade.exposure_interior == -1
    assert retail_shade.exposure_exterior == ComponentExposureExterior.EXTERIOR
    assert retail_shade.assembly_type_id_num == -1
    assert retail_shade.get_total_gross_component_area() == pytest.approx(52.0)

    xml_shades = _wufi_shades(generate_WUFI_XML_from_object(phx_proj))
    metr_shades = _metr_shades(json.loads(generate_metr_json_text(phx_proj)))
    assert xml_shades == {
        "House": [{"name": "Retail Shading", "inner": -1, "outer": -1, "assembly": -1}],
    }
    assert metr_shades == {
        "House": [{"name": "Retail Shading", "inner": -1, "outer": -1, "assembly": -1, "area": pytest.approx(52.0)}],
    }


@pytest.mark.parametrize("neighbor_is_certified", [True, False])
def test_segments_do_not_shade_each_other_unless_asked(neighbor_is_certified: bool) -> None:
    """The user's own orphaned Shades reach every Variant either way."""
    const = _wall_construction()
    rooms = [
        _box_room("RoomA", 0, 4, 0, 4, 0, 3, _segment("SegA"), const),
        _box_room("RoomB", 10, 14, 0, 4, 0, 3, _segment("SegB", neighbor_is_certified), const),
    ]
    tree = Shade("Tree", Face3D([Point3D(-5, 0, 0), Point3D(-4, 0, 0), Point3D(-4, 0, 5), Point3D(-5, 0, 5)]))
    tree.display_name = "Tree"
    hb_model = model.Model("Site", rooms=rooms, orphaned_shades=[tree])

    default = create_project.convert_hb_model_to_PhxProject(hb_model)
    public = from_honeybee(hb_model)
    asked = from_honeybee(hb_model, shade_between_segments=True)

    names = ["SegA", "SegB"] if neighbor_is_certified else ["SegA"]
    for project in (default, public):
        assert _metr_shade_names(project) == {name: ["Tree"] for name in names}
        assert {n: [s["name"] for s in v] for n, v in _wufi_shades(generate_WUFI_XML_from_object(project)).items()} == {
            name: ["Tree"] for name in names
        }
    others = {"SegA": ["SegB Shading", "Tree"], "SegB": ["SegA Shading", "Tree"]}
    assert _metr_shade_names(asked) == {name: others[name] for name in names}


def _metr_shade_names(project) -> dict[str, list[str]]:
    shades = _metr_shades(json.loads(generate_metr_json_text(project)))
    return {name: sorted(str(shade["name"]) for shade in case) for name, case in shades.items()}


@pytest.mark.parametrize("flag", [None, "False", "True"])
@pytest.mark.parametrize(("script", "suffix"), [("hbjson_to_wufi_xml", "xml"), ("hbjson_to_metr_json", "json")])
def test_the_command_line_converters_take_the_option_last_and_optionally(tmp_path, script, suffix, flag) -> None:
    const = _wall_construction()
    rooms = [
        _box_room("RoomA", 0, 4, 0, 4, 0, 3, _segment("SegA"), const),
        _box_room("RoomB", 10, 14, 0, 4, 0, 3, _segment("SegB"), const),
    ]
    source = tmp_path / "site.hbjson"
    source.write_text(json.dumps(model.Model("Site", rooms=rooms).to_dict()), encoding="utf-8")
    args = [str(source), "out", str(tmp_path), "True", "False", "False", "False", "0", *([flag] if flag else [])]

    subprocess.run([sys.executable, "-m", f"PHX.{script}", *args], check=True, capture_output=True)

    assert ("SegB Shading" in (tmp_path / f"out.{suffix}").read_text(encoding="utf-8")) is (flag == "True")


@pytest.mark.parametrize("wrapper", [run.convert_hbjson_to_WUFI_XML, run.convert_hbjson_to_METR_JSON])
def test_the_run_wrappers_keep_the_positions_older_grasshopper_components_use(monkeypatch, wrapper) -> None:
    commands: list[list[str]] = []
    monkeypatch.setattr(run, "_run_subprocess", lambda command: commands.append(command) or ("", ""))
    monkeypatch.setattr(run.os.path, "isfile", lambda _: True)
    older_call = ("model.hbjson", "out", "folder", True, 0.01, False, True, 20)

    wrapper(*older_call)
    wrapper(*older_call, True)

    sent = ["model.hbjson", "out", "folder", "True", "0.01", "False", "True", "20"]
    assert [command[2:] for command in commands] == [[*sent, "False"], [*sent, "True"]]
