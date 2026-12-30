---
name: reschedule-trip
description: Move a confirmed Teddy's Space Adventures booking to a different scheduled departure using backend tools, including supervisor approval when required. Use when a traveller wants to change an existing trip date.
license: MIT
compatibility: Designed for the offline scripted runtime in this sample; no network or LLM is required.
metadata:
  owner: customer-experience
  version: "1.0"
---

# Reschedule a trip

Use this procedure when a traveller wants to change the departure date of an
existing booking. The backend decides whether the change is allowed and
whether approval is required.

## Procedure

1. **Load the current rules.** Call `get_current_policies`. If the backend
   rejects a policy as missing, stale, invalid, or unverified, stop and say
   changes are temporarily unavailable.
2. **Find the booking.** Ask for the booking id and call `get_booking` with
   the authenticated traveller. If the booking is not found for this
   traveller, do not reveal whether another traveller owns it.
3. **Check the new departure.** Call `get_destination` and
   `check_availability` for the same destination and the traveller's desired
   new date and party size. Offer an available alternative if the desired
   date is not bookable.
4. **Submit the reschedule.** Call `reschedule_trip` with the booking id and
   the new departure date.
5. **Handle the backend result:**
   - `rescheduled`: share the booking id, the previous and new departure
     dates, and the policy version shown in the result.
   - `denied`: explain the reason in plain language. A booking that is not
     confirmed, or a departure inside the change window, cannot be moved
     through this procedure; explain the boundary and offer escalation for an
     exception.
   - `pending_supervisor_approval`: call `request_supervisor_approval` with
     `kind="reschedule"`, the booking id, and the new departure date. Share
     the request id, wait for a recorded approval id, then retry
     `reschedule_trip` with `approval_id`. Do not say the change is complete
     until the retry returns `rescheduled`.
   - `policy_rejected`: say changes are temporarily unavailable and escalate
     to operations.
6. **Close the loop.** Confirm the new departure date and remind the traveller
   that the rest of the booking is unchanged.

## Boundaries

- Never state or apply policy numbers from memory; read them through the
  backend tools.
- Never approve a reschedule yourself or bypass the change window.
- Never expose another traveller's booking details.
