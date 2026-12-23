# PHPP export: messages on the component, and a guard before writing

**DATE:** 2026-12-23
**STATUS:** Scoped. Waiting for Ed's decisions. No code is written for #62, #68 or #6.
**AUTHOR:** Claude, for Ed May
**ISSUE:** [#62](https://github.com/PH-Tools/PHX/issues/62) (messages),
[#68](https://github.com/PH-Tools/PHX/issues/68) (overwrite guard),
[#283](https://github.com/PH-Tools/PHX/issues/283) (ground floors),
[#6](https://github.com/PH-Tools/PHX/issues/6) (workbook protection)

## Decisions needed

| # | Question | Recommendation |
|---|---|---|
| 1 | On macOS, may Rhino wait until the PHPP export finishes? Today it does not wait. | Yes. The component cannot show a message from an export that is still running. Windows already waits. |
| 2 | Which guard protects a filled PHPP (#68)? | Option C: copy the workbook file before the first write. No Grasshopper definition stops working. |
| 3 | What should a project with more than one Variant do in a PHPP export (#283)? | Refuse it, workbook untouched. Its results are already wrong today. |
| 4 | May Claude run live Excel on a disposable blank PHPP? | Yes. #6 and part of #68 cannot be settled without it. |

## 1. Messages reach the component (#62)

### What happens today

| | macOS | Windows |
|---|---|---|
| How the export starts | The launcher opens a Terminal window and returns at once | Directly, and the component waits |
| Export warnings (18 places in the code) | Only in the Terminal window | In the `out` text; only the PHPP version warning becomes a balloon |
| Refusals, such as `UValuesCapacityException` | Only in the Terminal window. The component looks successful | Red component with a full Python traceback |
| Conversion warnings (about 20 places, Python `logging`) | Only in the Terminal window | **Red component, although the PHPP was fully written** |

The last Windows cell is a separate defect. Python sends unhandled `logging` warnings to stderr, and `run.py`
raises an exception for any stderr text. "No people found on any rooms" is enough to cause it. I reproduced it
by running `_run_subprocess` on macOS with a script that logs one warning. It has not been run on Windows.

### Plan

One route for both platforms: the export prints each message on stdout as a marked line, and stdout always
comes back to the component.

```
PHX-MESSAGE {"level": "warning", "text": "PHPPAreasCapacityWarning: ..."}
```

The JSON is ASCII only, so the Windows code page cannot damage it. The normal text stays readable for
command-line users.

**Stage 1, PHX: the export reports properly**

- Add `XLConnection.warn()`. The 18 warnings use it. "Reading" and "Writing" lines stay on `output()`.
- Send conversion warnings from `logging` to the same marked lines, not to stderr.
- Catch every exception at the top of `hbjson_to_phpp.py` and print one clear message with no traceback:
  - raised by a check: "Nothing was written to the workbook."
  - raised later: "The export stopped part-way. Close the workbook without saving." PHX never saves the workbook,
    so the file on disk is still the old one.
- `run.py` decides failure from the exit code for the PHPP export, not from stderr. The WUFI, METr and PPP
  exports do not change.
- Move the checks ahead of `unprotect_all_sheets()`. Today a refused workbook keeps its values but loses its
  sheet protection. The guard in section 2 needs the same split.

**Stage 2, PHX: the macOS launcher waits**

- `_hbjson_to_phpp.sh` still opens a Terminal window, because Rhino has no permission to control Excel.
- The export's output goes to the window and to a temporary log. The launcher waits, then prints the log, so
  `run.py` receives the same text as on Windows.
- The launcher must never hang Rhino. The Terminal job records its process number at the start and its exit code
  at the end. If the job never starts, or the window is closed, the launcher stops and says so.

**Stage 3, `honeybee_grasshopper_ph`: the component shows them**

- One orange balloon per warning. Identical texts are merged, with a count.
- A refusal or failure turns the component red with the clear message from stage 1.
- The `_write` input and all other inputs stay the same.

### Mixed versions

`write_hbjson_to_phpp` keeps its arguments and its `(stdout, stderr)` return.

| | New PHX | Old PHX |
|---|---|---|
| **New component** | Everything works | No marked lines, so it falls back to today's version check |
| **Old component** | Refusals turn red on both platforms. The version warning also works on macOS. Other warnings appear in `out` | As today |

### Cost of decision 1

Rhino does not respond while Excel is written. The last measured project took about 50 seconds. If that is not
acceptable, the alternative is a second "read the export messages" button that reads the log afterwards. It keeps
Rhino free, but a refusal then stays invisible until someone presses it.

### Verification

- Without Excel: tests for each message level, each exit path, and the launcher with a stand-in for Terminal
  (normal end, refusal, window closed, never started).
- In Rhino on macOS: an `Addl vent` list that is too long, a shorter second export, and a refusal. This needs Ed's
  Rhino and Excel.
- In Rhino on Windows: the same three. **I know of no Windows machine for this**, so Windows would ship tested
  only outside Rhino unless Ed names one.

## 2. A guard before writing into a filled PHPP (#68)

PHX never saves the workbook. Until someone saves, closing without saving restores the last saved file. Two cases
are not covered: the user saves and only then notices, or the workbook had unsaved edits before the export.

| Option | What it does | What it breaks |
|---|---|---|
| **A. `_overwrite` input, off by default** (the issue's proposal) | Writes nothing until it is True | Every existing definition. A component already on a canvas has no such input, so it must be **replaced**, not only switched on. Command-line scripts also stop |
| **B. Refuse only a filled PHPP** | A blank PHPP exports freely. A filled one needs `_overwrite` | Every second export to the same workbook, which is the normal way of working. PHX cannot tell its own rows from typed ones |
| **C. Copy the file first** (recommended) | Before the first write, copies the workbook file next to the original with a date and time, and reports the copy's name | Nothing. Costs 6 to 35 MB per copy, so keep the newest three |
| **D. Warn only** | Says which lists already had entries | Nothing, but the message arrives after the write |

**Recommendation: C, on by default, with a command-line switch to turn it off.** It covers the first case fully.
For the second case, it adds a warning that the copy does not hold the unsaved edits, if Excel reports unsaved
changes reliably. A freshly opened PHPP may always count as changed, because it recalculates. That is part of the
live Excel check. A workbook that was never saved has no file to copy, so it exports with a warning.

C does not meet #68's first acceptance line ("without the flag, makes no writes"). If Ed picks C, that line
changes to "the previous file can always be restored".

If Ed prefers A, release it with the component change, and let PHX refuse only when the new component asks for it.
Old definitions then keep writing until their component is replaced.

C needs #62 first, so the user sees where the copy is.

## 3. Ground floors of a Variant without a Foundation (#283)

[PR #380](https://github.com/PH-Tools/PHX/pull/380) covers the other half of #283: the Foundation value checks run
before the first write.

The remaining question is wider than the ground. A PHPP describes one building, but PHX writes every Variant into
the same workbook. I exported a two-Variant model into the test workbook:

| Input | Variant A | Variant B | In the PHPP |
|---|---|---|---|
| Ground floor area | 16 m² | 32 m² | 48 m² (both) |
| Treated floor area | 16 m² | 32 m² | **32 m² (B only)** |
| Foundation | one | none | A's, applied to all 48 m² |

Heat losses count both Variants, and the specific demand is divided by the area of the last one. Net volume and
airtightness are also written once per Variant to the same cells, so the last one wins there too.

| Option | Result |
|---|---|
| **Refuse more than one Variant** (recommended) | Correct or nothing. Matches Ed's earlier choice, "refuse, workbook untouched". The message says how to continue: certify one Building Segment, or put all HB Rooms in one |
| Refuse only ground floors without a Foundation | Fixes the ground and leaves the wrong treated floor area. It would also reject one Foundation meant for the whole building, which is a correct input |
| Warn | The wrong result is still written |
| Add the Variants together | Right for parts of one building, wrong for alternative versions of it. PHX cannot tell which |

A model with several certified segments that exports today would stop. A non-certified segment gets no Variant, so
it is not affected.

One related gap stays: a single Variant whose Foundation covers only part of its ground floors. PHPP still applies
that Foundation to all of them.

## 4. Workbook protection (#6)

It waits for #62, because its message has to reach the component. The live Excel check, on a disposable copy of a
blank PHPP:

1. Protect the workbook structure, export, and time it against the same export unprotected.
2. Read the protection state through xlwings on macOS.
3. Read the "unsaved changes" state of a freshly opened PHPP (needed by option C).

## Order

1. Decision 3, which is small and corrects a wrong result.
2. #62 stages 1, 2, 3.
3. #68.
4. #6.
