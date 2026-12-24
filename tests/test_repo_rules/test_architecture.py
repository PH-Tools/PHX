"""Architecture rules of the PHX package, checked on its syntax trees.

Each finder takes a syntax tree and returns the violations, so that the tests at the bottom can show
that it reports a seeded violation as well as passing on the real source.
"""

from __future__ import annotations

import ast
import pathlib
import re

import pytest

from tests.test_repo_rules._source import PACKAGE, REPO, SHIM, imported_modules, modules, tree, where

# -- What each package family may import from the rest of PHX. A top-level module (a CLI, 'conversion.py')
# -- wires families together, so it is not listed and may import any of them.
ALLOWED_FAMILY_IMPORTS = {
    "model": set(),
    "from_HBJSON": {"model"},
    "from_WUFI_XML": {"model"},
    "from_PHPP": {"PHPP", "xl"},
    "to_WUFI_XML": {"model"},
    "to_METr_JSON": {"model"},
    "to_PPP": {"model"},
    "PHPP": {"model", "xl"},
    "xl": set(),
}

SERIALIZER_MODULES = {"json", "pickle", "shelve", "marshal", "dill", "cloudpickle", "joblib", "yaml", "msgpack"}
PICKLERS = {"pickle", "shelve", "marshal", "dill", "cloudpickle", "joblib"}
SERIALIZER_METHODS = {
    "to_dict",
    "from_dict",
    "to_json",
    "from_json",
    "to_file",
    "from_file",
    "save",
    "load",
    "dump",
    "dumps",
    "serialize",
    "deserialize",
    "__getstate__",
    "__setstate__",
    "__reduce__",
}


# -- Older names, and names that copy a label of the target tool. Do not add to this list.
NAMES_THAT_SAY_ERV = {
    "MERGE_SPACES_BY_ERV",
    "SummerHRVHumidityRecovery",
    "SummerHrvMode",
    "_merge_spaces_by_erv",
    "hrv_summer_mode",
    "merge_spaces_by_erv",
    "ventilated_spaces_grouped_by_erv",
    "write_summer_hrv_mode",
}


def family_import_violations(path: pathlib.Path, module: ast.Module, family: str) -> list[str]:
    allowed = ALLOWED_FAMILY_IMPORTS[family] | {family}
    return [
        f"{where(path, node)}: '{family}' imports '{name}'"
        for node, name in imported_modules(module)
        if name.startswith("PHX.") and name.split(".")[1] not in allowed
    ]


def serialization_violations(path: pathlib.Path, module: ast.Module) -> list[str]:
    found = [
        f"{where(path, node)}: imports '{name}'"
        for node, name in imported_modules(module)
        if name.split(".")[0] in SERIALIZER_MODULES
    ]
    found += [
        f"{where(path, node)}: defines '{node.name}'"
        for node in ast.walk(module)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in SERIALIZER_METHODS
    ]
    return found


def pickling_violations(path: pathlib.Path, module: ast.Module) -> list[str]:
    return [
        f"{where(path, node)}: imports '{name}'"
        for node, name in imported_modules(module)
        if name.split(".")[0] in PICKLERS
    ]


def room_zone_violations(path: pathlib.Path, module: ast.Module) -> list[str]:
    return [
        f"{where(path, node)}: reads '.zone'"
        for node in ast.walk(module)
        if isinstance(node, ast.Attribute) and node.attr == "zone"
    ]


def python_3_only_syntax(path: pathlib.Path, module: ast.Module) -> list[str]:
    """Syntax that IronPython 2.7 cannot parse, as far as a Python 3 parser can see it."""
    found = []
    for node in ast.walk(module):
        problem = None
        if isinstance(node, ast.JoinedStr):
            problem = "an f-string (use '{}'.format())"
        elif isinstance(node, ast.AnnAssign):
            problem = "a variable annotation (use a '# type:' comment)"
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            every = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
            if node.returns or any(a is not None and a.annotation for a in every):
                problem = "a function annotation (use a '# type:' comment)"
            elif args.kwonlyargs or args.posonlyargs:
                problem = "keyword-only or positional-only arguments"
            elif isinstance(node, ast.AsyncFunctionDef):
                problem = "'async def'"
        elif isinstance(node, ast.ClassDef) and node.keywords:
            problem = "class keyword arguments"
        elif isinstance(node, (ast.NamedExpr, ast.Match, ast.Nonlocal, ast.YieldFrom, ast.Await, ast.MatMult)):
            problem = f"'{type(node).__name__}'"
        elif isinstance(node, ast.Raise) and node.cause:
            problem = "'raise ... from ...'"
        elif isinstance(node, ast.Starred) and isinstance(node.ctx, ast.Store):
            problem = "starred assignment"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "super":
            problem = None if node.args else "'super()' without arguments"
        if problem:
            found.append(f"{where(path, node)}: {problem}")
    return found


def ventilator_names(path: pathlib.Path, module: ast.Module) -> set[str]:
    """Names this module defines that call a Ventilator an ERV or HRV: classes, functions, arguments, fields."""
    names = {path.stem}
    for node in ast.walk(module):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
    words = {name: {w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", name)} for name in names}
    return {name for name in names if words[name] & {"erv", "ervs", "hrv", "hrvs"}}


def test_every_package_family_has_an_import_rule():
    families = {p.name for p in PACKAGE.iterdir() if (p / "__init__.py").is_file()}
    assert families == set(ALLOWED_FAMILY_IMPORTS), (
        "Add each new package family to ALLOWED_FAMILY_IMPORTS in this file. "
        "A from_* or to_* family normally imports only 'model'."
    )


@pytest.mark.parametrize("family", sorted(ALLOWED_FAMILY_IMPORTS))
def test_families_share_only_the_model(family):
    found = [v for path in modules(PACKAGE / family) for v in family_import_violations(path, tree(path), family)]
    assert not found, (
        "An importer and an exporter may share only PHX/model. Move the shared code into PHX/model "
        "(or keep a copy in each family):\n" + "\n".join(found)
    )


def test_phx_model_is_not_serialized():
    found = [v for path in modules(PACKAGE / "model") for v in serialization_violations(path, tree(path))]
    found += [v for path in modules() if path != SHIM for v in pickling_violations(path, tree(path))]
    assert not found, (
        "The PHX model exists only in memory. Store the source (HBJSON) or the written target file, "
        "and convert again when the model is needed:\n" + "\n".join(found)
    )


def test_honeybee_room_zone_is_not_read():
    found = [v for path in modules() for v in room_zone_violations(path, tree(path))]
    assert not found, (
        "Honeybee's Room.zone is an EnergyPlus instruction with no Passive House meaning. Group Rooms by "
        "'properties.ph.ph_bldg_segment' and count dwellings by PhDwellings identity:\n" + "\n".join(found)
    )


def test_grasshopper_shim_parses_on_python_27():
    found = python_3_only_syntax(SHIM, tree(SHIM))
    assert not found, "PHX/run.py runs in Rhino's IronPython 2.7, which cannot parse:\n" + "\n".join(found)


def test_new_names_say_ventilator():
    found = {name for path in modules() for name in ventilator_names(path, tree(path))} - NAMES_THAT_SAY_ERV
    assert not found, (
        f"Name the device a 'ventilator', not an ERV or HRV: {sorted(found)}. The model has one class for both, "
        "PhxDeviceVentilator (context/UBIQUITOUS_LANGUAGE.md)."
    )


def test_class_counters_are_all_reset(reset_class_counters):
    from tests.conftest import classes_with_a_counter

    counted = {cls.__name__ for cls in classes_with_a_counter()}
    declared = {
        node.name
        for path in modules(PACKAGE / "model")
        for node in ast.walk(tree(path))
        if isinstance(node, ast.ClassDef)
        for item in node.body
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == "_count"
    }
    # -- 'LegacyCounterOwner' is the Protocol that describes a counted class, not one itself.
    assert declared - {"LegacyCounterOwner"} <= counted
    assert all(cls._count == 0 for cls in classes_with_a_counter())


# -- Each finder reports a seeded violation --


@pytest.mark.parametrize(
    "finder, source",
    [
        (serialization_violations, "import json"),
        (serialization_violations, "class PhxA:\n    def to_dict(self): ..."),
        (pickling_violations, "def cached():\n    import pickle"),
        (room_zone_violations, "x = hb_room.zone"),
        (ventilator_names, "class PhxErvSummary: ..."),
        (ventilator_names, "def summarize_ervs(): ..."),
        (python_3_only_syntax, "x = f'{y}'"),
        (python_3_only_syntax, "def f(a: int): ..."),
        (python_3_only_syntax, "def f(a, *, b=1): ..."),
        (python_3_only_syntax, "x: int = 1"),
        (python_3_only_syntax, "raise ValueError() from None"),
        (lambda p, m: family_import_violations(p, m, "to_METr_JSON"), "from PHX.to_WUFI_XML import xml_schemas"),
        (lambda p, m: family_import_violations(p, m, "to_PPP"), "from PHX import from_HBJSON"),
        (lambda p, m: family_import_violations(p, m, "model"), "import PHX.xl.xl_app"),
    ],
)
def test_finder_reports_a_seeded_violation(finder, source):
    assert finder(REPO / "seeded.py", ast.parse(source))
