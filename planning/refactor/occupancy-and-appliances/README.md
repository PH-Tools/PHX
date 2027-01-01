---
DATE: 2027-01-01
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Occupancy and appliances

> **Frozen 2027-01-01. Do not act on this packet.** The maintainer paused it. The design is being worked through again on the [design board](board/README.md), one scenario at a time. The decisions, cases and phases here are an archive of earlier answers, and any of them may change. Until the board review is done, do not authorize phase 00, update the issues, or confirm the unconfirmed consequences.

**[Start with the review outline](REVIEW.md).** It explains the failures, the agreed division of responsibilities, the three resolved product questions and the open questions from the second review. [PHX #589](https://github.com/PH-Tools/PHX/issues/589) coordinates 19 work items across seven repositories.

The first design review is complete. Q1, Q2 and Q3 are recorded in [D2d](DECISIONS.md#d2d--residential-people-by-floor-area), [D7i](DECISIONS.md#d7i--explicit-room-overrides-in-residential-set) and [D8](DECISIONS.md#d8--residential-revive-outage-population). The packet has 54 approved decisions and 46 acceptance cases. D3b remains deferred. A [second review](REVIEW.md#second-review--2027-01-01) on 2027-01-01 found that the Grasshopper authoring interface was undefined and logged 23 findings. [D9a–D9z](DECISIONS.md#d9a--saved-canvases-adopt-the-new-rules) answer R1–R17. No question is open. The consequences that DECISIONS marks as not yet confirmed still need the maintainer. No open question gates phase 02. Technical choices still require compatibility and target evidence. Phase 00 awaits authorization. No implementation or release is assigned.

## Read in order

1. [Status and issue map](STATUS.md) identifies the next action, work owners and outstanding evidence.
2. [Behavior contract](PRD.md) defines ownership and the limits of this batch.
3. [Decisions](DECISIONS.md) records approvals, the deferred scope and the compatibility test.
4. [Acceptance cases](ACCEPTANCE.md) gives the shared examples and the checks for each target.
5. [Delivery order](PLAN.md) names what each phase consumes and produces.
6. [Coordinator brief](COORDINATOR.md) is the reusable starting prompt and handoff procedure.

The coordinator updates the cross-repository ledger here. Each repository owns its implementation, tests, local issue and release evidence. Link existing local plans, especially the [WUFI import plan](../../bug-fix/wufi-import-space-reconciliation/STATUS.md) and [Dwelling and Thermal Zone work](../dwelling-zone-decoupling.md). Preserve their approved scope. Use synthetic inputs in public records. Keep private checks and restricted material outside the repositories.
