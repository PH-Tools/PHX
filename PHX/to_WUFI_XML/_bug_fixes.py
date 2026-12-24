# -*- Python Version: 3.10 -*-

"""Apply bug-fixes to the WUFI-XML."""

import logging

from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.cooling_params import PhxCoolingParams
from PHX.model.hvac.heat_pumps import PhxHeatPumpAnnual
from PHX.model.project import PhxProject

logger = logging.getLogger(__name__)


def _warn_of_large_supply_air_cooling(_phx_project: PhxProject) -> None:
    """Name each system with 200 kW or more of supply-air cooling, as WUFI-Passive will store it.

    WUFI-Passive limits supply-air and recirculation cooling separately. Supply-air cooling is not split,
    because it depends on the airflow of its own system. Phius asks for all cooling to be modeled as
    recirculation cooling (2024 Guidebook, 1.4.4.13).
    """
    for phx_variant in _phx_project.variants:
        for collection in phx_variant.mech_collections:
            supply_air = collection.combined_cooling_params.ventilation
            # -- An HBJSON may hold the capacity as text, which the XML writer accepts
            if not supply_air.used or (capacity := float(supply_air.capacity)) < 200.0:
                continue
            # -- Converted systems all have the same default name, so name their devices too
            devices = [d.display_name for d in collection.cooling_devices if d.params_cooling.ventilation.used]
            logger.warning(
                f"Mechanical System '{collection.display_name}' of Variant '{phx_variant.name}' has "
                f"{capacity:.1f} kW of supply-air cooling, from: "
                + ", ".join(f"'{name}'" for name in devices)
                + ". WUFI-Passive limits the supply-air cooling of one system to 200 kW, and PHX does not split it. "
                "Model it as recirculation cooling, which PHX splits across several systems."
            )


def split_cooling_into_multiple_systems(_phx_project: PhxProject) -> PhxProject:
    """Split each PhxVariant's recirculation cooling across more systems when it is 200 kW or more in total.

    WUFI-Passive v3.x has a bug where any single Ideal-Air-System's cooling capacity may not be > 200 kW.
    The systems which cool by recirculation are re-sized, and new ones added, all of one size. Together
    they keep the capacity, airflow and (up to 100%) the cooling coverage of the original systems, and
    dehumidify only if the originals do. Heat pumps with no recirculation cooling keep their size and coverage.

    A system's capacity is the sum of its heat pumps (`PhxMechanicalSystemCollection.combined_cooling_params`),
    so the heat pumps of one system divide that system's share between them.

    Supply-air cooling is not split. A system with 200 kW or more of it is reported in a warning.
    """
    for phx_variant in _phx_project.variants:
        collections = [c for c in phx_variant.mech_collections if c.combined_cooling_params.recirculation.used]
        systems = [
            [device for device in collection.cooling_devices if device.params_cooling.recirculation.used]
            for collection in collections
        ]
        existing = [device for devices in systems for device in devices]
        coverages = [device.usage_profile.cooling_percent for device in existing]
        combined = PhxCoolingParams.combined(zip((device.params_cooling for device in existing), coverages))
        recirculation, dehumidification = combined.recirculation, combined.dehumidification
        if not existing or recirculation.capacity < 200.0:
            continue

        # -- The existing systems are re-sized alongside the new ones, so the capacity,
        # -- airflow and coverage divide over every system the variant ends up with.
        number_of_new_systems = int(recirculation.capacity / 200.0)
        number_of_systems = len(systems) + number_of_new_systems
        target_capacity = recirculation.capacity / number_of_systems
        target_airflow = recirculation.flow_rate_m3_hr / number_of_systems
        target_coverage = min(sum(coverages), 1.0) / number_of_systems
        min_coil_temp = min(12.0, recirculation.min_coil_temp)

        # -- The coverages which weight the COPs are about to change, so first give the devices the COP they
        # -- have together now. Supply-air and panel cooling stay in their own system. If the new systems
        # -- dehumidify, that is spread over all the systems, so it is the same in every one of them.
        if dehumidification.used:
            dehumidification = PhxCoolingParams.combined(
                (device.params_cooling, device.usage_profile.cooling_percent)
                for collection in collections
                for device in collection.cooling_devices
            ).dehumidification
        for collection in collections:
            before = collection.combined_cooling_params
            for device in collection.cooling_devices:
                if dehumidification.used and device.params_cooling.dehumidification.used:
                    device.params_cooling.dehumidification.annual_COP = dehumidification.annual_COP
                    device.params_cooling.dehumidification.useful_heat_loss = dehumidification.useful_heat_loss
                if device.params_cooling.ventilation.used:
                    device.params_cooling.ventilation.annual_COP = before.ventilation.annual_COP
                if device.params_cooling.panel.used:
                    device.params_cooling.panel.annual_COP = before.panel.annual_COP

        # ---------------------------------------------------------------------
        # -- Add each of the new cooling systems needed. This runs after the conversion
        # -- has returned, so the new objects must join the project's identity regime
        # -- explicitly -- see PhxProject.identity_scope.
        with _phx_project.identity_scope(owner=phx_variant.id_num):
            for i in range(number_of_new_systems):
                new_collection = PhxMechanicalSystemCollection()
                new_collection.display_name = f"Cooling System [{i + 2}]"

                # -- Build the new Heat Pump for cooling only
                new_heat_pump = PhxHeatPumpAnnual()
                new_heat_pump.display_name = f"Cooling System [{i + 2}]"
                new_heat_pump.params_cooling.recirculation.used = True
                new_heat_pump.params_cooling.recirculation.single_speed = recirculation.single_speed
                new_heat_pump.params_cooling.recirculation.flow_rate_variable = recirculation.flow_rate_variable
                new_heat_pump.params_cooling.dehumidification.used = dehumidification.used
                new_heat_pump.params_cooling.dehumidification.annual_COP = dehumidification.annual_COP
                new_heat_pump.params_cooling.dehumidification.useful_heat_loss = (
                    dehumidification.used and dehumidification.useful_heat_loss
                )
                systems.append([new_heat_pump])

                # -- Add the new heat-pump to the mech-collection and to the variant
                new_collection.add_new_mech_device(new_heat_pump.identifier, new_heat_pump)
                phx_variant.add_mechanical_collection(new_collection)

        # ---------------------------------------------------------------------
        # -- Size every system, existing and new, the same
        for devices in systems:
            for device in devices:
                device.usage_profile.cooling_percent = target_coverage / len(devices)
                device.params_cooling.recirculation.capacity = target_capacity / len(devices)
                device.params_cooling.recirculation.flow_rate_m3_hr = target_airflow / len(devices)
                device.params_cooling.recirculation.annual_COP = recirculation.annual_COP
                device.params_cooling.recirculation.min_coil_temp = min_coil_temp

    _warn_of_large_supply_air_cooling(_phx_project)
    return _phx_project
