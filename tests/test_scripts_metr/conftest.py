# -*- Python Version: 3.10 -*-

"""Make the (non-packaged) 'scripts/metr/' module importable for these tests."""

import pathlib
import sys

SCRIPTS_METR_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "metr"
if str(SCRIPTS_METR_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_METR_DIR))
