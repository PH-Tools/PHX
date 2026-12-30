# PHX architecture: decisions the code does not show

The package map, data flow and identity rules are in [`../docs/dev/architecture.md`](../docs/dev/architecture.md). The
import boundaries are checks in `tests/test_repo_rules/test_architecture.py`; the optional-library and honeybee-ph
boundaries are checks in `tests/test_optional_dependencies.py`, `tests/test_from_HBJSON/test_bare_project.py` and CI.

- **Rooms become one Zone per building segment.** Honeybee Rooms are grouped by
  `room.properties.ph.ph_bldg_segment.identifier` (`create_project.sort_hb_rooms_by_bldg_segment`), then merged to one
  Room per segment (`cleanup.merge_rooms()`). Each segment gives one `PhxVariant` with one `PhxZone`. PHX sees nothing
  else of how the caller divided the Rooms.
- **Rooms with different specific heat capacities give the Zone their average**, weighted by iCFA/TFA and written as
  user-defined, with a warning (`cleanup.merge_specific_heat_capacities()`). The value is per m² of iCFA/TFA, and both
  PHI and Phius estimate it from the average number of heavy surfaces per room, so the average is the value of the Zone
  ([#528](https://github.com/PH-Tools/PHX/issues/528)).
- **Dwellings are counted by `PhDwellings` object identity** (`honeybee_energy_ph.dwellings.total_dwelling_count()`),
  so a dwelling that spans several Rooms counts once. The count goes to `PhxZone.res_number_dwellings` and
  `ph_building_data.num_of_units`, then to WUFI `NumberUnits`, PHPP `num_of_units`, METr `nUnits` and PPP `num_units`.
  `cleanup.merge_occupancies()` writes at least 1, so a non-residential segment still reports one unit.
- **`Room.zone` is not used on purpose.** honeybee-energy reads it as an EnergyPlus thermal-zone instruction. See
  honeybee-ph decision [0002](https://github.com/PH-Tools/honeybee_ph/blob/main/context/decisions/0002-dwelling-identity-not-room-zone.md).
