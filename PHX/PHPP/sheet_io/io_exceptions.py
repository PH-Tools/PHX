# -*- Python Version: 3.10 -*-

"""Exceptions used by the IO classes."""


class FindSectionMarkerException(Exception):
    """Raised when a section marker string cannot be found in a worksheet column."""

    def __init__(self, search_string, _sheet_name, _col_letter):
        """Raises when the IO controller cannot find the reference marker in a column."""
        self.msg = (
            f"\n\tError: Cannot find the the marker: '{search_string}' "
            f"in the worksheet '{_sheet_name}' column '{_col_letter}'?"
        )
        super().__init__(self.msg)


class PerReferenceAreaException(Exception):
    """Raised when the PER reference area (TFA or footprint) cannot be found."""

    def __init__(self, _sheet_name, _search_address):
        """Raises when the PER reference area (TFA / Footprint) is missing."""
        self.msg = (
            f"\n\tError: Cannot find the the reference area on '{_sheet_name}' "
            f"worksheet at location '{_search_address}'?"
        )
        super().__init__(self.msg)


class ReadDataException(Exception):
    """Raised when a value cannot be read from a PHPP worksheet cell."""

    def __init__(self, _sheet_name, _read_address):
        """Raised when there is an error reading a value from Excel."""
        self.msg = f"\n\tError: Cannot read the value from '{_sheet_name}' " f"worksheet at location '{_read_address}'?"
        super().__init__(self.msg)


class PipeHeaderNotFoundException(Exception):
    """Raised when the 'DHW+Distribution' worksheet has no header for the branch or the circulation pipes."""


class ResolveComponentIDException(Exception):
    """Raised when a component's PHPP ID cannot be built because its ID cell is empty."""

    def __init__(self, _component_name, _sheet_name, _id_address):
        """Raised when the ID cell beside a matched component name holds no value."""
        self.msg = (
            f"\n\tError: Cannot build the PHPP ID for the component "
            f"'{_component_name}': the ID cell '{_sheet_name}'!{_id_address} is "
            "empty. An unresolvable component ID is never a valid export - PHPP "
            "would silently fail to look the component up. Please check that the "
            "component is entered in the worksheet's entry section."
        )
        super().__init__(self.msg)


class UValuesCapacityException(Exception):
    """Raised when a project has more Assemblies than the PHPP 'U-Values' worksheet has blocks for."""

    def __init__(self, _sheet_name: str, _required: int, _available: int):
        """Raised before any Assembly block is cleared or written."""
        self.required = _required
        self.available = _available
        self.msg = (
            f"\n\tError: This project has {_required} Assemblies, but the PHPP '{_sheet_name}' worksheet has room "
            f"for {_available} ({_required - _available} too many). The Assemblies already in the workbook were not "
            "changed. Please combine or remove Assemblies in the model, then export again."
        )
        super().__init__(self.msg)


class SurfaceAssemblyException(Exception):
    """Raised when a surface uses an Assembly that is not in the project, so it would get no U-value."""

    def __init__(self, _surface_names: list[str]):
        """Raised before anything is written."""
        self.surface_names = _surface_names
        self.msg = (
            f"\n\tError: {len(_surface_names)} surfaces use an Assembly that is not in the project's 'assembly_types', "
            f"so PHPP would have no U-value for them: {', '.join(_surface_names)}. Nothing was written to the "
            "workbook. Please add the Assembly to the project, and assign it with 'set_assembly_type'."
        )
        super().__init__(self.msg)


class VentilatorCapacityException(Exception):
    """Raised when a project has more ventilators and exhaust units than a PHPP worksheet has rows for."""

    def __init__(self, _sheet_name: str, _required: int, _available: int, _exhaust_units: int = 0):
        """Raised before anything is written. '_required' includes the '_exhaust_units'."""
        self.required = _required
        self.available = _available
        self.msg = (
            f"\n\tError: This project has {_required - _exhaust_units} ventilators that serve a Space"
            + (f" and {_exhaust_units} different exhaust devices" if _exhaust_units else "")
            + f", but the PHPP '{_sheet_name}' "
            f"worksheet has room for {_available} ({_required - _available} too many). Nothing was written to the "
            "workbook. Please add ventilator rows with PHPP's Tools workbook, or combine ventilators in the model, "
            "then export again."
        )
        super().__init__(self.msg)


class ExhaustDuctCapacityException(Exception):
    """Raised when the duct rows that PHPP needs for the exhaust units do not fit on 'Additional Vent'."""

    def __init__(self, _reason: str):
        """Raised before anything is written."""
        self.msg = (
            "\n\tError: PHPP leaves out the heat recovery of the whole building if a ventilation unit has no duct "
            f"rows, so an exhaust device needs two of them. {_reason} Nothing was written to the "
            "workbook. Please combine ventilators, exhaust devices or ducts in the model, then export again."
        )
        super().__init__(self.msg)


class WindowTypeCapacityException(Exception):
    """Raised when windows would be written without a frame or glazing, because the PHPP list is too short."""

    def __init__(self, _sheet_name: str, _list_name: str, _required: int, _available: int, _without_row: int):
        """Raised before any frame or glazing is written."""
        self.required = _required
        self.available = _available
        self.without_row = _without_row
        self.msg = (
            f"\n\tError: This project has {_required} window types, but the {_list_name} list on the PHPP "
            f"'{_sheet_name}' worksheet has room for {_available}. Windows that use {_without_row} of them would have "
            f"no {_list_name}. Nothing was written to the workbook. Please add {_list_name} rows with PHPP's Tools "
            "workbook, or combine window types in the model, then export again."
        )
        super().__init__(self.msg)


class SeveralVariantsException(Exception):
    """Raised when a project has more than one Variant: a PHPP describes one building."""

    def __init__(self, _variant_names: list[str]):
        """Raised before anything is written."""
        self.variant_names = _variant_names
        listed = "; ".join(f"Variant {i} '{name}'" for i, name in enumerate(_variant_names, start=1))
        self.msg = (
            f"\n\tError: A PHPP describes one building, but this project has {len(_variant_names)} Variants, one for "
            f"each certified Building Segment: {listed}. PHPP would get the surfaces of all of them, but the treated "
            "floor area of the last one only. Nothing was written to the workbook. Please set 'is_certified' to "
            "False on every Building Segment except one (input 'is_certified_' in Grasshopper), or put all HB Rooms "
            "in one Building Segment, then export again."
        )
        super().__init__(self.msg)


class PHPPDataMissingException(Exception):
    """Raised when a required PHPP field returns None."""

    def __init__(self, _sheet_name, _read_address):
        """Raised when there a required field returns 'None'."""
        self.msg = (
            f"Error: Required value missing in PHPP "
            f"worksheet '{_sheet_name}' at cell '{_read_address}'. "
            "Please correct the PHPP."
        )
        super().__init__(self.msg)
