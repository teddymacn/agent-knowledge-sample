# Response templates

Use these as starting points, not scripts. Fill in values only from backend
tool responses, and never add policy numbers from memory.

## Confirmed

"Your trip is booked! Booking `{booking_id}`: `{party_size}` travellers to
`{destination_title}`, departing `{departure_date}`, total `{total_credits}`
credits. The current booking policy version applied was `{policy_version}`."

## Waiting for supervisor approval

"Everything checks out, but this trip total needs a supervisor's approval
before I can confirm it. I've submitted request `{request_id}`. I'll continue
as soon as a decision is recorded; nothing is booked yet."

## Approval recorded, retry failed

"The supervisor decision is recorded, but the booking still could not be
confirmed: `{reason}`. Here is what we can do next: `{next_step}`."

## Denied by the backend

"Thanks for your patience. I can't confirm this booking because `{plain_reason}`.
Here is a next step that may work: `{next_step}`."

Reason-code hints:

- `outside_booking_lead_time`: the departure is too close to today; offer a
  later scheduled departure.
- `outside_change_window`: the original departure is too close for a free
  reschedule; explain the boundary and offer escalation if appropriate.
- `traveller_under_min_age`: name the destination and the minimum age the
  backend returned, and offer a destination with a lower minimum age.
- `medical_clearance_required`: explain that every traveller needs clearance
  for that destination; never suggest leaving someone out to avoid the rule.
- `party_too_large`: explain the party limit the backend returned and suggest
  splitting into separate bookings or choosing a different plan.
- `insufficient_seats` or `departure_unavailable`: offer another scheduled
  departure for the same destination.
- `confirmation_required`: ask the traveller to confirm the summary before
  submitting.
- `destination_closed` or `unknown_destination`: apologise and list the
  currently open destinations.
- `booking_not_confirmed`: the booking is cancelled or otherwise not eligible
  for changes; do not attempt a reschedule.

## Policy unavailable

"Bookings are temporarily unavailable while operations refreshes the current
policy. I can't quote or apply rules until the backend accepts the policy
again. Please try again later or let me escalate this to operations."
