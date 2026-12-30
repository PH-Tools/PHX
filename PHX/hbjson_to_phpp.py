# -*- Python Version: 3.10 -*-

"""Export an HBJSON file to a PHPP excel document."""

import io
import logging
import pathlib
import signal
import sys
import threading
import traceback
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager, redirect_stderr

from PHX import _phpp_export_guard, _phpp_messages
from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.model.identity_validation import IdentityValidationTarget, validate_project_export_readiness
from PHX.model.refusal import ModelRefusedError
from PHX.PHPP import phpp_app, workbook_copy
from PHX.xl import xl_app

_NOTHING_WRITTEN = "Nothing was written to the workbook."

# -- SIGHUP: the user closed the Terminal window. SIGBREAK: the same for a Windows console. Each platform has some.
_STOP_SIGNALS = ("SIGHUP", "SIGTERM", "SIGINT", "SIGBREAK")


class _ExportStopped(BaseException):
    """Raised when the export is told to stop. Like KeyboardInterrupt, this is no error that a check may handle."""


def write_phx_project_to_phpp(
    phpp_conn: "phpp_app.PHPPConnection",
    phx_project,
    activate_variants: bool = False,
    *,
    clear_stale: bool = False,
    before_first_write: Callable[[], None] | None = None,
) -> None:
    """Write a complete PhxProject to an open PHPP document.

    This is the canonical PHPP write sequence. It is used by the command-line
    export (below) and by the performance-profiling harness in 'scripts/perf/'
    so that profiled runs always execute the exact production sequence.

    Note: the caller is responsible for entering 'xl.in_silent_mode()' and for
    un-protecting the sheets, first or in 'before_first_write'.

    Arguments:
    ----------
        * phpp_conn (phpp_app.PHPPConnection): An open PHPP connection.
        * phx_project (PhxProject): The PhxProject to write to the PHPP.
        * activate_variants (bool): Set True to activate the PHPP 'Variants'
            inputs after writing. Default=False.
        * clear_stale (bool): Clear the rows that an earlier, longer export left in the PHPP lists. Set
            False to only warn about them. On 'Shading' it also empties the values that the model does not have,
            such as those typed by hand. With False, they stay if their row still has the same window.
            Default=False.
        * before_first_write (Callable | None): Called once the checks have passed, and before anything
            is written. A refused project never gets here. Default=None.

    Returns:
    --------
        * None
    """
    validate_project_export_readiness(phx_project, IdentityValidationTarget.PHPP)
    phpp_conn.check_project_variants(phx_project)
    phpp_conn.check_project_ground(phx_project)
    phpp_conn.check_project_constructions(phx_project)
    phpp_conn.check_project_custom_groups(phx_project)
    phpp_conn.check_project_window_types(phx_project)
    phpp_conn.check_project_ventilators(phx_project)
    if before_first_write:
        before_first_write()
    phpp_conn.write_certification_config(phx_project)
    phpp_conn.write_climate_data(phx_project)
    # Note: have to re-calc after Climate is set to avoid having any 'errors' in
    # PHPP cells. Errors will cause XLWings to silently skip the cell, resulting in
    # erroneous counts when locating write rows (ie: Ventilation Components)
    phpp_conn.calculate()
    phpp_conn.write_project_constructions(phx_project)
    phpp_conn.write_project_tfa(phx_project)
    phpp_conn.write_project_opaque_surfaces(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_ground(phx_project)
    phpp_conn.write_project_thermal_bridges(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_window_components(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_window_surfaces(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_window_shading(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_ventilation_components(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_ventilators(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_vent_ducting(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_spaces(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_ventilation_type(phx_project)
    phpp_conn.write_project_summer_ventilation(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_airtightness(phx_project)
    phpp_conn.write_project_volume(phx_project)
    phpp_conn.write_project_hot_water(phx_project, clear_stale=clear_stale)
    phpp_conn.write_project_res_elec_appliances(phx_project)

    if activate_variants:
        phpp_conn.activate_variant_assemblies()
        phpp_conn.activate_variant_windows()
        phpp_conn.activate_variant_ventilation()
        phpp_conn.activate_variant_additional_vent()


def _parse_cli_flags(argv: list[str]) -> tuple[bool, bool]:
    """Return the activate-variants and clear-stale flags from trailing CLI arguments."""
    activate_variants = any(arg.strip().lower() == "true" for arg in argv)
    clear_stale = "--clear-stale" in argv
    return activate_variants, clear_stale


def _print_message(_level: str, _text: str) -> None:
    """Print one message for 'PHX.run' to pass on to the Grasshopper component."""
    print(_phpp_messages.format_message(_level, _text), flush=True)


def _print_warning(_text: str) -> None:
    _print_message(_phpp_messages.WARNING, _text)


def _print_progress(_text: str) -> None:
    """Print normal output on one line, so that no text from the model can start a line like a message does."""
    print("\\n".join(_text.splitlines()), flush=True)


class _MessageLogHandler(logging.Handler):
    """Print logged warnings as messages. Without a handler, Python sends them to stderr."""

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno < logging.ERROR:
            _print_warning(record.getMessage())
        else:
            # -- PHX logs an error just before it raises it, and 'main' reports what is raised.
            _print_progress(record.getMessage())


@contextmanager
def _stop_signals_raise() -> Iterator[Callable[[], None]]:
    """Turn the first signal to stop into an exception, so that Excel gets its settings back. Ignore any others.

    Gives the function that ignores all of them from then on.
    """
    found = {}

    def _ignore() -> None:
        for number in found:
            signal.signal(number, signal.SIG_IGN)

    def _stop(_number: int, _frame) -> None:
        _ignore()  # -- A closed window can send several, and a second one must not interrupt the clean-up
        raise _ExportStopped(f"The PHPP export was told to stop ({signal.Signals(_number).name}).")

    # -- Python sets signal handlers in the main thread only.
    if threading.current_thread() is threading.main_thread():
        for name in _STOP_SIGNALS:
            number = getattr(signal, name, None)
            # -- Ignored already, as under 'nohup': that is the choice of whoever started the export.
            if number is not None and signal.getsignal(number) not in (signal.SIG_IGN, None):
                found[number] = signal.signal(number, _stop)
    try:
        yield _ignore
    finally:
        for number, handler in found.items():
            signal.signal(number, handler)


@contextmanager
def _no_traceback_of_a_refusal() -> Iterator[None]:
    """Hold back what is printed to stderr, and drop it if the model is refused.

    Honeybee prints the traceback of each error that honeybee-ph raises while it reads or scales a model.
    """
    held_back = io.StringIO()
    try:
        with redirect_stderr(held_back):
            yield
    except ModelRefusedError:
        held_back.truncate(0)
        raise
    finally:
        if sys.stderr is not None:  # -- As in a program without a console
            sys.stderr.write(held_back.getvalue())


def _describe_failure(_error: BaseException, _writing: bool) -> str:
    """Return what went wrong, and the state it leaves the workbook in, for the user."""
    text = str(_error).strip().removeprefix("Error:").strip()
    name = type(_error).__name__
    if not isinstance(_error, _ExportStopped) and not _is_phx_exception(_error) and not text.startswith(name):
        text = f"{name}: {text}"
    if _writing:
        text = text.replace(_NOTHING_WRITTEN, "").strip()
        return (
            "The PHPP export stopped part-way, so the workbook may be incomplete. Close it without saving, "
            f"then open it again. {_phpp_messages.CHECK_CALCULATION}\n{text}"
        )
    return text if _NOTHING_WRITTEN in text else f"{text}\n{_NOTHING_WRITTEN}"


def _copy_workbook(_xl: xl_app.XLConnection, _unsaved_changes: bool) -> None:
    """Copy the workbook file, and say where the copy is. An export without a copy goes on, with a warning."""
    try:
        workbook = _xl.get_workbook_file()
        if workbook is None:
            _xl.warn(
                "PHX did not copy the PHPP file before this export, because the workbook was never saved, or is open "
                "from OneDrive or SharePoint."
            )
            return None
        copy = workbook_copy.copy_workbook_file(workbook)
    except Exception as e:
        _xl.warn(f"PHX could not copy the PHPP file before this export: {e}")
        return None

    text = f"The PHPP file as last saved, before this export: {copy}"
    if _unsaved_changes:
        text += "\nIf you changed the workbook after you last saved it, those changes are not in the copy."
    _print_message(_phpp_messages.REMARK, text)
    return None


def _is_phx_exception(_error: BaseException) -> bool:
    return type(_error).__module__.split(".")[0] == "PHX"


def _export(_argv: list[str], _on_first_write: Callable[[], None], _ignore_stop_signals: Callable[[], None]) -> None:
    """Export the HBJSON file named in the command-line arguments, unless another export is running."""
    try:
        import xlwings as xw
    except ModuleNotFoundError as e:
        if e.name != "xlwings":
            raise
        raise ImportError(
            "Writing to an open PHPP needs 'xlwings', which is not installed. "
            "Install it with: pip install 'PHX[phpp]'. "
            "Grasshopper users: re-run the current Honeybee-PH installer.",
            name=e.name,
        ) from e

    # -- Before the conversion, so that a refused export ends at once.
    with _phpp_export_guard.one_export_at_a_time(_print_warning):
        _convert_and_write(xw, _argv, _on_first_write, _ignore_stop_signals)


def _convert_and_write(
    _xl_framework, _argv: list[str], _on_first_write: Callable[[], None], _ignore_stop_signals: Callable[[], None]
) -> None:
    """Convert the HBJSON file, and write it to the open PHPP. No other export of this user may be running."""
    # --- Command line arguments
    # -------------------------------------------------------------------------
    source_file = pathlib.Path(str(_argv[1])).resolve()
    # -- The callers pass different argv layouts: 'run.py' on macOS gives
    # -- [hbjson, activate_variants], on Windows [hbjson, site_packages, activate_variants].
    # -- Scan the trailing args for both flags. (Variants was previously parsed as a pathlib.Path,
    # -- so the old '== "True"' check could never pass and variants never activated.)
    activate_variants, clear_stale = _parse_cli_flags(_argv[2:])
    copy_workbook = "--no-copy" not in _argv[2:]

    # --- Read in an existing HB_JSON and re-build the HB Objects
    # -------------------------------------------------------------------------
    hb_json_dict = read_HBJSON_file.read_hb_json_from_file(source_file)
    with _no_traceback_of_a_refusal():
        hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)

    # --- Generate the PhxProject file.
    # -------------------------------------------------------------------------
    phx_project = create_project.convert_hb_model_to_PhxProject(hb_model, _group_components=True)

    # --- Connect to open instance of XL, Load the correct PHPP Shape file
    # -------------------------------------------------------------------------
    xl = xl_app.XLConnection(xl_framework=_xl_framework, output=_print_progress, warn=_print_warning)
    phpp_conn = phpp_app.PHPPConnection(xl)
    xl.output(f"> connected to excel doc: {xl.wb.name}")

    # -- Before the export changes anything.
    try:
        unsaved_changes = xl.has_unsaved_changes()
    except Exception:
        unsaved_changes = True  # -- Unknown: the message must not promise more than the copy holds

    with ExitStack() as silent_mode:

        def before_first_write() -> None:
            if copy_workbook:
                _copy_workbook(xl, unsaved_changes)
            # -- Not before the checks: Excel can recalculate when silent mode ends, also if nothing was written.
            found, calculation = silent_mode.enter_context(_phpp_export_guard.calculation_on_record(xl.wb.app))
            if calculation != found:
                _print_message(
                    _phpp_messages.REMARK,
                    f"Excel was still in {found} calculation, because an earlier PHPP export was ended before it "
                    f"could put the setting back. This export sets it back to {calculation} when it ends.",
                )
            silent_mode.enter_context(xl.in_silent_mode(calculation))
            silent_mode.callback(_ignore_stop_signals)  # -- Runs first, so that nothing interrupts the restore
            _on_first_write()  # -- Not later: a workbook with some sheets unprotected is changed too
            xl.unprotect_all_sheets()

        write_phx_project_to_phpp(
            phpp_conn,
            phx_project,
            activate_variants=activate_variants,
            clear_stale=clear_stale,
            before_first_write=before_first_write,
        )


def main(_argv: list[str]) -> int:
    """Run the export, and return the exit code: 0 if the PHPP was written, else 1 and one ERROR message."""
    handler = _MessageLogHandler(logging.WARNING)
    logging.getLogger().addHandler(handler)
    first_write: list[bool] = []
    try:
        with _stop_signals_raise() as ignore_stop_signals:
            _export(_argv, lambda: first_write.append(True), ignore_stop_signals)
    except (Exception, _ExportStopped) as e:
        writing = bool(first_write)
        # -- PHX's own exceptions before the first write are refusals: the message says it all.
        if not isinstance(e, _ExportStopped) and (writing or not _is_phx_exception(e)):
            traceback.print_exc()
        _print_message(_phpp_messages.ERROR, _describe_failure(e, writing))
        return 1
    finally:
        logging.getLogger().removeHandler(handler)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
