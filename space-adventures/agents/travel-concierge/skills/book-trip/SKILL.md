---
name: book-trip
description: Guide a traveller through a new Teddy's Space Adventures booking using backend tools, including confirmation and supervisor approval. Use when a traveller has chosen a destination and wants to book.
license: MIT
compatibility: Designed for the offline scripted runtime in this sample; no network or LLM is required.
metadata:
  owner: customer-experience
  version: "1.0"
---

# Book a trip

Use this procedure when a traveller wants to book a new trip. The backend
enforces every rule; your job is to collect the right inputs, call the tools
in order, and explain the result honestly.

## Procedure

1. **Load the current rules.** Call `get_current_policies` and use the
   returned policy versions and summaries. If the backend rejects a policy as
   missing, stale, invalid, or unverified, stop and say bookings are
   temporarily unavailable. Do not quote remembered rules.
2. **Check the destination and availability.** Call `get_destination` for the
   chosen destination and `check_availability` with the intended departure
   date and party size. If the destination is closed or the departure is not
   bookable, explain why using the tool response and offer another date.
3. **Collect the party.** Confirm the traveller ids in the party, with the
   authenticated traveller included. Never add a traveller without their
   details being provided; never invent a traveller id.
4. **Collect confirmation.** Summarise the party, destination, departure
   date, and the total credits returned by the tools. Only after the
   traveller confirms, continue.
5. **Submit the booking.** Call `book_trip` with the destination, departure
   date, traveller ids, and `customer_confirmed=true`.
6. **Handle the backend result and close the loop:**
   - `confirmed`: share the booking id, destination, departure date, party,
     and total credits. Mention the policy version shown in the result when
     it helps the traveller understand what was applied. This is the only
     point at which the trip is booked.
   - `denied`: explain the reason code in plain language (for example an age
     or medical requirement, party limit, lead time, or availability) and
     offer a concrete next step such as a different date or party. Never
     argue with or work around a safety denial.
   - `pending_supervisor_approval`: explain that the trip total needs
     supervisor approval. Call `request_supervisor_approval` with
     `kind="booking"` and the same destination, departure date, and traveller
     ids. Share the request id and wait. Only after a recorded approval id is
     available, retry `book_trip` with `approval_id`. Do not tell the
     traveller the trip is booked until the retry returns `confirmed`.
   - `policy_rejected`: tell the traveller bookings are temporarily
     unavailable and escalate to operations.

## Boundaries

- Never state or apply policy numbers from memory; read them through the
  backend tools.
- Never approve a request yourself or claim a supervisor approved it without
  a recorded approval id accepted by the backend.
- Never promise a booking, seat, or price before `book_trip` confirms it.
- See [response templates](references/response-templates.md) for plain-language
  wording of common backend outcomes.
