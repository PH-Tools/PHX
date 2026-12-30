# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""The messages that cross from the PHPP export process to 'PHX.run', and on to the Grasshopper component.

The export prints each message on stdout as one marked line of ASCII JSON, among its normal output:

    PHX-MESSAGE {"level": "warning", "text": "PHPPAreasCapacityWarning: ..."}

'hbjson_to_phpp' writes these lines in Python 3. 'run' reads them inside Rhino, so this file must run in IronPython 2.7.
"""

import json

try:
    from typing import List, Tuple
except ImportError:
    pass  # Python 2.7

PREFIX = "PHX-MESSAGE "

# -- The levels are those of a Grasshopper component. A failed export has one ERROR message, and any other has none.
REMARK = "remark"
WARNING = "warning"
ERROR = "error"

# -- For an export that ended before it could put Excel's settings back. '_hbjson_to_phpp.sh' has the same text.
CHECK_CALCULATION = (
    "If Excel no longer recalculates by itself, choose Automatic under Formulas, Calculation Options, or run the "
    "export again. This setting belongs to Excel, so closing the workbook does not change it."
)


def format_message(_level, _text):
    # type: (str, str) -> str
    """Return one message as a line to print."""
    # -- ASCII only, so that the Windows code page cannot change it.
    return PREFIX + json.dumps({"level": _level, "text": _text.strip()}, ensure_ascii=True, sort_keys=True)


def parse_messages(_stdout):
    # type: (str) -> List[Tuple[str, str]]
    """Return the (level, text) of each message in the output of an export, in order."""
    messages = []
    for line in _stdout.splitlines():
        if not line.startswith(PREFIX):
            continue
        try:
            message = json.loads(line[len(PREFIX) :])
            messages.append((message["level"], message["text"]))
        except (ValueError, KeyError, TypeError):
            # -- A damaged line is still worth showing.
            messages.append((WARNING, line[len(PREFIX) :]))
    return messages
