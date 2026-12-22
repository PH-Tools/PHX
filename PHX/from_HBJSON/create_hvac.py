# -*- Python Version: 3.10 -*-

"""Functions to create PHX-HVAC objects from Honeybee-Energy-PH HVAC"""

import logging
from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import Any, TypeVar

from honeybee import room
from honeybee_phhvac import _base, ducting, heat_pumps, heating, supportive_device, ventilation
from honeybee_phhvac.properties.room import RoomPhHvacProperties
from honeybee_phhvac.renewable_devices import PhPhotovoltaicDevice, PhRenewableEnergyDevice
from ladybug_geometry.geometry3d.polyline import LineSegment3D

from PHX.model import hvac
from PHX.model.enums.hvac import PhxFuelType, PhxSupportiveDeviceType, PhxVentDuctType
from PHX.model.geometry import PhxLineSegment, PhxVertix
from PHX.model.hvac.heat_pumps import AnyPhxHeatPump
from PHX.model.hvac.heating import AnyPhxHeater, AnyPhxHeaterBoiler
from PHX.model.hvac.renewable_devices import AnyRenewableDevice, PhxDevicePhotovoltaic
from PHX.model.hvac.ventilation import AnyPhxVentilation

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=AnyPhxVentilation | AnyPhxHeater | AnyPhxHeatPump)

# -- Fractions that make up a whole may add up to just over 1 (20 x 0.05)
_COVERAGE_TOLERANCE = 1e-6


def _transfer_attributes(_hbeph_obj: _base._PhHVACBase, _phx_obj: T) -> T:
    """Copy the common attributes from a Honeybee-Energy-PH obj to a PHX-object

    Arguments:
    ---------
        * _hbeph_obj (_base._PhHVACBase): A Honeybee-Energy-PH HVAC Object.
        * _phx_obj (mech_equip.PhxMechanicalEquipment): A PHX-Mechanical
            Equipment object.

    Returns:
    --------
        * (mech_equip.PhxMechanicalEquipment): The input PHX Mechanical Equipment
            object, with its attribute values set to match the Honeybee-PH object.
    """

    # -- Copy the base scope attributes from HB->PHX
    hb_attrs = {attr_name for attr_name in dir(_hbeph_obj) if not attr_name.startswith("_")}
    phx_base_attrs = {attr_name for attr_name in dir(_phx_obj) if not attr_name.startswith("_")}

    for attr_nm in hb_attrs.intersection(phx_base_attrs):
        setattr(_phx_obj, attr_nm, getattr(_hbeph_obj, attr_nm))

    # -- Also copy attrs to PHX.params for objects which have them
    if _phx_obj.params:
        phx_params_attrs = {attr_name for attr_name in dir(_phx_obj.params) if not attr_name.startswith("_")}
        for attr_nm in hb_attrs.intersection(phx_params_attrs):
            setattr(_phx_obj.params, attr_nm, getattr(_hbeph_obj, attr_nm))

    return _phx_obj


# -----------------------------------------------------------------------------
# -- Ventilation


def _default_ventilator_name(_hr: float, _mr: float) -> str:
    """Return a Ventilation Unit name

    Arguments:
    ----------
        * _hr (float): The Heat Recovery efficiency of the unit.
        * _mr (float): The Moisture Recovery efficiency of the unit.
    Returns:
    --------
        * (str)
    """
    return f"Ventilator: {_hr*100 :0.0f}%-HR, {_mr*100 :0.0f}%-MR"


def _mechanical_devices(_hb_room: room.Room) -> Iterator[tuple[str, Any]]:
    """Yield (category, source object) for each HVAC object of the HB Room that PHX keys by identifier."""
    ph_hvac = getattr(_hb_room.properties, "ph_hvac", None)
    if ph_hvac is None:
        return
    if ph_hvac.ventilation_system:
        yield "Ventilation System", ph_hvac.ventilation_system
    for system in ph_hvac.heating_systems:
        yield "Heating System", system
    for system in ph_hvac.heat_pump_systems:
        yield "Heat Pump System", system
    if ph_hvac.hot_water_system:
        for tank in ph_hvac.hot_water_system.tanks:
            if tank:
                yield "Hot Water Tank", tank
        for heater in ph_hvac.hot_water_system.heaters:
            if heater:
                yield "Hot Water Heater", heater


def check_mechanical_device_keys(_hb_rooms: Iterable[room.Room]) -> None:
    """Refuse HVAC objects of different categories that share an identifier.

    PHX stores Ventilation Systems, Heating and Heat Pump Systems, and Hot Water tanks
    and heaters in one device collection keyed by the source identifier, so one would
    silently replace the other. Raise ValueError naming both objects and their HB Rooms.

    Arguments:
    ----------
        * _hb_rooms (Iterable[room.Room]): The HB Rooms of one certified Variant.
    """
    first_use: dict[str, tuple[str, Any, room.Room]] = {}
    for hb_room in _hb_rooms:
        for category, device in _mechanical_devices(hb_room):
            first = first_use.setdefault(device.identifier, (category, device, hb_room))
            if first[0] != category:
                raise ValueError(
                    f"The {first[0]} '{first[1].display_name}' on HB Room '{first[2].display_name}' and the "
                    f"{category} '{device.display_name}' on HB Room '{hb_room.display_name}' share the "
                    f"identifier '{device.identifier}'. PHX keys every mechanical device by its identifier: "
                    "give each its own."
                )


def _conditioning_uses(_hb_room: room.Room) -> Iterator[tuple[str, str, _base._PhHVACBase, Any]]:
    """Yield (load, category, system, coverage) for each heating and cooling use of an HB Room's systems."""
    ph_hvac = getattr(_hb_room.properties, "ph_hvac", None)
    if ph_hvac is None:
        return
    for heater in sorted(ph_hvac.heating_systems):
        yield "heating", "Heating System", heater, heater.percent_coverage
    for heat_pump in sorted(ph_hvac.heat_pump_systems):
        yield "heating", "Heat Pump System", heat_pump, heat_pump.percent_coverage
        if hbph_heat_pump_has_cooling(heat_pump):
            yield "cooling", "Heat Pump System", heat_pump, heat_pump.cooling_params.percent_coverage


def check_conditioning_coverage(_hb_rooms: Sequence[room.Room]) -> None:
    """Refuse a Heating or Heat Pump System whose coverage is not a fraction of the building's load (0 to 1).

    Coverage is not an amount of energy, so a central heater or heat pump may serve two certified
    Building Segments: each Variant applies the fraction to its own heating or cooling load.

    Systems that together cover more than the whole load are reported with a warning, not refused:
    every system covers 100% until told otherwise, so many working models would stop.

    Arguments:
    ----------
        * _hb_rooms (Sequence[room.Room]): The HB Rooms of one certified Variant.
    """
    uses: dict[str, dict[str, tuple[str, float]]] = {"heating": {}, "cooling": {}}
    for hb_room in _hb_rooms:
        for load, category, system, coverage in _conditioning_uses(hb_room):
            is_number = isinstance(coverage, (int, float)) and not isinstance(coverage, bool)
            if not is_number or not 0 <= coverage <= 1 + _COVERAGE_TOLERANCE:
                raise ValueError(
                    f"{category} '{system.display_name}' ({system.identifier}) on HB Room "
                    f"'{hb_room.display_name}' covers {coverage!r} of the building's {load} load. "
                    "Its coverage must be a fraction from 0 to 1 (0.6 for 60%)."
                )
            uses[load][system.identifier] = (system.display_name, coverage)

    for load, systems in uses.items():
        total = sum(coverage for _, coverage in systems.values())
        if total > 1 + _COVERAGE_TOLERANCE:
            logger.warning(
                f"The systems serving Building Segment '{_hb_rooms[0].properties.ph.ph_bldg_segment.display_name}' "
                f"cover {total * 100:.4g}% of its {load} load: "
                + ", ".join(f"'{name}' {coverage * 100:.4g}%" for name, coverage in systems.values())
                + ". Set each system's coverage so that together they cover 100% or less."
            )


def check_ventilation_accounting(_certified_room_groups: Iterable[Sequence[room.Room]]) -> None:
    """Refuse a Ventilation System whose ducts would be counted in two certified Variants.

    Each certified Building Segment becomes one Variant, which gets every Ventilation
    System serving its HB Rooms. A system serving two certified segments is a central
    plant: each Variant models the Ventilator serving only its own PH Spaces' airflow,
    so the unit itself is shared out by service. Its ducts are one physical installation
    whose heat losses each Variant would count in full, so a system with ducts may serve
    the HB Rooms of one certified segment only.

    Arguments:
    ----------
        * _certified_room_groups (Iterable[Sequence[room.Room]]): The HB Rooms of each
            certified Building Segment.
    """
    owners: dict[str, Any] = {}
    for room_group in _certified_room_groups:
        segment = room_group[0].properties.ph.ph_bldg_segment
        for hb_room in room_group:
            ph_hvac = getattr(hb_room.properties, "ph_hvac", None)
            system = ph_hvac.ventilation_system if ph_hvac else None
            if not system or not (system.supply_ducting or system.exhaust_ducting):
                continue
            owner = owners.setdefault(system.identifier, segment)
            if owner.identifier != segment.identifier:
                raise ValueError(
                    f"Ventilation System '{system.display_name}' ({system.identifier}) serves HB Rooms in two "
                    f"certified Building Segments, '{owner.display_name}' ({owner.identifier}) and "
                    f"'{segment.display_name}' ({segment.identifier}), and its ducts would be counted in both. "
                    "Give each building its own Ventilation System with its own ducts, or serve both "
                    "segments from a system without ducts."
                )


def _check_devices_serve_one_certified_segment(
    _certified_room_groups: Iterable[Sequence[room.Room]],
    _devices_of: Callable[[RoomPhHvacProperties], Iterable[Any]],
    _consequence: str,
    _remedy: str,
) -> None:
    """Refuse a device that serves HB Rooms in two certified Building Segments.

    Each certified Building Segment becomes one Variant, which gets every device serving its HB
    Rooms, with the device's whole annual energy or airflow. A device is one physical installation, so it may
    serve the HB Rooms of one certified segment only. HB Rooms outside certification (a neighbor)
    are not counted, so they may share it.

    Arguments:
    ----------
        * _certified_room_groups (Iterable[Sequence[room.Room]]): The HB Rooms of each
            certified Building Segment.
        * _devices_of (Callable[[RoomPhHvacProperties], Iterable[Any]]): Gives the devices an HB
            Room's 'ph_hvac' properties contribute to a Variant.
        * _consequence (str): What each Variant would do with a shared device, for the message.
        * _remedy (str): How to model it instead, for the message.
    """
    owners: dict[str, Any] = {}
    for room_group in _certified_room_groups:
        segment = room_group[0].properties.ph.ph_bldg_segment
        for hb_room in room_group:
            ph_hvac = getattr(hb_room.properties, "ph_hvac", None)
            for device in sorted(_devices_of(ph_hvac)) if ph_hvac else ():
                owner = owners.setdefault(device.identifier, segment)
                if owner.identifier != segment.identifier:
                    raise ValueError(
                        f"{device.KIND} '{device.display_name}' ({device.identifier}) serves HB Rooms in "
                        f"two certified Building Segments, '{owner.display_name}' ({owner.identifier}) and "
                        f"'{segment.display_name}' ({segment.identifier}), and each would {_consequence}. {_remedy}"
                    )


def check_renewable_accounting(_certified_room_groups: Iterable[Sequence[room.Room]]) -> None:
    """Refuse a Renewable Energy Device that two certified Variants would each credit in full."""
    _check_devices_serve_one_certified_segment(
        _certified_room_groups,
        lambda ph_hvac: ph_hvac.renewable_devices,
        "credit its full generation",
        "Assign the array to the HB Rooms of one certified segment, or give each building its own "
        "array with its own share of the generation.",
    )


def check_supportive_accounting(_certified_room_groups: Iterable[Sequence[room.Room]]) -> None:
    """Refuse a Supportive Device whose electricity use two certified Variants would each count in full."""
    _check_devices_serve_one_certified_segment(
        _certified_room_groups,
        lambda ph_hvac: ph_hvac.supportive_devices,
        "count its full electricity use",
        "Assign the device to the HB Rooms of one certified segment, or give each building its own "
        "device with its own share of the operating hours.",
    )


def installed_exhaust_vent_devices(_ph_hvac: RoomPhHvacProperties) -> list[ventilation._ExhaustVentilatorBase]:
    """Return an HB Room's Exhaust Ventilators in identifier order, without those of quantity 0 (they add no exhaust)."""
    return [device for device in sorted(_ph_hvac.exhaust_vent_devices) if device.quantity >= 1]


def check_exhaust_vent_accounting(_certified_room_groups: Iterable[Sequence[room.Room]]) -> None:
    """Refuse an Exhaust Ventilator that two certified Variants would each model in full.

    The rule is the same for every kind. A user-defined record writes the total flow of the device's
    units, so two Variants would exhaust it twice. A range hood or dryer record takes its exhaust from
    the target's usage pattern, but still stands for equipment installed in one building.
    """
    _check_devices_serve_one_certified_segment(
        _certified_room_groups,
        installed_exhaust_vent_devices,
        "model the whole installation",
        "Assign the device to the HB Rooms of one certified segment, or give each building its own "
        "device with its own quantity and flow.",
    )


def validate_ventilation_system_source(_hbeph_vent_sys: ventilation.PhVentilationSystem) -> None:
    """Raise when a source mechanical ventilation system has no real unit."""
    if not _hbeph_vent_sys.ventilation_unit:
        raise ValueError(
            "Cannot convert honeybee-ph ventilation system {!r}: ventilation_unit is required "
            "for a mechanical system.".format(_hbeph_vent_sys.display_name)
        )


def build_phx_ventilator(
    _hbeph_vent_sys: ventilation.PhVentilationSystem,
) -> hvac.PhxDeviceVentilator:
    """Returns a new Fresh-Air Ventilator built from the hb-energy hvac parameters.

    This will look at the Space's Host-Room .properties.energy.hvac for data.

    Arguments:
    ----------
        *_hbeph_vent (ventilation.PhVentilationSystem): The Honeybee-PH Ventilation System
            to build the PHX-Ventilation from.

    Returns:
    --------
        * (mech_equip.Ventilator): The new Passive House Ventilator created.
    """

    validate_ventilation_system_source(_hbeph_vent_sys)

    phx_vent = hvac.PhxDeviceVentilator()
    _id_num = phx_vent.id_num  # preserver so 'transfer_attributes' doesn't kill it...
    phx_vent = _transfer_attributes(_hbeph_vent_sys, phx_vent)
    phx_vent = _transfer_attributes(_hbeph_vent_sys.ventilation_unit, phx_vent)

    # -- Carry the PHPP K12 fresh-air system-type from the hb-ph system (not the unit).
    phx_vent.params.sys_type = _hbeph_vent_sys.sys_type

    # -- Sort out the Display name to use
    if _hbeph_vent_sys.ventilation_unit.display_name == "_unnamed_ventilator_":
        ventilator_name = _default_ventilator_name(
            _hbeph_vent_sys.ventilation_unit.sensible_heat_recovery,
            _hbeph_vent_sys.ventilation_unit.latent_heat_recovery,
        )
    else:
        ventilator_name = _hbeph_vent_sys.ventilation_unit.display_name

    phx_vent.display_name = ventilator_name
    phx_vent.id_num = _id_num

    return phx_vent


def build_phx_duct(_hbph_duct: ducting.PhDuctElement, _vent_unit_id: int) -> hvac.PhxDuctElement:
    """Return a new PHX Ventilation Duct based on an HB-PH Duct.

    Arguments:
    ----------
        * _hbph_duct (ducting.PhDuctElement): The HB-PH DuctElement to use as
            the source.
        * _vent_unit_id (int): The ID-Number of the ventilation unit this duct
            is assigned to.

    Returns:
    --------
        * (hvac.PhxDuctElement)
    """

    phx_duct = hvac.PhxDuctElement(
        _hbph_duct.identifier,
        _hbph_duct.display_name,
        _vent_unit_id,
    )

    phx_duct.duct_type = PhxVentDuctType(
        _hbph_duct.duct_type,
    )

    for hbph_duct_segment in _hbph_duct.segments:
        lbt_geom: LineSegment3D = hbph_duct_segment.geometry
        phx_geom = PhxLineSegment(
            PhxVertix(lbt_geom.p.x, lbt_geom.p.y, lbt_geom.p.z),
            PhxVertix(lbt_geom.p2.x, lbt_geom.p2.y, lbt_geom.p2.z),
        )
        phx_duct.add_segment(
            hvac.PhxDuctSegment(
                hbph_duct_segment.identifier,
                hbph_duct_segment.display_name,
                phx_geom,
                hbph_duct_segment.diameter,
                hbph_duct_segment.height,
                hbph_duct_segment.width,
                hbph_duct_segment.insulation_thickness,
                hbph_duct_segment.insulation_conductivity,
                hbph_duct_segment.insulation_reflective,
            )
        )

    return phx_duct


def _set_exh_vent_identity_quantity_and_flow(
    _phx_exhaust_vent: hvac.AnyPhxExhaustVent,
    _hbeph_exhaust_vent: ventilation._ExhaustVentilatorBase,
) -> None:
    """Copy the HBPH device's identifier, count and the flow rate of one unit onto the PHX device."""
    _phx_exhaust_vent.identifier = _hbeph_exhaust_vent.identifier
    _phx_exhaust_vent.quantity = _hbeph_exhaust_vent.quantity
    _phx_exhaust_vent.params.exhaust_flow_rate_m3h = _hbeph_exhaust_vent.exhaust_flow_rate_m3s * 60 * 60


def build_phx_exh_vent_dryer(
    _hbeph_exhaust_vent: ventilation.ExhaustVentDryer,
) -> hvac.PhxExhaustVentilatorDryer:
    """Create a new PHX Exhaust Vent (Dryer) based on the attributes of an HBPH-Vent Dryer

    Arguments:
    ----------
        * _hbeph_exhaust_vent (ventilation.ExhaustVentDryer): The HBPH Exhaust Vent. Device.

    Returns:
    --------
        * (hvac.PhxExhaustVentilatorDryer): The new PHX Exhaust Vent Device (Dryer)
    """

    obj = hvac.PhxExhaustVentilatorDryer()
    obj.display_name = _hbeph_exhaust_vent.display_name
    _set_exh_vent_identity_quantity_and_flow(obj, _hbeph_exhaust_vent)
    obj.params.annual_runtime_minutes = _hbeph_exhaust_vent.annual_runtime_minutes
    return obj


def build_phx_exh_vent_kitchen_vent(
    _hbeph_exhaust_vent: ventilation.ExhaustVentKitchenHood,
) -> hvac.PhxExhaustVentilatorRangeHood:
    """Create a new PHX Exhaust Vent (Kitchen Hood) based on the attributes of an HBPH-Vent Kitchen Hood

    Arguments:
    ----------
        * _hbeph_exhaust_vent (ventilation.ExhaustVentKitchenHood): The HBPH Exhaust Vent. Device.

    Returns:
    --------
        * (hvac.PhxExhaustVentilatorRangeHood): The new PHX Exhaust Vent Device (Dryer)
    """

    obj = hvac.PhxExhaustVentilatorRangeHood()
    obj.display_name = _hbeph_exhaust_vent.display_name
    _set_exh_vent_identity_quantity_and_flow(obj, _hbeph_exhaust_vent)
    obj.params.annual_runtime_minutes = _hbeph_exhaust_vent.annual_runtime_minutes
    return obj


def build_phx_exh_vent_use_defined(
    _hbeph_exhaust_vent: ventilation.ExhaustVentUserDefined,
) -> hvac.PhxExhaustVentilatorUserDefined:
    """Create a new PHX Exhaust Vent (User Defined) based on the attributes of an HBPH-Vent User Defined

    Arguments:
    ----------
        * _hbeph_exhaust_vent (ventilation.ExhaustVentUserDefined): The HBPH Exhaust Vent. Device.

    Returns:
    --------
        * (hvac.PhxExhaustVentilatorUserDefined): The new PHX Exhaust Vent Device (Dryer)
    """

    obj = hvac.PhxExhaustVentilatorUserDefined()
    obj.display_name = _hbeph_exhaust_vent.display_name
    _set_exh_vent_identity_quantity_and_flow(obj, _hbeph_exhaust_vent)
    # -- A user-defined record's runtime is explicit, so its flow is the total of all its units.
    obj.params.exhaust_flow_rate_m3h = obj.params.exhaust_flow_rate_m3h * _hbeph_exhaust_vent.quantity
    obj.params.annual_runtime_minutes = _hbeph_exhaust_vent.annual_runtime_minutes
    return obj


def build_phx_exhaust_vent_device(
    _hbeph_exhaust_vent: ventilation._ExhaustVentilatorBase,
) -> hvac.AnyPhxExhaustVent:
    """Build a new PHX Exhaust Ventilation Mechanical Device.

    Arguments:
    ----------
        *_hbeph_exhaust_vent (ventilation._ExhaustVentilatorBase): The Honeybee-PH
            Exhaust Ventilation Device to build the PHX-Ventilation Device from.

    Returns:
    --------
        * (mech.AnyPhxExhaustVent): A new PHX Exhaust ventilation device.
    """

    # -- Mapping Honeybee-PH -> PHX types
    phx_device_classes = {
        "ExhaustVentDryer": build_phx_exh_vent_dryer,
        "ExhaustVentKitchenHood": build_phx_exh_vent_kitchen_vent,
        "ExhaustVentUserDefined": build_phx_exh_vent_use_defined,
    }

    # -- Get and build the right device type
    phx_device = phx_device_classes[_hbeph_exhaust_vent.device_class_name](_hbeph_exhaust_vent)
    return phx_device


# -----------------------------------------------------------------------------
# -- Heating


def build_phx_heating_electric(
    _hbeph_heater: heating.PhHeatingSystem,
) -> hvac.PhxHeaterElectric:
    """Return a new PHX electric heater from an HBPH heating system."""
    phx_obj = hvac.PhxHeaterElectric()
    phx_obj = _transfer_attributes(_hbeph_heater, phx_obj)
    phx_obj.usage_profile.space_heating_percent = _hbeph_heater.percent_coverage
    return phx_obj


def _check_boiler_fuel(
    _hbeph_heater: heating.PhHeatingSystem, _phx_boiler: AnyPhxHeaterBoiler, *_allowed: PhxFuelType
) -> None:
    """Refuse a fuel the boiler type does not burn: the WUFI writer picks a boiler's parameters by its fuel."""
    if _phx_boiler.params.fuel not in _allowed:
        raise ValueError(
            f"Heating System '{_hbeph_heater.display_name}' ({_hbeph_heater.identifier}) is a "
            f"{_hbeph_heater.heating_type} burning {_phx_boiler.params.fuel.name}. Its fuel must be "
            f"{' or '.join(fuel.name for fuel in _allowed)}."
        )


def build_phx_heating_fossil_boiler(
    _hbeph_heater: heating.PhHeatingSystem,
) -> hvac.PhxHeaterBoilerFossil:
    """Return a new PHX fossil boiler heater from an HBPH heating system."""
    phx_obj = hvac.PhxHeaterBoilerFossil()
    phx_obj = _transfer_attributes(_hbeph_heater, phx_obj)
    _check_boiler_fuel(_hbeph_heater, phx_obj, PhxFuelType.NATURAL_GAS, PhxFuelType.OIL)
    phx_obj.usage_profile.space_heating_percent = _hbeph_heater.percent_coverage
    return phx_obj


def build_phx_heating_wood_boiler(
    _hbeph_heater: heating.PhHeatingSystem,
) -> hvac.PhxHeaterBoilerWood:
    """Return a new PHX wood boiler heater from an HBPH heating system."""
    phx_obj = hvac.PhxHeaterBoilerWood()
    phx_obj = _transfer_attributes(_hbeph_heater, phx_obj)
    _check_boiler_fuel(_hbeph_heater, phx_obj, PhxFuelType.WOOD_LOG, PhxFuelType.WOOD_PELLET)
    phx_obj.usage_profile.space_heating_percent = _hbeph_heater.percent_coverage
    return phx_obj


def build_phx_heating_district(
    _hbeph_heater: heating.PhHeatingSystem,
) -> hvac.PhxHeaterDistrictHeat:
    """Return a new PHX district heat device from an HBPH heating system."""
    phx_obj = hvac.PhxHeaterDistrictHeat()
    phx_obj = _transfer_attributes(_hbeph_heater, phx_obj)
    phx_obj.usage_profile.space_heating_percent = _hbeph_heater.percent_coverage
    return phx_obj


def build_phx_heating_device(_htg_sys: heating.PhHeatingSystem) -> hvac.PhxHeatingDevice:
    """Returns a new PHX-Heating-Device based on an input Honeybee-PH Heating System."""

    # -- Mapping Honeybee-PH -> PHX types
    phx_heater_classes: dict[str, Callable[[heating.PhHeatingSystem], hvac.PhxHeatingDevice]] = {
        "PhHeatingDirectElectric": build_phx_heating_electric,
        "PhHeatingFossilBoiler": build_phx_heating_fossil_boiler,
        "PhHeatingWoodBoiler": build_phx_heating_wood_boiler,
        "PhHeatingDistrict": build_phx_heating_district,
    }

    # -- Get and build the right heater equipment type
    phx_heater = phx_heater_classes[_htg_sys.heating_type](_htg_sys)
    return phx_heater


def build_phx_heating_sys(_htg_sys: heating.PhHeatingSystem) -> hvac.PhxHeatingDevice:
    """Build a new PHX-Heating-Device Device from a Honeybee-PH Heating System."""

    phx_htg_device = build_phx_heating_device(_htg_sys)

    # TODO: Distribution...

    return phx_htg_device


# -----------------------------------------------------------------------------
# -- Heat Pumps


def hbph_heat_pump_has_cooling(_hbph_heat_pump: heat_pumps.PhHeatPumpSystem) -> bool:
    """Return True if the HBPH heat pump has any cooling mode enabled (vent, recirc, dehumid, or panel)."""
    return any(
        [
            _hbph_heat_pump.cooling_params.ventilation.used,
            _hbph_heat_pump.cooling_params.recirculation.used,
            _hbph_heat_pump.cooling_params.dehumidification.used,
            _hbph_heat_pump.cooling_params.panel.used,
        ]
    )


def build_phx_heat_pump_cooling_params(
    _hbph_heat_pump: heat_pumps.PhHeatPumpSystem,
) -> hvac.PhxCoolingParams:
    """Return a new PHX Cooling Params object based on an input Honeybee-PH Heat-Pump System."""

    new_params_obj = hvac.PhxCoolingParams()

    new_params_obj.ventilation = build_phx_cooling_ventilation_params(_hbph_heat_pump.cooling_params.ventilation)
    new_params_obj.recirculation = build_phx_cooling_recirculation_params(_hbph_heat_pump.cooling_params.recirculation)
    new_params_obj.dehumidification = build_phx_cooling_dehumidification_params(
        _hbph_heat_pump.cooling_params.dehumidification
    )
    new_params_obj.panel = build_phx_cooling_panel_params(_hbph_heat_pump.cooling_params.panel)

    return new_params_obj


def build_phx_heating_hp_annual(
    _hbph_heat_pump: heat_pumps.PhHeatPumpSystem,
) -> hvac.PhxHeatPumpAnnual:
    """Returns a new Annual PHX-Heat-Pump-Device based on an input Honeybee-PH Heat-Pump System."""

    phx_obj = hvac.PhxHeatPumpAnnual()
    phx_obj = _transfer_attributes(_hbph_heat_pump, phx_obj)
    phx_obj.usage_profile.space_heating_percent = _hbph_heat_pump.percent_coverage

    if hbph_heat_pump_has_cooling(_hbph_heat_pump):
        phx_obj.usage_profile.cooling_percent = _hbph_heat_pump.cooling_params.percent_coverage
        phx_obj.params_cooling = build_phx_heat_pump_cooling_params(_hbph_heat_pump)

    return phx_obj


def build_phx_heating_hp_monthly(
    _hbph_heat_pump: heat_pumps.PhHeatPumpSystem,
) -> hvac.PhxHeatPumpMonthly:
    """Returns a new Monthly PHX-Heat-Pump-Device based on an input Honeybee-PH Heat-Pump System."""

    phx_obj = hvac.PhxHeatPumpMonthly()
    phx_obj = _transfer_attributes(_hbph_heat_pump, phx_obj)
    phx_obj.usage_profile.space_heating_percent = _hbph_heat_pump.percent_coverage

    if hbph_heat_pump_has_cooling(_hbph_heat_pump):
        phx_obj.usage_profile.cooling_percent = _hbph_heat_pump.cooling_params.percent_coverage
        phx_obj.params_cooling = build_phx_heat_pump_cooling_params(_hbph_heat_pump)

    return phx_obj


def build_phx_heating_hp_combined(
    _hbph_heat_pump: heat_pumps.PhHeatPumpSystem,
) -> hvac.PhxHeatPumpCombined:
    """Returns a new Combined PHX-Heat-Pump-Device based on an input Honeybee-PH Heat-Pump System."""

    phx_obj = hvac.PhxHeatPumpCombined()
    phx_obj = _transfer_attributes(_hbph_heat_pump, phx_obj)
    phx_obj.usage_profile.space_heating_percent = _hbph_heat_pump.percent_coverage

    if hbph_heat_pump_has_cooling(_hbph_heat_pump):
        phx_obj.usage_profile.cooling_percent = _hbph_heat_pump.cooling_params.percent_coverage
        phx_obj.params_cooling = build_phx_heat_pump_cooling_params(_hbph_heat_pump)

    return phx_obj


def build_phx_heat_pump_device(
    _hbph_heat_pump: heat_pumps.PhHeatPumpSystem,
) -> hvac.PhxHeatPumpDevice:
    """Returns a new PHX-He"at-Pump-Device based on an input Honeybee-PH Heat-Pump System."""

    # -- Mapping Honeybee-PH -> PHX types
    phx_heat_pump_classes: dict[str, Callable[[heat_pumps.PhHeatPumpSystem], hvac.PhxHeatPumpDevice]] = {
        "PhHeatPumpAnnual": build_phx_heating_hp_annual,
        "PhHeatPumpRatedMonthly": build_phx_heating_hp_monthly,
        "PhHeatPumpCombined": build_phx_heating_hp_combined,
    }

    # -- Get and build the right heater equipment type
    phx_heat_pump = phx_heat_pump_classes[_hbph_heat_pump.heat_pump_class_name](_hbph_heat_pump)
    return phx_heat_pump


def build_phx_heat_pump_sys(
    _hbph_heat_pump: heat_pumps.PhHeatPumpSystem,
) -> hvac.PhxHeatPumpDevice:
    """Build a new PHX-Heat-Pump-Device Device from a Honeybee-PH Heat-Pump System."""

    phx_htg_device = build_phx_heat_pump_device(_hbph_heat_pump)

    return phx_htg_device


# -----------------------------------------------------------------------------
# --- Cooling Parameters for Heat Pumps


def _transfer_cooling_attributes(_hbph_params, _phx_params):
    """Copy the common attributes from a Honeybee-PH Cooling-Params obj to a PHX-Cooling-Params object"""
    # -- Copy the base scope attributes from HBPH->PHX
    hb_attrs = {attr_name for attr_name in dir(_hbph_params) if not attr_name.startswith("_")}
    phx_base_attrs = {attr_name for attr_name in dir(_phx_params) if not attr_name.startswith("_")}

    for attr_nm in hb_attrs.intersection(phx_base_attrs):
        setattr(_phx_params, attr_nm, getattr(_hbph_params, attr_nm))

    return _phx_params


def build_phx_cooling_ventilation_params(
    _hbph_cooling_params: heat_pumps.PhHeatPumpCoolingParams_Ventilation,
) -> hvac.PhxCoolingVentilationParams:
    """Build a new PHX Cooling Ventilation Params object from a Honeybee-PH Cooling Ventilation Params object."""

    phx_obj = hvac.PhxCoolingVentilationParams()
    phx_obj = _transfer_cooling_attributes(_hbph_cooling_params, phx_obj)
    return phx_obj


def build_phx_cooling_recirculation_params(
    _hbph_cooling_params: heat_pumps.PhHeatPumpCoolingParams_Recirculation,
) -> hvac.PhxCoolingRecirculationParams:
    """Build a new PHX-Cooling-Recirculation-Params object from a Honeybee-PH Cooling-Params object."""

    phx_obj = hvac.PhxCoolingRecirculationParams()
    phx_obj = _transfer_cooling_attributes(_hbph_cooling_params, phx_obj)
    return phx_obj


def build_phx_cooling_dehumidification_params(
    _hbph_cooling_params: heat_pumps.PhHeatPumpCoolingParams_Dehumidification,
) -> hvac.PhxCoolingDehumidificationParams:
    """Build a new PHX-Cooling-Dehumidification-Params object from a Honeybee-PH Cooling-Params object."""

    phx_obj = hvac.PhxCoolingDehumidificationParams()
    phx_obj = _transfer_cooling_attributes(_hbph_cooling_params, phx_obj)
    return phx_obj


def build_phx_cooling_panel_params(
    _hbph_cooling_params: heat_pumps.PhHeatPumpCoolingParams_Panel,
) -> hvac.PhxCoolingPanelParams:
    """Build a new PHX-Cooling-Panel-Params object from a Honeybee-PH Cooling-Params object."""

    phx_obj = hvac.PhxCoolingPanelParams()
    phx_obj = _transfer_cooling_attributes(_hbph_cooling_params, phx_obj)
    return phx_obj


# -----------------------------------------------------------------------------
# --- Supportive Devices


def build_phx_supportive_device(
    _hbph_supportive_device: supportive_device.PhSupportiveDevice,
) -> hvac.PhxSupportiveDevice:
    """Build a new PhxSupportiveDevice Device based on a HBPH PhSupportiveDevice."""
    phx_device = hvac.PhxSupportiveDevice()

    # -- basics
    phx_device.identifier = _hbph_supportive_device.identifier
    phx_device.display_name = _hbph_supportive_device.display_name
    phx_device.device_type = PhxSupportiveDeviceType(_hbph_supportive_device.device_type)
    phx_device.quantity = _hbph_supportive_device.quantity

    # -- params
    phx_device.params.in_conditioned_space = _hbph_supportive_device.in_conditioned_space
    phx_device.params.norm_energy_demand_W = _hbph_supportive_device.norm_energy_demand_W
    phx_device.params.annual_period_operation_khrs = _hbph_supportive_device.annual_period_operation_khrs
    phx_device.params.ihg_utilization_factor = _hbph_supportive_device.ihg_utilization_factor
    phx_device.params.ihg_usage_profile = _hbph_supportive_device.ihg_usage_profile

    return phx_device


# -----------------------------------------------------------------------------
# -- Renewable Devices


def build_phx_photovoltaic_device(_hbph_d: PhPhotovoltaicDevice) -> PhxDevicePhotovoltaic:
    """Build a new PhxPhotovoltaicDevice Device from a Honeybee-PH Photovoltaic Device."""
    d = PhxDevicePhotovoltaic()
    d.identifier = _hbph_d.identifier
    d.display_name = _hbph_d.display_name
    d.params.photovoltaic_renewable_energy = _hbph_d.photovoltaic_renewable_energy
    d.params.onsite_utilization_factor = _hbph_d.utilization_factor
    d.params.array_size = _hbph_d.array_size
    d.params.location_type = _hbph_d.location_type
    d.params.onsite_utilization_type = _hbph_d.onsite_utilization_type
    d.params.utilization_type = _hbph_d.offsite_utilization_type
    return d


def build_phx_renewable_device(_device: PhRenewableEnergyDevice) -> AnyRenewableDevice:
    """Build a new PHX-Renewable-Device Device from a Honeybee-PH Renewable-Device."""
    # -- Mapping Honeybee-PH -> PHX types
    phx_renewable_classes = {
        "PhPhotovoltaicDevice": build_phx_photovoltaic_device,
    }

    # -- Get and build the right heater equipment type
    phx_device = phx_renewable_classes[_device.device_typename](_device)  # type: ignore
    return phx_device
