# Open issue backlog, December 2026: coordinator notes

**STATUS:** In progress
**ISSUE:** one per item below. The "Decided 2026-12-24" block at the top of each issue is its plan and acceptance list.

One coordinator starts background workers, checks their results, and is the only one who edits this file and
`planning/STATUS.md`. At most two workers run at once, on separate files. Each batch is one pull request.

## Batches

From 2026-12-24 one unattended run does only the simple issues, in two lanes. Lane 1 is W1, W2, W3, then D1. Lane 2 is
P1, then H1. Everything else is held for Ed.

| Batch | Issues | Lane | State |
|---|---|---|---|
| A1 | #241, #108 | | Merged, PR #392, PHX 2.1.27 |
| B1 | #327, #347, #349, #391 | | Merged, PR #393, PHX 2.1.28 |
| A2 | #296, #297 | | Merged, PR #395, PHX 2.1.29. Both stay open for the METr check |
| #394 | #394 | | Merged by another session, PR #397, PHX 2.1.30 |
| W1 | #234, #165, #245 | 1 | Merged, PR #401, PHX 2.1.31. #165 and #245 stay open for the METr check, #234 for W1b |
| W2 | #226, #344, #396, #337 | 1 | Merged, PR #403, PHX 2.1.33. #396 stays open for the METr lookup of `solFrB` |
| W1b | #234, second part | 1 | In progress. Ed's answer, 2026-12-24: treat the comment "default" as blank, in PHX |
| W3 | #310 | 1 | In progress |
| D1 | #43, #45 | 1 | After W1b and W3 |
| P1 | #375, #360 | 2 | Merged, PR #399, PHX 2.1.32. #360 stays open for the Excel check |
| H1 | #291 | 2 | Parked. PR #405 is reviewed and green but not merged: see the question below |
| Done elsewhere | #62 | | Closed, Honeybee-PH 2.1.0 |

W1, W2 and D1 share the WUFI and METr writers, and `context/METR.md`, so they never run together.

## Questions for Ed

- #291 (parked): a ventilated Space moved into a Room of another segment, where that Room has no Ventilation System but
  another Room of the segment does. The live model exports today; its saved file is refused. PR #405 refuses both. Is that
  right? If yes, merge #405 as it is.
- #344 (merged): when WUFI leaves a window's overall frame U-value blank, PHX uses the plain mean of the four side values.
  Is that right, or should the sides be weighted by frame width or length? Nothing waits for the answer.

## Held for Ed

Ed takes these one at a time. Do not start them, even where the issue says it is decided.

| Issue | Note |
|---|---|
| #332 | METr writer. Also needs the METr sign-in |
| #105 | WUFI importer |
| #49 | PHPP Ground |
| #66 | PHPP SummVent, after #49 |
| #65 | PHPP Areas, after #66 and #332 |
| #11 | PHPP Addl vent, after #65 |
| #64 | PHPP Cooling Units, after #11 |
| #240 | Waits for #105, and comes last of all |
| #40, #112 | Blocked. See each issue |

New issues found by this run are filed and left: #400 (custom devices lose their built-in name), #402 (WUFI import drops a
tank's auxiliary energy), #406 (WUFI import accepts a blank required number that has a unit), #407 (a live model in feet gets no warning for a moved
Space).

## Owed at the end

- One METr sign-in: #165, #245, #296, #297, #332. Also look up what `solFrB` means (#396). `context/METR.md` marks the
  fields from #296 and #297 that are not confirmed yet.
- One live Excel sitting on disposable blank workbooks: #11, #49, #64, #65, #360, and the wind protection classes from
  #391.
- The next Honeybee-PH release notes: name every PHX change after 2.1.28 that changes exported results, starting with
  PR #395.

## What each worker is told

- The issue's "Decided" block wins over older text. No further design approval is needed.
- Load the `pr-loop` and `phx-model` skills. Work only in its own worktree, from fresh `origin/main`. Never touch the
  main checkout: other sessions use it.
- Name the files it owns and the files the other worker is editing.
- A worktree has no `.venv`. Use the main checkout's interpreter by absolute path, and first confirm that
  `PHX.__file__` is inside the worktree.
- Keep every scratch file, and `COVERAGE_FILE`, in its own subfolder. Two workers overwrote each other's logs in a
  shared one.
- Failing test first. Coverage floor 100%. Run every test, split into parts that run at the same time.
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
