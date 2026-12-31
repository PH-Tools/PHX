---
title: PHX Model Reference
card_title: Reference
card_description: "The PHX object graph, the WUFI XML schema, and the PHPP field mapping."
description: "Complete object graph, module map, design patterns, and testing conventions for the PHX in-memory data model."
ref_meta:
  schema_version: "PHX 1.x"
  maintainer: "bldgtyp"
  source: "PHX / docs"
llm_purpose: "Complete object graph, module map, design patterns, and testing conventions for the PHX in-memory data model"
llm_use_when: "Before navigating, modifying, extending, or testing any PHX model class"
llm_related:
  - "reference/wufi-xml-schema.md"
  - "dev/architecture.md"
---

# PHX Model Reference

PHX (Passive House Exchange) is an in-memory intermediate representation of Passive House building data. Models are created from source formats (HBJSON, WUFI XML) and consumed by exporters (WUFI XML, PHPP, PPP, METr JSON). PHX models are never serialized directly.

---

## Object Graph

```mermaid
graph TD
    P["Project"]:::project

    P -->|"0..* in each library"| LIB
    P -->|"1"| PD["Project Data"]:::meta
    P -->|"0..*"| V["Variant"]:::variant

    V -->|"1 of each"| SITE["Site<br/>Phius and PHI<br/>Certification"]:::meta
    V -->|"1"| B["Building"]:::env
    V -->|"0..*"| M["Mechanical System<br/>Collection"]:::mech

    B -->|"0..*"| C["Component"]:::env
    B -->|"0..*"| Z["Zone"]:::env
    C -->|"0..*"| AP["Aperture"]:::env
    Z -->|"0..*"| SP["Space"]:::env
    M -->|"0..*"| D["Device"]:::mech

    subgraph LIB[" "]
        A["Assembly"]:::lib
        W["Window Type"]:::lib
        S["Shade Type"]:::lib
        U["Utilization Pattern"]:::lib
    end

    C -.->|"1"| A
    AP -.->|"1"| W
    W -.->|"0..1"| S
    SP -.->|"3"| U
    SP -.->|"0..1 ventilator"| D

    classDef project fill:#2d3748,color:#e2e8f0,stroke:#4a5568,font-weight:bold
    classDef meta fill:#edf2f7,color:#2d3748,stroke:#a0aec0
    classDef lib fill:#fefcbf,color:#744210,stroke:#d69e2e
    classDef variant fill:#bee3f8,color:#2a4365,stroke:#3182ce,stroke-width:2px,font-weight:bold
    classDef env fill:#c6f6d5,color:#22543d,stroke:#48bb78
    classDef mech fill:#fed7e2,color:#702459,stroke:#ed64a6
```

Solid lines show ownership. Dashed lines show references to an object owned elsewhere in the graph. The
label counts the objects at the arrowhead: `0..*` is a list or dictionary, which can be empty, and `0..1` is a
reference that can be unset.

- A Space refers to three Utilization Patterns through its Programs: ventilation, occupancy and lighting. The
  Project has a separate library for each.
- An object with nothing assigned holds a default that is in no library: the Assembly of a shading Component, or
  the lighting pattern of a Space with no lighting data.
- A new Variant starts with one Mechanical System Collection.

Left out for readability: the parts of each library type, Aperture Elements and polygons, everything in a Zone
except its Spaces, everything in a Mechanical System Collection except its Devices, and the references by ID number
to Zones (from Components, Apertures and Zone Coverage) and from ducts to ventilators. The tree below has the owned
objects with their classes and field names.

```
PhxProject
├── assembly_types: dict[str, PhxConstructionOpaque]
│   └── layers: list[PhxLayer]
│       ├── material: PhxMaterial
│       └── divisions: PhxLayerDivisionGrid (no cells unless the layer is composite)
│           └── cells: list[PhxLayerDivisionCell]
├── window_types: dict[str, PhxConstructionWindow]
│   ├── frame_top/right/bottom/left: PhxWindowFrameElement
│   └── id_num_shade → PhxWindowShade (only for an aperture that sets no shade_type_id_num)
├── shade_types: dict[str, PhxWindowShade]
├── utilization_patterns_ventilation: UtilizationPatternCollection_Ventilation
├── utilization_patterns_occupancy: UtilizationPatternCollection_Occupancy
├── utilization_patterns_lighting: UtilizationPatternCollection_Lighting
├── project_data: PhxProjectData
│   ├── customer: ProjectData_Agent
│   ├── building: ProjectData_Agent
│   ├── owner: ProjectData_Agent
│   ├── designer: ProjectData_Agent
│   └── project_date: PhxProjectDate
└── variants: list[PhxVariant]
    ├── plugin: WufiPlugin (optional)
    ├── building: PhxBuilding
    │   ├── _components: list[PhxComponentOpaque]
    │   │   ├── assembly → PhxConstructionOpaque (ref by identifier)
    │   │   ├── polygons: list[PhxPolygon]
    │   │   │   └── vertices: list[PhxVertix]
    │   │   └── apertures: list[PhxComponentAperture]
    │   │       ├── window_type → PhxConstructionWindow (ref by identifier)
    │   │       ├── shade_type_id_num → PhxWindowShade (ref by ID number, -1 = no shade)
    │   │       └── elements: list[PhxApertureElement]
    │   │           ├── polygon: PhxPolygonRectangular | PhxPolygon | None
    │   │           ├── shading_dimensions: PhxApertureShadingDimensions
    │   │           └── install_psi: PhxApertureElementPsiInstall (optional)
    │   └── zones: list[PhxZone]
    │       ├── spaces: list[PhxSpace]
    │       │   ├── ventilation: PhxProgramVentilation (load + schedule)
    │       │   ├── occupancy: PhxProgramOccupancy (load + schedule)
    │       │   └── lighting: PhxProgramLighting (load + schedule)
    │       ├── _thermal_bridges: dict[str, PhxComponentThermalBridge]
    │       ├── elec_equipment_collection: PhxElectricDeviceCollection
    │       │   └── _devices: dict[str, PhxElectricalDevice subclass]
    │       ├── exhaust_ventilator_collection: PhxExhaustVentilatorCollection
    │       └── process_loads: list[PhxProcessLoad]
    ├── site: PhxSite
    │   ├── location: PhxLocation
    │   ├── climate: PhxClimate
    │   │   └── peak_heating_1/_2, peak_cooling_1/_2: PhxClimatePeakLoad
    │   ├── ground: PhxGround
    │   ├── phpp_codes: PhxPHPPCodes
    │   └── energy_factors: PhxSiteEnergyFactors
    │       ├── pe_factors: dict[str, PhxPEFactor]
    │       └── co2_factors: dict[str, PhxCO2Factor]
    ├── phius_cert: PhxPhiusCertification
    │   ├── phius_certification_criteria: PhxPhiusCertificationCriteria
    │   ├── phius_certification_settings: PhxPhiusCertificationSettings
    │   └── ph_building_data: PhxPhBuildingData
    │       ├── setpoints: PhxSetpoints
    │       ├── summer_ventilation: PhxSummerVentilation
    │       └── foundations: list[PhxFoundation]
    │           (subtypes: PhxHeatedBasement, PhxUnHeatedBasement,
    │            PhxSlabOnGrade, PhxVentedCrawlspace)
    ├── phi_cert: PhxPhiCertification
    │   └── phi_certification_settings: PhxPhiCertificationSettings
    └── _mech_collections: list[PhxMechanicalSystemCollection]
        ├── zone_coverage: PhxZoneCoverage
        ├── _devices: dict[str, AnyMechDevice]
        │   (PhxDeviceVentilator, PhxHeater*, PhxHeatPump*, PhxHotWaterTank)
        ├── _distribution_hw_recirculation_params: PhxRecirculationParameters
        ├── _distribution_piping_trunks: dict[str, PhxPipeTrunk]
        │   ├── pipe_element: PhxPipeElement
        │   └── branches: list[PhxPipeBranch]
        │       ├── pipe_element: PhxPipeElement
        │       └── fixtures: list[PhxPipeElement]
        │           └── _segments: dict[str, PhxPipeSegment]
        ├── _distribution_piping_recirc: dict[str, PhxPipeElement]
        ├── _distribution_ducting: dict[tuple[int, str], PhxDuctElement]
        │   └── _segments: dict[str, PhxDuctSegment]
        ├── supportive_devices: PhxSupportiveDeviceCollection
        │   └── _devices: dict[str, PhxSupportiveDevice]
        └── renewable_devices: PhxRenewableDeviceCollection
            └── _devices: dict[str, PhxDevicePhotovoltaic]
```

---

## Quick Lookup

| You want to find... | Navigate to... |
|---------------------|----------------|
| Wall/floor/roof surfaces | `PhxBuilding._components` (list of `PhxComponentOpaque`) |
| Windows in a wall | `PhxComponentOpaque.apertures` (list of `PhxComponentAperture`). From a WUFI file, one `PhxComponentAperture` can be in several opaque components: use `PhxComponentOpaque.hosted_aperture_elements` for the windows of this wall only |
| Area of a wall surface | `PhxPolygon.component_area`, windows included. The outline of a WUFI wall can go around a window, so `PhxPolygon.area` leaves it out: the import keeps the window's shape in `gap_openings`, and `component_area` adds it. If the window is scaled, the WUFI and METr exports first fill the gap and list the window as a child (`fill_gaps_around_scaled_windows` in `model/transforms.py`) |
| A window that no WUFI polygon lists | The import puts it in the wall or roof that it fits (`PhxPolygon.fit_of_opening`), and logs a warning if there is none or several. `child_polygon_ids` stays as in the file until a scaled model is exported |
| Exterior doors | `PhxBuilding._components`, where `PhxComponentOpaque.is_exterior_door` is True |
| Any opaque door, louver or panel | A `PhxComponentOpaque` whose polygon is in another opaque Component's `PhxPolygon.child_polygon_ids`. The Bare PHX Model sets no exterior door flag |
| Construction/U-value | `PhxComponentOpaque.assembly` → `PhxConstructionOpaque` |
| Shading of an opaque surface | `PhxComponentOpaque.opaque_shading_factor`: 0.0 is fully shaded, 1.0 (the default) is no reduction. The windows of the surface have their own factors |
| Material layers | `PhxConstructionOpaque.layers` → `PhxLayer` → `PhxMaterial` |
| Mixed-material layers | `PhxLayer.divisions` → `PhxLayerDivisionGrid` → `PhxLayerDivisionCell` |
| Steel-stud layers | One equivalent `PhxLayer` material that already includes the studs. `divisions` has no cells; only `is_a_steel_stud_cavity` is set |
| Heat-flow pathways | `PhxConstructionOpaque.heat_flow_pathways` → `list[PhxHeatFlowPathway]` |
| Window properties | `PhxComponentAperture.window_type` → `PhxConstructionWindow` |
| Window frames | `PhxConstructionWindow.frame_top/right/bottom/left` → `PhxWindowFrameElement` |
| Room ventilation rates | `PhxSpace.ventilation` → `PhxProgramVentilation.load` → `PhxLoadVentilation` |
| Room ventilation-unit assignment | `PhxSpace.vent_unit_id_num` → matching variant ventilation device, or `None` |
| Occupancy schedule | `PhxSpace.occupancy` → `PhxProgramOccupancy.schedule` → `PhxScheduleOccupancy` |
| Thermal bridges | `PhxZone.thermal_bridges` (returns `ValuesView[PhxComponentThermalBridge]`) |
| HVAC devices | `PhxVariant.mech_collections` → `PhxMechanicalSystemCollection.devices` |
| Hot water piping | `PhxMechanicalSystemCollection.dhw_distribution_trunks` → `PhxPipeTrunk` → `PhxPipeBranch` |
| Recirculation piping | `PhxMechanicalSystemCollection.dhw_recirc_piping` → `list[PhxPipeElement]` |
| Ventilation ducting | `PhxMechanicalSystemCollection.vent_ducting` → `list[PhxDuctElement]` |
| Electrical equipment | `PhxZone.elec_equipment_collection` → `PhxElectricDeviceCollection` |
| Exhaust ventilators | `PhxZone.exhaust_ventilator_collection` → `PhxExhaustVentilatorCollection` |
| Supportive devices | `PhxMechanicalSystemCollection.supportive_devices` → `PhxSupportiveDeviceCollection` |
| Renewable energy (PV) | `PhxMechanicalSystemCollection.renewable_devices` → `PhxRenewableDeviceCollection` |
| Climate/location | `PhxVariant.site` → `PhxSite` → `.location`, `.climate` |
| Certification data | `PhxVariant.phius_cert` or `PhxVariant.phi_cert` |
| Foundation data | `PhxVariant.phius_cert.ph_building_data.foundations` |
| All assembly types | `PhxProject.assembly_types` (dict by identifier) |
| All window types | `PhxProject.window_types` (dict by identifier) |
| All shade types | `PhxProject.shade_types` (dict by identifier) |

---

## Module Map

| Module | Key Classes | Purpose |
|--------|------------|---------|
| `model/project.py` | `PhxProject`, `PhxVariant`, `PhxProjectData`, `ProjectData_Agent`, `PhxProjectDate`, `WufiPlugin` | Top-level containers |
| `model/building.py` | `PhxBuilding`, `PhxZone` | Building geometry container, thermal zones |
| `model/components.py` | `PhxComponentBase`, `PhxComponentOpaque`, `PhxComponentAperture`, `PhxApertureElement`, `PhxApertureElementPsiInstall`, `PhxApertureShadingDimensions`, `PhxComponentThermalBridge` | Surfaces, windows, thermal bridges |
| `model/constructions.py` | `PhxConstructionOpaque`, `PhxConstructionWindow`, `PhxWindowFrameElement`, `PhxLayer`, `PhxLayerDivisionGrid`, `PhxLayerDivisionCell`, `PhxMaterial`, `PhxColor` | Assembly/material definitions |
| `model/assembly_pathways.py` | `PhxHeatFlowPathway`, `identify_heat_flow_pathways()`, `compute_r_value_from_pathways()` | ISO 6946 heat-flow pathway analysis for composite assemblies |
| `model/geometry.py` | `PhxPolygon`, `PhxPolygonRectangular`, `PhxVertix`, `PhxVertix2D`, `PhxVector`, `PhxPlane`, `PhxLineSegment`, `PhxGraphics3D` | 3D geometry primitives |
| `model/spaces.py` | `PhxSpace` | Individual room/subzone with programs |
| `model/certification.py` | `PhxPhiCertification`, `PhxPhiCertificationSettings`, `PhxPhiusCertification`, `PhxPhiusCertificationCriteria`, `PhxPhiusCertificationSettings`, `PhxPhBuildingData`, `PhxSetpoints`, `PhxSummerVentilation` | Passive house certification data |
| `model/elec_equip.py` | `PhxElectricalDevice` (base), `PhxElectricDeviceCollection`, + device subclasses (see below) | Household electrical devices |
| `model/ground.py` | `PhxFoundation` (base), `PhxHeatedBasement`, `PhxUnHeatedBasement`, `PhxSlabOnGrade`, `PhxVentedCrawlspace` | Ground/foundation models |
| `model/phx_site.py` | `PhxSite`, `PhxLocation`, `PhxClimate`, `PhxClimatePeakLoad`, `PhxClimateIterOutput`, `PhxGround`, `PhxPEFactor`, `PhxCO2Factor`, `PhxSiteEnergyFactors`, `PhxPHPPCodes` | Location and climate data |
| `model/shades.py` | `PhxWindowShade` | Window shading devices |
| `model/utilization_patterns.py` | `UtilizationPatternCollection_Ventilation`, `UtilizationPatternCollection_Occupancy`, `UtilizationPatternCollection_Lighting` | Schedule collections |
| `model/refusal.py` | `ModelRefusedError`, `UnsupportedMaterialError` | A source model that must be changed before PHX can convert it. The PHPP export shows only the message |
| `model/enums/` | Various enums | `building.py`, `hvac.py`, `elec_equip.py`, `foundations.py`, `phx_site.py`, `phi_certification_phpp_9.py`, `phi_certification_phpp_10.py`, `phius_certification.py` |
| `model/schedules/` | `PhxScheduleVentilation` (+ `Vent_UtilPeriods`, `Vent_OperatingPeriod`), `PhxScheduleOccupancy`, `PhxScheduleLighting` | Time-based operating patterns |
| `model/loads/` | `PhxLoadVentilation`, `PhxLoadOccupancy`, `PhxLoadLighting`, `PhxProcessLoad` | Numeric load definitions. `PhxProcessLoad` (on `PhxZone.process_loads`) is a Phius non-res annual-energy line item built from the Honeybee-Energy ElectricEquipment and Process loads |
| `model/programs/` | `PhxProgramVentilation`, `PhxProgramOccupancy`, `PhxProgramLighting` | Load + Schedule pairs |

### Electrical Equipment Devices (`model/elec_equip.py`)

All subclass `PhxElectricalDevice`:

| Class | Device Type |
|-------|------------|
| `PhxDeviceDishwasher` | Kitchen dishwasher |
| `PhxDeviceClothesWasher` | Laundry washer |
| `PhxDeviceClothesDryer` | Laundry dryer |
| `PhxDeviceRefrigerator` | Refrigerator |
| `PhxDeviceFreezer` | Freezer |
| `PhxDeviceFridgeFreezer` | Fridge/freezer combo |
| `PhxDeviceCooktop` | Kitchen cooking |
| `PhxDeviceMEL` | Misc. electric loads |
| `PhxDeviceLightingInterior` | Interior lighting |
| `PhxDeviceLightingExterior` | Exterior lighting |
| `PhxDeviceLightingGarage` | Garage lighting |
| `PhxDeviceCustomElec` | User-defined electric |
| `PhxDeviceCustomLighting` | User-defined lighting |
| `PhxDeviceCustomMEL` | User-defined MEL |
| `PhxElevatorHydraulic` | Hydraulic elevator |
| `PhxElevatorGearedTraction` | Geared traction elevator |
| `PhxElevatorGearlessTraction` | Gearless traction elevator |

**Quantity.** `energy_demand` is per unit and `quantity` is the number of units; every writer takes the annual energy as `get_energy_demand() * get_quantity()`. A stored quantity of 0 (the legacy honeybee-ph default) counts as one unit. `PhxDeviceCustomLighting`, `PhxDeviceCustomMEL` and the three elevator classes return the total from `get_energy_demand()` and 1 from `get_quantity()`, so WUFI and METr show one line item. When rooms merge, `cleanup.merge_process_loads` makes one device from those that share an identifier. The Rooms of one dwelling share a Process load that a Grasshopper component put on several of them: its appliance counts once for each dwelling unit, with the `quantity_per_dwelling_unit` in its `user_data` if it has one. Different Process loads (the dishwashers of two kitchens), different dwellings, Rooms without a dwelling, and all user-defined loads add up.

### HVAC Subsystem (`model/hvac/`)

| Module | Key Classes |
|--------|------------|
| `_base.py` | `PhxMechanicalDevice` (base), `PhxMechanicalDeviceParams` (base), `PhxUsageProfile` |
| `collection.py` | `PhxMechanicalSystemCollection`, `PhxExhaustVentilatorCollection`, `PhxSupportiveDeviceCollection`, `PhxRenewableDeviceCollection`, `PhxZoneCoverage` |
| `ventilation.py` | `PhxDeviceVentilation` (base), `PhxDeviceVentilator`, `PhxDeviceVentilatorParams`, `PhxExhaustVentilatorBase`, `PhxExhaustVentilatorRangeHood`, `PhxExhaustVentilatorDryer`, `PhxExhaustVentilatorUserDefined`, `PhxExhaustVentilatorParams` |
| `heating.py` | `PhxHeatingDevice` (base), `PhxHeaterElectric`, `PhxHeaterBoilerFossil`, `PhxHeaterBoilerWood`, `PhxHeaterDistrictHeat`, `PhxHeaterUserDefined`, + corresponding `*Params` classes |
| `heat_pumps.py` | `PhxHeatPumpDevice` (base), `PhxHeatPumpAnnual`, `PhxHeatPumpMonthly`, `PhxHeatPumpHotWater`, `PhxHeatPumpCombined`, + corresponding `*Params` classes |
| `water.py` | `PhxHotWaterDevice` (base), `PhxHotWaterTank`, `PhxHotWaterTankParams` |
| `piping.py` | `PhxPipeTrunk`, `PhxPipeBranch`, `PhxPipeElement`, `PhxPipeSegment`, `PhxRecirculationParameters` |
| `ducting.py` | `PhxDuctElement`, `PhxDuctSegment` |
| `renewable_devices.py` | `PhxDevicePhotovoltaic`, `PhxDevicePhotovoltaicParams` |
| `supportive_devices.py` | `PhxSupportiveDevice`, `PhxSupportiveDeviceParams` |
| `cooling_params.py` | `PhxCoolingParams` (collection), `PhxCoolingVentilationParams`, `PhxCoolingRecirculationParams`, `PhxCoolingDehumidificationParams`, `PhxCoolingPanelParams` |

---

## Design Patterns

### Project-scoped identities

Public Honeybee and WUFI conversions build each `PhxProject` inside a fresh
`IdentityAllocator` scope. Integer IDs are allocated in reference-domain
namespaces (assemblies, windows, components, variant geometry, HVAC, etc.), so
sequential and concurrent conversions of independent projects cannot change one
another's output. Imported WUFI IDs are explicit claims and are reserved for
later allocation.

The completed project retains its allocator. Later model construction that must
join the project graph uses `with phx_project.identity_scope(owner=variant.id_num):`
for variant-owned objects. Scaling needs no scope: `PhxPolygon.scale()`, and the
Component and `PhxBuilding` methods that call it, number the new corners from the
project the polygon was made in. Concurrent mutation of the same project is not
supported. Legacy `_count` ClassVars remain only as a compatibility fallback for
standalone constructors outside a project identity scope.

A project built from bare constructors has no allocator, and `identity_scope()`
is a no-op for it — it yields `None` and leaves the legacy-counter numbering in
place, which is that project's own consistent identity regime. Callers therefore
enter the scope unconditionally rather than testing whether the project was
converter-built.

### Copying a Program: new load, shared schedule

`PhxProgramVentilation` / `PhxProgramOccupancy` / `PhxProgramLighting` pair a
per-instance `load` with a project-registered `schedule`. When deriving one
program from another the two halves need opposite treatment:

- the **load** must be a fresh object. Sharing it means a write through one
  reference silently lands in the other - this is what made the ERV space-merge
  corrupt the model it was serializing, compounding airflow on every export.
- the **schedule** must stay the *same object*. Schedules are project-registered
  utilization patterns referenced from the output by `id_num` and validated
  against the project's pattern collections; a copy is unregistered, so the
  exporters would write a dangling pattern reference.

A `deepcopy` of a program is therefore wrong on both counts.

### UUID + id_num Dual Identity
Constructions and devices carry both a `uuid.UUID | str` identifier and an integer `id_num`. The UUID is for lookup/deduplication; `id_num` is for sequential output numbering.

### `__add__` Merging
The following model classes support `+` for consolidation (merging coplanar surfaces, combining spaces by ERV, etc.):

- `PhxComponentOpaque` — merge surfaces with same assembly; `is_inner_partition` is `True` when `exposure_interior > 0` and `exposure_exterior.value == exposure_interior` (e.g., cross-Segment `Surface` boundary between two certified Building Segments), excluding it from `PhxBuilding.get_total_gross_envelope_area()` and PHPP/PPP envelope surfaces.
- `PhxComponentAperture` — merge windows with same type
- `PhxComponentThermalBridge` — merge TBs with the same name, type, interior-pipe flag, psi and fRsi (both to four decimals; length-weighted psi recalculation). `total_length` is length × quantity, which WUFI XML and METr JSON write as the length
- `PhxSpace` — merge spaces by ERV assignment
- `PhxLoadVentilation` — combine airflow values
- `PhxUsageProfile` — combine coverage percentages
- `PhxMechanicalDevice` (and subclasses) — merge device quantities/coverage
- `PhxMechanicalDeviceParams` (and subclasses) — merge device parameters
- Various exhaust ventilator types, `PhxHotWaterTank`, `PhxSupportiveDevice`, `PhxDevicePhotovoltaic`

### Program = Load + Schedule
Ventilation, occupancy, and lighting each follow: `PhxProgram* = PhxLoad* + PhxSchedule*`. The load holds numeric values (airflow, people, watts); the schedule holds operating periods and hours.

### Ventilation Assignment Integrity

`PhxSpace.vent_unit_id_num` is `None` when no mechanical ventilation unit is
assigned. Positive identifiers resolve against all ventilation devices in the
Space's `PhxVariant`; the display name is descriptive and never repairs a bad
reference. Duct identifiers are scoped to their owning
`PhxMechanicalSystemCollection`, so separate collections may reuse a numeric
device ID without making their ducts ambiguous. Within a collection a duct is
keyed by its ventilation unit and identifier, so two units may each own a copy
of one source duct (a reused Honeybee-PH duct, or a WUFI duct assigned to two
units); a different duct under the same unit and identifier is refused.

From Honeybee-PH, each Variant builds one ventilation device per distinct
Ventilation System serving its HB Rooms (including HB Rooms without PH Spaces),
keyed by the system's identifier. A Space gets its device's ID-Number through
`create_variant.ventilator_id_nums` by its host's system identifier; PHX never
writes ID-Numbers back onto the Honeybee-PH system. Before conversion PHX
refuses HVAC objects of different categories sharing an identifier within a
certified Variant (`create_hvac.check_mechanical_device_keys`: ventilation,
heating, heat pumps and hot-water tanks and heaters share one device
namespace).

#### Items on several certified Building Segments

Every certified Building Segment becomes one Variant (a case in WUFI-Passive and
METr; the PHPP export refuses a project with more than one), and each Variant counts every item on its own HB Rooms once and in full,
whatever the other Variants count. Segments may be alternative versions of one
building, where that is right, or parts of one building, where an item on two of
them counts twice. PHX cannot tell which, so assigning items to the right HB
Rooms is up to the user. One warning per conversion
(`_items_in_several_variants.warn_of_items_in_several_variants`) names the
Thermal Bridges, Foundations, Ventilation Systems (for their ducts), Hot Water
Systems (for their tanks, pipes and tap points), Renewable Energy Devices, Supportive Devices and Exhaust Ventilators which several
Variants count. Heating and Heat Pump Systems are not named, since each Variant
applies their coverage to its own load, nor is a Ventilation System without ducts,
which serves each Variant's own Spaces. HB Rooms outside certification are not
counted.

A Variant reads HVAC only from the HB Rooms of its own segment, and a PH-Space always
uses the HB Room that contains it: that HB Room sets its ventilation device, its
occupancy, and any airflow the Space does not state. On a live model, a Space moved into
another HB Room (`Space.move()`, then `add_new_space()`) still has its old HB Room as
host, so `create_variant.from_hb_room` gives the merged HB Room's copy of the Space the
HB Room that contains it, as an HBJSON round trip does. This holds within one segment,
between segments, when the old host is outside certification or no longer in the Model,
and when the host is an outdated copy of the HB Room that contains the Space. When the
old host is in another segment, certified or not, a second warning per conversion names
the first three such Spaces, each with its old host and both segments, and counts the
rest. `from_honeybee` converts a Model that is not in metres on a copy, and gives
the copy's Spaces their old hosts back, so the warning does not depend on the units.

PHX makes no shading between segments on its own. `shade_between_segments` adds the
exterior faces of every other segment, certified or not, to each Variant, which is right
for parts of one site and wrong for versions of one building. The Honeybee
model's orphaned shades and shade meshes reach every Variant, as always. Shades and
meshes with one display name become one shading Component.

Call `PhxVariant.ventilation_assignment_issues()` to collect every invalid
Space and duct reference, or `assert_ventilation_assignments_ready()` to raise
one aggregate `VentilationAssignmentError`. Project-level exporters run the
same readiness check before writing. A Space with supply/extract airflow may
remain unassigned when the variant has no mechanical ventilation devices; once
a device is modeled, every mechanically ventilated Space must resolve to one
device.

### Occupancy Channels and Lighting EFLH

HBJSON occupancy reaches WUFI XML and METr JSON through two independent channels:

| Channel | PHX field | WUFI XML | METr JSON |
|---------|-----------|----------|-----------|
| Explicit Passive House occupancy | `PhxZone.res_occupant_quantity` | `OccupantQuantityUserDef` | `loadsZ.nOcc` |
| Derived Honeybee People load | `PhxSpace.occupancy.load.people_per_m2` / `peak_occupancy` | `LoadPerson/NumberOccupants` | `loadsZ.lPersZ[].nOcc` |

The channels are mutually exclusive per dwelling group of one Building Segment. If any pre-merge Honeybee Room in a
dwelling group carries explicit PH occupancy, PHX suppresses the derived Space occupancy for
every Room in that group. Otherwise it derives occupants from the Honeybee People load. An
untagged Room is a group of one. The gate is group-level because the upstream *Set Occupancy*
workflow normalizes `people_per_area` across the whole dwelling; a per-Room gate would leak
derived occupants from the other Rooms and double-count the same people. PHX distributes each
Room's derived total among its Spaces by their share of total PH Space floor area, preserving
the Room total even when the Spaces do not tile the Honeybee Room.

A Phius non-residential case derives its whole-building Occupant Quantity (the 24-hour
annual average, Phius 2024 Certification Guidebook 1.4.4.9) directly from the source
Rooms' Honeybee-Energy occupancy programs when `res_occupant_quantity` is 0.
`from_HBJSON` sums `people_per_area * floor_area * annual_utilization_factor` across the
Segment's pre-merge Rooms into `PhxZone.non_res_occupant_quantity`. When
`res_occupant_quantity` is 0, `PhxZone.occupant_quantity` writes that derived average,
rounded half up, to `OccupantQuantityUserDef` and `loadsZ.nOcc`, while each Space retains
its peak design occupancy (`NumberOccupants` / `lPersZ[].nOcc`) for internal gains. When
`res_occupant_quantity > 0` (residential cases or files read from WUFI-Passive XML), both
writers take `res_occupant_quantity` truncated to a whole number, as before. WUFI-Passive
holds the value as an integer.

`PhxZone.process_loads` reads the same pre-merge Rooms, so a Room with no PH-Spaces still
contributes its electric equipment and Process loads. The Rooms hosting PH-Spaces come first,
in Space order, then the Rooms with none.

`PhxScheduleLighting.full_load_lighting_hours` is an equivalent-full-load-hours (EFLH) value:
the schedule's annual operating-window hours multiplied by its relative utilization factor,
clamped to 0-8760. It is not merely the operating window. This follows the Phius non-residential
loads protocol: the shared occupancy utilization pattern describes when the space is in use,
while lighting EFLH carries the load-weighted annual lighting operation and overrides the
lighting pattern in WUFI.

### Dict-Keyed vs List Collections
- **Dict-keyed** (by identifier/key): `assembly_types`, `window_types`, `shade_types`, `_devices`, `_thermal_bridges` — O(1) lookup
- **List-ordered**: `variants`, `zones`, `spaces`, `_components` — ordered iteration

### Component Classes Use `__init__` (not dataclass)
`PhxComponentBase` subclasses (`PhxComponentOpaque`, `PhxComponentAperture`, `PhxApertureShadingDimensions`, `PhxComponentThermalBridge`) use plain `__init__` with a shared `_count` on `PhxComponentBase`, unlike most other model classes which use `@dataclass`.

### Library References
Constructions/windows/shades live in project-level dicts; components reference them by identifier, not by embedding.

### Piping Hierarchy
DHW piping uses a three-level hierarchy: `PhxPipeTrunk` → `PhxPipeBranch` → `PhxPipeElement` (fixtures). Each `PhxPipeElement` contains `PhxPipeSegment` objects. Recirculation piping is stored separately as flat `PhxPipeElement` entries.

One `PhxRecirculationParameters` per variant holds the piping calculation method (`calc_method`, 1 to 4) and its inputs. `from_HBJSON` reads it from honeybee-ph's `PhHotWaterSystem.piping_method`: hot water systems with no method are ignored, and systems that disagree log a warning and keep the default, the floor method (4). Under Simplified Individual Pipes (1), `dhw_individual_pipes_length_m` is the explicit length or else `dhw_distribution_source_to_tap_length_m` (trunk + branch + twig per tap, times the trunk `multiplier`), and `dhw_individual_pipes_diameter_mm` is the nominal diameter plus 1/8 in (3.175 mm). Both writers use these two properties. WUFI and METr take a trunk, branch, fixture or simplified-method pipe size from a fixed list of eight: both writers get it from `PhxHotWaterPipingInchDiameterType.nearest_key_from_mm()`, which gives the nearest size, and the smaller one when the diameter is halfway between two. `demand_recirc` is the distribution's own value: `from_HBJSON` turns it on when any trunk has demand recirculation and otherwise off, `from_WUFI_XML` keeps the saved value, and both writers write it as it is.

`from_HBJSON` reads a Building Segment's HVAC (ventilation, heating, heat pumps, exhaust, supportive and renewable devices, and hot water systems) from the host Room of each PH-Space and from every other Room in the segment, so a Room with no PH-Spaces still contributes. The host of a PH-Space is the Room that contains it, also when the Space was moved there from another Room. Systems and devices found more than once count once, by key or identifier. honeybee-ph keeps a Room's heating and heat-pump systems and its exhaust, supportive and renewable devices in sets, so `from_HBJSON` reads each Room's in identifier order; otherwise their order and ID numbers in every export would follow Python's hash seed. A ventilator on such a Room serves no Space (`PhxVariant.ventilation_device_ids_serving_spaces()`): METr and WUFI write it with no rooms, PHPP leaves it and its ducts out with a warning, and it does not make an unassigned Space's airflow an export error. For hot water, a system shared by several Rooms counts once, by identifier, in first-occurrence order; two different systems under one identifier are refused. The tap point count is the total over the distinct systems (an explicit 0 is kept). Only systems with recirculation piping of positive length set the recirculation temperature and hours; when they disagree a warning names each system's value and the defaults apply (60 °C, 24 h), as they do when none has any. Before conversion `create_shw_devices.check_hot_water_children` refuses two different tanks, heaters, Trunks or recirculation pipes under one identifier within a certified Variant (one identifier is one device or pipe, whichever systems list it, so a heater shared by two systems is one device). PHX never writes to the Honeybee-PH system. A Heating System (direct electric, boiler or district heat) shared by several Rooms is one device per Variant, keyed by and keeping its Honeybee-PH identifier, with its own coverage: six Rooms on a 60% heater still give one heating use at 60%. A Heat Pump System is likewise one device per Variant, with its own heating coverage and, when any cooling mode is used, its own cooling coverage and cooling parameters. WUFI-Passive and METr hold one set of cooling values per mechanical system, so both writers use `PhxMechanicalSystemCollection.combined_cooling_params`: for each mode, over the heat pumps that use it, capacity and airflow add up, the COP is the one that uses the same electricity as the separate units (1 / Σ(share / COP), each share being the unit's cooling coverage over the total), and the coil temperature is the lowest. `create_hvac.check_conditioning_coverage` refuses a heating or cooling coverage outside 0 to 1, and warns, without refusing, when the systems of a Variant together cover more than 100% of its heating or cooling load. `check_mechanical_device_keys` refuses a heater or heat pump that shares an identifier with another mechanical device (Ventilation System, Heating System, Heat Pump System, hot water tank or heater). A PV array shared by several Rooms is one record per Variant, with its own size, generation and method choices; equal arrays with their own identifiers are separate records. The record keeps the array's Honeybee-PH identifier, so importing the same Room twice adds nothing. A Supportive Device shared by several Rooms is likewise one record per Variant, keyed by its Honeybee-PH identifier, with its own quantity, power, hours, location and heat-gain profile; importing the same Room twice adds nothing, and devices with their own identifiers are never combined. An Exhaust Ventilator (dryer, range hood or user-defined) shared by several Rooms is one record on each simulated Zone, keyed by and keeping its Honeybee-PH identifier; devices with their own identifiers stay separate PHX devices unless `merge_exhaust_vent_devices` is on. Both writers use `PhxExhaustVentilatorCollection.export_devices`, which gives at most one range hood line and one dryer line per zone whatever that option is, since each such line already accounts for the full annual use (Phius 2024 §1.4.4.10, Phius 2021 §6.7.4). In an export the option therefore only decides whether user-defined devices share one line. An exhaust device's quantity is kept on the PHX record. WUFI-Passive and METr have no quantity on an exhaust record, so a user-defined record writes the total flow of its units (3 fans at 100 m³/h write 300 m³/h) at the per-unit runtime, while an unmerged range hood or dryer writes the flow of one unit, since those types take their exhaust from the target's usage pattern (Phius 2024 §1.4.4.10). Merging keeps those meanings: merged hoods or dryers write the average flow of one unit (each record weighted by its quantity), and merged user-defined records the total. `merge_all_devices` on the exhaust, supportive and renewable collections replaces the collection only once every group has merged: a merge that fails, or two device types under one identifier, raises and leaves the collection as it was. A device with quantity 0 is left out.

A PH-Space with a `quantity` over 1 stands for more rooms than are drawn. The calculated floor area, net volume, lighting shares, person rows and Ventilation Rooms count them all. The gross volume, the Zone's occupants, the equipment and the envelope come from the Rooms as drawn, so `from_HBJSON` logs one warning that names these Spaces (`_items_in_several_variants.warn_of_repeated_spaces`). It does not multiply those values, because a Room can hold Spaces with different quantities.

### `unique_key` Property
Classes that may be grouped by construction or type expose a `unique_key` property. Components with the same `unique_key` can be merged via `__add__`. For example, `PhxComponentOpaque` instances with the same face type, opacity, exposures, assembly, exterior door flag and opaque shading factor have the same `unique_key` and can be combined into a single component.

### Opaque shading factor
`Face.properties.ph.opaque_shading_factor` (honeybee-ph 2.0.24) is the share of the incident solar radiation that reaches the opaque part of a Face. The modeler sets it. PHX does not calculate it from shades.

- **Values:** any number from 0.0 (fully shaded) to 1.0 (no reduction). For example, 0.4 keeps 40%. A Face without a value gets 1.0. When PHX reads an HBJSON, it refuses a value outside this range, or one it would lose because the Model has no `ph` properties, and names the Face.
- **Grouping:** Faces and Components with different factors are never merged, whatever `merge_faces` and `group_components` are. They keep one shared assembly. An unset factor and 1.0 count as equal.
- **Scope:** the factor is for the Face's own surface. Its windows and opaque doors do not get it. The Bare PHX Model ignores it.
- **Exports:** METr gets it as `shadeC`. WUFI, PHPP and PPP do not get it, but they can have more rows for the same total area, because the Components are split before any export.

### Enum Runtime Extension
Some enums use `_missing_()` to handle unknown values at runtime rather than raising. For example, `ComponentExposureExterior` returns a fallback member for unrecognized integer values from WUFI XML imports. This prevents deserialization failures on non-standard model files.

---

## Honeybee to PHX Concept Mapping

| Honeybee | PHX | Notes |
|----------|-----|-------|
| `Model` | `PhxProject` | Top-level container. One HB Model → one PhxProject. |
| `Room` | `PhxZone` (via `PhxBuilding`) | HB Rooms grouped by `ph_bldg_segment` into zones. |
| `Room` (sub-space) | `PhxSpace` | Each HB Room → one or more PhxSpaces within a zone. |
| `Face` (Wall/Floor/Roof) | `PhxComponentOpaque` | Each HB Face → component with geometry + assembly ref. |
| `Face.properties.ph.opaque_shading_factor` | `PhxComponentOpaque.opaque_shading_factor` | Unset is 1.0. See [Opaque shading factor](#opaque-shading-factor). |
| `Aperture` | `PhxComponentAperture` / `PhxApertureElement` | Windows within opaque components. Each element carries resolved per-edge psi-install values (aperture-level Install Types over window-type defaults); WUFI/METr exports synthesize content-keyed window-type variants from them (`model/transforms.py`), PHPP writes them per-row. |
| `Door` (opaque) | `PhxComponentOpaque` | A Component of its own, beside its host's. `is_exterior_door` comes from honeybee-ph. The host polygon lists the door's polygon as a child and `opaque_children_area` takes its area out of the host. A glass `Door` is not converted, and PHX logs a warning. |
| `OpaqueConstruction` | `PhxConstructionOpaque` | Reusable assembly in `PhxProject.assembly_types`. |
| `WindowConstruction` | `PhxConstructionWindow` | Reusable window type in `PhxProject.window_types`. |
| `WindowConstructionShade` | `PhxWindowShade` + the base construction's `PhxConstructionWindow` | One shade type per shade material in `PhxProject.shade_types`. The shade goes on the aperture (`shade_type_id_num`), because shaded and bare windows can share a window type. WUFI and METr get it; PHPP and PPP do not ([#492](https://github.com/PH-Tools/PHX/issues/492)). |
| `EnergyMaterial` | `PhxMaterial` | Part of construction layers. |
| `EnergyMaterialNoMass` | `PhxLayer` + `PhxMaterial` | Has no thickness of its own, so PHX assigns a 0.1 m default and back-solves conductivity from the R-value. A marked Declared-U Assembly overrides that (see below). |
| `IdealAirSystem` / HVAC | `PhxMechanicalSystemCollection` | HB HVAC → PHX device collections. |
| `Schedule` | `PhxSchedule*` | Operating patterns with utilization periods. |
| `ph_bldg_segment` | `PhxVariant` | Rooms sharing a segment become one variant. |

### Key Structural Differences

**Libraries vs inline:** Honeybee stores constructions/schedules inline on rooms and faces. PHX extracts them into project-level libraries and components reference by identifier.

**Room → Zone + Space split:** A single HB Room may become one PhxZone with one PhxSpace, or multiple rooms may be grouped into a single zone with multiple spaces (grouped by `ph_bldg_segment`).

**WUFI load-only Spaces:** A WUFI zone may contain person/lighting utilization-zone records that
have no matching `RoomsVentilation` record. The WUFI importer still creates a `PhxSpace` for each
person-load record so those loads survive a round-trip. Such a Space has zero ventilation airflow;
the WUFI exporter includes it in `LoadsPersonsPH` / `LoadsLightingsPH` but correctly omits it from
`RoomsVentilation`.

**Declared-U Assemblies:** an assembly stated as a U-value and a thickness rather than as real
layers arrives as a sandwich — a 10 mm, 100 W/mK shell on each side of one `EnergyMaterialNoMass`
whose R-value is the declared U with the surface films removed. When the no-mass material carries
`properties.ph.user_data["phn_declared_u"]`, `from_HBJSON` reads `thickness_mm` from it for the
layer thickness and collapses the two shells away, so the assembly shows the single layer that was
declared. The marker is read for the thickness only; R always comes from the Honeybee material, so
the U-value is unchanged (the shells account for about 0.0002 m²K/W). An unmarked sandwich, such as
the one `GHCompo_CreateSDConstructions` builds, is left alone.

**Surface resistances:** no PHX model class carries one. WUFI-Passive and METr apply the films
themselves from each component's exposure, so an assembly reaching them is film-free by design.
PHPP instead resolves them per assembly block from two selector cells, so the PHPP writer
(`phpp_app.write_project_constructions`) derives the selectors from the `ComponentFaceType` and
`ComponentExposureExterior` of the components which reference the assembly: `WALL`/`ROOF_CEILING`/
`FLOOR` pick the orientation (Rsi), and `EXTERIOR`/`GROUND`/adjacent-zone pick the adjacency (Rse).
The selector strings are written, not numbers, so PHPP keeps the climate dependence of Rsi and the
`Rse = Rsi` behavior of "Ventilated". PHPP allows one selector pair per assembly, so an assembly
used at more than one exposure takes the pair covering the largest area and warns.

**Foundations:** the model is WUFI-shaped (perimeter, depths, heights) plus the PHPP 10 `Ground`
inputs WUFI lacks (`interior_wall_to_heated_area_m2`/`_u_value` on slab, unheated basement and
crawlspace; `wind_velocity_at_10m_m_s` and `wind_shield_factor` on the crawlspace; none of them
has a WUFI target). Each Variant gets one `PhxFoundation` per distinct Honeybee-PH Foundation
on its source HB Rooms (`foundations_for_rooms`, first-use order), carrying the source
`identifier`. Two different Foundations under one identifier are refused before conversion. `phpp_app.write_project_ground` writes
the project's one foundation into `Ground` building section 1, dispatching on the concrete class:

| PHX | PHPP `Ground` (section 1) |
|---|---|
| `PhxGround.ground_thermal_conductivity` | `H9` |
| `ground_density` × `ground_heat_capacity` / 1e6 (J/(m³K) → MJ/(m³K)) | `H10` |
| `depth_groundwater`, `flow_rate_groundwater` | `H53`, `H54` |
| class → type selector (siblings cleared) | `C24` slab / `C30` heated / `C33` unheated / `C40` crawlspace |
| exposed perimeter (crawlspace: `crawlspace_floor_exposed_perimeter_m`) | `H19` |
| slab: insulation width/depth, thickness, conductivity | `H25`, `H26`, `H27` |
| slab: `perim_insulation_position == HORIZONTAL` | `P25` (`"x"`; blank = vertical, `P26` derives) |
| slab / unheated / crawlspace: interior wall to heated, area and U | `H28`/`P28`, `H36`/`P36`, `H44`/`P44` |
| heated: perimeter × `slab_depth_below_grade_m`, `basement_wall_u_value` | `H31`, `P31` |
| unheated: perimeter × `basement_wall_height_above_grade_m`, U above grade | `H34`, `P34` |
| unheated: perimeter × `slab_depth_below_grade_m`, U below grade | `H35`, `P35` |
| unheated: `basement_ventilation_ach`, `basement_volume_m3`, `floor_slab_u_value` | `H37`, `H38`, `P37` |
| crawlspace: floor U, wall height, wall U | `H41`, `H42`, `H43` |
| crawlspace: vent opening area, wind velocity, wind shield factor | `P41`, `P42`, `P43` |

PHPP 10.4 IP and 10.6 IP have the same cells, in IP units, with an R-value in place of each U-value and a
resistance per inch in place of each conductivity. A U-value or conductivity of zero has no R-value, so its cell
stays blank. A blank breaks the IP calculation in two places: `P44` of a crawlspace, and `P34` of an unheated basement
with no wall above grade. PHX writes R-100,000 there, for a wall that is not there.

The floor area and U-value (`H18`/`P18`) are formulas reading `Areas`, so the foundation's own
`floor_slab_area_m2`, ceiling U-values and slab U-value on slab/heated types are WUFI-only. The
writer refuses a heated basement whose below-grade wall area or U-value is not above zero (PHPP
flags `Ground!S31`), a bare `PhxFoundation`, a `foundation_type_num` that contradicts the class,
and more than one foundation in the project: sections 2 and 3 have no `Areas` link, so a second
foundation would count its floor area twice, and a second Variant's would overwrite section 1.
`check_project_ground` makes all of these refusals before anything is written; the last one names each
Variant and Foundation identifier. A PHPP whose `Ground` layout is not mapped gets no foundation, so none of
them apply there. `H48` (phase shift) is never written.

WUFI XML writes every foundation once, under `PH_Building` (no count limit is enforced). METr JSON writes them in `lFoundPH` on
the heated zone; an attached zone's `lFoundPH` is empty.

`PhxUnHeatedBasement` holds the slab area (`floor_slab_area_m2`) apart from the ceiling area (`floor_ceiling_area_m2`).
WUFI XML and METr JSON write each to its own field, and the WUFI import reads both. Until a slab area is set it equals
the ceiling area: Honeybee-PH has no slab area for an unheated basement. A blank slab area in a WUFI file stays blank;
one with no element equals the ceiling area.

**Attached zones:** each Variant gets one attached `PhxZone` per distinct `PhAdditionalZone` identifier on the Faces of its
HB Rooms. Two different definitions under one identifier, on any HB Room of the model, are refused before conversion
(`create_building.check_attached_zone_identifiers`). `zone_id_num` may differ. The Zone carries the five reduction factors
that honeybee-ph resolves (`PhxZone.attached_zone_factors`). WUFI and METr get only the heating demand factor,
`attached_zone_reduction_factor`. A Zone read from WUFI has no other, so all five have its value. PHX does not turn
`adjacent_zone_temperature_c` into factors: the conversion warns if a Zone has a temperature and every factor is 1.0.

**Program composition:** HB stores loads and schedules separately. PHX pairs them: `PhxProgramVentilation` = `PhxLoadVentilation` + `PhxScheduleVentilation`.

**HVAC disaggregation:** HB uses high-level `IdealAirSystem`. PHX disaggregates into specific device types (ventilators, heaters, heat pumps, hot water tanks, piping) with usage profiles specifying coverage percentages.

**Ventilation absence:** A Honeybee Room with no PH ventilation system becomes
an unassigned `PhxSpace` and creates no PHX ventilator. A source mechanical
system must contain a real `Ventilator`; incomplete systems fail before any
PHX device, duct, or source-ID mutation occurs. Empty exterior-duct collections
remain empty.

### Conversion Entry Points

The public live-object entry point is:

- `PHX.conversion.from_honeybee()` — convert a live Honeybee + honeybee-ph `Model` to a transient
  `PhxProject` without file I/O or serialization. Without honeybee-ph importable it returns a bare
  model (envelope only) built by `from_HBJSON/_bare_project.py`

The established implementation remains under `from_HBJSON/` for backwards compatibility and
for the file-oriented CLI workflows:

- `create_project.convert_hb_model_to_PhxProject()` — legacy-compatible conversion implementation
- `create_variant.py` — build PhxVariant from HB model
- `create_building.py`, `create_rooms.py`, `create_geometry.py` — geometry conversion
- `create_assemblies.py` — construction/material conversion
- `create_hvac.py` — HVAC device conversion
- `create_schedules.py` — schedule conversion
- `create_elec_equip.py` — electrical equipment conversion
- `create_shades.py` — orphaned shade, shade mesh and optional inter-Segment shading conversion
- `create_shw_devices.py` — service hot water device conversion
- `create_foundations.py` — foundation/ground conversion
- `cleanup.py`, `cleanup_merge_faces.py` — post-conversion cleanup (vertex welding, face merging, component grouping)

---

## Testing Patterns

### Legacy class-counter reset

Use `reset_class_counters` only for tests that directly construct standalone
model objects and explicitly assert compatibility numbering:

```python
@pytest.fixture
def reset_class_counters():
    _reset_phx_class_counters()
    try:
        yield
    finally:
        _reset_phx_class_counters()
```

Public conversion and reference-case tests must not reset counters or reload
modules. Their determinism is part of the conversion-boundary contract.

### Test Organization

Tests mirror the source structure under `tests/`:

| Directory | Coverage |
|-----------|----------|
| `test_model/` | Unit tests for model classes (building, components, constructions, geometry, hvac, spaces, etc.) |
| `test_from_HBJSON/` | HBJSON → PHX conversion tests |
| `test_to_WUFI_xml/` | PHX → XML export tests (includes end-to-end reference cases) |
| `test_from_WUFI/` | XML → PHX reverse conversion tests |
| `test_PHPP/` | PHPP Excel export tests |
| `test_to_PPP/` | PPP export tests |

### Writing New Tests

1. Place tests in the directory that mirrors the source module path
2. Use `reset_class_counters` only when asserting standalone fallback numbering
3. Test `__str__`/`__repr__` to catch serialization issues early
4. Test `__add__` if the class supports merging
5. Test `unique_key` if the class supports grouping
6. For new HVAC device types, test both standalone creation and addition to `PhxMechanicalSystemCollection`

### Common Test Patterns

**Unit test (model class):**
```python
def test_blank_project(reset_class_counters):
    proj = project.PhxProject()
    assert str(proj)
    assert not proj.assembly_types
    assert not proj.variants
```

**Property / behavior test:**
```python
def test_component_face_type(reset_class_counters):
    comp = PhxComponentOpaque()
    comp.face_type = ComponentFaceType.WALL
    comp.exposure_exterior = ComponentExposureExterior.EXTERIOR
    assert comp.is_above_grade_wall is True
```

**Merge / addition test:**
```python
def test_space_addition(reset_class_counters):
    space_a = PhxSpace()
    space_a.floor_area = 100.0
    space_b = PhxSpace()
    space_b.floor_area = 50.0
    merged = space_a + space_b
    assert merged.floor_area == 150.0
```

**End-to-end reference case:**
```python
@pytest.mark.parametrize("hbjson_file, xml_file", WUFI_XML_CASES)
def test_xml_output(hbjson_file, xml_file):
    expected = flatten_xml(xml_file.read_text(encoding="utf-8"))
    assert_same_document(flatten_xml(wufi_xml_text(hbjson_file)), expected, xml_file)
```

**Geometry fixture:**
```python
@pytest.fixture
def polygon_1x1x0():  # 1m x 1m square at z=0
    p = PhxPolygon("no_name", 100.0, PhxVertix(1,1,0), PhxVector(0,0,1), plane)
    p.add_vertix(PhxVertix(0,0,0))
    p.add_vertix(PhxVertix(0,1,0))
    p.add_vertix(PhxVertix(1,1,0))
    p.add_vertix(PhxVertix(1,0,0))
    return p
```
