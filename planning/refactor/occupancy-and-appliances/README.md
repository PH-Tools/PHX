---
DATE: 2026-12-31
STATUS: Scoped
AUTHOR: Codex
ISSUE: https://github.com/PH-Tools/PHX/issues/589
---

# Residential occupancy and appliances

[PHX #589](https://github.com/PH-Tools/PHX/issues/589) coordinates one change across seven repositories. Authoring components match native energy loads with PH attributes. Honeybee-PH carries the data. PHX enforces the rules of its own model. EnergyPlus and PH calculations can use different methods.

**Design review.** The maintainer approved the planning and coordination approach, [D1](DECISIONS.md#d1--aggregate-dwellings), [D2a](DECISIONS.md#d2a--generated-residential-people), [D2b](DECISIONS.md#d2b--nonresidential-occupancy), [D2c](DECISIONS.md#d2c--schedule-edits-and-legacy-sizing), [D3a](DECISIONS.md#d3a--shared-appliances-within-one-building-segment), [D4a](DECISIONS.md#d4a--explicit-equipment-quantity-zero), [D4b](DECISIONS.md#d4b--dwelling-resident-overrides), [D4c](DECISIONS.md#d4c--conflicting-ph-declarations), [D5a](DECISIONS.md#d5a--room-membership-in-a-dwelling), [D5b](DECISIONS.md#d5b--copying-rooms-and-dwellings), [D5c](DECISIONS.md#d5c--hbjson-dwelling-records), [D5d](DECISIONS.md#d5d--compatibility-with-older-readers), [D6a](DECISIONS.md#d6a--metr-occupancy-groups-by-building-segment), [D6b](DECISIONS.md#d6b--nonresidential-room-participation), [D6c](DECISIONS.md#d6c--nonresidential-utilization-inputs), [D6d](DECISIONS.md#d6d--phius-nonresidential-building-count), [D6e](DECISIONS.md#d6e--grouping-nonresidential-design-occupants), [D6f](DECISIONS.md#d6f--nonresidential-activity-categories), [D7a](DECISIONS.md#d7a--refrigeration-rating-period), [D7b](DECISIONS.md#d7b--installed-appliance-counts), [D7c](DECISIONS.md#d7c--selecting-several-rooms), [D7d](DECISIONS.md#d7d--room-distribution-weights), [D7e](DECISIONS.md#d7e--annual-electricity-and-design-watts), [D7f](DECISIONS.md#d7f--load-ownership-and-validation) and [D7g](DECISIONS.md#d7g--set-and-add-components). Equipment serving several Segments is [deferred](DECISIONS.md#d3b--equipment-serving-several-building-segments). Continue with the next open decision in [Status](STATUS.md). Implementation, releases and schema changes remain on hold.

## Read in order

1. [Status and issue map](STATUS.md) identifies the next action, work owners and outstanding evidence.
2. [Behavior contract](PRD.md) defines ownership and the limits of this batch.
3. [Decisions](DECISIONS.md) separates working direction, open choices and the compatibility test.
4. [Acceptance cases](ACCEPTANCE.md) gives the shared examples and the checks for each target.
5. [Delivery order](PLAN.md) names what each phase consumes and produces.
6. [Coordinator brief](COORDINATOR.md) is the reusable starting prompt and handoff procedure.

The coordinator updates the cross-repository ledger here. Each repository owns its implementation, tests, local issue and release evidence. Link existing local plans, especially the [WUFI import plan](../../bug-fix/wufi-import-space-reconciliation/STATUS.md) and [Dwelling and Thermal Zone work](../dwelling-zone-decoupling.md). Preserve their approved scope. Use synthetic inputs in public records. Keep private checks and restricted material outside the repositories.
