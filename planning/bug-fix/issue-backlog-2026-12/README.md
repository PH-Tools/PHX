# Open issue backlog, December 2026: coordinator notes

**STATUS:** In progress
**ISSUE:** one per item below. The "Decided 2026-12-24" block at the top of each issue is its plan and acceptance list.

One coordinator starts background workers, checks their results, and is the only one who edits this file and
`planning/STATUS.md`. At most two workers run at once, on separate files. Each batch is one pull request.

## Batches

| Batch | Issues | State |
|---|---|---|
| A1 | #241, #108 | Merged, PR #392, PHX 2.1.27 |
| B1 | #327, #347, #349, #391 | Merged, PR #393, PHX 2.1.28 |
| A2 | #296, #297 | Merged, PR #395, PHX 2.1.29. Both stay open for the METr check |
| B2 | #375, #360, #394 | Next for PHPP and PPP |
| A3 | #332, #165, #234, #245 | Next for WUFI and METr |
| A4 | #226, #337, #344, #396 | After A3 |
| A5 | #105 | After A4 |
| A6 | #310 | After A5 |
| B3 | #49 | After B2 |
| B4 | #66 | After B3 |
| B5 | #65 | After B4 and A3 |
| B6 | #11 | After B5 |
| B7 | #64 | After B6 |
| Any gap | #291; documentation #43, #45 | Only when its files are free |
| A7 | #240 | Last of all |
| Done elsewhere | #62 | Closed, Honeybee-PH 2.1.0 |
| Blocked | #40, #112 | See each issue |

A batches share the WUFI and METr writers, and B batches share `phpp_app.py`, so batches with the same letter never
run together. #291 edits `create_variant.py` and `create_rooms.py`.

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
