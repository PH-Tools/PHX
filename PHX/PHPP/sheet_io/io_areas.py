# -*- Python Version: 3.10 -*-

"""Controller Class for the PHPP "Areas" worksheet."""

from __future__ import annotations

from collections.abc import Collection, Generator, Sequence

from ph_units.unit_type import Unit

from PHX.PHPP.phpp_localization import shape_model
from PHX.PHPP.phpp_model import areas_custom_groups, areas_data, areas_surface, areas_thermal_bridges
from PHX.PHPP.sheet_io._row_capacity import find_last_numbered_row, rows_that_fit
from PHX.PHPP.sheet_io._stale_rows import (
    _cell_has_value,
    _read_column_with_integrity_guard,
    clear_rows,
    input_columns,
    warn_or_clear_stale_rows,
)
from PHX.PHPP.sheet_io.io_exceptions import ResolveComponentIDException
from PHX.xl import xl_app, xl_data
from PHX.xl.xl_data import col_offset


class AreasInputLocation:
    """Generic input item for Areas worksheet items."""

    def __init__(
        self,
        _xl: xl_app.XLConnection,
        _sheet_name: str,
        _search_col: str,
        _search_item: str,
        _input_row_offset: int,
    ):
        self.xl = _xl
        self.sheet_name = _sheet_name
        self.search_col = _search_col
        self.search_item = _search_item
        self.input_row_offset = _input_row_offset

    def find_input_row(self, _row_start: int = 1, _row_end: int = 200) -> int:
        """Return the row number where the search-item is found input."""
        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.sheet_name,
            _col=self.search_col,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        for i, val in enumerate(xl_data, start=_row_start):
            if self.search_item in str(val):
                return i + self.input_row_offset

        raise Exception(
            f'\n\tError: Not able to find the "{self.search_item}" input '
            f'section of the "{self.sheet_name}" worksheet? Please be sure '
            f'the item is note with the "{self.search_item}" flag in column {self.search_col}?'
        )


class Surfaces:
    """Reads and writes surface data to the PHPP 'Areas' worksheet."""

    def __init__(
        self,
        _xl: xl_app.XLConnection,
        _shape: shape_model.Areas,
        _group_type_exposures: dict[int, str],
    ) -> None:
        self.xl = _xl
        self.shape = _shape
        self._section_header_row: int | None = None
        self._section_first_entry_row: int | None = None
        self._section_last_entry_row: int | None = None
        self.surface_cache = {}
        self.group_type_exposures = _group_type_exposures

    @property
    def section_header_row(self) -> int:
        """Return the row number of the 'Area input' section header."""
        if not self._section_header_row:
            self._section_header_row = self.find_section_header_row()
        return self._section_header_row

    @property
    def section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the 'Area input' section."""
        if not self._section_first_entry_row:
            self._section_first_entry_row = self.find_section_first_entry_row()
        return self._section_first_entry_row

    @property
    def section_last_entry_row(self) -> int:
        """Return the row number of the last user-input entry row in the 'Area input' section."""
        if not self._section_last_entry_row:
            self._section_last_entry_row = self.find_section_last_entry_row()
        return self._section_last_entry_row

    @property
    def row_capacity(self) -> int:
        """Return the number of surface rows on the open worksheet, including rows the user added."""
        return self.section_last_entry_row - self.section_first_entry_row + 1

    def find_section_header_row(self, _row_start: int = 1, _row_end: int = 100) -> int:
        """Return the row number of the 'Area input' section header."""

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.surface_rows.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        # -- The data begins at '_row_start', so enumerate from there: the
        # -- caller wants a worksheet row number, not an index into the block.
        for i, val in enumerate(xl_data, start=_row_start):
            if val == self.shape.surface_rows.locator_string_header:
                return i

        raise Exception(
            f'\n\tError: Not able to find the "Areas input" input section of '
            f'the "{self.shape.name}" worksheet? Please be sure the section begins '
            f'with the "{self.shape.surface_rows.locator_string_header}" flag in '
            f"column {self.shape.surface_rows.locator_col_header}."
        )

    def find_section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the 'Area input' section."""

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.surface_rows.locator_col_entry,
            _row_start=self.section_header_row,
            _row_end=self.section_header_row + 25,
        )

        for i, val in enumerate(xl_data, start=self.section_header_row):
            try:
                val = str(int(val))  # type: ignore - Value comes in as  "1.0" from Excel?
            except:
                continue

            if val == self.shape.surface_rows.locator_string_entry:
                return i

        raise Exception('\n\tError: Not able to find the first surface entry row in the "Areas input" section?')

    def find_section_last_entry_row(self, _start_row: int | None = None) -> int:
        """Return the row number of the last user-input entry row in the 'Area input' section."""

        return find_last_numbered_row(
            self.xl,
            self.shape.name,
            self.shape.surface_rows.locator_col_entry,
            _start_row or self.section_first_entry_row,
        )

    def get_surface_phpp_id_by_name(self, _name: str, _use_cache: bool = False) -> str:
        """Return the PHPP-Style id ("1-NorthRoofSurface", ...) when given the surface name."""

        # -- Try and return the Cached value first.
        if _use_cache:
            try:
                return self.surface_cache[_name]
            except KeyError:
                pass

        row = self.xl.get_row_num_of_value_in_column(
            sheet_name=self.shape.name,
            row_start=self.section_first_entry_row,
            row_end=self.section_last_entry_row,
            col=str(self.shape.surface_rows.inputs.description.column),
            find=_name,
        )

        if not row:
            raise Exception(
                f"Error: Cannot locate the phpp surface named: {_name} in"
                f"column {self.shape.surface_rows.inputs.description.column}?"
            )

        # -- Figure out the right full PHPP name, with the ID-number prefix
        prefix_range = f"{col_offset(str(self.shape.surface_rows.inputs.description.column), -1)}{row}"
        prefix_value = self.xl.get_data(self.shape.name, prefix_range)

        try:
            prefix_value = str(prefix_value)  # prefix_value comes in from excel as "1.0"
            prefix_value = float(prefix_value)  # Can't convert "1.0" -> 1 directly??
            prefix_value = int(prefix_value)
        except:
            msg = (
                f"\n\tError: Something went wrong trying to find the PHPP-ID "
                f"number for the surface: '{_name}'? Expected to find an integer "
                f"value but got: '{prefix_value}' at {self.shape.name}:{prefix_range}"
            )
            raise Exception(msg)

        self.xl.output(f"Getting PHPP Surface id for {_name}")
        name = f"{prefix_value}-{_name}"

        # -- Save in cache
        self.surface_cache[_name] = name

        return name

    def get_phpp_ids_in_row_order(self, _names: Sequence[str]) -> list[str]:
        """Return the PHPP ID ("1-NorthRoofSurface", ...) of each surface, from the first entry row down.

        '_names' are the names of the surfaces in the order they were written. Two surfaces can share a name, so
        the ID comes from the row. The result is shorter than '_names' if they do not all fit on the worksheet.
        Raises ResolveComponentIDException if the row number beside a surface is empty.
        """
        if not _names:
            return []
        names = _names[: self.row_capacity]
        id_column = col_offset(str(self.shape.surface_rows.inputs.description.column), -1)
        start = self.section_first_entry_row
        numbers = _read_column_with_integrity_guard(self.xl, self.shape.name, id_column, start, start + len(names) - 1)
        for row, (number, name) in enumerate(zip(numbers, names, strict=True), start=start):
            if number is None or not str(number).strip():
                raise ResolveComponentIDException(name, self.shape.name, f"{id_column}{row}")
        # -- The number comes in from Excel as 1.0
        return [f"{int(float(str(number)))}-{name}" for number, name in zip(numbers, names, strict=True)]

    def get_all_construction_names(self) -> set[str]:
        """Return a set of all the construction names used in the Areas worksheet."""
        assembly_data = self.xl.get_single_column_data(
            self.shape.name,
            str(self.shape.surface_rows.inputs.assembly_id.column),
            self.section_first_entry_row,
            self.section_last_entry_row,
        )
        return {areas_surface.get_name_from_assembly_id(_d) for _d in assembly_data}

    @property
    def all_surface_rows(
        self,
    ) -> Generator[tuple[int, areas_surface.ExistingSurfaceRow], None, None]:
        """Return a generator of all the row_nums and surface rows in the Areas worksheet.

        Yields:
        -------
            * Tuple[int, ExistingSurfaceRow]: The row-number and the surface row object.
        """

        for i in range(self.section_first_entry_row, self.section_last_entry_row + 1):
            existing_surface_row = areas_surface.ExistingSurfaceRow(
                self.shape,
                self.xl.get_single_row_data(self.shape.name, i),
                self.group_type_exposures,
            )
            yield i, existing_surface_row


class ThermalBridges:
    """Reads and writes thermal bridge data to the PHPP 'Areas' worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Areas) -> None:
        self.xl = _xl
        self.shape = _shape
        self._section_header_row: int | None = None
        self._section_first_entry_row: int | None = None
        self._section_last_entry_row: int | None = None

    @property
    def section_header_row(self) -> int:
        if not self._section_header_row:
            self._section_header_row = self.find_section_header_row()
        return self._section_header_row

    @property
    def section_first_entry_row(self) -> int:
        if not self._section_first_entry_row:
            self._section_first_entry_row = self.find_section_first_entry_row()
        return self._section_first_entry_row

    @property
    def section_last_entry_row(self) -> int:
        """Return the row number of the last user-input entry row in the 'Thermal Bridge input' section."""
        if not self._section_last_entry_row:
            self._section_last_entry_row = self.find_section_last_entry_row()
        return self._section_last_entry_row

    @property
    def row_capacity(self) -> int:
        """Return the number of thermal bridge rows on the open worksheet, including rows the user added."""
        return self.section_last_entry_row - self.section_first_entry_row + 1

    def find_section_header_row(self, _row_start: int = 100, _row_end: int = 500) -> int:
        """Return the row number of the 'Thermal Bridge input' section header."""

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.thermal_bridge_rows.locator_col_header,
            _row_start=_row_start,
            _row_end=_row_end,
        )

        for i, val in enumerate(xl_data, start=_row_start):
            if val == self.shape.thermal_bridge_rows.locator_string_header:
                return i

        # -- If isn't found in the first batch of data, recursively look further.
        if _row_end < 10_000:
            return self.find_section_header_row(
                _row_start=_row_end,
                _row_end=_row_end + 1_000,
            )

        raise Exception(
            f'\n\tError: Not able to find the "Thermal Bridge input" input section of '
            f'the "{self.shape.name}" worksheet? Please be sure the section begins '
            f'with the "{self.shape.thermal_bridge_rows.locator_string_header}" flag in '
            f"column {self.shape.thermal_bridge_rows.locator_col_header}."
        )

    def find_section_first_entry_row(self) -> int:
        """Return the row number of the very first user-input entry row in the 'Thermal Bridge input' section."""

        xl_data = self.xl.get_single_column_data(
            _sheet_name=self.shape.name,
            _col=self.shape.thermal_bridge_rows.locator_col_entry,
            _row_start=self.section_header_row,
            _row_end=self.section_header_row + 25,
        )

        for i, val in enumerate(xl_data, start=self.section_header_row):
            try:
                val = str(int(val))  # type: ignore - Value comes in as  "1.0" from Excel?
            except:
                continue

            if val == self.shape.thermal_bridge_rows.locator_string_entry:
                return i

        raise Exception(
            '\n\tError: Not able to find the first Thermal Bridge entry row in the "Thermal Bridge input" section?'
        )

    def find_section_last_entry_row(self) -> int:
        """Return the row number of the last user-input entry row in the 'Thermal Bridge input' section."""
        return find_last_numbered_row(
            self.xl,
            self.shape.name,
            self.shape.thermal_bridge_rows.locator_col_entry,
            self.section_first_entry_row,
        )


class Areas:
    """IO Controller for the PHPP Areas worksheet."""

    def __init__(self, _xl: xl_app.XLConnection, _shape: shape_model.Areas) -> None:
        self.xl = _xl
        self.shape = _shape
        self.group_type_exposures = self.get_group_type_exposures()
        self.surfaces = Surfaces(self.xl, self.shape, self.group_type_exposures)
        self.thermal_bridges = ThermalBridges(self.xl, self.shape)

    def _write_block_rows(
        self,
        _rows: Sequence[areas_surface.SurfaceRow | areas_thermal_bridges.ThermalBridgeRow],
        _block: Surfaces | ThermalBridges,
        _section_name: str,
        _inputs: shape_model.AreasSurfaceInputs | shape_model.AreasThermalBridgeInputs,
        _clear_stale: bool,
    ) -> None:
        """Write the rows that fit in an entry block, then check the rows below them."""
        if not _rows and not _clear_stale:
            return

        rows = rows_that_fit(
            self.xl,
            _rows,
            _warning="PHPPAreasCapacityWarning",
            _sheet_name=self.shape.name,
            _section_name=_section_name,
            _capacity=_block.row_capacity,
        )
        start = _block.section_first_entry_row
        row_items = [row.create_xl_items(self.shape.name, _row_num=i) for i, row in enumerate(rows, start=start)]
        for item in xl_data.merge_xl_item_rows(row_items):
            self.xl.write_xl_item(item)

        warn_or_clear_stale_rows(
            self.xl,
            _sheet_name=self.shape.name,
            _section_name=_section_name,
            _search_columns=[str(_inputs.quantity.column)],
            _clear_columns=input_columns(_inputs),
            _row_start=start + len(rows),
            _row_end=_block.section_last_entry_row,
            _clear_stale=_clear_stale,
        )

    def write_thermal_bridges(
        self, _tbs: list[areas_thermal_bridges.ThermalBridgeRow], *, clear_stale: bool = False
    ) -> None:
        """Write the thermal bridge data to the PHPP Areas worksheet.

        Thermal bridges past the last entry row are left out, with a warning. Also warns if filled
        rows remain below the written ones; pass clear_stale=True to clear those rows as well.
        """
        self._write_block_rows(
            _tbs, self.thermal_bridges, "Thermal bridges", self.shape.thermal_bridge_rows.inputs, clear_stale
        )

    def write_surfaces(self, _surfaces: list[areas_surface.SurfaceRow], *, clear_stale: bool = False) -> None:
        """Write the surface data to the PHPP Areas worksheet.

        Surfaces past the last entry row are left out, with a warning. Also warns if filled
        rows remain below the written ones; pass clear_stale=True to clear those rows as well.
        """
        self.surfaces.surface_cache.clear()  # -- a surface can move to another row, which changes its PHPP id
        self._write_block_rows(_surfaces, self.surfaces, "Surfaces", self.shape.surface_rows.inputs, clear_stale)

    def _create_input_location_object(self, _phpp_model_obj: areas_data.AreasInput) -> AreasInputLocation:
        """Create and setup the AreasInputLocation object with the correct data."""
        phpp_obj_shape: shape_model.AreasDataInput = getattr(self.shape, _phpp_model_obj.input_type)
        return AreasInputLocation(
            _xl=self.xl,
            _sheet_name=self.shape.name,
            _search_col=phpp_obj_shape.locator_col,
            _search_item=phpp_obj_shape.locator_string,
            _input_row_offset=phpp_obj_shape.input_row_offset,
        )

    def write_item(self, _phpp_model_obj: areas_data.AreasInput) -> None:
        """Write the VerificationInputItem item out to the PHPP Areas Worksheet."""
        input_object = self._create_input_location_object(_phpp_model_obj)
        input_row = input_object.find_input_row()
        xl_item = _phpp_model_obj.create_xl_item(self.shape.name, input_row)
        self.xl.write_xl_item(xl_item)

    def write_custom_group_summaries(
        self, _groups: Collection[areas_custom_groups.CustomAreaGroup], *, clear_stale: bool = False
    ) -> None:
        """Write the temperature zone, description and reduction factors of the custom area groups (12-14) in use.

        WHY: PHPP needs the summary row of a custom group populated so it routes the group's UA to the correct
        transmission loss column (R112 for ambient "A", R113 for ground "B"), or gives an attached Zone its
        reduction factors ("X", "Y", "Z").

        Also warns about what an earlier export or the user left in these rows; pass clear_stale=True to clear it.
        """
        factor_columns = self.shape.summary_rows.temperature_factors
        if not _groups and not factor_columns:
            return

        groups = [areas_custom_groups.CustomAreaGroup(*group) for group in _groups]
        group_numbers = _read_column_with_integrity_guard(
            self.xl, self.shape.name, self.shape.summary_rows.group_number, 1, 30
        )
        rows: dict[int, int] = {}
        for row, value in enumerate(group_numbers, start=1):
            try:
                rows.setdefault(int(value), row)  # type: ignore[call-overload]
            except (TypeError, ValueError):
                continue

        row_items: list[list[xl_data.XlItem]] = []
        for group in groups:
            if not (row := rows.get(group.number)):
                continue
            values = {
                self.shape.summary_rows.temp_zones: group.temp_zone,
                self.shape.summary_rows.area_type: group.description,
            }
            if group.factors and factor_columns:
                values |= {getattr(factor_columns, name): value for name, value in group.factors._asdict().items()}
            row_items.append(
                [xl_data.XlItem(self.shape.name, f"{column}{row}", value) for column, value in values.items()]
            )
        for item in xl_data.merge_xl_item_rows(row_items):
            self.xl.write_xl_item(item)

        if factor_columns:
            self._check_custom_group_leftovers(groups, rows, factor_columns, clear_stale)

    def _check_custom_group_leftovers(
        self,
        _groups: Collection[areas_custom_groups.CustomAreaGroup],
        _rows: dict[int, int],
        _factor_columns: shape_model.AreasTemperatureFactors,
        _clear_stale: bool,
    ) -> None:
        """Warn about old entries in the rows of the custom groups, and clear them if '_clear_stale'.

        Old factors beside a group that this export uses for outdoor air or the ground are always cleared:
        'Verification' multiplies each group with the factors in its row, whatever its temperature zone is.
        """
        groups = {group.number: group for group in _groups}
        factors = list(dict(_factor_columns).values())
        summary = self.shape.summary_rows
        rows = {number: _rows[number] for number in areas_custom_groups.ATTACHED_ZONE_LETTERS if number in _rows}
        rows = {number: row for number, row in rows.items() if number not in groups or not groups[number].factors}
        if not rows:
            return
        first_row = min(rows.values())
        cells_by_column = {
            column: _read_column_with_integrity_guard(self.xl, self.shape.name, column, first_row, max(rows.values()))
            for column in (summary.temp_zones, summary.area_type, *factors)
        }
        for number, row in rows.items():
            group = groups.get(number)
            columns = factors if group else list(cells_by_column)
            # -- A formula with an empty result reads back like an empty cell, but it can give a factor later.
            filled = [
                column
                for column in columns
                if _cell_has_value(cells_by_column[column][row - first_row])
                or (group and self.xl.get_formula(self.shape.name, f"{column}{row}"))
            ]
            if not filled:
                continue

            cells = ", ".join(f"{column}{row}" for column in filled)
            if group:
                self.xl.warn(
                    f"\nPHPPAreaGroupWarning: the temperature reduction factors in {cells} on worksheet "
                    f"'{self.shape.name}' were cleared. They are from an earlier export or typed by hand, and area "
                    f"group {number} now has temperature zone '{group.temp_zone}', which takes none.\n"
                )
            else:
                self.xl.warn(
                    f"\nPHPPAreaGroupWarning: this export does not use area group {number}, but its row on worksheet "
                    f"'{self.shape.name}' has entries from an earlier export or typed by hand ({cells}). "
                    f"{'They were cleared.' if _clear_stale else 'They should be cleared or verified.'}\n"
                )
            if group or _clear_stale:
                clear_rows(self.xl, self.shape.name, filled, [row])

    def get_group_type_exposures(self) -> dict[int, str]:
        """Return the group type exposures dictionary from the PHPP Areas worksheet."""
        zone_type_letters = self.xl.get_single_column_data(
            self.shape.name,
            self.shape.summary_rows.temp_zones,
            1,
            30,
        )
        zone_group_numbers = self.xl.get_single_column_data(
            self.shape.name,
            self.shape.summary_rows.group_number,
            1,
            30,
        )

        d = {}
        for group_num, temp_zone in zip(zone_group_numbers, zone_type_letters, strict=False):
            if not group_num or not temp_zone:
                continue

            try:
                d[int(group_num)] = temp_zone
            except TypeError:
                pass
            except ValueError:
                pass
        return d

    def get_total_net_wall_area(self) -> Unit:
        """Return the total net (apertures punched) wall area from the PHPP Areas worksheet."""
        item = self.shape.defined_ranges.exposed_wall_area
        value = self.xl.get_single_data_item(self.shape.name, f"{item.column}{item.row}")
        return Unit(float(value or 0.0), str(item.unit))

    def get_total_net_roof_area(self) -> Unit:
        """Return the total net (apertures punched) Roof area from the PHPP Areas worksheet."""
        item = self.shape.defined_ranges.roof_ceiling_area
        value = self.xl.get_single_data_item(self.shape.name, f"{item.column}{item.row}")
        return Unit(float(value or 0.0), str(item.unit))

    def get_total_vertical_window_area(self) -> Unit:
        """Return the total window area from the PHPP Areas worksheet.


        Note: this value includes any non-horizontal windows and so may include "skylights",
        if the skylights are on sloped roof surfaces. Use the
        io_windows.get_total_window_area() function to get the total window area only.
        """
        unit_type = self.shape.defined_ranges.window_area_north.unit
        start = self.shape.defined_ranges.window_area_north.xl_range
        end = self.shape.defined_ranges.window_area_west.xl_range
        _range = f"{start}:{end}"

        xl_data: list[float] = self.xl.get_data(self.shape.name, _range)  # type: ignore
        unit_data: list[Unit] = [Unit(v, str(unit_type)) for v in xl_data]

        return sum(unit_data) or Unit(0.0, str(unit_type))

    def get_total_horizontal_window_area(self) -> Unit:
        """Return the total skylight area from the PHPP Areas worksheet.

        Note: this value includes ONLY flat windows and not all the "skylights",
        if the skylights are on sloped roof surfaces. Use the
        io_windows.get_total_skylight_area() function to get the total skylight area.
        """
        item = self.shape.defined_ranges.window_area_horizontal
        value = self.xl.get_single_data_item(self.shape.name, f"{item.column}{item.row}")
        return Unit(float(value or 0.0), str(item.unit))

    def set_surface_row_construction(self, _row_num: int, _phpp_constriction_id: str) -> None:
        """Set the construction-id for the surface row in the PHPP Areas worksheet."""
        col = self.shape.surface_rows.inputs.assembly_id.column
        item = xl_data.XlItem(self.shape.name, f"{col}{_row_num}", _phpp_constriction_id)
        self.xl.write_xl_item(item)

    def set_surface_row_solar_absorptivity(self, _row_num: int, _absorptivity: float = 0.75) -> None:
        """Set the solar absorptivity for the surface row in the PHPP Areas worksheet."""
        col = self.shape.surface_rows.inputs.absorptivity.column
        item = xl_data.XlItem(self.shape.name, f"{col}{_row_num}", _absorptivity)
        self.xl.write_xl_item(item)

    def set_surface_row_emissivity(self, _row_num: int, _emissivity: float = 0.90) -> None:
        """Set the emissivity for the surface row in the PHPP Areas worksheet."""
        col = self.shape.surface_rows.inputs.emissivity.column
        item = xl_data.XlItem(self.shape.name, f"{col}{_row_num}", _emissivity)
        self.xl.write_xl_item(item)
