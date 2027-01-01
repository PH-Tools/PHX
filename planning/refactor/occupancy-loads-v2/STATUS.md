---
DATE: 2027-01-01
STATUS: Requested
AUTHOR: Claude
ISSUE: none yet
---

# Status

**Requested · 2027-01-01.** The base is prepared. No design work has started. The next step is the maintainer's: he
starts a new session from this folder.

## What is here

- The problem, the issues reduced to their problems, today's behavior with three measured buildings, the rules and
  calculators with how far each is prepared, the maintainer's own words, and the working method.
- A bench that measures today's components, writes the files PHX makes, builds a page and draws rows on the canvas.
- A test that keeps the earlier attempt out of this folder.

## What is not here

- No design, no chosen components, pins or fields, and no plan.
- No worked example against a Phius calculator, and so no expected value for any of the three buildings. The first
  one is the new session's work.
- No description of PH-Composer's export. A checkout exists at `ph-composer/ph-composer-skp`; one subagent saw that it
  writes the same dwelling and equipment objects, and traced no further.
- No teardown of the multifamily, non-residential lighting, hot-water or criteria calculators. See
  [RULES.md](RULES.md).

## Waiting on the maintainer

1. **The goals, and what "done" means for the design.** None are written here. A designer cannot judge an option
   without them.
2. **The scope.** Whether each of these is in or out: REVIVE and its outage head count; hot water and ventilation
   that depend on people; mixed-use buildings; PHI and PHPP beside Phius; PH-Composer's export beside the Grasshopper
   components; the Programs library's own values; files saved by older versions.
3. **Whether the three bench rows are how he models.** He has confirmed the office's row in part. The house and the
   apartment building are not confirmed.
4. **The issues.** Seven issue bodies are mostly the earlier attempt. Until they are cleaned, a new session reads
   [ISSUES.md](ISSUES.md) and not those bodies.
5. **The earlier attempt's folder** sits beside this one, and issue bodies link into it.
6. **The canvas** still shows the earlier attempt's rows.
7. **A coordinating issue** for this restart, if he wants one.

## Not verified

- Most of [TODAY.md](TODAY.md) is traced by subagents and not checked line by line.
- The issue digests were written by a subagent from `gh`.
- Several of the maintainer's quotes came through a review of transcripts.
- Nothing has been loaded in WUFI-Passive, METr, Excel or EnergyPlus.

## Found outside this stage

Nothing yet.
