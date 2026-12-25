# -*- Python Version: 3.10 -*-

"""Context shading stored as a ShadeMesh reaches the PHX model, like orphaned Shades (#414)."""

from __future__ import annotations

import pytest
from honeybee.model import Model
from honeybee.room import Room
from honeybee.shade import Shade
from honeybee.shademesh import ShadeMesh
from ladybug_geometry.geometry3d import Face3D, Mesh3D, Point3D, Vector3D

from PHX.from_HBJSON import _bare_project, create_shades
from PHX.model import project

QUAD = [Point3D(10, 0, 0), Point3D(13, 0, 0), Point3D(13, 0, 5), Point3D(10, 0, 5)]


def _model(shades=(), meshes=()) -> Model:
    return Model("shading", [Room.from_box("room", 5, 5, 3)], orphaned_shades=list(shades), shade_meshes=list(meshes))


def _shade(name: str, points=QUAD) -> Shade:
    shade = Shade(name.replace(" ", "_"), Face3D(points))
    shade.display_name = name
    return shade


def _mesh(name: str, points=QUAD, faces=((0, 1, 2, 3),)) -> ShadeMesh:
    mesh = ShadeMesh(name.replace(" ", "_") + "_mesh", Mesh3D(points, faces))
    mesh.display_name = name
    return mesh


def _shading(model: Model, merge_faces: bool) -> dict[str, float]:
    variant = project.PhxVariant()
    create_shades.add_hb_model_shades_to_variant(variant, model, merge_faces, model.tolerance, model.angle_tolerance)
    return {
        component.display_name: sum(polygon.area for polygon in component.polygons)
        for component in variant.building.shading_components
    }


@pytest.mark.parametrize("merge_faces", [False, True])
def test_a_shade_mesh_gives_the_same_shading_as_shades(merge_faces):
    as_shades = _shading(_model(shades=[_shade("Trees")]), merge_faces)
    as_mesh = _shading(_model(meshes=[_mesh("Trees")]), merge_faces)

    assert as_shades == {"Trees": pytest.approx(15.0)}
    assert as_mesh == as_shades


def test_quad_and_triangle_faces_of_one_mesh_are_one_component():
    points = QUAD + [Point3D(16, 0, 0)]
    mesh = _mesh("Trees", points, faces=((0, 1, 2, 3), (1, 4, 2)))

    assert _shading(_model(meshes=[mesh]), merge_faces=False) == {"Trees": pytest.approx(15.0 + 7.5)}


def test_a_shade_and_a_mesh_of_one_name_join_one_component_and_others_stay_apart():
    shading = _shading(
        _model(
            shades=[_shade("Fence")],
            meshes=[_mesh("Fence", [p.move(Vector3D(0, -4, 0)) for p in QUAD]), _mesh("Trees")],
        ),
        merge_faces=False,
    )

    assert shading == {"Fence": pytest.approx(30.0), "Trees": pytest.approx(15.0)}


def test_a_model_with_only_shades_is_unchanged():
    assert _shading(_model(shades=[_shade("Fence"), _shade("Trees")]), merge_faces=False) == {
        "Fence": pytest.approx(15.0),
        "Trees": pytest.approx(15.0),
    }


def test_the_bare_project_includes_shade_meshes():
    phx_project = _bare_project.convert_hb_model_to_bare_PhxProject(
        _model(shades=[_shade("Fence")], meshes=[_mesh("Trees")]), _group_components=False
    )

    building = phx_project.variants[0].building
    assert [component.display_name for component in building.shading_components] == ["Fence", "Trees"]
