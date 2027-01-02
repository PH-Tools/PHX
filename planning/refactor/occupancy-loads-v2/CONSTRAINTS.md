# Constraints

What limits the work. First the maintainer's own words, then the fixed limits of the repositories.

## What the maintainer has said

### Office walkthrough · 2027-01-01

Asked how he normally tells Grasshopper that the 16 people at the desks also use the meeting room.

> normally we would use the Program to set the occupancy. If there was a specific occupancy, we would normally work that out and build a custom program for that space / zone. Note that Phius has a non-res occupancy calculator that was never properly integrated into the older tools - be sure to check that out. We might want to update our components to support this tool? Something to consider

**Reading of the answer.** Check the custom Program workflow. Calculator integration is an idea to examine.
The answer leaves the meeting room's hourly occupancy open.

Asked how he wants to divide the work between Grasshopper and the Phius estimator workbook.

> In an ideal scenario, all work can be done in Grasshopper mirroring the structure and values of the Phius Calcualtor. For 'certification' work, we would then want tbe GH components to output the data in a format we can easily copy/paste into the Excel workbook. Phius will want the workbook as the record - but the ideal workflow for the modeler is to have all the work done in Grasshopper

**Reading of the answer.** The modeler enters the data and gets the results in Grasshopper. For certification,
the same inputs go into the official workbook by copy and paste. Retaining that workbook is the maintainer's
workflow. This statement does not establish a submission requirement or select particular components.

Asked how Grasshopper would distinguish a staff-only meeting room from a Room accidentally left out when
only the open office is wired as occupied.

> I don;t think I would Maybe I don't understand - if I accidentuially left something out or mis-wired something I would not expect the system to fix that for me. I'd expect the output to be wrong if the input is wrong

**Reading of the answer.** No attempt to infer missing wires or correct the modeler's input.

Asked whether the occupancy assignment in the office sketch overrides existing Program People.

> yes - I would expect it to override the existing Program People. So in the Mock-A, do you think there is a significant benefit to using a custom 'Apply Phius Occupancy' vs the standard honeybee-energy ''HB Apply Absolute Load Values' with its 'person_count_' ? It seems fine to have a combined 'create Phius People' component that setup up the schedule and what not, but If possible its prefferable to use the standard honeybee-energy components if we can? If not, its fine to create new ones - but double check ?

**Reading of the answer.** Override the Program People on the connected Rooms. Prefer standard Honeybee
components where they work. A combined calculator and schedule component is open for discussion.
See the [office test](OFFICE.md#standard-honeybee-components).

After seeing the two standard components tested with the office counts and schedules, he asked for the sketch.

> ok - lets update Mock-A on the canvas to show that workflow

**Reading of the answer.** Show Create Phius People feeding the two standard components in Mock A.
The request covers the canvas mock only.

He then asked about combining the two components.

> interesting. Ok, yes, this is getting closer. Do you think we could merge together the 'Create Phius People' and the 'Occupied Space' components? I'm not clear on the 'Occupied Space' ? what is this object? And existing honeybee, honeybee-energy, or honeybee-ph object? Or something new?

After seeing the combined sketch with a separate Utilization Pattern, he wrote

> edit the canvas so I can see

**Reading of the answer.** Try the combined component on the canvas for this office. How to enter multiple
groups is still open.

He asked whether the pattern needed a component of its own.

> ok, better. Next: do we really thing the 'Utilization Pattern' needs its own component? the hours and weeks per year are all on the 'Create Phius People'. -seems like the 'days per year' shoud be too?

After seeing the sketch with the name, annual days and weeks on Create Phius People, he wrote

> merge it in.

**Reading of the answer.** Show a single Phius component in the office mock. Keep annual pattern days
and weeks of occupancy as two inputs on it.

He asked what `_occupied_room` did. After discussing the four Rooms and the separate selection in Mock A,
he clarified who chooses the Room receiving the load.

> right, if the occupancy is for a specific room, we expect the user to pass in *that* room.

**Reading of the answer.** The modeler selects the Room directly. For the 16 staff, that is the open office.

After seeing the description of a single `_room` input and a separate meeting room override, he wrote

> ok - update the canvas so I can see

**Reading of the answer.** Show the single-Room version in Mock A. Use the Room name in the Excel row
and keep the meeting room assignment outside Create Phius People.

He then asked how far the assignment could be combined and whether it needs the Room.

> ok next. I know I directed you to use the existing honeybee-energy components before, but now its seeming clear we could do this all in one component - "Set Phius People" which takes in the room and the attributes, and internally does the 'People' object creation (load and schedule) and assignment - then we could remove the need for the downstream ''HB Apply Absolute Load Values' and "HB Apply Room Schedules". After all, we can do all those same operastions for the user, right? That seems a cleaner design.
>
> But: do we even *need* the 'room' to create the People object in the first place? I think yes, since we need the floor area, right? Otherwise I would say the 'create then apply' pattern we use everywhere else would be even better? But if we need the room as input, then thats ok.
>
> fix the canvas

**Reading of the answer.** Prefer separate creation and assignment if the People load can be made from
the headcount alone. For this office, the count needs a floor area to become a density. Show Set Phius
People on the canvas with the selected Room and leave the separate meeting room override in place.

After comparing the building total in PHX and Excel, he asked where the calculation belongs.

> ok, so can't we just fix that in PHX then? (obviously we're not fixing anything now - this is 100% planning only)

> ok, so do we even need the 'building_people_' output on the GH component then? Doesn't seem like it?

After discussing removal of the building output while keeping the group and Excel panels, he asked to move on.

> good. update the canvas. It seems to me that the non-res is actually the simpler case. it aligns better to the honeybee model here data is stored on a 'per room' basis. The more complex scenario are the two residential cases. Unless there is something else important we're still missing for non-res, I'd like to look at occupancy for those resi cases next?

**Reading of the answer.** Remove the building total from this Room mock. Keep the PHX work in planning
and walk through how the modeler enters residential occupancy.

### Residential walkthrough · 2027-01-01

Asked how he wants to enter the three bedrooms of one house modeled as several Honeybee Rooms.

> right. I think that moving to a true first-class 'Dwelling' object might be required in this case. the fundamental conflict: Phius wants 'whole building' values for things like occupancy which then get used to determine things like appliance energy consumption - but in the Grasshopper honeybee workflow, we only have access to the rooms during our work. There is no 'whole building' object to work with until the very end when we wrap it up into the honeybee 'model'. We might need to solve this in a similar fashion to the way we solved 'Building Segment'? Perhaps look at the PRs from that recfactoring work as we discuss this?

**Reading of the answer.** Examine how a Dwelling can supply occupancy to the components working
on Rooms before HB Model exists. The [Building Segment comparison](RESIDENTIAL.md#building-segment-precedent)
is an investigation. The object, its location and the component inputs are still open.

Asked whether to create a Dwelling separately and then assign it, or enter the data and Rooms together.

> yes, I think the 'create-then-apply' pattern is typical of the Grasshopper workflows, and if we can use that here i think that would make a lot of sense. So create a new 'PhDwelling' object, and then 'set' it on the Rooms. That makes sense I think. My preference would be for the 'PhDwelling' to stay a child of 'People' - is there an issue with keeping it there? We can move it, but in that case we start to decouple and separate occupancy data (not that 'People' and 'PhDwelling' are really coupled - setting one does not automatically set the other - thats a limitation of honeybee's extension architecture, but at least they are logically and semantically 'near' each other in the code, so easier to see they are connected)

**Reading of the answer.** Explore Create Dwelling followed by Set Dwelling. Keep the link on
People's PH properties as the preference. [Check what happens when People changes](RESIDENTIAL.md#keeping-the-link-on-people).
The choice of storage and what a full load reset means for membership remain open.

After discussing the full reset and the shared reference on People, he asked to see the design.

> ok, that makes sense. lets mock that up on the canvas so I can see it.

**Reading of the answer.** Show the [two-Room mock](RESIDENTIAL.md#live-two-room-house) beside
the existing workflow. This covers the canvas sketch only.

While reviewing that row, he asked whether Bldg Segment still needs an input for the total.

> ok, so do we even need the 'num_dwelling_units_' input on 'Bldg Segment' anymore then? I actually think that old attribute might never get used anyplace any more? A holdover from earlier versions of the tooling?

**Reading of the question.** Check the [history, consumers and file output](RESIDENTIAL.md#unit-count-on-bldg-segment).
No change to the installed component or stored field was requested.

He added a second residential case to the canvas. The screenshot sits between the two parts of
the following sentence.

> ok, next: lets consider how this might work on a more complex scenario (just added to the canvas) 2 units . Unit-

> A has 2-Rooms, and Unit-B has 1-room

**Reading of the example.** Follow the unit names in his description. The Split List output called
List B feeds Unit A, and List A feeds Unit B. See the [two-unit comparison](RESIDENTIAL.md#two-units-across-three-rooms).

Asked what he expects if the same Create Dwelling output feeds two Set Dwelling components.

> If I wire a single 'PhDwelling' object (the output of a 'Create Dwelling') into two separate 'Set Dwelling' components, I'd expect a single dwelling in the end. If 'Set Dwelling' also creates, that is fine - its basically what the 'HBPH - Set Dwelling' component does - builds a new dwelling based on the inputs. Thats a fine pattern, if that works more cleanly for our examples cases here.

**Reading of the answer.** An existing PhDwelling retains its identity wherever it is assigned.
Creating and assigning from the inputs together is also acceptable. The final component layout
is open. This does not require supporting both forms.

After the combined Set Dwelling sketch he clarified how to present each design step.

> update the canvas with what you are thinking ( **ALWAYS** - the point of the canvas is so I can see what you are thinkig, rather than read walls of text)

**Working instruction.** Put design ideas on the live Grasshopper canvas first. Keep chat brief.
Preserve the existing rows and layout. Keep the document unsaved.

After seeing the combined Set Dwelling on the two-unit model, he asked to try it on the other two buildings.

> so we're basically just merging together the existing 'Set Dwelling' and 'Set Res Occupancy'. Thats fine. I don't have any issue with this as a Grasshopper workflow.
>
> Lets try and apply this idea and component setup back to the P.01-A simple model, and then also the E.02-A multi-family model. We want to figure out an architecture and workflow that makes sense for all these cases.

**Reading of the answer.** The combined Grasshopper workflow is acceptable. How to store a group
of units and how the downstream loads use resident counts remain open.
See [the three live comparisons](RESIDENTIAL.md#one-workflow-across-three-models).

After comparing the three residential models, he asked why the final People loads differ.

> ok, lets dig into that. Why is there a difference between the single-family and multi-family occupancy? That might just be a bug we need to fix in PHX or honeybee-ph.
>
> The Grasshopper components seem fine though - combing the 'Set Dwelling' and 'Set Res Occupancy' components into one is fine - I have no issue with that. We should compare this proposed architecture to the GitHub Issue related to occupancy and dwellings to ensure that this actually fixes things though?

**Reading of the answer.** The combined workflow is acceptable. Check the underlying behavior
against the [open issues](RESIDENTIAL.md#what-the-combined-step-covers) before deciding on storage
or a schedule convention.

Asked whether three residents in a two-bedroom home means three people when everyone is home,
with the hourly schedule reducing their presence during the day.

> yes, that makes sense to me. But what does Phius say about that? Check the phius-rules carefully with regard to occupancy - I think it is *diffrerent* for residential vs non-residential.

**Reading of the answer.** Using the household count at full presence makes sense to the
maintainer. Keep that EnergyPlus interpretation distinct from the
[Phius certification inputs](RULES.md#which-occupancy-number-goes-where).

After checking the Phius headcount rules, he returned to dwelling membership.

> ok, that makes sense. So lets look at #305 next. How do we handle replacing the People object?

**Reading of the question.** Compare the earlier preference for a link on People with a
[Room-held link](RESIDENTIAL.md#replace-people-in-one-room) on the same canvas. The ownership
decision is open.

Asked whether replacing a Room's People load also ends its dwelling membership.

> explain the rational to me a little more? It seems to me its completely reasonable that if the user repalces/clears the 'People' object the Dwelling should also get lost? no?

**Reading of the question.** Consider losing the replaced load's link as an intentional
consequence. Distinguish the Room leaving the dwelling from losing the household totals
while another Room remains linked. See [the two mocks](RESIDENTIAL.md#replace-people-in-one-room).
The question leaves the choice open.

Asked whether later dwelling calculations exclude a Room after clearing or replacing its People.

> yes, that seems reasonable to me. If the user clears the People, I'd expect the Dwelling to go too. I think that seems fine? Compare this against the known GitHub issues regarding occupancy though? Are we leaving a failure case open that I'm not thinking about?

**Maintainer.** Use the People link in the walkthrough. The Room loses its membership when its
People is cleared. Other linked Rooms keep the shared dwelling. See the
[remaining failure cases](RESIDENTIAL.md#when-a-room-leaves-the-dwelling).
What to do with previously generated loads remains open.

After reviewing the duplicated dishwasher, he moved on to appliance ownership.

> ok, lets look at appliance ownership next. What are you thinking?

Asked whether one manual dishwasher wired to both Rooms in one home means two installations.
Excerpt omits the project discussion.

> I think I probably would, yes. any time I add A piece of equipment to a room, I'd expect it to get added to that room. I guess the 'default residential' case is maybe violating that 'rule' though, isn't it?

> yeah, it seems like this violates my own rule - we pass in all the rooms into 'Add Process Equipment', but only one of each piece of equipment gets added.

He then asked about counting one appliance by identifier.

> In this case, I guess the rule is something like "a single piece of equipment (by ID) can be added to as many rooms as the user wants, but only a single instance of a unique piece of equipment ever makes it through into PHX. If the user wants MORE than one piece of equipment, they need to make unique equipment and distribute it to the rooms" . Does that makes any sense in our scenarios here? Kind of a complicated 'rule', but I suppoise it has some logic to it?

Asked whether two separate Adds receiving the same Create output in one home share
one dishwasher's energy equally.

> yes, I think so. But how would either component know about the other one?

**Reading of the answer.** Try equal shares for this case. The
[point where Rooms meet](RESIDENTIAL.md#where-the-rooms-meet) is still under discussion.
No decision about defaults, separate dwellings or offices.

On the idea of dividing loads inside Bldg Segment:

> hmm... I don't love it - but I'm open to it. Walk me through the scenario one step at a time, with diagrams. Whats the issue exactly?

**Open.** Compare the inputs to the first Add before choosing where to divide the watts.

After comparing the two separate Adds with a single Add receiving both Rooms:

> Step 2 - but we don't need to know about 134.5? In PHX, when we convert to METr or WUFI, only a single instance of the Dishwasher survives conversion, right? So it doesn't matter how many times the Dishwasher is added in Grasshopper, does it? Remember, the only state that really matters is the final PHX model state.

> and no, I cannot think of any scenario where a single piece of equipment would get spread out over multiple rooms.

**Reading of the answer.** Judge this example by the final PHX equipment list and
quantity. No modeling case was identified for sharing a physical appliance across
separate Adds. The [file comparison](RESIDENTIAL.md#final-phx-quantity) separates
that question from assigning household defaults. The earlier equal split was hypothetical.

On the difference between steps 2 and 3:

> oh - wait, I see the difference - you are doing two SEPARATE adds, one for each room? So not a single Add Process Equipment, assigning to multiple rooms?

**Clarification.** Yes. Step 2 used separate calls and step 3 a single list.
The [four-Room control](RESIDENTIAL.md#one-call-or-two) holds the default set fixed.

On whether those separate calls represent an actual shared appliance:

> No, thats stupid - we don't do that. Thats not a real scenario

**Maintainer.** Drop the case of deliberately sharing a single appliance across
separate Adds. Keep one Add receiving the dwelling's Rooms together for the defaults.
This does not rule out two independently installed appliances.

On the scope of the next model comparison:

> yeah, don't worru about REVIVE right now - we can refactor all that part separately later on

**Maintainer.** Use real workflows. Defer REVIVE work. See [project records](METHOD.md#project-records).

### Multifamily walkthrough · 2027-01-02

Excerpts omit the project and workbook path.

> But yes, in this case a "Honeybee-Room" carries multiple dwellings within it.

> In this case the 'Get' components are not relevant and we're manually overriding. Ideal scenario is automatic calculation within Grasshopper though.

**Maintainer.** Multiple apartments in one Room are a normal workflow. Keep direct
entry of annual MEL and lighting totals from the multifamily calculator available.
Automatic calculation in Grasshopper is the preferred workflow. See the
[multifamily comparison](RESIDENTIAL.md#automatic-and-manual-multifamily-loads).

### Earlier statements

Only statements he typed himself are here. His answers to multiple-choice cards are left out. Quotes keep his
spelling. Where a quote came through a review of a transcript and not from this author's own reading of the thread,
it is marked *(via transcript review)*: open the thread if the exact wording matters.

**On what the data model can be**

> we can't create a self-validating data model which is guaranteed to be coherent: there are places where need to rely
> on tooling (grasshopper components) to ensure alignment

*(via transcript review)*

> the data model will **NOT** be prefect

and a script that edits the objects is the script author's problem, not a case to design for. *(via transcript
review)*

> Stop looking for edge-cases to the edge-cases.

*(via transcript review)*

**On the Phius rules and calculators**

> i did not even know that this calculator existed. This is great. yes - we should download, review and analyze this
> calculator and use it to inform our choices here

*(via transcript review. He was speaking of the Non-Residential Occupancy Estimator.)*

He has since named the page again: <https://www.phius.org/non-residential-occupancy-estimator-v2510>.

> I think that the phius-rules would actually require that a zone like retail would need to be a fully separate
> 'non-residential' model in METr.

*(via transcript review. `RULES.md` points to the section on mixed use.)*

**On how he models**

Shown that one equipment item wired through Add Process Equipment to four Rooms arrives four times:

> a piece of equipment, added to EACH room like that should come through on EACH room. So yes, should get added that
> many times. If the user only wants to add equipment to ONE room, they need to split out the room

He was speaking of a non-residential model. See the residential discussion above.

On people in a non-residential model:

> My instinct is that we should jsut use the Program. Why isn't that right?

This was a question. It has not been answered.

On existing canvases:

> its ok to require users to update their Grasshopper components. prefer not to - but it is acceptable

*(via transcript review)*

**On the scenarios**

> tabs for 'single-family-home', 'apartment' and 'non-res' showing the three primary scenarios (these are the three,
> right?)

*(via transcript review)*

**On how to work with him**

> I can't keep track of the design when we work in giant walls of text… **EVERY** time you ask me about design
> questions, I want you to render diagrams… Priority on diagrams over text

*(via transcript review)*

> we keep swinging from specific edge-case to specific edge-case and changing the domain model shape in ways that they
> cause us to circle back over and over.

*(via transcript review)*

> I think working right in Grasshopper is helping.

On mock components for a row that shows a design: "no implementation, just the nodes and wires and description". *(via transcript
review)*

He wants this work kept in as few sessions as possible, with everything learned written down as it is learned.

On this restart, he asked for "a whole new, clean version" and "a clean architectural fix", worked up from the
problems in the GitHub issues.

## Fixed limits

- **Supported authoring.** The Honeybee-PH Grasshopper components and PH-Composer's export. Nothing else.
- **The base model is not ours.** Honeybee-PH attaches its data to honeybee-energy objects: Rooms, ProgramTypes,
  People, Lighting, ElectricEquipment, Process, ServiceHotWater. Those classes and their HBJSON format belong to
  Ladybug Tools.
- **Four targets.** EnergyPlus, through Honeybee and through REVIVE. METr. WUFI-Passive. PHPP. METr and WUFI-Passive
  share one model shape. PHX converts; it is not a standard.
- **Two standards, not interchangeable.** Phius uses WUFI-Passive and METr. PHI uses PHPP.
- **Seven repositories.** `PHX`, `honeybee_ph`, `honeybee-ph-schema`, `honeybee_grasshopper_ph`, `honeybee_REVIVE`,
  `honeybee_REVIVE_grasshopper` under PH-Tools, and `ph-composer-skp` under ph-composer. PH-Navigator reads HBJSON
  files too.
- **Rhino runs two Pythons.** Honeybee-PH component code runs in IronPython 2.7 and in CPython 3.10 or later. Load the
  `ironpython-27-compatibility` skill before writing any.
- **Saved files exist.** Modelers have HBJSON files and Grasshopper canvases made with today's components. Load the
  `hbjson-serialization-contract` skill before changing a stored field.
- **Releases are public and permanent.** A merge to `main` that touches shipped code in PHX or `honeybee_ph` publishes
  to PyPI. Editing a file under a package folder in the `00_PH_Tools` checkouts copies it into Rhino's packages at
  once.
- **Public repositories.** See rule 3 in the README.
- **The maintainer's Rhino.** The open document is his. Read freely. Write only what he asked for. Never save or
  close it.
