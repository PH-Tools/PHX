import importlib
import pkgutil
import sys

import pytest

import PHX._phpp_export_guard
import PHX.model
from PHX.model import (
    geometry,
)
from tests.reference_exports import WUFI_XML_CASES


@pytest.fixture(scope="session")
def _export_guard_folder(tmp_path_factory):
    return tmp_path_factory.mktemp("export_guard")


@pytest.fixture(autouse=True)
def no_shared_export_lock(monkeypatch, _export_guard_folder) -> None:
    """Keep the tests away from the user's own lock and records, and from those of a test run beside this one."""
    monkeypatch.setattr(PHX._phpp_export_guard, "_folder", lambda: _export_guard_folder)


@pytest.fixture
def polygon_1x1x0() -> geometry.PhxPolygon:
    p1 = geometry.PhxPolygon(
        "no_name",
        100.0,
        geometry.PhxVertix(1.0, 1.0, 0.0),
        geometry.PhxVector(0.0, 0.0, 1.0),
        geometry.PhxPlane(
            geometry.PhxVector(0, 0, 1),
            geometry.PhxVertix(1, 1, 0),
            geometry.PhxVector(1, 0, 0),
            geometry.PhxVector(0, 1, 0),
        ),
    )
    p1.add_vertix(geometry.PhxVertix(0, 0, 0))
    p1.add_vertix(geometry.PhxVertix(0, 1, 0))
    p1.add_vertix(geometry.PhxVertix(1, 1, 0))
    p1.add_vertix(geometry.PhxVertix(1, 0, 0))
    return p1


@pytest.fixture
def polygon_2x2x0() -> geometry.PhxPolygon:
    p1 = geometry.PhxPolygon(
        "no_name",
        100.0,
        geometry.PhxVertix(1.0, 1.0, 0.0),
        geometry.PhxVector(0.0, 0.0, 1.0),
        geometry.PhxPlane(
            geometry.PhxVector(0, 0, 1),
            geometry.PhxVertix(1, 1, 0),
            geometry.PhxVector(1, 0, 0),
            geometry.PhxVector(0, 1, 0),
        ),
    )
    p1.add_vertix(geometry.PhxVertix(0, 0, 0))
    p1.add_vertix(geometry.PhxVertix(0, 2, 0))
    p1.add_vertix(geometry.PhxVertix(2, 2, 0))
    p1.add_vertix(geometry.PhxVertix(2, 0, 0))
    return p1


def classes_with_a_counter() -> list[type]:
    """Every PHX.model class with a legacy '_count', inherited ones included.

    A subclass that only inherits '_count' starts from its base's current value, so it must be reset too.
    """
    for module in pkgutil.walk_packages(PHX.model.__path__, "PHX.model."):
        importlib.import_module(module.name)
    return [
        value
        for name, module in sorted(sys.modules.items())
        if name.startswith("PHX.model.")
        for value in vars(module).values()
        if isinstance(value, type) and value.__module__ == name and isinstance(getattr(value, "_count", None), int)
    ]


def _reset_phx_class_counters():
    for cls in classes_with_a_counter():
        cls._count = 0


@pytest.fixture
def reset_class_counters():
    """Reset legacy fallback counters for standalone-constructor tests."""
    _reset_phx_class_counters()
    try:
        yield
    finally:
        _reset_phx_class_counters()


@pytest.fixture(params=WUFI_XML_CASES, ids=lambda _case: _case[0].stem)
def to_xml_reference_cases(request):
    """Return conversion reference paths without resetting process-global counters."""
    return request.param
