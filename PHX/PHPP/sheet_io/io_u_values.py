# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP "U-Values" worksheet."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass

from ph_units.unit_type import Unit

from PHX.model.constructions import PhxConstructionOpaque
from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model import uvalues_constructor
from PHX.PHPP.sheet_io._stale_rows import _cell_has_value, _read_column_with_integrity_guard
from PHX.PHPP.sheet_io.io_exceptions import ResolveComponentIDException, UValuesCapacityException
from PHX.PHPP.sheet_io.io_variants import VariantAssemblyLayerName
from PHX.xl import xl_app, xl_data
from PHX.xl.xl_data import col_offset


class NoEmptyConstructorError(Exception):
    """Raised when no empty constructor slots remain in the PHPP 'U-Values' worksheet."""

    def __init__(self):
        """Raises if there are no empty COnstructors in the worksheet."""
        self.msg = "No empty constructors found. Please remove some constructors and try again."
        super().__init__(self.msg)


@dataclass
class ExistingAssemblyData:
    """Stores name, U-value, R-value, and exposure data for an existing PHPP assembly."""

    name: str
    u_value: Unit
    r_value: Unit
    ext_exposure: str
    int_exposure: str


class UValues:
    """IO Controller for the PHPP "U-Values" worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.UValues) -> None:
        self.xl = _xl
        self.shape = _shape
        self._constructor_start_rows: list[int] = []
        self.cache = {}
        # -- {block start row: (Rsi-selector, Rse-selector)} as written, so that
        # -- 'activate_variants' can restore them after it clears the constructor blocks.
        self._surface_resistance_selectors: dict[int, tuple[str, str]] = {}
        # -- The block and the PHPP ID of each Assembly, by its 'id_num'.
        self._start_row_by_id_num: dict[int, int] = {}
        self._phpp_ids: dict[int, str] = {}

    # -------------------------------------------------------------------------
    # -- Getters

    @property
    def all_constructor_start_rows(self) -> list[int]:
        """Return a list of all of the PHPP Constructor starting rows"""
        if not self._constructor_start_rows:
            self._constructor_start_rows = self.get_start_rows()
        return self._constructor_start_rows

    @property
    def used_constructor_start_rows(self) -> Generator[int, None, None]:
        """Return the PHPP Constructors that have any data in them, one at a time."""
        for row_num in self.all_constructor_start_rows:
            name_col = self.shape.constructor.inputs.display_name.column
            name_range = f"{name_col}{row_num + self.shape.constructor.inputs.name_row_offset}"
            if self.xl.get_data(self.shape.name, name_range):
                yield row_num

    def get_start_rows(self, _row_start: int = 1, _row_end: int = 1730) -> list[int]:
        """Reads through the U-Values worksheet and finds each of the constructor 'start' (title) rows.

        Arguments:
        ----------
            * _row_start: (int) default=1
            * _row_end: (int) default=1730

        Returns:
        -------
            * (List[int]): A list of all of the starting title row numbers found.
        """

        # -- Get the data from Excel in one operation
        col_data = _read_column_with_integrity_guard(
            self.xl, self.shape.name, self.shape.constructor.locator_col_header, _row_start, _row_end
        )

        # -- Find the starting row numbers
        constructors: list[int] = []
        for i, value in enumerate(col_data):
            if value in (self.shape.constructor.locator_string_header, "Bauteil Nr."):
                constructors.append(i)

        return constructors

    def get_constructor_phpp_id_by_row_num(self, _start_row: int) -> str:
        """Return the PHPP ID ("01ud-Exterior Wall") of the constructor block that starts at '_start_row'.

        Raises ResolveComponentIDException if the ID cell is empty: PHPP cannot resolve "None-Exterior Wall",
        and leaves the U-value of every surface that uses it blank.
        """
        inputs = self.shape.constructor.inputs
        row = _start_row + inputs.name_row_offset
        name_column = str(inputs.display_name.column)
        id_address = f"{col_offset(name_column, inputs.phpp_id_num_col_offset)}{row}"
        name = self.xl.get_data(self.shape.name, f"{name_column}{row}")
        prefix = self.xl.get_data(self.shape.name, id_address)
        if prefix is None or not str(prefix).strip():
            raise ResolveComponentIDException(name, self.shape.name, id_address)
        return f"{prefix}-{name or ''}"

    def get_constructor_phpp_id(self, _phx_construction: PhxConstructionOpaque) -> str:
        """Return the PHPP ID of an Assembly written by 'write_constructor_blocks'.

        The ID comes from the Assembly's own block, so Assemblies that share a name keep their own U-values.
        Raises KeyError if the Assembly was not written.
        """
        id_num = _phx_construction.id_num
        if id_num not in self._phpp_ids:
            self._phpp_ids[id_num] = self.get_constructor_phpp_id_by_row_num(self._start_row_by_id_num[id_num])
        return self._phpp_ids[id_num]

    def get_constructor_phpp_id_by_name(
        self,
        _name: str,
        _row_start: int = 1,
        _row_end: int = 1730,
        _use_cache: bool = False,
    ) -> str | None:
        """Returns the full PHPP-style value for the first constructor with a specified name.

        ie: "Exterior Wall" in constructor 1 will return "01ud-Exterior Wall"

        Only the name cell of each block is searched, because the layer names are in the same column.
        Assemblies can share a name: use 'get_constructor_phpp_id' for one that PHX has written.

        Argument:
        ---------
            * _name: (str) The name to search for.
            * _row_start: (int) default=1
            * _row_end: (int) default=1730

        Returns:
        --------
            * (Optional[str]): The full PHPP-style id for the construction. ie: "01ud-MyConstruction"
        """

        if _use_cache:
            try:
                return self.cache[_name]
            except KeyError:
                pass

        self.xl.forget_column_reads(self.shape.name)  # -- a user can rename an Assembly between two calls
        for start_row, name in self._get_constructor_names():
            if name == _name and _row_start <= start_row + self.shape.constructor.inputs.name_row_offset <= _row_end:
                self.cache[_name] = self.get_constructor_phpp_id_by_row_num(start_row)
                return self.cache[_name]
        return None

    def _get_constructor_names(self) -> list[tuple[int, object]]:
        """Return the (start row, name) of every constructor block, from the top down. An unused block has no name."""
        if not (start_rows := self.all_constructor_start_rows):
            return []
        inputs = self.shape.constructor.inputs
        first_row = start_rows[0] + inputs.name_row_offset
        names = _read_column_with_integrity_guard(
            self.xl,
            self.shape.name,
            str(inputs.display_name.column),
            first_row,
            start_rows[-1] + inputs.name_row_offset,
        )
        return [(row, names[row - start_rows[0]]) for row in start_rows]

    def get_used_constructor_names(self) -> list[str]:
        """Return a sorted list of the used construction names."""
        return sorted(name for _, name in self._get_constructor_names() if name)  # type: ignore

    def get_constructor_r_si_type(self, _row_num: int) -> str:
        """Return "Wall", "Roof" or "Floor" depending on the constructor type."""
        col = self.shape.constructor.inputs.r_si.column
        row_num = _row_num + self.shape.constructor.inputs.rsi_row_offset
        return str(self.xl.get_data(self.shape.name, f"{col}{row_num}"))

    def get_constructor_r_se_type(self, _row_num: int) -> str:
        """Return "Ground", "Outdoor air" or "Ventilated" depending on the constructor type."""
        col = self.shape.constructor.inputs.r_se.column
        row_num = _row_num + self.shape.constructor.inputs.rse_row_offset
        return str(self.xl.get_data(self.shape.name, f"{col}{row_num}"))

    def get_constructor_name(self, _row_num: int) -> str:
        """Return the name of the constructor at the specified row."""
        col = self.shape.constructor.inputs.display_name.column
        row_num = _row_num + self.shape.constructor.inputs.name_row_offset
        return str(self.xl.get_data(self.shape.name, f"{col}{row_num}"))

    def get_first_empty_constructor_start_row(self) -> int:
        """Return the first empty constructor's row number."""
        for row_num in self.all_constructor_start_rows:
            name = self.get_constructor_name(row_num)
            if not self.get_constructor_name(row_num) or name == "None":
                return row_num
        else:
            raise NoEmptyConstructorError

    def get_constructor_u_value(self, _row_num: int) -> Unit:
        """Return the U-Value of the constructor at the specified row."""
        col = self.shape.constructor.inputs.result_val_col
        row_num = _row_num + self.shape.constructor.inputs.result_val_row_offset
        value = float(self.xl.get_data(self.shape.name, f"{col}{row_num}"))
        unit_type = self.shape.constructor.inputs.result_val_unit

        #  -- Handle the fact it might be SI or IP units
        if unit_type == "W/M2K":
            # -- It is already a U-Value
            return Unit(value, unit_type)
        else:
            # -- It is an R-Value, so return the inverse
            return Unit(value, unit_type).inverse()

    def get_constructor_r_value(self, _row_num: int) -> Unit:
        """Return the U-Value of the constructor at the specified row."""
        col = self.shape.constructor.inputs.result_val_col
        row_num = _row_num + self.shape.constructor.inputs.result_val_row_offset
        value = float(self.xl.get_data(self.shape.name, f"{col}{row_num}"))
        unit_type = self.shape.constructor.inputs.result_val_unit

        #  -- Handle the fact it might be SI or IP units
        if unit_type == "W/M2K":
            # -- It is an U-Value, so return the inverse
            return Unit(value, unit_type).inverse()
        else:
            # -- It is already an R-Value
            return Unit(value, unit_type)

    # -------------------------------------------------------------------------
    # -- Writers

    def write_single_PHX_construction(self, _phx_construction, _start_row) -> None:
        """Write a single PHX Construction to the PHPP worksheet."""
        new_constructor = uvalues_constructor.ConstructorBlock(self.shape, _phx_construction)
        self.write_single_constructor_block(new_constructor, _start_row)

    def write_single_constructor_block(
        self, _construction: uvalues_constructor.ConstructorBlock, _start_row: int
    ) -> None:
        """Write a single Construction with all the layers to the PHPP worksheet."""
        self._forget_assembly_at(_start_row)
        self._start_row_by_id_num[_construction.phx_construction.id_num] = _start_row
        self._surface_resistance_selectors[_start_row] = (
            _construction.r_si_selector,
            _construction.r_se_selector,
        )

        for item in _construction.create_xl_items(self.shape.name, _start_row):
            self.xl.write_xl_item(item)

    def check_constructor_capacity(self, _required: int) -> None:
        """Raise UValuesCapacityException if the worksheet has fewer than '_required' constructor blocks.

        Locates the blocks again each time, so a write never relies on positions found before a recalculation.
        """
        self._constructor_start_rows = self.get_start_rows()
        available = len(self.all_constructor_start_rows)
        if _required > available:
            raise UValuesCapacityException(self.shape.name, _required, available)

    def write_constructor_blocks(self, _const_blocks: list[uvalues_constructor.ConstructorBlock]) -> None:
        """Replace every Assembly on the U-Values worksheet with a list of ConstructorBlocks.

        Raises UValuesCapacityException, before clearing anything, if they do not all fit.
        """
        self.check_constructor_capacity(len(_const_blocks))
        self.clear_all_constructor_data(_clear_name=True)

        for construction, start_row in zip(_const_blocks, self.all_constructor_start_rows, strict=False):
            self.write_single_constructor_block(construction, start_row)

    def _forget_assembly_at(self, _start_row: int) -> None:
        """Drop what is kept about the Assembly in a block, because the block is about to change."""
        self.cache.clear()  # -- keyed by name, so any entry could be this block's
        self._phpp_ids.clear()
        self._surface_resistance_selectors.pop(_start_row, None)
        for id_num in [id_num for id_num, row in self._start_row_by_id_num.items() if row == _start_row]:
            del self._start_row_by_id_num[id_num]

    def add_new_phx_construction(self, _phx_construction: PhxConstructionOpaque) -> str:
        """Add a new PHX Construction to the PHPP worksheet in the first empty slot found.

        Returns:
        --------
            * (str): The PHPP-id of the new construction.
        """
        new_constructor = uvalues_constructor.ConstructorBlock(self.shape, _phx_construction)
        start_row = self.get_first_empty_constructor_start_row()
        self.write_single_constructor_block(new_constructor, start_row)

        return self.get_constructor_phpp_id_by_row_num(start_row)

    # -------------------------------------------------------------------------
    # -- Removers

    def clear_single_constructor_data(self, _row_num, _clear_name: bool = False) -> None:
        """Clears the existing data from a single constructor block."""
        # -- main body data
        data_block_start = f"{self.shape.constructor.inputs.sec_1_description.column}{_row_num + self.shape.constructor.inputs.first_layer_row_offset}"
        data_block_end = f"{self.shape.constructor.inputs.thickness.column}{_row_num + self.shape.constructor.inputs.last_layer_row_offset}"
        data_block_range = f"{data_block_start}:{data_block_end}"
        self.xl.write_xl_item(xl_data.XlItem(self.shape.name, data_block_range, None))

        # -- surface films
        self.xl.write_xl_item(
            xl_data.XlItem(
                self.shape.name,
                f"{self.shape.constructor.inputs.r_si.column}{_row_num + 4}:{self.shape.constructor.inputs.r_se.column}{_row_num + 5}",
                None,
            )
        )

        # -- Assembly Name (Sometimes, like with Variants, will want to keep this)
        if _clear_name:
            self._forget_assembly_at(_row_num)
            self.xl.write_xl_item(
                xl_data.XlItem(
                    self.shape.name,
                    f"{self.shape.constructor.inputs.display_name.column}{_row_num + self.shape.constructor.inputs.name_row_offset}",
                    None,
                )
            )

    def clear_all_constructor_data(self, _clear_name: bool = True) -> None:
        """Remove all of the existing input data from all of the constructors in the PHPP."""
        for row_num in self.all_constructor_start_rows:
            self.clear_single_constructor_data(row_num, _clear_name)
        self._clear_inputs_outside_the_layer_rows(self.all_constructor_start_rows)

    def _clear_inputs_outside_the_layer_rows(self, _start_rows: list[int]) -> None:
        """Clear the section 2 and 3 percentages and the Variants layer link of the blocks at '_start_rows'."""
        inputs = self.shape.constructor.inputs
        for column, row_offset in (
            (str(inputs.sec_2_percentage.column), inputs.sec_2_percentage.row),
            (str(inputs.sec_3_percentage.column), inputs.sec_3_percentage.row),
            (inputs.variants_layer_name, inputs.first_layer_row_offset),
        ):
            rows = [start_row + row_offset for start_row in _start_rows]
            if not rows:
                return
            values = _read_column_with_integrity_guard(self.xl, self.shape.name, column, rows[0], rows[-1])
            for row in rows:
                if _cell_has_value(values[row - rows[0]]):
                    self.xl.write_xl_item(xl_data.XlItem(self.shape.name, f"{column}{row}", None))

    # -------------------------------------------------------------------------

    def activate_variants(self, _assembly_phpp_ids: list[VariantAssemblyLayerName]) -> list[str]:
        """Connect all the links to make the 'Variants' page drive the input values.

        An Assembly with no entry in '_assembly_phpp_ids' is not linked, and keeps its own layers. Assemblies
        that share a name take the entries with that name in order, from the top of the worksheet down.

        Returns:
        --------
            * list[str]: The names of the Assemblies that were not linked.
        """
        inputs = self.shape.constructor.inputs
        ids_by_name: dict[str, list[str]] = {}
        for variant_layer_id in _assembly_phpp_ids:
            ids_by_name.setdefault(variant_layer_id.display_name, []).append(variant_layer_id.phpp_id)

        links: dict[int, str] = {}
        not_linked: dict[int, str] = {}
        for start_row, name in self._get_constructor_names():
            if _cell_has_value(name):
                if phpp_ids := ids_by_name.get(str(name)):
                    links[start_row] = phpp_ids.pop(0)
                else:
                    not_linked[start_row] = str(name)
            elif start_row in self._start_row_by_id_num.values():
                not_linked[start_row] = "(an Assembly with no name)"

        rows_to_clear = [row for row in self.all_constructor_start_rows if row not in not_linked]
        for start_row in rows_to_clear:
            self.clear_single_constructor_data(start_row, _clear_name=False)
        self._clear_inputs_outside_the_layer_rows(rows_to_clear)

        for start_row, phpp_id in links.items():
            layer_row = start_row + inputs.first_layer_row_offset
            for column, value in (
                (inputs.variants_layer_name, phpp_id),
                (inputs.sec_1_conductivity.column, f"={inputs.variants_conductivity}{layer_row}"),
                (inputs.thickness.column, f"={inputs.variants_thickness}{layer_row}"),
            ):
                self.xl.write_xl_item(xl_data.XlItem(self.shape.name, f"{column}{layer_row}", value))

            # -- Restore the surface-resistance selectors cleared above. Without
            # -- them PHPP leaves the block's U-value blank.
            self.write_surface_resistance_selectors(start_row)

        return list(not_linked.values())

    def write_surface_resistance_selectors(self, _row_num: int) -> None:
        """Write the Rsi / Rse selectors for a single constructor block.

        Uses the selectors recorded when the block was written. An assembly which was
        not written by this connection falls back to the PHPP defaults (wall / outdoor air).
        """
        inputs = self.shape.constructor.inputs
        r_si_selector, r_se_selector = self._surface_resistance_selectors.get(
            _row_num, (inputs.r_si_selectors.wall, inputs.r_se_selectors.exterior)
        )

        self.xl.write_xl_item(
            xl_data.XlItem(self.shape.name, f"{inputs.r_si.column}{_row_num + inputs.rsi_row_offset}", r_si_selector)
        )
        self.xl.write_xl_item(
            xl_data.XlItem(self.shape.name, f"{inputs.r_se.column}{_row_num + inputs.rse_row_offset}", r_se_selector)
        )

    def get_all_envelope_assemblies(self) -> list[ExistingAssemblyData]:
        assemblies: list[ExistingAssemblyData] = []

        for row_num in self.used_constructor_start_rows:
            existing_assembly = ExistingAssemblyData(
                self.get_constructor_name(row_num),
                self.get_constructor_u_value(row_num),
                self.get_constructor_r_value(row_num),
                self.get_constructor_r_se_type(row_num),
                self.get_constructor_r_si_type(row_num),
            )
            assemblies.append(existing_assembly)

        return assemblies
