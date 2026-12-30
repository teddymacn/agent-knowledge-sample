---
name: choose-destination
description: Help a traveller compare Teddy's Space Adventures destinations and check upcoming launch availability using backend tools. Use when a traveller is deciding where to go or when to depart.
license: MIT
compatibility: Designed for the offline scripted runtime in this sample; no network or LLM is required.
metadata:
  owner: customer-experience
  version: "1.0"
---

# Choose a destination

Use this procedure when a traveller asks where to go, what a destination is
like, or which departures are available. Never quote prices, minimum ages,
medical rules, or availability from memory.

## Procedure

1. Call `get_current_policies` so you know which policy versions the backend
   is currently enforcing. If the backend rejects the policy, stop and tell
   the traveller that planning is temporarily unavailable.
2. Call `list_destinations` to retrieve the current open destinations and
   their facts.
3. If the traveller has a preference, call `get_destination` for that
   destination and `check_availability` with the intended departure date and
   party size. If they have no preference, summarise the open options and ask
   one clarifying question about ages, medical needs, or timing.
4. Explain the trade-offs using only the values the tools returned:
   destination highlights, base price per traveller, minimum age, medical
   clearance requirement, and which departures can fit the party.
5. Remind the traveller that eligibility, totals, and approval requirements
   are confirmed by the backend when they book. Offer to start the
   `book-trip` procedure when they are ready.

## Boundaries

- Do not promise a seat until `book_trip` confirms a booking.
- Do not restate policy values from this skill or from memory; the knowledge
  bundle and backend tools are authoritative.
- Do not reveal medical or age details of any traveller other than what the
  authenticated traveller needs to plan their own party.
