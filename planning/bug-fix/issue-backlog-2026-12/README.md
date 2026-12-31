# Open issue backlog, December 2026: coordinator notes

**STATUS:** In progress
**ISSUE:** one per item below. The "Decided 2026-12-24" block at the top of each issue is its plan and acceptance list.

One coordinator starts background workers, checks their results, and is the only one who edits this file and
`planning/STATUS.md`. At most two workers run at once, on separate files. Each batch is one pull request.

## Batches

One unattended run on 2026-12-24 did the simple issues (batches W, D, P and H). It is finished: every batch is merged.
#165 and #245 stay open for a live check only. The PHPP issues that were held for Ed went into the run of 2026-12-30, below.

| Batch | Issues | Lane | State |
|---|---|---|---|
| A1 | #241, #108 | | Merged, PR #392, PHX 2.1.27 |
| B1 | #327, #347, #349, #391 | | Merged, PR #393, PHX 2.1.28 |
| A2 | #296, #297 | | Merged, PR #395, PHX 2.1.29. METr check passed, both closed |
| #394 | #394 | | Merged by another session, PR #397, PHX 2.1.30 |
| W1 | #234, #165, #245 | 1 | Merged, PR #401, PHX 2.1.31. #165 and #245 stay open for the METr check |
| W2 | #226, #344, #396, #337 | 1 | Merged, PR #403, PHX 2.1.33. The METr half of #396 is in W4 |
| W1b | #234, second part | 1 | Merged, PR #408, PHX 2.1.35 |
| W3 | #310 | 1 | Merged, PR #409, PHX 2.1.34 |
| D1 | #43, #45 | 1 | Merged, PR #413, PHX 2.1.37. #43 closed as not planned |
| W4 | #412, METr half of #396 | 1 | Merged, PR #415, PHX 2.1.38. Added by Ed, 2026-12-24 |
| P1 | #375, #360 | 2 | Merged, PR #399, PHX 2.1.32. Excel check passed 2026-12-30, both closed |
| H1 | #291 | 2 | Merged, PR #405, PHX 2.1.36. Ed's rule: a Space always uses the Room that contains it |
| #332 | #332 | | Merged, PR #430, PHX 2.1.45. METr check passed, closed |
| Done elsewhere | #62 | | Closed, Honeybee-PH 2.1.0 |

## PHPP run, 2026-12-30

Ed approved phases 1 to 3 of the open `TO_PHPP` issues. #64 is left for a session of its own. The plan and the result of
each issue are in its progress comment.

| Issue | Result |
|---|---|
| #466, #474, #66, #477, #476 | Merged: #536, #538, #537, #507, #506 |
| #418, #460, #465, #492, #497 | Merged: #434, #550, #556 and #558, #559, #551 |
| #419 | Merged: #547, #548, #552. Live Excel on Windows is owed |
| #49, #65, #11 | Merged: #557, #563 and #565, #564 |
| Found and fixed: #534, #539, #543, #560, #568, #569, #570, #577 | #535, #541, #567, #566, #575, #576 (two), #579 |
| Decided by Ed afterwards: #553 (combine layers), #581 (0.5 h/day for a hood with no run time) | #582, #583 |
| Found and left open | PHPP: #545, #546, #554, #561, #562, #571, #574, #578, #580. Other: #540, #544, #555, #572, #573 |

Ed also confirmed that a window with authored shading factors gets no reveal from its installation depth (#465).

## Questions for Ed

- #344 (merged): when WUFI leaves a window's overall frame U-value blank, PHX uses the plain mean of the four side values.
  Is that right, or should the sides be weighted by frame width or length? Nothing waits for the answer.

## Held for Ed

Ed takes these one at a time. Do not start them, even where the issue says it is decided.

| Issue | Note |
|---|---|
| #105 | WUFI importer |
| #64 | PHPP Cooling Units: a session of its own, with a writeup first. The decision of 2026-12-24 is open again |
| #240 | Waits for #105, and comes last of all |
| #40, #112 | Blocked. See each issue |

New issues found by this run are filed and left:

- #400: custom electrical devices and elevators lost their built-in name. Fixed in #422 (PHX 2.1.43).
- #402: WUFI import dropped a hot water tank's auxiliary energy. Fixed in #428 (PHX 2.1.64). Found with it: #478,
  a blank `InConditionedSpace` read as outside the envelope for three device types. Fixed in #482 (PHX 2.1.83).
- #406: WUFI import accepts a blank required number that has a unit. Fixed in #426 (PHX 2.1.46). The types that only
  cast a value: #438, fixed in #439 (PHX 2.1.47).
- #407: a live model in feet got no warning for a moved Space. The other half of the issue is settled by #291.
  Fixed in #520 (PHX 2.1.84). Found with it: #519, a live model in metres used the HVAC of an outdated copy of a
  Space's own Room. Fixed in #521 (PHX 2.1.85).
- #411: a non-residential Room with no Spaces lost its process loads. Fixed in #435 (PHX 2.1.42): it counts, with no warning.
- #437: WUFI import reads a reduction factor of 0 as 1.0, for attached Zones and solar protection. Found by #430.
  Fixed in #441 (PHX 2.1.48).
- #440: WUFI import reads a circulation running time of 0 hours as 24. Found by #437. Fixed in #443 (PHX 2.1.49),
  with the room and flow temperatures and the trunk count.
- #442: WUFI import fills a blank flow temperature and running time with values WUFI-Passive does not use. Found by #440.
  Fixed in #444 (PHX 2.1.50): 60 °C and 0 hours, as WUFI-Passive 3.6.0.1 calculates them.
- #445: WUFI import changes the circulation pipe heat loss coefficient, and stops on a high one. Found by #444.
- #459: windows are scaled twice if one WUFI component spans a wall and a roof. Found by #432.
  Fixed in #462 (PHX 2.1.58).
- #461: the PHPP export stops, and PPP repeats windows, if one WUFI component spans several walls or roofs. Found by #459.
  Fixed in #464 and #469 (PHX 2.1.59 and 2.1.60).
- #467: windows from a WUFI file have no width and height. Found by #464. Fixed in #469 (PHX 2.1.60).
- #468: PHPP windows go to the wrong wall if two surfaces share a name. Found by #464. Fixed in #471 (PHX 2.1.61).
- #470: the PHPP export of a WUFI model stops without a circulation pipe or airflow. Found by #469.
  Fixed in #472 (PHX 2.1.62).
- #473: a PHPP export with fewer hot water pipes keeps the earlier ones. Found by #472. Fixed in #475 (PHX 2.1.63).
- #474: the same for hot water tanks. Found by #475. Fixed in #538 (PHX 2.1.93).
- #463: WUFI import drops or misplaces a window that no wall lists as its child. Found by #462.
  Fixed in #479 (PHX 2.1.65).
- #481: the WUFI and METr exports leave a hole around a scaled window that fills a gap in its wall. Found by #463.
  Fixed in #483 (PHX 2.1.66).
- #416: **done** (#522). The coverage floor is a backstop in `pyproject.toml`, and CI enforces it.

## Owed at the end

- One METr sign-in: #165, #245. In the same sitting, load a boiler export from PHX 2.1.38 (#412), and a project
  read from WUFI XML and exported again (#403). Done on 2026-12-24: #296, #297, and what `solFrB` means (#396).
  Done on 2026-12-27: #332.
- Live Excel on Windows: #419. The other Excel checks were done on 2026-12-24 and 2026-12-30.
- The next Honeybee-PH release notes: name every PHX change after 2.1.28 that changes exported results. So far:

  | PR | PHX | What changes |
  |---|---|---|
  | #395 | 2.1.29 | Wood boilers and district heat, in WUFI and METr |
  | #397 | 2.1.30 | PPP refuses a project with more than one Variant |
  | #401, #408 | 2.1.31, 2.1.35 | Electrical devices show their name where they had no comment, or the comment "default". METr gets a real 0 |
  | #399 | 2.1.32 | PHPP 9.7 IP: per-window psi-install. PHPP 10: glazing-edge psi where window types share a frame row |
  | #403 | 2.1.33 | Projects read from WUFI XML: trunk recirculation, auxiliary energy, device location, basement slab area |
  | #405 | 2.1.36 | Live models with a moved Space use the HVAC of the Room that contains it |
  | #415 | 2.1.38 | METr: a boiler inside the thermal envelope loads as inside; a boiler's solar fraction |
  | #435 | 2.1.42 | Phius non-residential: a Room with no Spaces adds its electric equipment and Process loads |
  | #422 | 2.1.43 | Projects read from WUFI XML: a custom electrical device with no comment shows "User defined...", and custom devices can change order |
  | #433 | 2.1.44 | Context shading stored as a `ShadeMesh` is now exported. Before, it was left out with no warning |
  | #430 | 2.1.45 | METr: heat loss to an attached Zone goes down when its temperature reduction factor is below 1.0 |
  | #462 | 2.1.58 | Projects read from WUFI XML: METr net wall and roof areas, where one window component is in several walls or roofs |
  | #464, #469 | 2.1.59, 2.1.60 | Projects read from WUFI XML: PPP window count and sizes. The PHPP export no longer stops at the windows |
  | #471 | 2.1.61 | PHPP: windows of surfaces that share a name are on their own surface, with its orientation |
  | #479 | 2.1.65 | Projects read from WUFI XML: a window that no wall lists is in its own wall, which changes wall areas and window counts |
  | #483 | 2.1.66 | Projects read from WUFI XML: a wall keeps its full area in WUFI and METr when a window in a gap of its outline is scaled |
  | #535 | 2.1.92 | PHPP 9: hot water tanks, and their losses, are in the right rows |
  | #536 | 2.1.92 | PHPP: an opaque exterior door is in area group 7 |
  | #537 | 2.1.93 | PHPP 10: the modeled window ventilation rates |
  | #507 | 2.1.94 | PHPP: no climate of zeros; the user-defined climate has the name of the climate |
  | #506 | 2.1.94 | PHPP: a Space with weighting factor 0 has no area on `Addl vent` |
  | #550 | 2.1.99 | PHPP: the U-value of Assemblies whose divided layers have different shares |
  | #556 | 2.1.101 | PHPP: the installation depth is the window's reveal, so solar gains change for most models. WUFI and METr: windows of one type with different depths are separate Components |
  | #557 | 2.1.102 | PHPP 10.4 IP and 10.6 IP: the foundation |
  | #558 | 2.1.103 | PHPP: values typed on `Shading` stay if their row has the same window |
  | #565 | 2.1.106 | PHPP 10: attached Zones have their own area group and reduction factors |
  | #564 | 2.1.107 | PHPP 10: hoods, dryers and exhaust fans are ventilation units with 0 % heat recovery |
  | #566 | 2.1.108 | PPP: reveal depth and distance were swapped; the reveal from the installation depth |
  | #567 | 2.1.109 | PHPP: a hot water tank with storage goes before one without |
  | #576, #579 | 2.1.111, 2.1.112 | PHPP: a second export no longer leaves old marks, flags and sizes in a duct row |
  | #582 | 2.1.113 | PHPP: the U-value of Assemblies with more than 8 layers goes down to the right one. A workbook that an older version exported such an Assembly to needs a new blank PHPP |
  | #583 | 2.1.113 | PHPP 10: a kitchen hood with no run time runs 0.5 h/day. Before, it was left out |

## What each worker is told

- The issue's "Decided" block wins over older text. No further design approval is needed.
- Load the `pr-loop` and `phx-model` skills. Work only in its own worktree, from fresh `origin/main`. Never touch the
  main checkout: other sessions use it.
- Name the files it owns and the files the other worker is editing.
- A worktree has no `.venv`. Use the main checkout's interpreter by absolute path, and first confirm that
  `PHX.__file__` is inside the worktree.
- Keep every scratch file, and `COVERAGE_FILE`, in its own subfolder. Two workers overwrote each other's logs in a
  shared one.
- Failing test first. Test each behavior you add or change; do not write a test only to raise the coverage total. Run every test, split into parts that run at the same time.
- A pull request whose exports change says so in its first line. Use "Part of" instead of "Closes" while a METr or Excel
  check is still owed.
- Review, answer every thread, then merge. Auto-merge is off, so a merge may need a second try once CI ends.

## What the coordinator does after each merge

- Read the diff, not only the report. Confirm the issues closed and the release reached PyPI.
- Run the tests that need private PHPP blanks. Workers skip them. In a scratch worktree, link the ignored `_private`
  folders from the main checkout. `test_export_to_blank_templates.py` and `test_reexport_to_blank_templates.py` are the
  slow ones: run them split by workbook, for example `-k EN_10_6.json`. With six parts at a time the whole suite takes
  about 75 seconds. One process takes many minutes.
- Remove the finished worktree and update the table above.
