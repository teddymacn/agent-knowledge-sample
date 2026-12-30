---
type: Metric
title: Occupancy Rate
description: Share of scheduled seats on upcoming departures that are confirmed, measured over a rolling four-week window.
tags: [metric, operations, revenue]
generated:
  by: human:zoe-quasar
  at: "2026-11-22T10:00:00Z"
verified:
  - by: human:priya-natarajan
    at: "2026-11-23T11:00:00Z"
status: stable
stale_after: "2027-06-30T00:00:00Z"
sources:
  - id: ops-metrics-definitions
    resource: https://example.invalid/space-adventures/handbook/operations-metrics
    title: Synthetic Operations Metrics Definitions (fictional)
    author: team:flight-operations
    last_modified: "2026-11-19T00:00:00Z"
---

# Definition

Occupancy rate is the number of confirmed seats on departures in the next
rolling four-week window divided by the total scheduled seats on those same
departures.[^ops-metrics-definitions]

- **Numerator:** sum of `party_size` across confirmed bookings whose
  departure falls in the window.
- **Denominator:** sum of scheduled capacity across departures in the window.
- Cancelled bookings and unscheduled dates are excluded from both sides.

This concept defines the metric; the operations dashboard computes it. The
concierge does not compute or quote occupancy figures from this page.
Booking rules that affect confirmed seats live in the
[Booking Policy](/policies/booking-policy.md).

[^ops-metrics-definitions]: Synthetic Operations Metrics Definitions (fictional)
