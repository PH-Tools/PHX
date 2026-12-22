---
title: Getting Started
card_title: Getting Started
card_description: "Installation, prerequisites, and how PHX fits into the Passive House Tools ecosystem."
---

# Getting Started

PHX (Passive House Exchange) is a Python library that converts building energy model data
between [Honeybee-PH](https://github.com/PH-Tools/honeybee_ph) (HBJSON) and Passive House
formats — [WUFI-Passive](https://wufi.de/en/) XML, [PHPP](https://passivehouse.com/04_phpp/04_phpp.htm) Excel,
and PPP.

PHX models are **in-memory only** — they are never serialized directly. They serve as an
intermediate representation created from a source format and exported to a target format.

> This library is not affiliated with or created by PHI, Phius, or the WUFI development team.

## Prerequisites

PHX is designed to work as part of the [Honeybee-PH](/honeybee-ph/) workflow.
You will need:

- **Python 3.10+**
- [Honeybee-PH](https://github.com/PH-Tools/honeybee_ph) — the upstream data model that produces HBJSON files
- A target application: [WUFI-Passive](https://wufi.de/en/), [PHPP](https://passivehouse.com/04_phpp/04_phpp.htm), or both

For the full Grasshopper-based workflow, you will also need:

- [Ladybug Tools](https://www.ladybug.tools/) v1.9 or higher
- [Rhino 3D](https://www.rhino3d.com/) + Grasshopper
- [honeybee-grasshopper-ph](https://github.com/PH-Tools/honeybee_grasshopper_ph) (Grasshopper components)

## Installation

Install from PyPI. The base install covers the HBJSON conversions; the Excel and WUFI-import
libraries come with extras:

| Install | Adds | Unlocks |
|---|---|---|
| `pip install PHX` | (base only) | HBJSON → PHX model → METr JSON, WUFI XML, PPP |
| `pip install "PHX[phpp]"` | `xlwings`, `openpyxl` | Writing to an open PHPP (`PHX.PHPP`, `hbjson_to_phpp.py`) and reading a closed PHPP (`PHX.from_PHPP`) |
| `pip install "PHX[wufi]"` | `lxml` | Reading a WUFI-Passive XML file (`PHX.from_WUFI_XML`) |
| `pip install "PHX[all]"` | all three | Everything. The Honeybee-PH Grasshopper installer uses this |

PHX 2 needs honeybee-ph 2, and pip installs it. Coming from version 1? See
[Moving to version 2](/honeybee-ph/migrating-to-2/), which also lists the exported numbers that change.

**Writing** WUFI XML needs no extra: `pip install PHX` is enough. Running `hbjson_to_phpp.py`, or
importing `PHX.from_PHPP` or the WUFI XML reader, without its extra raises an `ImportError` that
names the extra to install.

Upgrading from before PHX 1.60: the base install used to bring `xlwings`, `lxml` and `rich` with it.
If your own scripts counted on that, install `PHX[all]`. PHX no longer uses or installs `rich`.

## Typical Workflow

```mermaid
graph LR
    A[Rhino / Grasshopper] -->|honeybee-grasshopper-ph| B[Honeybee-PH Model]
    B -->|HBJSON| C[PHX]
    C --> D[WUFI-Passive XML]
    C --> E[PHPP Excel]
    C --> F[PPP]
```

1. **Model** your building geometry in Rhino and assign Passive House attributes using the
   [Grasshopper components](https://github.com/PH-Tools/honeybee_grasshopper_ph).
2. **Export** the Honeybee-PH model as an HBJSON file.
3. **Convert** the HBJSON to your target format using PHX — either via the included
   command-line scripts or programmatically.
4. **Open** the resulting file in WUFI-Passive, PHPP, or your target application.

## Links

- [Source Code (GitHub)](https://github.com/PH-Tools/PHX)
- [PyPI](https://pypi.org/project/PHX/)
- [Passive House Tools](https://www.passivehousetools.com)
