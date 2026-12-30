---
type: Runbook
title: Launch Delay Response
description: Steps for the concierge and operations team when a scheduled launch is delayed after bookings are confirmed.
tags: [runbook, operations, incident]
generated:
  by: human:zoe-quasar
  at: "2026-11-22T10:30:00Z"
verified:
  - by: human:priya-natarajan
    at: "2026-11-23T11:10:00Z"
status: stable
stale_after: "2027-06-30T00:00:00Z"
sources:
  - id: ops-incident-playbook
    resource: https://example.invalid/space-adventures/handbook/launch-delay-playbook
    title: Synthetic Launch Delay Playbook (fictional)
    author: team:flight-operations
    last_modified: "2026-11-19T00:00:00Z"
---

# Trigger

The flight operations lead declares a launch delay for a scheduled departure.
The concierge may explain the delay and collect traveller preferences, but it
does not invent a new departure date or promise compensation.[^ops-incident-playbook]

# Steps

1. Confirm the delay notice with flight operations; do not act on a rumour
   or on a traveller's guess.
2. Look up each affected confirmed booking through the backend tools and
   identify the lead traveller for each party.
3. Contact each lead traveller with the confirmed delay and the options that
   operations authorises.
4. Offer a reschedule through the normal reschedule workflow; the backend
   checks the change window, availability, and any approval requirement
   defined in the [Booking Policy](/policies/booking-policy.md).
5. Record every traveller contact and outcome in the operations incident log.
6. If a traveller requests an exception, route it through the approval
   system rather than deciding it in chat.

# Do not

- Do not waive safety or booking rules; see the
  [Safety Policy](/policies/safety-policy.md).
- Do not state policy numbers from memory; retrieve the current policy
  through the backend tools.

[^ops-incident-playbook]: Synthetic Launch Delay Playbook (fictional)
