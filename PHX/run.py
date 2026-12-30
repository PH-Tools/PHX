# coding=utf-8
# -*- Python Version: 2.7 -*-

"""Module for reading in HBJSON and converting to PHX-Model.

Running the 'convert_hbjson_to_PHX' function will call a new subprocess using the
Ladybug Tools Python 3.7 interpreter.
"""

from __future__ import division

import os
import subprocess
import logging

try:
    from typing import Any, Dict, List, Tuple, Union
except ImportError:
    pass  # Python 2.7

try:  # import the core honeybee dependencies
    from honeybee.config import folders as hb_folders
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

from PHX import _phpp_messages


logger = logging.getLogger(__name__)


def _run_subprocess(commands):
    # type: (List[str]) -> Tuple[Any, Any]
    """Run a python subprocess.Popen, using the supplied commands

    Arguments:
    ----------
        * commands: (List[str]): A list of the commands to pass to Popen

    Returns:
    --------
        * Tuple:
            - [0]: stdout
            - [1]: stderr
    """
    # -- Create a new PYTHONHOME to avoid the Rhino-8 issues
    CUSTOM_ENV = os.environ.copy()
    CUSTOM_ENV["PYTHONHOME"] = ""

    use_shell = True if os.name == "nt" else False

    process = subprocess.Popen(
        commands,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=use_shell,
        env=CUSTOM_ENV,
    )

    stdout, stderr = process.communicate()
    # -- Not 'process.returncode': in Rhino on macOS, IronPython always leaves it at None.
    exit_code = process.wait()

    if stderr:
        # -- After a failure, stderr also holds the reason, and the user must see it.
        if exit_code == 0 and "Defaulting to Windows directory." in str(stderr):
            print("WARNING: {}".format(stderr))
        else:
            print(stderr)
            raise Exception(stderr)

    for _ in str(stdout).split("\\n"):
        print(_)

    return stdout, stderr


class PHPPExportError(Exception):
    """Raised when the PHPP export fails or is refused.

    'stdout' is everything the export printed, so that its warnings can still be read.
    """

    def __init__(self, _message, _stdout=""):
        # type: (str, str) -> None
        super(PHPPExportError, self).__init__(_message)
        self.stdout = _stdout


def _as_text(_output):
    # type: (Any) -> str
    """Return the output of a subprocess as text. Python 3 gives bytes, and IronPython 2.7 gives text."""
    if isinstance(_output, bytes) and not isinstance(_output, str):
        return _output.decode("utf-8", "replace")
    return _output or ""


def _print_line(_line):
    # type: (str) -> None
    """Print a line, also where the console has no such character: that must not fail a finished export."""
    try:
        print(_line)
    except UnicodeError:
        print(_line.encode("ascii", "backslashreplace").decode("ascii"))


def _phpp_export_error_text(_stdout, _stderr, _exit_code):
    # type: (str, str, int) -> str
    """Return the ERROR message of a failed export, or the end of its stderr if it could not print one."""
    errors = [text for level, text in _phpp_messages.parse_messages(_stdout) if level == _phpp_messages.ERROR]
    if errors:
        return "\n".join(errors)
    last_lines = [line for line in _stderr.splitlines() if line.strip()][-5:]
    return "\n".join(
        [
            "The PHPP export ended with exit code {}. Please check the workbook before you save it.".format(_exit_code),
            _phpp_messages.CHECK_CALCULATION,
        ]
        + last_lines
    )


def _run_phpp_export(commands):
    # type: (List[str]) -> Tuple[str, str]
    """Run the PHPP export and wait for it. Only its exit code decides if it failed, not text on stderr.

    Arguments:
    ----------
        * commands: (List[str]): A list of the commands to pass to Popen

    Returns:
    --------
        * Tuple:
            - [0]: stdout
            - [1]: stderr

    Raises PHPPExportError if the exit code is not 0.
    """
    # -- Create a new PYTHONHOME to avoid the Rhino-8 issues
    CUSTOM_ENV = os.environ.copy()
    CUSTOM_ENV["PYTHONHOME"] = ""
    # -- '_as_text' reads UTF-8, and Python on Windows would write its code page
    CUSTOM_ENV["PYTHONIOENCODING"] = "utf-8"

    process = subprocess.Popen(
        commands,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=os.name == "nt",
        env=CUSTOM_ENV,
    )
    stdout, stderr = [_as_text(output) for output in process.communicate()]
    # -- Not 'process.returncode': in Rhino on macOS, IronPython always leaves it at None.
    exit_code = process.wait()

    for line in stdout.splitlines() + stderr.splitlines():
        _print_line(line)

    if exit_code != 0:
        raise PHPPExportError(_phpp_export_error_text(stdout, stderr, exit_code), stdout)
    return stdout, stderr


def _run_subprocess_from_shell(commands):
    # type: (List[str]) -> Tuple[str, str]
    """Run the PHPP export THROUGH a MacOS terminal via a shell script, and wait for it.

    When talking to Excel on MacOS it is necessary to run through a Terminal since Rhino
    cannot get the right 'permissions' to interact with Excel. This is a workaround and not
    required on Windows OS.

    Arguments:
    ----------
        * _commands: (List[str]): A list of the commands to pass to Popen

    Returns:
    --------
        * Tuple:
            - [0]: stdout
            - [1]: stderr

    Raises PHPPExportError if the export fails, does not start, or its Terminal window is closed.
    """

    # -- Make sure the files are executable
    shell_file = commands[0]
    try:
        subprocess.check_call(["chmod", "u+x", shell_file])
    except Exception as e:
        print("Failed to make the shell file executable: {}".format(e))
        raise e

    python_script_path = commands[3]
    try:
        subprocess.check_call(["chmod", "u+x", python_script_path])
    except Exception as e:
        print("Failed to make the python script executable: {}".format(e))
        raise e

    return _run_phpp_export(commands)


def convert_hbjson_to_WUFI_XML(
    _hbjson_file,
    _save_file_name,
    _save_folder,
    _group_components=True,
    _merge_faces=False,
    _merge_spaces_by_erv=False,
    _merge_exhaust_vent_devices=False,
    _log_level=0,
    _shade_between_segments=False,
    *args,
    **kwargs
):
    # type: (str, str, str, bool, Union[bool, float], bool, bool, int, bool, List, Dict) -> tuple[str, str, str, str]
    """Read in an hbjson file and output a new WUFI XML file in the designated location.

    Arguments:
    ---------
        * _hbjson (str): File path to an HBJSON file to be read in and converted to a PHX-Model.
        * _save_file_name (str): The XML filename.
        * _save_folder (str): The folder to save the new XML file in.
        * _group_components (bool): Group components by construction? Default=True
        * _merge_faces (bool | float): Merge together faces of the same type and touching? If
            a number is provided, it will be used as the tolerance when merging faces. Default=False
        * _merge_spaces_by_erv (bool): Merge spaces that are connected by ERVs? Default=False
        * _merge_exhaust_vent_devices (bool): Write the user-defined exhaust devices as one line? Range hoods
            and dryers always are, one line per type. Default=False
        * _log_level (int): Set the logging level for the subprocess. Default=0
        * _shade_between_segments (bool): Add every other Building Segment to each case as shading? Default=False
        * args (List): Additional arguments to pass to the subprocess.
        * kwargs (Dict): Additional keyword arguments to pass to the subprocess.

    Returns:
    --------
        * tuple
            - [0] (str): The path to the output XML file.
            - [1] (str): The output xml filename.
            - [2] (str): The stdout from the subprocess.
            - [3] (str): The stderr from the subprocess.
    """

    # -- Specify the path to the subprocess python script to run
    run_file_path = os.path.join(hb_folders.python_package_path, "PHX", "hbjson_to_wufi_xml.py")

    # -- check the file paths
    assert os.path.isfile(_hbjson_file), "No HBJSON file found at {}.".format(_hbjson_file)
    assert os.path.isfile(run_file_path), "No Python file to run found at: {}".format(run_file_path)

    # -------------------------------------------------------------------------
    # -- Read in the HBJSON, convert to WUFI XML
    print("Using python interpreter: '{}'".format(hb_folders.python_exe_path))
    print("Running py script: '{}' Using HBJSON file: '{}'".format(run_file_path, _hbjson_file))
    commands = [
        hb_folders.python_exe_path,
        run_file_path,
        _hbjson_file,
        _save_file_name,
        _save_folder,
        str(_group_components),
        str(_merge_faces),
        str(_merge_spaces_by_erv),
        str(_merge_exhaust_vent_devices),
        str(_log_level),
        str(_shade_between_segments),
    ]
    stdout, stderr = _run_subprocess(commands)

    # -------------------------------------------------------------------------
    # -- return the dir and filename of the xml created
    return _save_folder, _save_file_name, stdout, stderr


def convert_hbjson_to_METR_JSON(
    _hbjson_file,
    _save_file_name,
    _save_folder,
    _group_components=True,
    _merge_faces=False,
    _merge_spaces_by_erv=False,
    _merge_exhaust_vent_devices=False,
    _log_level=0,
    _shade_between_segments=False,
    *args,
    **kwargs
):
    # type: (str, str, str, bool, Union[bool, float], bool, bool, int, bool, List, Dict) -> tuple[str, str, str, str]
    """Read in an hbjson file and output a new METr-JSON file in the designated location.

    Arguments:
    ---------
        * _hbjson (str): File path to an HBJSON file to be read in and converted to a PHX-Model.
        * _save_file_name (str): The METR-JSON filename.
        * _save_folder (str): The folder to save the new METR-JSON file in.
        * _group_components (bool): Group components by construction? Default=True
        * _merge_faces (bool | float): Merge together faces of the same type and touching? If
            a number is provided, it will be used as the tolerance when merging faces. Default=False
        * _merge_spaces_by_erv (bool): Merge spaces that are connected by ERVs? Default=False
        * _merge_exhaust_vent_devices (bool): Write the user-defined exhaust devices as one line? Range hoods
            and dryers always are, one line per type. Default=False
        * _log_level (int): Set the logging level for the subprocess. Default=0
        * _shade_between_segments (bool): Add every other Building Segment to each case as shading? Default=False
        * args (List): Additional arguments to pass to the subprocess.
        * kwargs (Dict): Additional keyword arguments to pass to the subprocess.

    Returns:
    --------
        * tuple
            - [0] (str): The path to the output METR-JSON file.
            - [1] (str): The output METR-JSON filename.
            - [2] (str): The stdout from the subprocess.
            - [3] (str): The stderr from the subprocess.
    """
    # -- Specify the path to the subprocess python script to run
    run_file_path = os.path.join(hb_folders.python_package_path, "PHX", "hbjson_to_metr_json.py")

    # -- check the file paths
    assert os.path.isfile(_hbjson_file), "No HBJSON file found at {}.".format(_hbjson_file)
    assert os.path.isfile(run_file_path), "No Python file to run found at: {}".format(run_file_path)

    # -------------------------------------------------------------------------
    # -- Read in the HBJSON, convert to METR JSON
    print("Using python interpreter: '{}'".format(hb_folders.python_exe_path))
    print("Running py script: '{}' Using HBJSON file: '{}'".format(run_file_path, _hbjson_file))
    commands = [
        hb_folders.python_exe_path,
        run_file_path,
        _hbjson_file,
        _save_file_name,
        _save_folder,
        str(_group_components),
        str(_merge_faces),
        str(_merge_spaces_by_erv),
        str(_merge_exhaust_vent_devices),
        str(_log_level),
        str(_shade_between_segments),
    ]
    stdout, stderr = _run_subprocess(commands)

    # -------------------------------------------------------------------------
    # -- return the dir and filename of the METR-JSON created
    return _save_folder, _save_file_name, stdout, stderr


def write_hbjson_to_phpp(
    _hbjson_file,
    _lbt_python_site_packages_path,
    _activate_variants="False",
    _clear_stale="False",
):
    # type: (str, str, str, str) -> Tuple[Any, Any]
    """Read in an hbjson file and write out to a PHPP file.

    Arguments:
    ---------
        * _hbjson (str): File path to an HBJSON file to be read in and converted to a PHX-Model.

        * _lbt_python_site_packages_path (str): The full path to the LBT Python-3 Site-packages
            folder where PHX and Honeybee-PH are installed

        * _activate_variants (str): Default="False". Set True if you would like to
            connect all of the various PHPP inputs to the 'Variants' worksheet. This
            is used when testing various combinations of attributes during the
            early design phase. Note that if activated, any inputs will get overwritten
            when the connection to the 'Variants' worksheet is made.
            Note: Args must be strings, not actual boolean True/False.

        * _clear_stale (str): Default="False". Set True to clear stale PHPP list
            rows after writing, and to empty the values on 'Shading' that the model does
            not have, such as those typed by hand. Note: Args must be strings, not
            actual boolean True/False.
    Returns:
    --------
        * Tuple:
            - [0]: stdout
            - [1]: stderr

    Raises PHPPExportError if the export fails or is refused.
    """

    # -- Specify the path to the subprocess python script to run
    run_file_path = os.path.join(hb_folders.python_package_path, "PHX", "hbjson_to_phpp.py")

    # -- check the file paths
    if not os.path.isfile(_hbjson_file):
        raise Exception("\nNo HBJSON file found at {}?".format(_hbjson_file))
    if not os.path.isfile(run_file_path):
        raise Exception("\nNo Python file to run found at: {}?".format(run_file_path))
    if not os.path.exists(_lbt_python_site_packages_path):
        raise Exception("\nNo Python site_packages folder found at: {}?".format(_lbt_python_site_packages_path))

    # -------------------------------------------------------------------------
    # -- Read in the HBJSON, write out to PHPP
    clear_stale = str(_clear_stale).strip().lower() == "true"
    if os.name == "nt":
        commands = [
            hb_folders.python_exe_path,
            run_file_path,
            _hbjson_file,
            _lbt_python_site_packages_path,
            _activate_variants,
        ]
        if clear_stale:
            commands.append("--clear-stale")
        stdout, stderr = _run_phpp_export(commands)
    else:
        # -- If on MacOS, run the subprocess through a shell
        # -- and another terminal window in order to connect to Excel.
        # -- This is a workaround for the permissions issue on MacOS.
        # -- See:
        # -- https://discourse.mcneel.com/t/python-subprocess-permissions-error-on-mac-os-1743/142830/6
        # -- Find the file paths to run
        shell_file = os.path.join(_lbt_python_site_packages_path, "PHX", "_hbjson_to_phpp.sh")
        execution_root = os.path.join(_lbt_python_site_packages_path, "PHX")
        python_path = hb_folders.python_exe_path
        python_script_path = os.path.join(_lbt_python_site_packages_path, "PHX", "hbjson_to_phpp.py")
        # -- The export runs in another folder, so a relative path would not be found. Not 'abspath', which can
        # -- point to another file: it removes 'link/..' without following the link.
        hbjson_file = os.path.join(os.getcwd(), _hbjson_file)
        # -- Build up the commands to run
        commands = [
            shell_file,
            execution_root,
            python_path,
            python_script_path,
            hbjson_file,
            _activate_variants,
            "--clear-stale" if clear_stale else "",
        ]
        stdout, stderr = _run_subprocess_from_shell(commands)

    return stdout, stderr


def read_phpp_messages(_stdout):
    # type: (str) -> List[Tuple[str, str]]
    """Return the messages in the output of 'write_hbjson_to_phpp', or of its PHPPExportError.

    Arguments:
    ----------
        * _stdout (str): The stdout that 'write_hbjson_to_phpp' returned, or 'PHPPExportError.stdout'.

    Returns:
    --------
        * (List[Tuple[str, str]]): The (level, text) of each message, in order. The level is 'remark', 'warning'
            or 'error'. The text of an 'error' is also the text of the PHPPExportError.
    """
    return _phpp_messages.parse_messages(_stdout)


def write_hbjson_to_ppp(
    _hbjson_file,
    _save_file_name,
    _save_folder,
    _log_level=0,
    *args,
    **kwargs
):
    # type: (str, str, str, int, list, dict) -> tuple[str, str, str, str]
    """Read in an hbjson file and output a new PPP file in the designated location.

    Arguments:
    ---------
        * _hbjson_file (str): File path to an HBJSON file to be read in and converted to a PHX-Model.
        * _save_file_name (str): The PPP filename.
        * _save_folder (str): The folder to save the new PPP file in.
        * _log_level (int): Set the logging level for the subprocess. Default=0
        * args (list): Additional arguments to pass to the subprocess.
        * kwargs (dict): Additional keyword arguments to pass to the subprocess.

    Returns:
    --------
        * tuple
            - [0] (str): The path to the output PPP file.
            - [1] (str): The output PPP filename.
            - [2] (str): The stdout from the subprocess.
            - [3] (str): The stderr from the subprocess.
    """

    # -- Specify the path to the subprocess python script to run
    run_file_path = os.path.join(
        hb_folders.python_package_path, "PHX", "hbjson_to_ppp.py"
    )

    # -- check the file paths
    if not os.path.isfile(_hbjson_file):
        raise Exception(
            "\nNo HBJSON file found at {}?".format(_hbjson_file)
        )
    if not os.path.isfile(run_file_path):
        raise Exception(
            "\nNo Python file to run found at: {}?".format(run_file_path)
        )

    # -------------------------------------------------------------------------
    # -- Read in the HBJSON, convert to PPP-File
    print(
        "Using python interpreter: '{}'".format(
            hb_folders.python_exe_path
        )
    )
    print(
        "Running py script: '{}' Using HBJSON file: '{}'".format(
            run_file_path, _hbjson_file
        )
    )
    commands = [
        hb_folders.python_exe_path,
        run_file_path,
        _hbjson_file,
        _save_file_name,
        _save_folder,
        str(_log_level),
    ]
    stdout, stderr = _run_subprocess(commands)

    # -------------------------------------------------------------------------
    # -- return the dir and filename of the ppp created
    return _save_folder, _save_file_name, stdout, stderr
