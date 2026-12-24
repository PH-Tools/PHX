# -*- Python Version: 3.10 -*-

"""Run script to convert an HBJSON file to PPP format."""

import logging
import os
import pathlib
import sys

from PHX.from_HBJSON import create_project, read_HBJSON_file
from PHX.to_PPP import ppp_builder, ppp_txt_to_file

logger = logging.getLogger(__name__)


class InputFileError(Exception):
    """Raised when the specified HBJSON source file cannot be found."""

    def __init__(self, path) -> None:
        self.msg = f"\nError: Cannot find HBJSON file: {path}"
        super().__init__(self.msg)


def resolve_paths(_args: list[str]) -> tuple[pathlib.Path, pathlib.Path]:
    """Sort out the file input and output paths.

    Arguments:
    ----------
        * _args: sys.argv list.
            - [1] (str): Source HBJSON file path.
            - [2] (str): Target file name (without extension).
            - [3] (str): Target directory path.

    Returns:
    --------
        * Tuple[pathlib.Path, pathlib.Path]: (source, target) paths.
    """
    src = pathlib.Path(_args[1])
    if not src.exists():
        raise InputFileError(src)

    target_file = f"{_args[2]}.ppp"
    target_dir = pathlib.Path(_args[3])

    if not target_dir.exists():
        os.mkdir(target_dir)

    target = pathlib.Path(target_dir, target_file)
    return src, target


def main(_args: list[str]) -> None:
    """Export an HBJSON file to a PPP file. Takes the arguments of 'resolve_paths'.

    Raises SystemExit, with the message for the user, if a PPP file cannot hold the project.
    """
    # --- Input / Output file paths
    SOURCE_FILE, TARGET_FILE_PPP = resolve_paths(_args)
    GROUP_COMPONENTS = False
    MERGE_FACES = False
    MERGE_SPACES_BY_ERV = True
    MERGE_EXHAUST_VENT_DEVICES = False

    # --- Read in the HBJSON and build HB Objects
    logger.info(f"> Reading HBJSON file: {SOURCE_FILE}")
    hb_json_dict = read_HBJSON_file.read_hb_json_from_file(SOURCE_FILE)
    hb_model = read_HBJSON_file.convert_hbjson_dict_to_hb_model(hb_json_dict)

    # --- Generate the PHX Project
    logger.info(f'> Generating PHX-Project from Honeybee-Model: "{hb_model}"')
    phx_project = create_project.convert_hb_model_to_PhxProject(
        hb_model,
        _group_components=GROUP_COMPONENTS,
        _merge_faces=MERGE_FACES,
        _merge_spaces_by_erv=MERGE_SPACES_BY_ERV,
        _merge_exhaust_vent_devices=MERGE_EXHAUST_VENT_DEVICES,
    )

    # --- Build and write the PPP file
    logger.info("> Building PPP file...")
    try:
        ppp_file = ppp_builder.build_ppp_file(phx_project)
    except (ppp_builder.PppSeveralVariantsError, ppp_builder.PppCapacityError) as e:
        # -- Exits with 1 and only the message on stderr, which is what 'PHX.run' raises to the user.
        sys.exit(str(e))

    logger.info(f"> Writing PPP file to: {TARGET_FILE_PPP}")
    ppp_txt_to_file.write_ppp_file(TARGET_FILE_PPP, ppp_file)
    logger.info("> Done.")


if __name__ == "__main__":
    # --- Setup logging
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    root_logger.addHandler(handler)

    main(sys.argv)
