# -*- Python Version: 3.10 -*-

"""Functions to create PHX-Service Hot Water objects from Honeybee-PH-HVAC Hot-Water"""

from collections.abc import Iterable, Iterator, Sequence
from typing import Any

from honeybee import room
from honeybee_phhvac import hot_water_devices, hot_water_piping
from honeybee_phhvac.hot_water_system import PhHotWaterSystem, distinct_hot_water_systems
from ladybug_geometry.geometry3d.polyline import LineSegment3D

from PHX.model import hvac
from PHX.model.enums.hvac import PhxHotWaterPipingMaterial, PhxHotWaterTankType, PhxHowWaterPipingInsulationQuality
from PHX.model.geometry import PhxLineSegment, PhxVertix
from PHX.model.hvac import piping


def _lbt_line_to_phx(geom: LineSegment3D) -> PhxLineSegment:
    """Convert a ladybug_geometry LineSegment3D to a PhxLineSegment."""
    return PhxLineSegment(
        PhxVertix(geom.p.x, geom.p.y, geom.p.z),
        PhxVertix(geom.p2.x, geom.p2.y, geom.p2.z),
    )


# -- Checks -------------------------------------------------------------------


def _hot_water_sources(_hb_rooms: Iterable[room.Room]) -> Iterator[tuple[str, PhHotWaterSystem | None]]:
    """Yield (name for messages, Hot Water System or None) for each HB Room."""
    for hb_room in _hb_rooms:
        ph_hvac = getattr(hb_room.properties, "ph_hvac", None)
        yield f"HB Room '{hb_room.display_name}'", ph_hvac.hot_water_system if ph_hvac else None


def _variant_children(_system: PhHotWaterSystem) -> Iterator[tuple[str, Any]]:
    """Yield (kind, child) for each child PHX keys by its identifier within a Variant."""
    for tank in _system.tanks:
        if tank:
            yield "tank", tank
    for heater in _system.heaters:
        yield "heater", heater
    for trunk in _system.distribution_piping:
        yield "distribution Trunk", trunk
    for pipe in _system.recirc_piping:
        yield "recirculation pipe", pipe


def check_hot_water_children(_hb_rooms: Sequence[room.Room]) -> None:
    """Refuse two different tanks, heaters or pipes under one identifier among one Variant's Hot Water Systems.

    A Variant holds one hot water installation: PHX keeps one device per tank or heater
    identifier and one pipe per Trunk or recirculation pipe identifier. Two different ones
    under one identifier would silently become whichever PHX read first. A tank or heater
    may serve two systems (shared plant: one device). A Trunk or recirculation pipe belongs
    to one system, since its fixture pipes are that system's tap points: one listed by two
    systems would be built once but counted in both systems' taps.

    Arguments:
    ----------
        * _hb_rooms (Sequence[room.Room]): The HB Rooms of one certified Variant.
    """
    first: dict[str, tuple[str, Any, PhHotWaterSystem]] = {}
    for system in distinct_hot_water_systems(_hot_water_sources(_hb_rooms)):
        for kind, child in _variant_children(system):
            kind_0, child_0, system_0 = first.setdefault(child.identifier, (kind, child, system))
            if kind_0 == kind and child_0.to_dict() == child.to_dict():
                if system_0 is system or kind in ("tank", "heater"):
                    continue
                raise ValueError(
                    f"The {kind} '{child.display_name}' ({child.identifier}) is listed by Hot Water Systems "
                    f"'{system_0.display_name}' and '{system.display_name}'. A pipe belongs to one system, whose "
                    "taps it serves: give each system its own pipes."
                )
            raise ValueError(
                f"The {kind_0} '{child_0.display_name}' of Hot Water System '{system_0.display_name}' and the "
                f"{kind} '{child.display_name}' of Hot Water System '{system.display_name}' differ but share the "
                f"identifier '{child.identifier}'. PHX keeps one device or pipe per identifier: give each its own."
            )


def _distribution(_system: PhHotWaterSystem) -> bool:
    """True if the system has drawn piping, tap points or an explicit Individual Pipes length."""
    explicit_length = getattr(_system.piping_method, "length_m", None)  # -- An explicit 0 is a length too
    return bool(_system.distribution_piping or _system.recirc_piping or _system.number_tap_points) or (
        explicit_length is not None
    )


def check_hot_water_accounting(_certified_room_groups: Iterable[Sequence[room.Room]]) -> None:
    """Refuse hot water piping or tap points that would be counted in two certified Variants.

    Each certified Building Segment becomes one Variant, which gets every Hot Water System
    serving its HB Rooms. A system with only tanks and heaters (plant) may serve two certified
    segments: each Variant models that plant serving its own demand. Its distribution and
    recirculation piping (drawn, or an explicit Individual Pipes length) and its tap points are
    one installation that each Variant would count in full, so a system with any of them may
    serve the HB Rooms of one certified segment only. So may a pipe, whichever systems list it.

    Arguments:
    ----------
        * _certified_room_groups (Iterable[Sequence[room.Room]]): The HB Rooms of each
            certified Building Segment.
    """
    owners: dict[str, Any] = {}
    pipe_owners: dict[str, Any] = {}
    for room_group in _certified_room_groups:
        segment = room_group[0].properties.ph.ph_bldg_segment
        for _, system in _hot_water_sources(room_group):
            if not system or not _distribution(system):
                continue
            owner = owners.setdefault(system.identifier, segment)
            if owner.identifier != segment.identifier:
                raise ValueError(
                    f"Hot Water System '{system.display_name}' ({system.identifier}) serves HB Rooms in two "
                    f"certified Building Segments, '{owner.display_name}' ({owner.identifier}) and "
                    f"'{segment.display_name}' ({segment.identifier}), and its piping and tap points would be "
                    "counted in both. Give each building its own Hot Water System, or serve both segments from "
                    "a system with only tanks and heaters."
                )
            for pipe in [*system.distribution_piping, *system.recirc_piping]:
                pipe_owner = pipe_owners.setdefault(pipe.identifier, segment)
                if pipe_owner.identifier != segment.identifier:
                    raise ValueError(
                        f"The pipe '{pipe.display_name}' ({pipe.identifier}) serves HB Rooms in two certified "
                        f"Building Segments, '{pipe_owner.display_name}' and '{segment.display_name}', and would "
                        "be counted in both. Give each building its own pipes."
                    )


# -- Storage ------------------------------------------------------------------


def build_phx_hw_tank(_ph_hvac_tank: hot_water_devices.PhHvacHotWaterTank) -> hvac.PhxHotWaterTank:
    """Returns a new PHX Hot-Water Tank based on the Honeybee-PH-HVAC Hot Water Tank input.

    Arguments:
    ----------
        * _ph_hvac_tank: The Honeybee-PH-HVAC Hot-Water tank to use as the source.

    Returns:
    --------
        * The new PHX-Hot-Water-Tank.
    """

    phx_tank = hvac.PhxHotWaterTank()

    phx_tank.identifier = _ph_hvac_tank.identifier  # -- The source's: the same tank on every conversion
    phx_tank.display_name = _ph_hvac_tank.display_name
    phx_tank.quantity = _ph_hvac_tank.quantity

    phx_tank.params.tank_type = PhxHotWaterTankType.from_hbph_type(_ph_hvac_tank.tank_type)
    phx_tank.params.in_conditioned_space = _ph_hvac_tank.in_conditioned_space

    phx_tank.params.solar_connection = _ph_hvac_tank.solar_connection
    phx_tank.params.solar_losses = _ph_hvac_tank.solar_losses

    phx_tank.params.storage_capacity = _ph_hvac_tank.storage_capacity
    phx_tank.params.storage_loss_rate = _ph_hvac_tank.storage_loss_rate

    phx_tank.params.standby_losses = _ph_hvac_tank.standby_losses
    phx_tank.params.standby_fraction = _ph_hvac_tank.standby_fraction

    phx_tank.params.room_temp = _ph_hvac_tank.room_temp
    phx_tank.params.water_temp = _ph_hvac_tank.water_temp

    return phx_tank


def build_phx_hw_storage(_ph_hvac_tank: hot_water_devices.PhHvacHotWaterTank) -> hvac.PhxHotWaterTank:
    """Returns a new PHX Hot-Water Storage Tank based on the Honeybee-PH-HVAC Hot Water Tank input.

    Arguments:
    ----------
        * _ph_hvac_tank: The Honeybee-PH-HVAC Hot-Water tank to use as the source.

    Returns:
    --------
        * The new Water Storage Tank.
    """

    phx_storage_tank = build_phx_hw_tank(_ph_hvac_tank)

    return phx_storage_tank


# -- Heaters ------------------------------------------------------------------


def build_phx_hw_heater(
    _ph_hvac_heater: hot_water_devices.PhHvacHotWaterHeater,
) -> hvac.AnyPhxHotWaterHeater:
    """Returns a new PHX Hot-Water Heater based on the Honeybee-PH-HVAC Hot Water Heater input.

    Arguments:
    ----------
        * _ph_hvac_heater: The Honeybee-PH-HVAC Hot-Water heater to use as the source for the PHX Heater.

    Returns:
    --------
        * The new PHX-Hot-Water-Heater.
    """

    # -- Get the right constructor based on the type of Honeybee-PH-HVAC heater
    heaters = {
        "PhHvacHotWaterHeaterElectric": hvac.PhxHeaterElectric,
        "PhHvacHotWaterHeaterBoiler": hvac.PhxHeaterBoilerFossil,
        "PhHvacHotWaterHeaterBoilerWood": hvac.PhxHeaterBoilerWood,
        "PhHvacHotWaterHeaterDistrict": hvac.PhxHeaterDistrictHeat,
        "PhHvacHotWaterHeaterHeatPump_Annual": hvac.PhxHeatPumpAnnual,
        "PhHvacHotWaterHeaterHeatPump_Monthly": hvac.PhxHeatPumpMonthly,
        "PhHvacHotWaterHeaterHeatPump_Inside": hvac.PhxHeatPumpHotWater,
        "PhHvacHotWaterHeaterUserDefined": hvac.PhxHeaterUserDefined,
    }

    # -- Build the basic heater and set basic data
    heater_class = heaters[_ph_hvac_heater.__class__.__name__]
    phx_hw_heater = heater_class()
    phx_hw_heater.display_name = _ph_hvac_heater.display_name

    # -- Pull out all the detailed data which varies depending on the 'type'
    for attr_name in vars(phx_hw_heater):
        try:
            if attr_name.startswith("_"):
                attr_name = attr_name[1:]
            setattr(phx_hw_heater, attr_name, getattr(_ph_hvac_heater, attr_name))
        except AttributeError:
            pass

    for attr_name in vars(phx_hw_heater.params):
        try:
            if attr_name.startswith("_"):
                attr_name = attr_name[1:]
            setattr(phx_hw_heater.params, attr_name, getattr(_ph_hvac_heater, attr_name))
        except AttributeError:
            pass

    phx_hw_heater.usage_profile.dhw_heating = True
    phx_hw_heater.usage_profile.dhw_heating_percent = _ph_hvac_heater.percent_coverage

    return phx_hw_heater


# -- Piping -------------------------------------------------------------------


def build_phx_pipe_element(_ph_hvac_pipe: hot_water_piping.PhHvacPipeElement) -> hvac.PhxPipeElement:
    """Create single PHX-PipeElement based on an input Honeybee-PH-HVAC PipeElement.

    Arguments:
    ----------
        * _ph_hvac_pipe: The Honeybee-PH-HVAC Pipe to use as the source.

    Returns:
    --------
        * The new PHX Pipe Element created.
    """

    phx_pipe = piping.PhxPipeElement(_ph_hvac_pipe.identifier, _ph_hvac_pipe.display_name)
    for segment in _ph_hvac_pipe.segments:
        phx_pipe.add_segment(
            piping.PhxPipeSegment(
                segment.identifier,
                segment.display_name,
                _lbt_line_to_phx(segment.geometry),
                PhxHotWaterPipingMaterial(segment.material.number),
                segment.diameter_m,
                segment.insulation_thickness_m,
                segment.insulation_conductivity,
                segment.insulation_reflective,
                PhxHowWaterPipingInsulationQuality(segment.insulation_quality.number),
                segment.daily_period,
                segment.water_temp_c,
            )
        )

    return phx_pipe


def build_phx_branch_pipe(_ph_hvac_branch: hot_water_piping.PhHvacPipeBranch) -> hvac.PhxPipeBranch:
    """Create new PHX-Branch-Pipe based on an input Honeybee-PH-HVAC Branch-Pipe.

    Arguments:
    ----------
        * _ph_hvac_branch: The Honeybee-PH-HVAC Branch-Pipe to use as the source.

    Returns:
    --------
        * The new PHX-Branch created.
    """

    phx_pipe_branch = piping.PhxPipeBranch(_ph_hvac_branch.identifier, _ph_hvac_branch.display_name)
    for segment in _ph_hvac_branch.segments:
        phx_pipe_branch.pipe_element.add_segment(
            piping.PhxPipeSegment(
                segment.identifier,
                segment.display_name,
                _lbt_line_to_phx(segment.geometry),
                PhxHotWaterPipingMaterial(segment.material.number),
                segment.diameter_m,
                segment.insulation_thickness_m,
                segment.insulation_conductivity,
                segment.insulation_reflective,
                PhxHowWaterPipingInsulationQuality(segment.insulation_quality.number),
                segment.daily_period,
                segment.water_temp_c,
            )
        )

    for fixture in _ph_hvac_branch.fixtures:
        phx_pipe_branch.add_fixture(build_phx_pipe_element(fixture))

    return phx_pipe_branch


def build_phx_trunk_pipe(_ph_hvac_trunk: hot_water_piping.PhHvacPipeTrunk) -> hvac.PhxPipeTrunk:
    """Create new PHX-Trunk based on an input Honeybee-PH-HVAC Trunk-Pipe.

    Arguments:
    ----------
        * _ph_hvac_trunk: The Honeybee-PH-HVAC Trunk-Pipe to use as the source.

    Returns:
    --------
        * The new PHX-Trunk created.
    """

    phx_pipe_trunk = piping.PhxPipeTrunk(_ph_hvac_trunk.identifier, _ph_hvac_trunk.display_name)
    phx_pipe_trunk.multiplier = _ph_hvac_trunk.multiplier
    phx_pipe_trunk.demand_recirculation = _ph_hvac_trunk.demand_recirculation
    phx_pipe_trunk.pipe_element.display_name = f"{_ph_hvac_trunk.display_name}-PIPE"
    for segment in _ph_hvac_trunk.segments:
        phx_pipe_trunk.pipe_element.add_segment(
            piping.PhxPipeSegment(
                segment.identifier,
                segment.display_name,
                _lbt_line_to_phx(segment.geometry),
                PhxHotWaterPipingMaterial(segment.material.number),
                segment.diameter_m,
                segment.insulation_thickness_m,
                segment.insulation_conductivity,
                segment.insulation_reflective,
                PhxHowWaterPipingInsulationQuality(segment.insulation_quality.number),
                segment.daily_period,
                segment.water_temp_c,
            )
        )

    for branch in _ph_hvac_trunk.branches:
        phx_pipe_trunk.add_branch(build_phx_branch_pipe(branch))

    return phx_pipe_trunk
