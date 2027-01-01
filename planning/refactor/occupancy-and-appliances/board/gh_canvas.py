"""Draw a variant on the open Grasshopper canvas as mock components: pins, wires and a description, no implementation.

This file runs inside Rhino, through the Rhino MCP tool ``run_python``. Do not run it directly. Get the full script from

    python board.py canvas <scenario> <variant> <id of the component that gives the Rooms>:<its output>

and pass what it prints to ``run_python``, or save it and pass ``exec(open(path).read())``. Running it again replaces
the mocks of that variant and touches nothing else on the canvas.

Each mock sits in a small group that carries its name. One large group holds the whole variant.
"""

import json

import Grasshopper
import System
from Grasshopper.Kernel import GH_ParameterSide, IGH_VariableParameterComponent
from Grasshopper.Kernel.Special import GH_Group, GH_Panel
from System.Drawing import Color, PointF, RectangleF

PLAN = json.loads(r"""__PLAN__""")
GH_PYTHON = System.Guid("410755b1-224a-4c1e-a407-bf32fb45ea7e")  # -- 'GhPython Script', the kind HBPH components are
TAG = "MOCK {} · ".format(PLAN["variant"])
STEP_X, PANEL_X, PANEL_STEP = 360, 270, 40

doc = Grasshopper.Instances.ActiveCanvas.Document


def remove_earlier_mocks():
    """Everything an earlier run of this variant drew: the members of its large group, and that group."""
    names = [spec["name"] for spec in PLAN["components"]]
    for group in [o for o in doc.Objects if isinstance(o, GH_Group) and o.NickName.startswith(TAG)]:
        for guid in list(group.ObjectIDs):
            member = doc.FindObject(guid, True)
            if member is not None:
                doc.RemoveObject(member, False)
        doc.RemoveObject(group, False)
    # -- Mocks from before the groups carried the membership, and name groups left with nothing in them.
    for old in [o for o in doc.Objects if o.NickName.startswith(TAG)]:
        doc.RemoveObject(old, False)
    for group in [o for o in doc.Objects if isinstance(o, GH_Group) and o.NickName in names]:
        if not [guid for guid in group.ObjectIDs if doc.FindObject(guid, True) is not None]:
            doc.RemoveObject(group, False)


def add_group(name, members, color):
    group = GH_Group()
    group.NickName = name
    group.Colour = color
    for member in members:
        group.AddObject(member.InstanceGuid)
    doc.AddObject(group, False)
    return group


remove_earlier_mocks()
rooms = doc.FindObject(System.Guid(PLAN["rooms_from"]["id"]), True)
rooms_out = next(p for p in rooms.Params.Output if p.NickName == PLAN["rooms_from"]["output"])
x0, y0 = rooms.Attributes.Pivot.X, rooms.Attributes.Pivot.Y + PLAN["drop"]

made, outputs = [], {PLAN["rooms_id"]: rooms_out}
for i, spec in enumerate(PLAN["components"]):
    comp = Grasshopper.Instances.ComponentServer.EmitObject(GH_PYTHON)
    comp.CreateAttributes()
    comp.Attributes.Pivot = PointF(x0 + STEP_X * (i + 1), y0)
    doc.AddObject(comp, False)
    pins = IGH_VariableParameterComponent(comp)
    for n, pin in enumerate(spec["inputs"]):
        if n < comp.Params.Input.Count:
            param = comp.Params.Input[n]
        else:
            param = pins.CreateParameter(GH_ParameterSide.Input, n)
            comp.Params.RegisterInputParam(param, n)
        param.Name = param.NickName = pin["name"]
        param.Description = "NEW in this variant." if pin.get("new") else ""
        if pin.get("from"):
            param.AddSource(outputs[pin["from"]])
        elif pin.get("value"):
            panel = GH_Panel()
            panel.NickName = pin["name"]
            panel.UserText = pin["value"]
            panel.CreateAttributes()
            top = y0 - 18 + PANEL_STEP * (n - (len(spec["inputs"]) - 1) / 2.0)
            panel.Attributes.Pivot = PointF(x0 + STEP_X * (i + 1) - PANEL_X, top)
            panel.Attributes.Bounds = RectangleF(panel.Attributes.Pivot.X, top, 70, 36)
            doc.AddObject(panel, False)
            param.AddSource(panel)
            made.append(panel)
    while comp.Params.Input.Count > max(len(spec["inputs"]), 1):
        comp.Params.UnregisterInputParameter(comp.Params.Input[comp.Params.Input.Count - 1], True)
    out = comp.Params.Output[comp.Params.Output.Count - 1]
    out.Name = out.NickName = spec["outputs"][0]
    passed = next((pin["name"] for pin in spec["inputs"] if pin.get("from")), None)
    note = "{} {}".format(spec.get("note", ""), " ".join(spec.get("decisions", []))).strip()
    comp.Name = comp.NickName = spec["name"]
    comp.Description = "Design mock. No implementation. " + note
    comp.Code = '"""Design mock. No implementation."""\nprint({!r})\n{} = {}\n'.format(note, spec["outputs"][0], passed)
    pins.VariableParameterMaintenance()
    comp.Params.OnParametersChanged()
    outputs[spec["id"]] = out
    made += [comp, add_group(spec["name"], [comp], Color.FromArgb(150, 255, 255, 255))]

add_group(TAG + PLAN["title"], made, Color.FromArgb(70, 60, 110, 220))
doc.NewSolution(True)
print("drew", [obj.NickName for obj in made if not isinstance(obj, (GH_Panel, GH_Group))])
