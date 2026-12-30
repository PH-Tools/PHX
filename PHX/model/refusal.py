# -*- Python Version: 3.10 -*-

"""The error for a source model that PHX cannot convert."""


class ModelRefusedError(ValueError):
    """Raised when a source model has to be changed before PHX can convert it.

    The message is for the user, and says what to change. The exporters show it without a traceback, so do not raise
    this for an error in PHX itself.
    """


class UnsupportedMaterialError(ModelRefusedError, TypeError):
    """Raised for a layer whose Honeybee material type PHX cannot convert."""

    def __init__(self, _material: object) -> None:
        super().__init__(f"Error: PHX does not support the Material type: '{type(_material)}'.")
