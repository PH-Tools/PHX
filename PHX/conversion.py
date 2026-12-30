# -*- Python Version: 3.10 -*-

"""Public live-object conversion from Honeybee to the transient PHX model.

Use :func:`from_honeybee` when a Honeybee model already exists in memory. HBJSON
file reading is a separate concern handled by :mod:`PHX.from_HBJSON`.
"""

import importlib
import logging
from types import ModuleType

from honeybee.model import Model

from PHX.model.project import PhxProject

__all__ = ["MissingHoneybeePhPropertiesError", "from_honeybee"]

logger = logging.getLogger(__name__)

# -- The packages the one honeybee-ph distribution ships.
_HONEYBEE_PH_PACKAGES = (
    "honeybee_ph",
    "honeybee_energy_ph",
    "honeybee_phhvac",
    "honeybee_ph_utils",
    "honeybee_ph_standards",
)


class MissingHoneybeePhPropertiesError(ValueError):
    """Required honeybee-ph properties are missing from a conversion input.

    Attributes:
        object_path (str): Path to the Honeybee object whose ``properties.ph``
            extension is missing.
    """

    def __init__(self, object_path: str) -> None:
        self.object_path = object_path
        super().__init__(
            f"Honeybee object at '{object_path}' is missing required honeybee-ph properties. "
            "Load honeybee-ph and attach the extension before PHX conversion."
        )


def _missing_honeybee_ph_package() -> str | None:
    """Return the name of the first honeybee-ph package that is missing, or None if all import.

    Raises:
    -------
        * ModuleNotFoundError: If a module other than a honeybee-ph package is missing.
    """
    for package_name in _HONEYBEE_PH_PACKAGES:
        try:
            importlib.import_module(package_name)
        except ModuleNotFoundError as e:
            if e.name in _HONEYBEE_PH_PACKAGES:
                return e.name
            raise
    return None


def __getattr__(name: str) -> ModuleType:
    """Import the full converter on first access, so this module imports without honeybee-ph."""
    if name == "create_project":
        from PHX.from_HBJSON import create_project

        return create_project
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _require_honeybee_ph_properties(hb_object: object, object_path: str) -> None:
    properties = getattr(hb_object, "properties", None)
    if properties is None or getattr(properties, "ph", None) is None:
        raise MissingHoneybeePhPropertiesError(object_path)


def _in_metres(hb_model: Model) -> Model:
    """Return the model in metres: itself, or a converted copy so the caller's model is left as it was."""
    if hb_model.units == "Meters":
        return hb_model
    from PHX.from_HBJSON._honeybee_ph_refusals import honeybee_ph_refusals

    metric_model = hb_model.duplicate()
    with honeybee_ph_refusals():
        metric_model.convert_to_units("Meters")
    return metric_model


def _restore_hosts_of_moved_spaces(hb_model: Model, metric_model: Model) -> None:
    """Give each moved PH-Space of the copy in metres its old host again, so the converter can warn about the move.

    `Model.duplicate()` makes the HB Room that contains a Space its host. A Space moved with `Space.move()` and
    `add_new_space()` had its old HB Room. An old host that is not in the Model is used as it is, not in metres:
    the converter only names it.
    """
    metric_rooms = {room.identifier: room for room in metric_model.rooms}
    for room, metric_room in zip(hb_model.rooms, metric_model.rooms, strict=True):
        spaces, metric_spaces = room.properties.ph.spaces, metric_room.properties.ph.spaces
        for space, metric_space in zip(spaces, metric_spaces, strict=True):
            if space.host is not None and space.host.identifier != room.identifier:
                metric_space.host = metric_rooms.get(space.host.identifier, space.host)


def _from_honeybee_bare(
    hb_model: Model, group_components: bool, merge_faces: bool | float, missing_package: str
) -> PhxProject:
    """Build a Bare PHX Model, logging what it leaves out."""
    from PHX.from_HBJSON import _bare_project

    logger.warning(
        f"honeybee-ph is not importable (no module named '{missing_package}'): "
        "building a bare PHX model (assemblies, window types, "
        "zones, components and shades only). Spaces, HVAC, loads and schedules, climate, "
        "certification data, foundations and thermal bridges are left at PHX defaults."
    )
    if merge_faces is not False:
        logger.warning("merge_faces needs honeybee-ph and is ignored: the faces are left unmerged.")
    return _bare_project.convert_hb_model_to_bare_PhxProject(hb_model, group_components)


def from_honeybee(
    hb_model: Model,
    *,
    group_components: bool = True,
    merge_faces: bool | float = False,
    merge_spaces_by_erv: bool = False,
    merge_exhaust_vent_devices: bool = False,
    shade_between_segments: bool = False,
) -> PhxProject:
    """Convert a live Honeybee model with honeybee-ph data to a PHX project.

    This public facade delegates to the established Honeybee conversion
    implementation. It performs no HBJSON serialization or file I/O.

    When honeybee-ph is not importable, it builds a Bare PHX Model from the
    Honeybee and honeybee-energy data alone and logs a warning: assemblies,
    window types, one variant, one zone per room, the envelope components and the
    orphaned shades and shade meshes. Everything else stays at the PHX model defaults.
    ``group_components`` applies, ``merge_faces`` is ignored with a warning, and
    ``merge_spaces_by_erv``, ``merge_exhaust_vent_devices`` and ``shade_between_segments``
    have nothing to act on.

    Arguments:
    ----------
        * hb_model (Model): Live Honeybee model, carrying honeybee-ph extensions
            when honeybee-ph is importable. A model in units other than Meters is
            converted on a copy; the model passed in is not changed.

        * group_components (bool): Group components by assembly type.
            Default: True.

        * merge_faces (bool | float): Merge coplanar faces. ``True`` uses the
            Honeybee model tolerance; a float supplies an explicit tolerance.
            Default: False.

        * merge_spaces_by_erv (bool): Merge spaces served by the same ERV.
            Default: False.

        * merge_exhaust_vent_devices (bool): Merge the user-defined exhaust devices
            within each output zone into one, too. Range hoods and dryers are always written
            as one line per type. Default: False.

        * shade_between_segments (bool): Add the exterior faces of every other Building
            Segment, certified or not, to each Variant as shading. Only right when the
            segments are parts of one site, and not alternative versions of one building.
            The Honeybee model's own orphaned shades and shade meshes are always converted.
            Default: False.

    Returns:
    --------
        * (PhxProject): Complete transient PHX project, or a Bare PHX Model when
            honeybee-ph is not importable.

    Raises:
    -------
        * TypeError: If ``hb_model`` is not a ``honeybee.model.Model``.
        * MissingHoneybeePhPropertiesError: If honeybee-ph is importable and the
            model or one of its rooms is missing the required ``properties.ph``
            extension.
    """
    if not isinstance(hb_model, Model):
        input_type = type(hb_model)
        raise TypeError(
            "hb_model must be honeybee.model.Model; " f"got {input_type.__module__}.{input_type.__qualname__}"
        )

    source_model = hb_model
    hb_model = _in_metres(source_model)

    if missing_package := _missing_honeybee_ph_package():
        return _from_honeybee_bare(hb_model, group_components, merge_faces, missing_package)

    model_path = f"Model '{hb_model.identifier}' at model.properties.ph"
    _require_honeybee_ph_properties(hb_model, model_path)
    for room in hb_model.rooms:
        room_path = f"Room '{room.identifier}' at rooms['{room.identifier}'].properties.ph"
        _require_honeybee_ph_properties(room, room_path)
    if hb_model is not source_model:
        _restore_hosts_of_moved_spaces(source_model, hb_model)

    from PHX.from_HBJSON import create_project

    return create_project.convert_hb_model_to_PhxProject(
        hb_model,
        _group_components=group_components,
        _merge_faces=merge_faces,
        _merge_spaces_by_erv=merge_spaces_by_erv,
        _merge_exhaust_vent_devices=merge_exhaust_vent_devices,
        _shade_between_segments=shade_between_segments,
    )
