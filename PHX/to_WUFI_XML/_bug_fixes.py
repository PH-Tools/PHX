# -*- Python Version: 3.10 -*-

"""Apply bug-fixes to the WUFI-XML."""

from PHX.model.hvac.collection import PhxMechanicalSystemCollection
from PHX.model.hvac.heat_pumps import PhxHeatPumpAnnual
from PHX.model.project import PhxProject


def split_cooling_into_multiple_systems(_phx_project: PhxProject) -> PhxProject:
    """Split each PhxVariant's recirculation cooling across more systems when it is 200 kW or more in total.

    WUFI-Passive v3.x has a bug where any single Ideal-Air-System's cooling capacity may not be > 200 kW.
    The systems which cool by recirculation are re-sized, and new ones added, all of one size. Together
    they keep the capacity, airflow and (up to 100%) the cooling coverage of the original systems, and
    dehumidify only if the originals do. Heat pumps with no recirculation cooling are left as they are.
    """
    for phx_variant in _phx_project.variants:
        existing = [
            device
            for collection in phx_variant.mech_collections
            for device in collection.heat_pump_devices
            if device.usage_profile.cooling and device.params_cooling.recirculation.used
        ]
        recirculation = [device.params_cooling.recirculation for device in existing]
        total_capacity = sum(params.capacity for params in recirculation)
        if total_capacity < 200.0:
            continue

        # -- The existing systems are re-sized alongside the new ones, so the capacity,
        # -- airflow and coverage divide over every system the variant ends up with.
        number_of_new_systems = int(total_capacity / 200.0)
        number_of_systems = len(existing) + number_of_new_systems
        target_capacity = total_capacity / number_of_systems
        target_airflow = sum(params.flow_rate_m3_hr for params in recirculation) / number_of_systems
        target_coverage = min(sum(device.usage_profile.cooling_percent for device in existing), 1.0) / number_of_systems

        # -- COPs are averaged over the *existing* systems, not divided up among the new ones
        target_cop = sum(params.annual_COP for params in recirculation) / len(recirculation)
        min_coil_temp = min(12.0, *(params.min_coil_temp for params in recirculation))
        single_speed = any(params.single_speed for params in recirculation)
        flow_rate_variable = any(params.flow_rate_variable for params in recirculation)

        dehumidification = [
            device.params_cooling.dehumidification for device in existing if device.params_cooling.dehumidification.used
        ]

        dehumidification_cop = sum(p.annual_COP for p in dehumidification) / max(len(dehumidification), 1)

        # ---------------------------------------------------------------------
        # -- Add each of the new cooling systems needed. This runs after the conversion
        # -- has returned, so the new objects must join the project's identity regime
        # -- explicitly -- see PhxProject.identity_scope.
        new = []
        with _phx_project.identity_scope(owner=phx_variant.id_num):
            for i in range(number_of_new_systems):
                new_collection = PhxMechanicalSystemCollection()
                new_collection.display_name = f"Cooling System [{i + 2}]"

                # -- Build the new Heat Pump for cooling only
                new_heat_pump = PhxHeatPumpAnnual()
                new_heat_pump.display_name = f"Cooling System [{i + 2}]"
                new_heat_pump.params_cooling.recirculation.used = True
                new_heat_pump.params_cooling.recirculation.single_speed = single_speed
                new_heat_pump.params_cooling.recirculation.flow_rate_variable = flow_rate_variable
                new_heat_pump.params_cooling.dehumidification.used = bool(dehumidification)
                new_heat_pump.params_cooling.dehumidification.useful_heat_loss = any(
                    params.useful_heat_loss for params in dehumidification
                )
                new.append(new_heat_pump)

                # -- Add the new heat-pump to the mech-collection and to the variant
                new_collection.add_new_mech_device(new_heat_pump.identifier, new_heat_pump)
                phx_variant.add_mechanical_collection(new_collection)

        # ---------------------------------------------------------------------
        # -- Size every system, existing and new, the same
        for device in existing + new:
            device.usage_profile.cooling_percent = target_coverage
            device.params_cooling.recirculation.capacity = target_capacity
            device.params_cooling.recirculation.flow_rate_m3_hr = target_airflow
            device.params_cooling.recirculation.annual_COP = target_cop
            device.params_cooling.recirculation.min_coil_temp = min_coil_temp
            if device.params_cooling.dehumidification.used:
                device.params_cooling.dehumidification.annual_COP = dehumidification_cop

    return _phx_project
