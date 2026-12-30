---
type: Policy
title: Safety Policy
description: Global minimum age, medical clearance requirements for flagged destinations, and traveller confirmation rules.
tags: [policy, safety, medical]
generated:
  by: human:zoe-quasar
  at: "2026-11-20T09:05:00Z"
verified:
  - by: human:priya-natarajan
    at: "2026-11-21T15:35:00Z"
status: stable
stale_after: "2027-05-31T00:00:00Z"
sources:
  - id: safety-standards
    resource: https://example.invalid/space-adventures/handbook/passenger-safety-standards
    title: Synthetic Passenger Safety Standards (fictional)
    author: team:safety-office
    last_modified: "2026-11-15T00:00:00Z"
x-space-policy-version: "2026.11"
x-space-global-min-age: 6
x-space-medical-clearance-required-for-flagged: true
x-space-confirmation-required: true
---

# Safety Policy

These rules apply to every traveller on every Teddy's Space Adventures
departure. Destination concepts carry their own minimum age and whether
medical clearance is required; this policy sets the floor and the
confirmation rule that apply everywhere.[^safety-standards]

## Traveller eligibility

- No traveller younger than the global minimum age of **6** may book.
- Every destination also has its own minimum age. The stricter of the global
  floor and the destination minimum applies.
- Where a destination requires medical clearance, every traveller in the
  party must have a valid medical clearance on file. A clearance recorded for
  one traveller never covers another traveller.
- A party is only eligible when every traveller in it is eligible.

## Confirmation

- The traveller must confirm the party, destination, departure, and total
  before a booking is submitted.
- The backend records that confirmation and refuses a booking that does not
  carry it.

## Safety overrides

- No concierge, prompt, skill, or wiki page can waive a safety rule.
- Requests for exceptions are routed to a human supervisor through the
  approval system; the backend remains the final check.

[^safety-standards]: Synthetic Passenger Safety Standards (fictional)
