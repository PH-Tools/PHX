# -*- Python Version: 3.10 -*-

"""Functions for importing / converting Honeybee Models into PHX Models"""

# -- Dev Note: Required to import all the base packages to run the __init__ startup routines
# -- which ensures that .ph properties slot is added to all HB Objects. This must be done before
# -- running read_hb_json to ensure there is a place for all the .ph properties to go.

# -----------------------------------------------------------------------------
# -- Dev Note: Do not remove v ------------------------------------------------

import json
import logging
import os
import pathlib
from typing import Any

from honeybee import model

from PHX.from_HBJSON._honeybee_ph_refusals import honeybee_ph_refusals
from PHX.model.refusal import ModelRefusedError

# -- Dev Note: Do not remove ^ ------------------------------------------------
# -----------------------------------------------------------------------------


logger = logging.getLogger()


class HBJSONModelReadError(ModelRefusedError):
    """Raised when an HBJSON file contains a non-Model object type.

    Attributes:
        message (str): Description of the error including the unexpected type.
    """

    def __init__(self, _in) -> None:
        self.message = (
            f"HBJSONModelReadError: Can only convert a Honeybee 'Model'.\n" f"Got a Honeybee object of type: {_in}."
        )

        super().__init__(self.message)


def read_hb_json_from_file(_file_address: pathlib.Path) -> dict:
    """Read in the HBJSON file and return it as a python dictionary.

    Arguments:
    ----------
        _file_address (pathlib.Path): A valid file path for the HBJSON file to read.

    Returns:
    --------
        Dict: The HBJSON dictionary, read in from the HBJSON file.
    """

    if not os.path.isfile(_file_address):
        msg = f"FileNotFoundError: {_file_address} is not a valid file path?"
        e = FileNotFoundError(msg)
        logger.critical(e)
        raise e

    with open(_file_address, encoding="utf-8") as json_file:
        data = json.load(json_file)

    if data.get("type", None) != "Model":
        e = HBJSONModelReadError(data.get("type", None))
        logger.critical(e.message)
        raise e
    else:
        return data


def _child(_parent: Any, _key: str, _type: type) -> Any:
    """Return an item of a dictionary, or an empty one if it is missing or malformed. Honeybee reports the latter."""
    child = _parent.get(_key) if isinstance(_parent, dict) else None
    return child if isinstance(child, _type) else _type()


def _check_opaque_shading_factors(_data: dict) -> None:
    """Refuse an opaque shading factor that would be refused or lost when the Model is read, and name its Face.

    The message of honeybee-ph does not say which Face it is. Honeybee reads no PH data at all, without a message,
    if the Model has no 'ph' properties of its own.
    """
    try:
        from honeybee_ph.properties.face import FacePhProperties
    except ImportError:
        return  # -- Without honeybee-ph, PHX ignores its data

    model_has_ph = "ph" in _child(_data, "properties", dict)
    faces = [hb_face for hb_room in _child(_data, "rooms", list) for hb_face in _child(hb_room, "faces", list)]
    for hb_face in faces + _child(_data, "orphaned_faces", list):
        value = _child(_child(hb_face, "properties", dict), "ph", dict).get("opaque_shading_factor")
        if value is None:
            continue
        name = f"Face '{hb_face.get('identifier')}'"
        try:
            FacePhProperties(None).opaque_shading_factor = value
        except ValueError as e:
            raise ModelRefusedError(f"{name} has the value {value!r}: {e}") from e
        if not model_has_ph:
            raise ModelRefusedError(
                f"{name} has an opaque_shading_factor, but the Model has no 'ph' properties, so it would be lost. "
                "Write the HBJSON again with honeybee-ph installed."
            )


def convert_hbjson_dict_to_hb_model(_data: dict) -> model.Model:
    """Convert an HBJSON python dictionary into an HB-Model

    Arguments:
    ----------
        _data (Dict): An HBJSON dictionary with all the model information.

    Returns:
    --------
        model.Model: A Honeybee Model, rebuilt from the HBJSON file.

    Raises ModelRefusedError if honeybee-ph refuses the model.
    """
    _check_opaque_shading_factors(_data)
    with honeybee_ph_refusals():
        hb_model: model.Model = model.Model.from_dict(_data)
        logger.info(f"Converting HB-Model from {hb_model.units} to Meters.")
        hb_model.convert_to_units("Meters")
    return hb_model
