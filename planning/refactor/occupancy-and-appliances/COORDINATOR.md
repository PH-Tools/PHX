---
DATE: 2027-01-01
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Coordinator brief

> **Frozen 2027-01-01. Do not start a coordinator session from this brief.** The maintainer paused the packet. The design is being worked through again on the [design board](board/README.md). See the notice in the [README](README.md).

Use this prompt in a new coordinator session after the maintainer authorizes the stated phase.

> Coordinate PH-Tools/PHX#589. Start in PHX at `planning/refactor/occupancy-and-appliances/README.md`. Read the packet and live issue bodies, including local decisions and linked plans. Reconcile the ledger with current branches, PRs, releases and installed packages. Report any contradictions before assigning dependent work. Read REVIEW.md and apply D2d, D7i and D8 for Q1–Q3. Apply D9a–D9z: the Grasshopper interface, the resident rule in D9g and D9h, Room files in D9i, the SET and ADD reach in D9o–D9r, REVIVE outages in D9s, the PHX boundary check in D9v and nonresidential occupancy on the Program in D9z. Check which consequences in DECISIONS are still marked as not yet confirmed, and do not build on one that is. Verify technical recommendations with the named acceptance cases. Follow the phase ledger in STATUS.md. Work only within the authorized phase. Do not treat this brief as release authorization.
>
> Own the integration ledger, cross-repository contracts, dependency order and final verification. Delegate bounded work to repository owners using the template below. Require independent checks at the real handoff between repositories. Never allow two writers to own the same files, shared host or release. Stop a dependent assignment when evidence changes its premise. Leave a restartable record before handing back.

## First assignment after authorization

Begin with phase 00 only. The coordinator refreshes [the issue map](STATUS.md#issue-map), checks pending releases and pins the exact producer and consumer stacks. Assign one GH PH worker the synthetic A2 and A9b baseline in #242. Require both component orders, individual Room loads, integrated kWh and a reloadable fixture. Have PHX independently read that fixture, report model totals and inspect both writers. Compare the result with A5 and A11 before choosing field names. Track Composer equivalents and the private #591 replay separately. Keep the checks on current behavior distinct from proposed expectations.

Record each return in [the ledger](STATUS.md#handoffs-and-verification). Pin the tested revision, include the units and the expected and actual results, and identify the next consumer. Keep phase 00 open until its [exit evidence](PLAN.md) is complete. A successful baseline can reproduce a failure.

## Responsibility for validation

Apply [D7f](DECISIONS.md#d7f--load-ownership-and-validation) to every assignment. Give Honeybee-PH the data, explicit helper and serialization work. Give the authoring tools responsibility for matching inputs and generating consistent native loads. Require PHX model checks independent of the input path or writer. Use A12 to verify these separately. A script changing a Honeybee object behind the components is outside the supported workflow. Do not add observers or a parallel Room model to repair such changes.

## Operating procedure

1. Check each repository's local instructions. Read its issue, comments and relevant code on the named base. Claim an unowned stage. For Composer, update the issue's existing plan and progress comment. Record the active phase and the next review date or event.
2. Assign one bounded task by default. Use two independent workers only where inputs are fixed and writes do not overlap. Use isolated checkouts for independent PRs. Serialize Rhino/Grasshopper, SketchUp, METr, WUFI and Excel sessions. Reserve a host with an explicit owner. Keep one implementation owner for each shared file.
3. Pin inputs by immutable revision or package version. A producer supplies a synthetic fixture and expectations. A different consumer verifies it without importing the producer's internal helpers. Require evidence of failure before changing a regression expectation. Report incompatible pins and unrun tests explicitly.
4. Reconcile results at every phase boundary. Inspect diffs, run integrating checks and confirm versions actually loaded. A merged PR is distinct from an available package and a tested installation. Do not close acceptance issues on a partial PR. Use qualified cross-repository references. Never auto-close #589 from a child PR.
5. Update [Status](STATUS.md) and [Decisions](DECISIONS.md) with the decision, proof and next action. Ask for one unresolved product decision at a time. Keep unrelated findings separate. Follow local review and release rules. On completion, move durable outcomes into tests and repository context, archive the packet and link the final evidence from #589.

## Worker assignment

- **Scope** — phase, owning repository and issue URL, approved base SHA, branch, files owned, files excluded and named interface dependencies.
- **Inputs** — relevant decision IDs, acceptance cases, fixture revision, producer version, supported readers and host reservation.
- **Task** — one observable outcome, expected failing case, required checks, explicit limits on publishing and changes to other repositories.
- **Return** — commit and PR URLs, changed public surface, exact commands, actual vs expected results and units, host versions, skipped checks, rollback and next consumer. Keep client data, licensed material and secrets out of public artifacts.

## Stop conditions

Pause a dependent phase for silent data loss, ambiguous ownership, an unsupported file or release change, an unexplained golden delta, conflicting agents or a missing required host. Continue independent authorized work. Record what can resume, where and on what evidence. Never promote a stubbed or file-only result to native acceptance.
