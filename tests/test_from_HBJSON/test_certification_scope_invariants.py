# -*- Python Version: 3.10 -*-

"""Regression tests for PHX#269 certification scope, aperture exposure, and infiltration weighting."""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from honeybee import model, room
from honeybee.aperture import Aperture
from honeybee.boundarycondition import Adiabatic, Ground, Outdoors
from honeybee.face import Face
from honeybee_energy.construction.opaque import OpaqueConstruction
from honeybee_energy.construction.window import WindowConstruction
from honeybee_energy.construction.windowshade import WindowConstructionShade
from honeybee_energy.load.infiltration import Infiltration
from honeybee_energy.load.lighting import Lighting
from honeybee_energy.load.people import People
from honeybee_energy.load.ventilation import Ventilation
from honeybee_energy.material.glazing import EnergyWindowMaterialSimpleGlazSys
from honeybee_energy.material.opaque import EnergyMaterial
from honeybee_energy.material.shade import EnergyWindowMaterialShade
from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval
from honeybee_energy.schedule.ruleset import ScheduleRuleset
from honeybee_energy_ph.boundarycondition import PhAdditionalZone
from honeybee_energy_ph.properties.load.people import PhDwellings
from honeybee_ph.bldg_segment import BldgSegment
from honeybee_ph.space import Space, SpaceFloor, SpaceFloorSegment, SpaceVolume
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from PHX.from_HBJSON import create_project, create_variant
from PHX.model.enums.building import ComponentExposureExterior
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


def _segment(name: str, is_certified: bool | None = True) -> BldgSegment:
    seg = BldgSegment()
    seg.display_name = name
    seg.identifier = name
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
    infiltration_flow: float | None = None,
) -> room.Room:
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


def _wufi_component_attachments_by_name(xml_text: str) -> dict[str, tuple[int, int]]:
    """Return {component_name: (InnerAttachment, OuterAttachment)} from WUFI XML."""
    result: dict[str, tuple[int, int]] = {}
    for block in re.findall(r'<Component index="\d+">(.*?)</Component>', xml_text, re.S):
        name_m = re.search(r"<Name>([^<]*)</Name>", block)
        inner_m = re.search(r"<InnerAttachment>(-?\d+)</InnerAttachment>", block)
        outer_m = re.search(r"<OuterAttachment>(-?\d+)</OuterAttachment>", block)
        if name_m and inner_m and outer_m:
            result[name_m.group(1)] = (int(inner_m.group(1)), int(outer_m.group(1)))
    return result


def _metr_component_attachments_by_name(metr_dict: dict[str, Any]) -> dict[str, tuple[int, int]]:
    """Return {component_name: (idIC, idEC)} from METr JSON first Variant."""
    return {c["n"]: (c["idIC"], c["idEC"]) for c in metr_dict["lVariant"][0]["building"]["lComponent"]}


# ---------------------------------------------------------------------------
# Invariant 1: Project-level libraries & DwellingOccupancyIndex scoped to certified Rooms
# ---------------------------------------------------------------------------


def test_omitted_segment_opaque_assembly_excluded_from_project() -> None:
    cert_wall = _wall_construction("CertWall")
    omitted_wall = _wall_construction("OmittedWall")
    omitted_wall.properties.ph.id_num = 0

    rm_cert = _box_room("CertRoom", 0, 4, 0, 4, 0, 3, _segment("CertSeg", True), cert_wall)
    rm_omit = _box_room("OmitRoom", 4, 8, 0, 4, 0, 3, _segment("OmitSeg", False), omitted_wall)
    _pair_faces(
        next(f for f in rm_cert.faces if f.identifier == "CertRoom_East"),
        next(f for f in rm_omit.faces if f.identifier == "OmitRoom_West"),
        cert_wall,
    )
    hb_model = model.Model("MixedOpaqueModel", rooms=[rm_omit, rm_cert])

    phx_proj = create_project.convert_hb_model_to_PhxProject(
        hb_model, _group_components=False, _shade_between_segments=True
    )

    assert "CertWall" in phx_proj.assembly_types
    assert "OmittedWall" not in phx_proj.assembly_types
    assert omitted_wall.properties.ph.id_num == 0
    # Non-certified Segment still casts inter-Segment shading onto the certified Variant.
    shade_names = {c.display_name for c in phx_proj.variants[0].building.shading_components}
    assert "OmitSeg Shading" in shade_names


def test_omitted_segment_shaded_window_does_not_poison_certified_window_type() -> None:
    wall = _wall_construction("Wall")
    base_win = _window_construction("SharedBaseWin")
    shade_mat = EnergyWindowMaterialShade("OmittedShadeMat", solar_transmittance=0.3)
    shaded_win = WindowConstructionShade("OmittedShadedWin", base_win, shade_mat)

    rm_omit = _box_room("OmitRoom", 4, 8, 0, 4, 0, 3, _segment("OmitSeg", False), wall)
    rm_cert = _box_room("CertRoom", 0, 4, 0, 4, 0, 3, _segment("CertSeg", True), wall)

    omit_south = next(f for f in rm_omit.faces if f.identifier == "OmitRoom_South")
    omit_ap = Aperture("OmitAp", Face3D([Point3D(5, 0, 1), Point3D(6, 0, 1), Point3D(6, 0, 2), Point3D(5, 0, 2)]))
    omit_ap.properties.energy.construction = shaded_win
    omit_south.add_aperture(omit_ap)

    cert_south = next(f for f in rm_cert.faces if f.identifier == "CertRoom_South")
    cert_ap = Aperture("CertAp", Face3D([Point3D(1, 0, 1), Point3D(2, 0, 1), Point3D(2, 0, 2), Point3D(1, 0, 2)]))
    cert_ap.properties.energy.construction = base_win
    cert_south.add_aperture(cert_ap)

    # Place omitted Room first so unfiltered collection would visit WindowConstructionShade first.
    hb_model = model.Model("MixedWindowModel", rooms=[rm_omit, rm_cert])
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)

    assert len(phx_proj.shade_types) == 0
    (cert_phx_ap,) = phx_proj.variants[0].building.aperture_components
    assert cert_phx_ap.window_type is phx_proj.window_types[base_win.identifier]
    assert cert_phx_ap.window_type.id_num_shade == -1
    assert cert_phx_ap.shade_type_id_num == -1


def test_omitted_segment_fixed_interval_schedule_does_not_fail_export() -> None:
    wall = _wall_construction("Wall")
    rm_cert = _box_room("CertRoom", 0, 4, 0, 4, 0, 3, _segment("CertSeg", True), wall)
    rm_omit = _box_room("OmitRoom", 4, 8, 0, 4, 0, 3, _segment("OmitSeg", False), wall)

    cert_vent_sched = ScheduleRuleset.from_constant_value("CertVentSched", 1.0)
    cert_occ_sched = ScheduleRuleset.from_constant_value("CertOccSched", 1.0)
    cert_ltg_sched = ScheduleRuleset.from_constant_value("CertLtgSched", 1.0)
    rm_cert.properties.energy.ventilation = Ventilation("CertVent", 0.001, schedule=cert_vent_sched)
    rm_cert.properties.energy.people = People("CertPpl", 0.05, occupancy_schedule=cert_occ_sched)
    rm_cert.properties.energy.lighting = Lighting("CertLtg", 5.0, schedule=cert_ltg_sched)

    # Fixed-interval schedules lack .properties.ph and would raise AttributeError if processed.
    fixed_sched = ScheduleFixedInterval("OmittedFixedSched", values=[1.0] * 8760)
    rm_omit.properties.energy.ventilation = Ventilation("OmitVent", 0.001, schedule=fixed_sched)
    rm_omit.properties.energy.people = People("OmitPpl", 0.05, occupancy_schedule=fixed_sched)
    rm_omit.properties.energy.lighting = Lighting("OmitLtg", 5.0, schedule=fixed_sched)

    hb_model = model.Model("MixedScheduleModel", rooms=[rm_omit, rm_cert])
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)

    assert [v.name for v in phx_proj.variants] == ["CertSeg"]
    assert not phx_proj.vent_sched_in_project_collection("OmittedFixedSched")
    assert not phx_proj.occupancy_sched_in_project_collection("OmittedFixedSched")
    assert not phx_proj.lighting_sched_in_project_collection("OmittedFixedSched")
    assert phx_proj.vent_sched_in_project_collection("CertVentSched")
    assert phx_proj.occupancy_sched_in_project_collection("CertOccSched")
    assert phx_proj.lighting_sched_in_project_collection("CertLtgSched")


def test_omitted_segment_dwelling_occupancy_does_not_suppress_certified_derived_occupancy() -> None:
    wall = _wall_construction("Wall")
    rm_cert = _box_room("CertRoom", 0, 4, 0, 4, 0, 3, _segment("CertSeg", True), wall)
    rm_omit = _box_room("OmitRoom", 4, 8, 0, 4, 0, 3, _segment("OmitSeg", False), wall)

    shared_dwelling = PhDwellings(_num_dwellings=1)
    occ_sched = ScheduleRuleset.from_constant_value("SharedOccSched", 1.0)

    cert_ppl = People("CertPpl", 0.05, occupancy_schedule=occ_sched)
    cert_ppl.properties.ph.dwellings = shared_dwelling
    cert_ppl.properties.ph.number_people = 0.0
    rm_cert.properties.energy.people = cert_ppl

    omit_ppl = People("OmitPpl", 0.05, occupancy_schedule=occ_sched)
    omit_ppl.properties.ph.dwellings = shared_dwelling
    omit_ppl.properties.ph.number_people = 3.0
    rm_omit.properties.energy.people = omit_ppl

    hb_model = model.Model("CrossScopeDwellingModel", rooms=[rm_omit, rm_cert])
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)

    # Certified Room (16 m2 * 0.05 ppl/m2 = 0.8) must retain derived Honeybee People occupancy.
    cert_spaces = phx_proj.variants[0].building.all_spaces
    assert len(cert_spaces) == 1
    assert cert_spaces[0].peak_occupancy == pytest.approx(0.8)


# ---------------------------------------------------------------------------
# Invariant 2: Unconditional host-exposure inheritance on Apertures
# ---------------------------------------------------------------------------


def test_aperture_on_shared_non_certified_surface_inherits_surface_exposure() -> None:
    wall = _wall_construction("Wall")
    win = _window_construction("SharedWin")
    rm_cert = _box_room("CertRoom", 0, 4, 0, 4, 0, 3, _segment("CertSeg", True), wall)
    rm_omit = _box_room("OmitRoom", 4, 8, 0, 4, 0, 3, _segment("OmitSeg", False), wall)

    east_cert = next(f for f in rm_cert.faces if f.identifier == "CertRoom_East")
    west_omit = next(f for f in rm_omit.faces if f.identifier == "OmitRoom_West")

    ap_cert = Aperture("CertSharedAp", Face3D([Point3D(4, 1, 1), Point3D(4, 2, 1), Point3D(4, 2, 2), Point3D(4, 1, 2)]))
    ap_omit = Aperture("OmitSharedAp", Face3D([Point3D(4, 2, 1), Point3D(4, 1, 1), Point3D(4, 1, 2), Point3D(4, 2, 2)]))
    ap_cert.properties.energy.construction = win
    ap_omit.properties.energy.construction = win
    east_cert.add_aperture(ap_cert)
    west_omit.add_aperture(ap_omit)
    _pair_faces(east_cert, west_omit, wall)
    ap_cert.set_adjacency(ap_omit)

    hb_model = model.Model("SharedApertureModel", rooms=[rm_cert, rm_omit])
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)

    bldg = phx_proj.variants[0].building
    host = next(c for c in bldg.opaque_components if c.display_name == "CertRoom_East")
    assert host.exposure_exterior == ComponentExposureExterior.SURFACE
    assert len(host.apertures) == 1
    assert host.apertures[0].exposure_exterior == ComponentExposureExterior.SURFACE

    xml_text = generate_WUFI_XML_from_object(phx_proj)
    wufi_att = _wufi_component_attachments_by_name(xml_text)
    assert wufi_att["CertRoom_East"] == (1, -3)
    assert wufi_att["CertSharedAp"] == (1, -3)

    metr_dict = json.loads(generate_metr_json_text(phx_proj))
    metr_att = _metr_component_attachments_by_name(metr_dict)
    assert metr_att["CertRoom_East"] == (1, -3)
    assert metr_att["CertSharedAp"] == (1, -3)


def test_apertures_inherit_distinct_host_exposures_and_stay_separate_when_grouped() -> None:
    from PHX.from_HBJSON import create_building
    from PHX.model import components as phx_components
    from PHX.model import constructions as phx_constructions

    wall = _wall_construction("Wall")
    win = _window_construction("SharedWin")

    # End-to-end: CertSeg borders NonCertSeg on East (-3), CertNeighbor on North (1), Outdoors on West (-1).
    rm_cert = _box_room("CertRoom", 0, 4, 0, 4, 0, 3, _segment("CertSeg", True), wall)
    rm_omit = _box_room("OmitRoom", 4, 8, 0, 4, 0, 3, _segment("NonCertSeg", False), wall)
    rm_peer = _box_room("PeerRoom", 0, 4, 4, 8, 0, 3, _segment("CertNeighbor", True), wall)

    east_cert = next(f for f in rm_cert.faces if f.identifier == "CertRoom_East")
    west_omit = next(f for f in rm_omit.faces if f.identifier == "OmitRoom_West")
    north_cert = next(f for f in rm_cert.faces if f.identifier == "CertRoom_North")
    south_peer = next(f for f in rm_peer.faces if f.identifier == "PeerRoom_South")
    west_cert = next(f for f in rm_cert.faces if f.identifier == "CertRoom_West")

    ap_non_cert = Aperture(
        "NonCertAp", Face3D([Point3D(4, 1, 1), Point3D(4, 2, 1), Point3D(4, 2, 2), Point3D(4, 1, 2)])
    )
    ap_omit = Aperture("OmitAp", Face3D([Point3D(4, 2, 1), Point3D(4, 1, 1), Point3D(4, 1, 2), Point3D(4, 2, 2)]))
    ap_inner = Aperture("InnerAp", Face3D([Point3D(2, 4, 1), Point3D(1, 4, 1), Point3D(1, 4, 2), Point3D(2, 4, 2)]))
    ap_peer = Aperture("PeerAp", Face3D([Point3D(1, 4, 1), Point3D(2, 4, 1), Point3D(2, 4, 2), Point3D(1, 4, 2)]))
    ap_ext = Aperture("ExtAp", Face3D([Point3D(0, 2, 1), Point3D(0, 1, 1), Point3D(0, 1, 2), Point3D(0, 2, 2)]))
    for ap in (ap_non_cert, ap_omit, ap_inner, ap_peer, ap_ext):
        ap.properties.energy.construction = win

    east_cert.add_aperture(ap_non_cert)
    west_omit.add_aperture(ap_omit)
    north_cert.add_aperture(ap_inner)
    south_peer.add_aperture(ap_peer)
    west_cert.add_aperture(ap_ext)

    _pair_faces(east_cert, west_omit, wall)
    ap_non_cert.set_adjacency(ap_omit)
    _pair_faces(north_cert, south_peer, wall)
    ap_inner.set_adjacency(ap_peer)

    hb_model = model.Model("MixedHostExposureModel", rooms=[rm_cert, rm_omit, rm_peer])

    # Ungrouped: assert host & child attachments in PHX, WUFI XML, and METr JSON for -1, -3, and 1.
    phx_ungrouped = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)
    cert_xml_blocks = re.findall(
        r'<Variant index="\d+">(.*?)</Variant>', generate_WUFI_XML_from_object(phx_ungrouped), re.S
    )
    cert_xml = next(b for b in cert_xml_blocks if "<Name>CertSeg</Name>" in b)
    wufi_att = _wufi_component_attachments_by_name(cert_xml)
    assert wufi_att["CertRoom_West"] == (1, -1)
    assert wufi_att["ExtAp"] == (1, -1)
    assert wufi_att["CertRoom_East"] == (1, -3)
    assert wufi_att["NonCertAp"] == (1, -3)
    assert wufi_att["CertRoom_North"] == (1, 1)
    assert wufi_att["InnerAp"] == (1, 1)

    metr_dict = json.loads(generate_metr_json_text(phx_ungrouped))
    cert_metr_variant = next(v for v in metr_dict["lVariant"] if v["n"] == "CertSeg")
    metr_att = {c["n"]: (c["idIC"], c["idEC"]) for c in cert_metr_variant["building"]["lComponent"]}
    assert metr_att["CertRoom_West"] == (1, -1)
    assert metr_att["ExtAp"] == (1, -1)
    assert metr_att["CertRoom_East"] == (1, -3)
    assert metr_att["NonCertAp"] == (1, -3)
    assert metr_att["CertRoom_North"] == (1, 1)
    assert metr_att["InnerAp"] == (1, 1)

    phx_grouped = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)
    cert_variant = next(v for v in phx_grouped.variants if v.name == "CertSeg")
    grouped_exposures = sorted(ap.exposure_exterior.value for ap in cert_variant.building.aperture_components)
    assert grouped_exposures == [-3, -1, 1]

    # Direct host-exposure inheritance + exporter check for Adiabatic (SURFACE/-3) and PhAdditionalZone (2),
    # where Honeybee's public Face.boundary_condition setter forbids sub-faces on those boundary types.
    from PHX.from_HBJSON import create_geometry
    from PHX.model import building as phx_building
    from PHX.model import project as phx_project_mod
    from PHX.model.enums.building import ZoneType
    from PHX.model.identity import build_project_with_identities, identity_owner_scope

    def _build_synthetic_project() -> phx_project_mod.PhxProject:
        proj = phx_project_mod.PhxProject()
        phx_win = phx_constructions.PhxConstructionWindow()
        phx_win.identifier = win.identifier
        phx_win.display_name = win.display_name
        proj.add_new_window_type(phx_win)
        phx_asm = phx_constructions.PhxConstructionOpaque()
        phx_asm.display_name = "SynWall"
        proj.add_assembly_type(phx_asm, "SynWall")

        with identity_owner_scope(1):
            syn_variant = phx_project_mod.PhxVariant()
            syn_variant.name = "SynSeg"
            sim_zone = phx_building.PhxZone()
            sim_zone.display_name = "SimZone"
            att_zone = phx_building.PhxZone()
            att_zone.display_name = "Garage"
            att_zone.zone_type = ZoneType.ATTACHED
            syn_variant.building.add_zones([sim_zone, att_zone])
            rm_cert.properties.ph.id_num = sim_zone.id_num

            for label, expected in (
                ("Adiabatic", ComponentExposureExterior.SURFACE),
                ("Garage", ComponentExposureExterior(att_zone.id_num)),
            ):
                host = phx_components.PhxComponentOpaque()
                host.display_name = f"{label}Host"
                host.assembly = phx_asm
                host.assembly_type_id_num = phx_asm.id_num
                host.exposure_interior = sim_zone.id_num
                host.exposure_exterior = expected
                host_poly = create_geometry.create_PhxPolygon_from_hb_Face(west_cert)
                host.add_polygons(host_poly)

                phx_ap = create_building.create_component_from_hb_aperture(
                    host, ap_ext, rm_cert, {win.identifier: phx_win}
                )
                phx_ap.display_name = f"{label}Ap"
                assert phx_ap.exposure_exterior == expected
                host_poly.add_child_poly_id(phx_ap.polygon_ids)
                host.add_aperture(phx_ap)
                syn_variant.building.add_component(host)

        proj.add_new_variant(syn_variant)
        return proj

    phx_proj_syn = build_project_with_identities(_build_synthetic_project)

    syn_wufi_att = _wufi_component_attachments_by_name(generate_WUFI_XML_from_object(phx_proj_syn))
    assert syn_wufi_att["AdiabaticHost"] == (1, -3)
    assert syn_wufi_att["AdiabaticAp"] == (1, -3)
    assert syn_wufi_att["GarageHost"] == (1, 2)
    assert syn_wufi_att["GarageAp"] == (1, 2)

    syn_metr_att = _metr_component_attachments_by_name(json.loads(generate_metr_json_text(phx_proj_syn)))
    assert syn_metr_att["AdiabaticHost"] == (1, -3)
    assert syn_metr_att["AdiabaticAp"] == (1, -3)
    assert syn_metr_att["GarageHost"] == (1, 2)
    assert syn_metr_att["GarageAp"] == (1, 2)


def test_inherited_aperture_construction_preserved_across_room_merge_with_omitted_generic_room() -> None:
    from honeybee_energy.constructionset import ConstructionSet

    wall = _wall_construction("Wall")
    custom_win = _window_construction("CustomCertWin")
    generic_win = _window_construction("GenericOmittedWin")

    generic_cs = ConstructionSet("GenericCS")
    generic_cs.aperture_set.window_construction = generic_win
    custom_cs = ConstructionSet("CustomCS")
    custom_cs.aperture_set.window_construction = custom_win

    seg_cert = _segment("CertSeg", True)
    seg_omit = _segment("OmitSeg", False)

    # First certified Room has no apertures and uses generic_cs; second certified Room inherits
    # custom_win from custom_cs. Omitted Room has an aperture inheriting generic_win.
    rm_cert_1 = _box_room("CertRoom1", 0, 4, 0, 4, 0, 3, seg_cert, wall)
    rm_cert_1.properties.energy.construction_set = generic_cs

    rm_cert_2 = _box_room("CertRoom2", 4, 8, 0, 4, 0, 3, seg_cert, wall)
    rm_cert_2.properties.energy.construction_set = custom_cs
    cert2_south = next(f for f in rm_cert_2.faces if f.identifier == "CertRoom2_South")
    cert2_ap = Aperture("Cert2Ap", Face3D([Point3D(5, 0, 1), Point3D(6, 0, 1), Point3D(6, 0, 2), Point3D(5, 0, 2)]))
    cert2_south.add_aperture(cert2_ap)  # No explicit construction; inherits custom_win from custom_cs.

    rm_omit = _box_room("OmitRoom", 8, 12, 0, 4, 0, 3, seg_omit, wall)
    rm_omit.properties.energy.construction_set = generic_cs
    omit_south = next(f for f in rm_omit.faces if f.identifier == "OmitRoom_South")
    omit_ap = Aperture("OmitAp", Face3D([Point3D(9, 0, 1), Point3D(10, 0, 1), Point3D(10, 0, 2), Point3D(9, 0, 2)]))
    omit_south.add_aperture(omit_ap)

    _pair_faces(
        next(f for f in rm_cert_1.faces if f.identifier == "CertRoom1_East"),
        next(f for f in rm_cert_2.faces if f.identifier == "CertRoom2_West"),
        wall,
    )

    hb_model = model.Model.from_dict(model.Model("MixedCSModel", rooms=[rm_cert_1, rm_cert_2, rm_omit]).to_dict())
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)

    assert "CustomCertWin" in phx_proj.window_types
    assert "GenericOmittedWin" not in phx_proj.window_types
    aps = phx_proj.variants[0].building.aperture_components
    assert len(aps) == 1
    assert aps[0].window_type.identifier == "CustomCertWin"


# ---------------------------------------------------------------------------
# Invariant 3: Infiltration area weighting aligned with resolved envelope area
# ---------------------------------------------------------------------------


def test_infiltration_weighting_includes_non_certified_boundary_and_excludes_certified_partition() -> None:
    wall = _wall_construction("Wall")
    seg_a = _segment("SegA", True)
    seg_b = _segment("SegB", True)
    seg_c = _segment("SegC", False)

    # Three 4x4x3 rooms in a row along X:
    #   OmitC [-4..0] (non-certified) | RoomA1 [0..4] (SegA) | RoomA2 [4..8] (SegA) | CertB [8..12] (certified)
    # Each cube has 80 m2 total area (Floor 16, Roof 16, 4 walls x 12 = 48).
    # RoomA1 envelope area = 80 - 12 (intra-Segment East to A2) = 68 m2 (West -3 boundary to OmitC IS included).
    # RoomA2 envelope area = 80 - 12 (intra-Segment West to A1) - 12 (certified East inner partition to CertB) = 56 m2.
    flow_a1 = 0.0002
    flow_a2 = 0.0006
    rm_c = _box_room("OmitC", -4, 0, 0, 4, 0, 3, seg_c, wall, infiltration_flow=0.005)
    rm_a1 = _box_room("RoomA1", 0, 4, 0, 4, 0, 3, seg_a, wall, infiltration_flow=flow_a1)
    rm_a2 = _box_room("RoomA2", 4, 8, 0, 4, 0, 3, seg_a, wall, infiltration_flow=flow_a2)
    rm_b = _box_room("CertB", 8, 12, 0, 4, 0, 3, seg_b, wall, infiltration_flow=0.001)

    _pair_faces(
        next(f for f in rm_c.faces if f.identifier == "OmitC_East"),
        next(f for f in rm_a1.faces if f.identifier == "RoomA1_West"),
        wall,
    )
    _pair_faces(
        next(f for f in rm_a1.faces if f.identifier == "RoomA1_East"),
        next(f for f in rm_a2.faces if f.identifier == "RoomA2_West"),
        wall,
    )
    _pair_faces(
        next(f for f in rm_a2.faces if f.identifier == "RoomA2_East"),
        next(f for f in rm_b.faces if f.identifier == "CertB_West"),
        wall,
    )

    hb_model = model.Model("InfilWeightModel", rooms=[rm_c, rm_a1, rm_a2, rm_b])
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)

    var_a = next(v for v in phx_proj.variants if v.name == "SegA")
    assert var_a.get_total_gross_envelope_area() == pytest.approx(124.0)

    expected_flow = (68.0 * flow_a1 + 56.0 * flow_a2) / (68.0 + 56.0)
    expected_q50 = create_variant.get_infiltration_at_50Pa(expected_flow)
    expected_n50 = expected_q50 * 124.0 / var_a.building.net_volume

    ph_bldg = var_a.phius_cert.ph_building_data
    assert ph_bldg.airtightness_q50 == pytest.approx(expected_q50)
    assert ph_bldg.airtightness_n50 == pytest.approx(expected_n50)


def test_infiltration_weighting_includes_adiabatic_and_additional_zone_faces() -> None:
    wall = _wall_construction("Wall")
    seg_a = _segment("SegA", True)

    flow_a1 = 0.0002
    flow_a2 = 0.0008
    rm_a1 = _box_room("RoomA1", 0, 4, 0, 4, 0, 3, seg_a, wall, infiltration_flow=flow_a1)
    rm_a2 = _box_room("RoomA2", 4, 8, 0, 4, 0, 3, seg_a, wall, infiltration_flow=flow_a2)
    _pair_faces(
        next(f for f in rm_a1.faces if f.identifier == "RoomA1_East"),
        next(f for f in rm_a2.faces if f.identifier == "RoomA2_West"),
        wall,
    )
    # Convert two walls on RoomA1 to Adiabatic and PhAdditionalZone; both remain in A_env (68 m2 each).
    next(f for f in rm_a1.faces if f.identifier == "RoomA1_North").boundary_condition = Adiabatic()
    next(f for f in rm_a1.faces if f.identifier == "RoomA1_South").boundary_condition = PhAdditionalZone(
        identifier="atz_1",
        zone_name="Garage",
        zone_type="Unheated space",
        temperature_reduction_factor=0.5,
    )

    hb_model = model.Model("AdiabaticInfilModel", rooms=[rm_a1, rm_a2])
    phx_proj = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=False)

    var_a = phx_proj.variants[0]
    assert var_a.get_total_gross_envelope_area() == pytest.approx(136.0)
    expected_flow = (68.0 * flow_a1 + 68.0 * flow_a2) / 136.0
    expected_q50 = create_variant.get_infiltration_at_50Pa(expected_flow)
    expected_n50 = expected_q50 * 136.0 / var_a.building.net_volume

    ph_bldg = var_a.phius_cert.ph_building_data
    assert ph_bldg.airtightness_q50 == pytest.approx(expected_q50)
    assert ph_bldg.airtightness_n50 == pytest.approx(expected_n50)
