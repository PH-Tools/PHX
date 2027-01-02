"""Draw a scenario on the open Grasshopper canvas: today's real components, and a variant as mock components.

This file runs inside Rhino, through the Rhino MCP tool ``run_python``. Do not run it directly. Get the full script from

    python board.py canvas <scenario> [variant]

save what it prints, and pass ``exec(open(path).read())`` to ``run_python``. Running it again replaces what an earlier
run drew for that scenario and touches nothing else on the canvas. Never save the maintainer's document.

A real component is placed from the component library by its name. A mock is a GhPython component with the variant's
pins, a panel for each typed value, wires and a description. The office mock puts a fixed example on a Room copy.
Each mock sits in a small group that carries its name. One large group holds each row.
"""

import json

import Grasshopper
import Rhino
import System
from Grasshopper.Kernel import GH_DataMapping, GH_ParameterSide, IGH_VariableParameterComponent
from Grasshopper.Kernel.Parameters import Param_Brep
from Grasshopper.Kernel.Special import GH_Group, GH_Panel, GH_Scribble
from Grasshopper.Kernel.Types import GH_Brep
from System.Drawing import Color, PointF, RectangleF

PLAN = json.loads(r"""__PLAN__""")
GH_PYTHON = System.Guid("410755b1-224a-4c1e-a407-bf32fb45ea7e")  # -- 'GhPython Script', the kind HBPH components are
STEP_X, LANE_Y = 430, 230

doc = Grasshopper.Instances.ActiveCanvas.Document
server = Grasshopper.Instances.ComponentServer
to_doc_units = Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters, __rhino_doc__.ModelUnitSystem)  # noqa: F821


def remove_earlier(tag, names):
    """Everything an earlier run drew under this tag: the members of its large group, and that group."""
    for group in [o for o in doc.Objects if isinstance(o, GH_Group) and o.NickName.startswith(tag)]:
        for guid in list(group.ObjectIDs):
            member = doc.FindObject(guid, True)
            if member is not None:
                doc.RemoveObject(member, False)
        doc.RemoveObject(group, False)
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


def place(obj, x, y):
    obj.CreateAttributes()
    obj.Attributes.Pivot = PointF(x, y)
    doc.AddObject(obj, False)
    return obj


def solids(spec, x, y):
    """A Brep parameter that holds boxes of (x, y, z, width, depth, height) in meters."""
    param = place(Param_Brep(), x, y)
    param.NickName = spec["name"]
    for bx, by, bz, w, d, h in spec["boxes"]:
        corner = [v * to_doc_units for v in (bx, by, bz, bx + w, by + d, bz + h)]
        box = Rhino.Geometry.BoundingBox(corner[0], corner[1], corner[2], corner[3], corner[4], corner[5])
        param.PersistentData.Append(GH_Brep(Rhino.Geometry.Box(box).ToBrep()))
    return param


def library(spec, x, y):
    proxy = next(p for p in server.ObjectProxies if p.Desc.Name == spec["library"] and not p.Obsolete)
    return place(proxy.CreateInstance(), x, y)


def preview_code(spec):
    """Static examples only. The office fixture starts on Sunday and contains 50 work weeks."""
    lines = ['"""Design mock. No implementation."""', "print(" + repr(spec.get("note", "")) + ")"]
    for name, value in spec.get("preview", {}).items():
        if name == "room_" and value == {"sample": "office_staff"}:
            lines.extend(
                [
                    "from ladybug_rhino.config import conversion_to_meters",
                    "from honeybee_energy.schedule.fixedinterval import ScheduleFixedInterval",
                    "from honeybee_energy.lib.scheduletypelimits import schedule_type_limit_by_identifier",
                    "weekday = [0]*7 + [1]*11 + [0]*6",
                    "hours = [0]*24 + (weekday*5 + [0]*48)*50 + [0]*336",
                    "fraction = schedule_type_limit_by_identifier('Fractional')",
                    "room_ = _room.duplicate()",
                    "energy = room_.properties.energy",
                    "energy.absolute_people(int(group_people_), conversion_to_meters())",
                    "staff = energy.people.duplicate()",
                    "staff.occupancy_schedule = ScheduleFixedInterval('Office_staff_sample', hours, fraction)",
                    "energy.people = staff",
                ]
            )
        elif name == "spaces_copy" and "room_" in spec["outputs"]:
            # Only the Room name comes from the wire. The other twelve entries are fixed examples.
            lines.append("spaces_copy = _room.display_name + " + repr("\t" + value.split("\t", 1)[1]))
        else:
            lines.append(name + " = " + repr(value))
    if "hb_rooms_" in spec["outputs"]:
        lines.append("hb_rooms_ = _hb_rooms")
    return "\n".join(lines) + "\n"


def mock(spec, x, y):
    comp = place(server.EmitObject(GH_PYTHON), x, y)
    pins = IGH_VariableParameterComponent(comp)
    names = []
    for pin in spec["inputs"]:
        if pin["name"] not in names:
            names.append(pin["name"])
    for n, name in enumerate(names):
        if n >= comp.Params.Input.Count:
            comp.Params.RegisterInputParam(pins.CreateParameter(GH_ParameterSide.Input, n), n)
        comp.Params.Input[n].Name = comp.Params.Input[n].NickName = name
        if name == "_hb_rooms" or any(p["name"] == name and p.get("list") for p in spec["inputs"]):
            comp.Params.Input[n].Access = Grasshopper.Kernel.GH_ParamAccess.list
    while comp.Params.Input.Count > max(len(names), 1):
        comp.Params.UnregisterInputParameter(comp.Params.Input[comp.Params.Input.Count - 1], True)
    for n, name in enumerate(spec["outputs"]):
        if n + 1 >= comp.Params.Output.Count:
            comp.Params.RegisterOutputParam(pins.CreateParameter(GH_ParameterSide.Output, n + 1), n + 1)
        comp.Params.Output[n + 1].Name = comp.Params.Output[n + 1].NickName = name
    note = spec.get("note", "")
    comp.Name = comp.NickName = spec["name"]
    comp.Description = "Design mock. No implementation. " + note
    comp.Code = preview_code(spec)
    pins.VariableParameterMaintenance()
    comp.Params.OnParametersChanged()
    return comp


def output_of(obj, name):
    if not hasattr(obj, "Params"):
        return obj  # -- a parameter is its own output
    found = [p for p in obj.Params.Output if p.NickName == name]
    return found[0] if found else obj.Params.Output[obj.Params.Output.Count - 1]


def is_real(spec):
    """Solids and library components are real. Anything else in a variant's row is a mock."""
    return "boxes" in spec or "library" in spec


def wire(obj, pin, objects, left, top, height):
    """Give one input pin its setting, its wires and its panel. Returns the panels it made."""
    param = next(p for p in obj.Params.Input if p.NickName == pin["name"])
    param.Description = "NEW in this variant." if pin.get("new") else param.Description
    if pin.get("graft"):
        param.DataMapping = GH_DataMapping.Graft
    if pin.get("flatten"):
        param.DataMapping = GH_DataMapping.Flatten
    for source in pin.get("sources", [pin["from"]] if pin.get("from") else []):
        param.AddSource(output_of(objects[source], pin.get("out")))
    if not pin.get("value"):
        return []
    width = pin.get("width", 80)  # -- a wider panel for a long value
    panel = place(GH_Panel(), left - width - 40, top)
    panel.NickName = pin["name"]
    panel.UserText = pin["value"]
    panel.Properties.Multiline = not pin.get("list")
    panel.Attributes.Bounds = RectangleF(left - width - 40, top, width, height)
    param.AddSource(panel)
    return [panel]


def draw(row, made_before):
    """One row. 'made_before' holds the objects of the rows drawn earlier, which a later row may wire from.

    Returns the objects, the row's group, and the pins marked 'late'. A late pin exists only after its component has
    solved once, as the pins of Create PH Equipment do once '_type' is set. It is wired after the first solution.
    """
    is_mock = row["mock"]
    remove_earlier(row["tag"], [spec["name"] for spec in row["components"] if is_mock and not is_real(spec)])
    objects, members, late = dict(made_before), [], []
    x0, y0 = row["origin"]
    if row.get("label"):
        title = place(GH_Scribble(), x0 - 220, y0 - 150)
        title.Text = row["label"]
        title.Font = System.Drawing.Font("Microsoft Sans Serif", 25)
        members.append(title)
    for i, spec in enumerate(row["components"]):
        x, y = x0 + STEP_X * spec.get("col", i), y0 + LANE_Y * spec.get("lane", 0)
        obj = solids(spec, x, y) if "boxes" in spec else library(spec, x, y) if "library" in spec else mock(spec, x, y)
        objects[spec["id"]] = obj
        members.append(obj)
        # -- Shift the panel stack down where upstream wires need room above it.
        obj.Attributes.ExpireLayout()
        obj.Attributes.PerformLayout()
        left = obj.Attributes.Bounds.Left
        heights = {p["name"]: 24 + 16 * len(p["value"].split("\n")) for p in spec.get("inputs", []) if p.get("value")}
        top = y + spec.get("panel_offset_y", 0) - (sum(heights.values()) + 8 * (len(heights) - 1)) / 2.0
        for pin in spec.get("inputs", []):
            height = heights.get(pin["name"], 0)
            if pin.get("late") and not (is_mock and not is_real(spec)):
                late.append((obj, pin, objects, left, top, height))
            else:
                members.extend(wire(obj, pin, objects, left, top, height))
            top += height + 8 if height else 0
        if is_mock and not is_real(spec):
            members.append(add_group(spec["name"], [obj], Color.FromArgb(150, 255, 255, 255)))
            if spec.get("show_preview"):
                for n, name in enumerate(spec["show_preview"]):
                    px, py = obj.Attributes.Bounds.Right + 100, y - 120 + n * 83
                    sample = place(GH_Panel(), px, py)
                    sample.NickName = name + " (example)"
                    sample.Properties.DrawIndices = False
                    sample.Properties.DrawPaths = False
                    sample.Attributes.Bounds = RectangleF(px, py, 490 if name == "spaces_copy" else 210, 70)
                    sample.AddSource(output_of(obj, name))
                    members.append(sample)
    color = Color.FromArgb(70, 60, 110, 220) if is_mock else Color.FromArgb(60, 120, 120, 120)
    return objects, add_group(row["tag"] + row["title"], members, color), late


# -- A row that is already on the canvas may have been arranged by hand. Drawing it again would remove every member of
# -- its group first. So stop, unless REPLACE is set to True by hand in the script that was printed.
# -- This stop has not been run in Rhino yet.
REPLACE = False
already = [
    group.NickName
    for group in doc.Objects
    if isinstance(group, GH_Group) and any(group.NickName.startswith(row["tag"]) for row in PLAN["rows"])
]
if already and not REPLACE:
    raise RuntimeError(
        "These rows are already on the canvas: {}. Drawing would replace them and lose any arrangement made by "
        "hand. Add or change single objects, or set REPLACE = True in this script if the row is yours to "
        "replace.".format(", ".join(already))
    )

made = {}
for key, found in PLAN.get("existing_objects", {}).items():
    made[key] = doc.FindObject(System.Guid(found), True)
by_row = []  # -- each row's own objects. Two rows may use one id, so 'made' alone would report the later row twice.
waiting = []
for row in PLAN["rows"]:
    made, group, late = draw(row, made)
    by_row.append({spec["id"]: made[spec["id"]] for spec in row["components"]})
    waiting += [(group, pin) for pin in late]
doc.NewSolution(True)
# -- Not yet run in Rhino: this block, which moves the panels after a component's pins are renamed.
grown = {}  # -- a component whose pins were renamed by the first solution is wider: its left edge has moved
for group, (obj, pin, objects, left, top, height) in waiting:
    key = str(obj.InstanceGuid)
    if key not in grown:
        obj.Attributes.ExpireLayout()
        obj.Attributes.PerformLayout()
        grown[key] = obj.Attributes.Bounds.Left - left
        for param in obj.Params.Input:
            for source in param.Sources:
                if isinstance(source, GH_Panel):
                    was = source.Attributes.Bounds
                    source.Attributes.Pivot = PointF(was.X + grown[key], was.Y)
                    source.Attributes.Bounds = RectangleF(was.X + grown[key], was.Y, was.Width, was.Height)
    for panel in wire(obj, pin, objects, left + grown[key], top, height):
        group.AddObject(panel.InstanceGuid)
if waiting:
    doc.NewSolution(True)
for index, row in enumerate(PLAN["rows"]):
    objects = by_row[index]
    print(row["tag"])
    for spec in row["components"]:
        obj = objects[spec["id"]]
        level = str(obj.RuntimeMessageLevel)
        said = (
            [str(m) for m in obj.RuntimeMessages(obj.RuntimeMessageLevel)] if level not in ("Blank", "Remark") else []
        )
        print("{:<9} {:<34} {}".format(level, spec.get("name", spec.get("library", ""))[:34], " | ".join(said)[:300]))
