# -*- Python Version: 3.10 -*-

"""The Bare PHX Model: built by 'from_honeybee' when honeybee-ph is not importable.

honeybee-ph is importable in this test session, so the bare converter is called directly,
'from_honeybee' is routed by monkeypatching its importability check, and the real
no-honeybee-ph case runs in a child interpreter with the five honeybee-ph packages hidden.
"""

import ast
import json
import logging
import pathlib
import subprocess
import sys
import textwrap

import pytest
from honeybee.boundarycondition import Surface
from honeybee.model import Model
from honeybee.room import Room
from honeybee_energy.construction.opaque import OpaqueConstruction
from honeybee_energy.material.opaque import EnergyMaterial

from PHX import conversion
from PHX.from_HBJSON import _bare_project, create_project, read_HBJSON_file
from PHX.model.enums.building import ComponentExposureExterior
from PHX.model.project import PhxProject
from PHX.to_METr_JSON import metr_builder
from PHX.to_PPP import ppp_builder
from PHX.to_WUFI_XML import xml_builder

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
HBJSON = REPO_ROOT / "tests" / "reference_files" / "from_grasshopper_tests" / "hbjson" / "Multi_Room_Complete.hbjson"
HONEYBEE_PH_PACKAGES = (
    "honeybee_ph",
    "honeybee_energy_ph",
    "honeybee_phhvac",
    "honeybee_ph_utils",
    "honeybee_ph_standards",
)


def _load_model() -> Model:
    return read_HBJSON_file.convert_hbjson_dict_to_hb_model(read_HBJSON_file.read_hb_json_from_file(HBJSON))


def test_bare_project_holds_one_zone_per_room_and_one_component_per_envelope_face() -> None:
    project = _bare_project.convert_hb_model_to_bare_PhxProject(_load_model(), _group_components=False)

    assert len(project.variants) == 1
    building = project.variants[0].building
    assert [
        (z.display_name, round(z.volume_gross, 2), round(z.weighted_net_floor_area, 2)) for z in building.zones
    ] == [
        ("Room_4", 133.1, 24.2),
        ("Room_3", 133.1, 24.2),
    ]
    # -- 12 Faces, less the 2 'Surface' Faces between the two Rooms.
    assert len(building.opaque_components) == 10
    assert len(building.aperture_components) == 5
    assert len(building.shading_components) == 2
    assert len(project.assembly_types) == 4
    assert len(project.window_types) == 1
    zone_id_by_room = {z.display_name: z.id_num for z in building.zones}
    for component in building.opaque_components:
        room_name = component.display_name.split("_")[0] + "_" + component.display_name.split("_")[1]
        assert component.exposure_interior == zone_id_by_room[room_name], component.display_name
        assert all(a.exposure_interior == component.exposure_interior for a in component.apertures)


def test_surface_face_toward_a_room_outside_the_model_is_envelope() -> None:
    hb_room = Room.from_box("lone_room", 5.0, 5.0, 3.0)
    hb_room.faces[0].boundary_condition = Surface(("other_face", "other_room"))
    project = _bare_project.convert_hb_model_to_bare_PhxProject(Model("one_room", [hb_room]), _group_components=False)

    opaque = project.variants[0].building.opaque_components
    assert len(opaque) == 6
    assert ComponentExposureExterior.SURFACE in {c.exposure_exterior for c in opaque}


def test_bare_project_envelope_area_matches_the_full_converter() -> None:
    full = create_project.convert_hb_model_to_PhxProject(_load_model(), _group_components=True)
    bare = _bare_project.convert_hb_model_to_bare_PhxProject(_load_model(), _group_components=True)

    full_area = full.variants[0].building.get_total_gross_envelope_area()
    bare_area = bare.variants[0].building.get_total_gross_envelope_area()
    assert bare_area == pytest.approx(full_area)
    assert len(bare.variants[0].building.shading_components) == 2


def test_window_type_takes_the_construction_u_factor_and_shgc() -> None:
    hb_model = _load_model()
    hb_const = hb_model.rooms[0].faces[0].apertures[0].properties.energy.construction
    project = _bare_project.convert_hb_model_to_bare_PhxProject(hb_model)

    window_type = project.window_types[hb_const.identifier]
    assert window_type.u_value_window == pytest.approx(hb_const.u_factor)
    assert window_type.glass_g_value == pytest.approx(hb_const.shgc)


@pytest.mark.parametrize(
    "write",
    [
        metr_builder.generate_metr_json_text,
        lambda p: "\n".join(ppp_builder.build_ppp_file(p).to_lines()),
        xml_builder.generate_WUFI_XML_from_object,
    ],
    ids=["metr_json", "ppp", "wufi_xml"],
)
def test_each_writer_accepts_the_bare_project(write) -> None:
    assert write(_bare_project.convert_hb_model_to_bare_PhxProject(_load_model()))


def test_bare_module_imports_no_honeybee_ph_package_and_reads_no_ph_property() -> None:
    tree = ast.parse(pathlib.Path(_bare_project.__file__).read_text())

    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported |= {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert not {name.split(".")[0] for name in imported} & set(HONEYBEE_PH_PACKAGES)

    ph_reads = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr == "ph"]
    ph_reads += [
        node.lineno for node in ast.walk(tree) if isinstance(node, ast.Constant) and node.value in ("ph", "_ph")
    ]
    assert not ph_reads


def test_from_honeybee_builds_a_bare_project_when_honeybee_ph_is_missing(monkeypatch, caplog) -> None:
    monkeypatch.setattr(conversion, "_missing_honeybee_ph_package", lambda: "honeybee_ph")

    with caplog.at_level(logging.WARNING, logger=conversion.__name__):
        project = conversion.from_honeybee(_load_model(), merge_faces=True)

    assert isinstance(project, PhxProject)
    assert len(project.variants[0].building.zones) == 2
    assert "building a bare PHX model" in caplog.text
    assert "merge_faces needs honeybee-ph and is ignored" in caplog.text


def test_importability_check_re_raises_an_unrelated_missing_module(monkeypatch) -> None:
    def fake_import(name: str):
        raise ModuleNotFoundError("No module named 'not_a_ph_package'", name="not_a_ph_package")

    monkeypatch.setattr(conversion.importlib, "import_module", fake_import)

    with pytest.raises(ModuleNotFoundError, match="not_a_ph_package"):
        conversion._missing_honeybee_ph_package()


def test_importability_check_names_the_one_missing_honeybee_ph_package(monkeypatch) -> None:
    real_import = conversion.importlib.import_module

    def fake_import(name: str):
        if name == "honeybee_phhvac":
            raise ModuleNotFoundError("No module named 'honeybee_phhvac'", name="honeybee_phhvac")
        return real_import(name)

    monkeypatch.setattr(conversion.importlib, "import_module", fake_import)

    assert conversion._missing_honeybee_ph_package() == "honeybee_phhvac"


def test_child_without_honeybee_ph_imports_conversion_and_builds_a_bare_project() -> None:
    code = f"""
        import json, logging, sys
        for name in {HONEYBEE_PH_PACKAGES!r}:
            sys.modules[name] = None

        messages = []
        handler = logging.Handler()
        handler.emit = lambda record: messages.append(record.getMessage())
        logging.getLogger("PHX.conversion").addHandler(handler)

        import PHX.conversion
        from PHX.from_HBJSON import read_HBJSON_file
        from PHX.to_METr_JSON import metr_builder

        hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(
            read_HBJSON_file.read_hb_json_from_file({str(HBJSON)!r})
        )
        face = hb_model.rooms[0].faces[0]
        hosts = [hb_model, *hb_model.rooms, face, face.properties.energy.construction,
                 face.properties.energy.construction.materials[0]]
        project = PHX.conversion.from_honeybee(hb_model)
        assert metr_builder.generate_metr_json_text(project)
        print(json.dumps({{
            "ph_attached": [hasattr(h.properties, "ph") for h in hosts],
            "zones": len(project.variants[0].building.zones),
            "warnings": messages,
        }}))
        """
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert not any(report["ph_attached"])
    assert report["zones"] == 2
    assert any("building a bare PHX model" in m for m in report["warnings"])


def test_assembly_takes_exterior_radiation_properties_from_the_outermost_material() -> None:
    outer = EnergyMaterial("outer", 0.02, 0.5, 500, 900, solar_absorptance=0.31, thermal_absorptance=0.85)
    inner = EnergyMaterial("inner", 0.1, 0.04, 30, 1400)
    hb_room = Room.from_box("one_room", 5.0, 5.0, 3.0)
    hb_room.faces[1].properties.energy.construction = OpaqueConstruction("dark_wall", [outer, inner])
    project = _bare_project.convert_hb_model_to_bare_PhxProject(Model("one_room", [hb_room]))

    assembly = project.assembly_types["dark_wall"]
    assert assembly.exterior_solar_absorptance == pytest.approx(0.31)
    assert assembly.exterior_thermal_emissivity == pytest.approx(0.85)


def test_aperture_in_a_surface_face_takes_the_surface_exposure() -> None:
    hb_room = Room.from_box("lone_room", 5.0, 5.0, 3.0)
    hb_face = hb_room.faces[1]
    hb_face.apertures_by_ratio(0.3)
    hb_face.boundary_condition = Surface(("other_face", "other_room"))
    hb_face.apertures[0].boundary_condition = Surface(("other_aperture", "other_face", "other_room"), True)
    project = _bare_project.convert_hb_model_to_bare_PhxProject(Model("one_room", [hb_room]), _group_components=False)

    (aperture,) = project.variants[0].building.aperture_components
    assert aperture.exposure_exterior == ComponentExposureExterior.SURFACE
