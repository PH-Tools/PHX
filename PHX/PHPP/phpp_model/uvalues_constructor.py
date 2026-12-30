# -*- Python Version: 3.10 -*-

"""Data-entry constructor for the U-Values Worksheet."""

from collections import defaultdict
from dataclasses import dataclass
from functools import partial

from PHX.model.constructions import PhxConstructionOpaque, PhxLayer
from PHX.model.enums.building import ComponentExposureExterior, ComponentFaceType
from PHX.PHPP.phpp_localization import shape_model
from PHX.xl import xl_data

# -- PHPP has three area sections in each block, and one share for each of them.
MAX_SECTIONS = 3

# -- EN ISO 6946 surface resistances (m2K/W). PHPP uses its own: these only weigh the heat-flow paths.
R_SI = {ComponentFaceType.ROOF_CEILING: 0.10, ComponentFaceType.FLOOR: 0.17}
R_SI_WALL = 0.13
R_SE_EXTERIOR = 0.04


def _layer_paths(_layer: PhxLayer) -> list[tuple[float, float]]:
    """Return the (share of the area, conductivity) of each material in a layer, the base material first."""
    base, *others = _layer.materials
    paths = [(material.percentage_of_assembly, material.conductivity) for material in others]
    return [(1 - sum(share for share, _ in paths), base.conductivity), *paths]


def _mean_conductivity(_layer: PhxLayer) -> float:
    """Return the average conductivity of a layer, weighted by area."""
    return sum(share * conductivity for share, conductivity in _layer_paths(_layer))


@dataclass
class ConstructorBlock:
    """A single U-Value/Constructor entry block.

    PHPP resolves each block's surface resistances from two selector cells: an
    orientation (Rsi) and an adjacency (Rse). Both are properties of how the assembly
    is *used*, not of the assembly itself, so the exposure of the Components which
    reference the assembly is carried alongside the construction.
    """

    shape: shape_model.UValues
    phx_construction: PhxConstructionOpaque = PhxConstructionOpaque()
    face_type: ComponentFaceType = ComponentFaceType.WALL
    exposure_exterior: ComponentExposureExterior = ComponentExposureExterior.EXTERIOR

    @property
    def r_si_selector(self) -> str:
        """Return the PHPP orientation-selector string (Rsi) for the block's face-type."""
        selectors = self.shape.constructor.inputs.r_si_selectors
        if self.face_type == ComponentFaceType.ROOF_CEILING:
            return selectors.roof
        elif self.face_type == ComponentFaceType.FLOOR:
            return selectors.floor
        else:
            return selectors.wall

    @property
    def r_se_selector(self) -> str:
        """Return the PHPP adjacency-selector string (Rse) for the block's exterior exposure."""
        selectors = self.shape.constructor.inputs.r_se_selectors
        if self.exposure_exterior == ComponentExposureExterior.GROUND:
            return selectors.ground
        elif self.exposure_exterior == ComponentExposureExterior.SURFACE or self.exposure_exterior.value > 0:
            # -- Adjacent to another zone: EN ISO 6946 treats the outer face as interior.
            return selectors.ventilated
        else:
            return selectors.exterior

    def _create_range(self, _field_name: str, _row_offset: int, _start_row: int) -> str:
        """Return the XL Range ("P12",...) for the specific field name."""
        col = getattr(self.shape.constructor.inputs, _field_name).column
        return f"{col}{_start_row + _row_offset}"

    def _get_target_unit(self, _field_name: str) -> str:
        "Return the right target unit for the PHPP item writing (IP | SI)"
        return getattr(self.shape.constructor.inputs, _field_name).unit

    def is_mass_material(self, _layer: PhxLayer) -> bool:
        """Return True if the Layer is an SD 'Mass' Layer."""

        for material in _layer.materials:
            if material.display_name == "MAT_Mass" and material.conductivity == 100:
                return True

        return False

    @property
    def _layers(self) -> list[PhxLayer]:
        """Return the layers of the Assembly that PHPP gets, without any 'Mass' layer."""
        return [layer for layer in self.phx_construction.layers if not self.is_mass_material(layer)]

    @property
    def combines_materials(self) -> bool:
        """Return True if the sections of a PHPP block cannot describe the divided layers of the Assembly.

        A block has one share per section for all its layers, so two layers with different shares do not fit.
        Neither does a layer with more materials than there are sections.
        """
        shares_by_section: dict[int, float] = {}
        for layer in self._layers:
            others = _layer_paths(layer)[1:]
            if len(others) >= MAX_SECTIONS:
                return True
            for section, (share, _) in enumerate(others, start=2):
                if abs(shares_by_section.setdefault(section, share) - share) > 1e-6:
                    return True
        return False

    def _equivalent_conductivities(self) -> dict[int, float]:
        """Return the conductivity that stands for all the materials of a divided layer, by the 'id()' of the layer.

        With them, the resistance of the Assembly is the mean of the two limits in EN ISO 6946, which is also what
        PHPP calculates. The average by area alone is only the lower limit (isothermal planes), and gives a U-value
        that is too high. For the upper limit (parallel paths), framing in different layers is taken as staggered,
        as honeybee-ph does. The difference between the mean and the lower limit is spread over the divided layers
        in proportion to their resistance.
        """
        r_si = R_SI.get(self.face_type, R_SI_WALL)
        selectors = self.shape.constructor.inputs.r_se_selectors
        r_se = {selectors.ground: 0.0, selectors.ventilated: r_si}.get(self.r_se_selector, R_SE_EXTERIOR)

        divided = [layer for layer in self._layers if len(layer.materials) > 1 and _mean_conductivity(layer) > 0]
        r_other_layers = sum(
            layer.thickness_m / layer.material.conductivity
            for layer in self._layers
            if len(layer.materials) == 1 and layer.material.conductivity > 0
        )
        r_divided = sum(layer.thickness_m / _mean_conductivity(layer) for layer in divided)
        if not r_divided:
            return {}

        # -- {resistance of a path: its share of the area}
        paths: dict[float, float] = {r_si + r_se + r_other_layers: 1.0}
        for layer in divided:
            longer_paths: dict[float, float] = defaultdict(float)
            for r_path, path_share in paths.items():
                for share, conductivity in _layer_paths(layer):
                    if conductivity > 0:  # -- no heat passes through a material with none
                        # -- Rounded, so that paths with the same resistance become one.
                        longer_paths[round(r_path + layer.thickness_m / conductivity, 5)] += path_share * share
            paths = longer_paths
        r_upper = 1 / sum(share / r_path for r_path, share in paths.items())
        r_lower = r_si + r_se + r_other_layers + r_divided

        factor = 1 + (r_upper - r_lower) / 2 / r_divided
        return {id(layer): _mean_conductivity(layer) / factor for layer in divided}

    def _layer_sections(self, _layer: PhxLayer, _equivalent: dict[int, float]) -> list[tuple[str, float, float]]:
        """Return the (name, conductivity, share of the area) for each PHPP section of a layer."""
        if id(_layer) in _equivalent:
            names = " + ".join(dict.fromkeys(material.display_name for material in _layer.materials))
            return [(names, _equivalent[id(_layer)], 1.0)]
        return [
            (material.display_name, material.conductivity, material.percentage_of_assembly)
            for material in _layer.materials[:MAX_SECTIONS]
        ]

    def create_xl_items(self, _sheet_name: str, _start_row: int) -> list[xl_data.XlItem]:
        """Convert the PHX-Construction into a list of XLItems for writing to the PHPP."""

        create_range = partial(self._create_range, _start_row=_start_row)
        XLItemUValues = partial(xl_data.XlItem, _sheet_name)

        # -- Build the basic assembly attributes
        xl_items_list: list[xl_data.XlItem] = [
            XLItemUValues(
                create_range("display_name", self.shape.constructor.inputs.name_row_offset),
                f"'{self.phx_construction.display_name}",
            ),
            # -- Note: the selectors are written as strings, not numbers. PHPP reads only the
            # -- leading digit and resolves the resistance itself, which keeps the
            # -- climate-dependence of Rsi and the 'Rse = Rsi' behavior of 'Ventilated' intact.
            XLItemUValues(
                create_range("r_si", self.shape.constructor.inputs.rsi_row_offset),
                self.r_si_selector,
            ),
            XLItemUValues(
                create_range("r_se", self.shape.constructor.inputs.rse_row_offset),
                self.r_se_selector,
            ),
        ]

        equivalent = self._equivalent_conductivities() if self.combines_materials else {}

        # -- Build all the layers of the assembly
        for i, layer in enumerate(
            self.phx_construction.layers,
            start=self.shape.constructor.inputs.first_layer_row_offset,
        ):
            if self.is_mass_material(layer):
                continue

            xl_items_list.append(
                XLItemUValues(
                    create_range("thickness", i),
                    layer.thickness_mm,
                    "MM",
                    self._get_target_unit("thickness"),
                )
            )

            for j, (name, conductivity, share) in enumerate(self._layer_sections(layer, equivalent), start=1):
                layer_items: list[xl_data.XlItem] = [
                    XLItemUValues(
                        create_range(f"sec_{j}_description", i),
                        f"'{name}",
                    ),
                    XLItemUValues(
                        create_range(f"sec_{j}_conductivity", i),
                        conductivity,
                        "W/MK",
                        self._get_target_unit(f"sec_{j}_conductivity"),
                    ),
                ]
                # -- Only add the percentage info for sections 2 and 3...
                if j > 1:
                    layer_items.append(
                        XLItemUValues(
                            create_range(
                                f"sec_{j}_percentage",
                                getattr(self.shape.constructor.inputs, f"sec_{j}_percentage").row,
                            ),
                            share,
                        )
                    )
                xl_items_list.extend(layer_items)

        return xl_items_list
