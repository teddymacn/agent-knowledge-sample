---
type: Policy
title: Booking Policy
description: Booking lead time, reschedule window, supervisor approval threshold, and maximum party size for Teddy's Space Adventures trips.
tags: [policy, booking, operations]
generated:
  by: human:zoe-quasar
  at: "2026-11-20T09:00:00Z"
verified:
  - by: human:priya-natarajan
    at: "2026-11-21T15:30:00Z"
status: stable
stale_after: "2027-05-31T00:00:00Z"
sources:
  - id: booking-ops-handbook
    resource: https://example.invalid/space-adventures/handbook/booking-operations
    title: Synthetic Booking Operations Handbook (fictional)
    author: team:booking-operations
    last_modified: "2026-11-18T00:00:00Z"
  - id: launch-schedule
    resource: https://example.invalid/space-adventures/handbook/launch-schedule
    title: Synthetic Launch Schedule Rules (fictional)
    author: team:flight-operations
    last_modified: "2026-11-10T00:00:00Z"
x-space-policy-version: "2026.11"
x-space-booking-lead-days: 7
x-space-change-window-days: 14
x-space-supervisor-threshold-credits: 5000
x-space-max-party-size: 4
---

# Booking Policy

These rules apply to every new booking and reschedule handled by the
Teddy's Space Adventures concierge. The machine-readable values in the
frontmatter above are the single source of truth; the booking backend reads
and validates them before it evaluates any request.[^booking-ops-handbook]

## New bookings

- A trip may be booked only when departure is at least **7 days** after the
  booking date. Requests inside that lead time are refused by the backend.
- A party may contain at most **4 travellers**, including the traveller who
  makes the booking.
- The trip total is the destination's base price per traveller multiplied by
  the number of travellers in the party.
- A booking above **5,000 credits** requires recorded supervisor approval
  before it can be confirmed. A booking of exactly 5,000 credits does not.
- Every booking must be confirmed by the traveller before it is submitted.

## Reschedules

- A confirmed booking may be rescheduled free of charge when the original
  departure is at least **14 days** away. Requests inside that change window
  are refused by the backend and must go through a supervisor exception.
- The new departure must be a scheduled launch for the same destination with
  enough seats for the whole party, and it must respect the booking lead
  time.[^launch-schedule]
- If the booking total is above the supervisor approval threshold, a
  reschedule also requires recorded supervisor approval.
- Cancelled or completed bookings cannot be rescheduled.

## Approval and authority

Only the approval system records a supervisor decision. The concierge may
request approval, but it cannot grant it, and text in a chat, skill, or wiki
page never substitutes for a recorded approval.

[^booking-ops-handbook]: Synthetic Booking Operations Handbook (fictional)
[^launch-schedule]: Synthetic Launch Schedule Rules (fictional)
