# Architecture — space-adventures

This document is the human reference for how the Teddy's Space Adventures
sample is put together: which layer holds which knowledge, how a request
flows, what the backend enforces, and where the trust boundaries sit.

## Layers at a glance

```text
+-------------------------------------------------------------------+
| Business agent runtime (agents/travel-concierge/)                 |
|   config.yaml       tools, allowlist, knowledge source, approvals |
|   instructions.md   role, tone, boundaries          (always on)   |
|   skills/*/SKILL.md procedures per intent          (on demand)   |
+-----------------------------+-------------------------------------+
                              | backend tools only (allowlisted)
                              v
+-------------------------------------------------------------------+
| Backend service (src/space_adventures/service.py)                 |
|   authoritative checks, totals, approvals, audit log              |
|   loads + validates knowledge on every request                    |
+-----------------------------+-------------------------------------+
                              | read-only, validated
                              v
+-------------------------------------------------------------------+
| Shared knowledge bundle (../space-knowledge/)                     |
|   destinations/*.md   policies/*.md   metrics/   runbooks/        |
|   single source of truth; maintained and verified separately      |
+-------------------------------------------------------------------+
```

The **coding agent** works on the left and middle boxes: it reads
`AGENTS.md`, `.agents/skills/`, and the shared knowledge bundle to implement
and test the backend. The **business agent** runs in the top box: it reads
its own instructions, loads its own skills, and reaches the shared knowledge
only through backend tools. Neither role redefines policy.

## Request flow

1. `TravelConciergeRuntime.start()` loads `config.yaml` and the always-on
   `instructions.md`. Skills are not loaded yet.
2. A request arrives with an `intent` and an authenticated `customer_id`.
   The runtime loads the matching skill on demand (`choose-destination`,
   `book-trip`, or `reschedule-trip`).
3. The scripted agent calls backend tools through a gateway that:
   - rejects any tool not on `tools.allow` (supervisor decision and policy
     editing are not exposed),
   - injects `customer_id` from the authenticated session, never from model
     text,
   - records a trace entry naming the backend file and tool result.
4. Every backend call reloads and validates the booking policy, the safety
   policy, and the destination concepts from `space-knowledge/`. There is no
   cache and no fallback to defaults.
5. The backend evaluates checks in a fixed order and returns a structured
   result with `status`, `reason_code`, `checks`, policy versions, and
   `as_of`.
6. If the total is above the supervisor threshold, the backend returns
   `pending_supervisor_approval`. The agent may call
   `request_supervisor_approval` to create a pending request; only
   `ApprovalStore.decide` records a supervisor decision, and only a matching
   recorded approval id lets the retried action succeed.

## Knowledge loading and validation

`knowledge.py` parses OKF-style frontmatter with the stdlib-only parser in
`yamlish.py`. For policies and destinations it requires:

- `type` matching the expected concept type (`Policy` or `Destination`),
- `status` explicitly `stable` (OKF lifecycle vocabulary: `draft`,
  `stable`, `deprecated`),
- `generated: { by, at }` and at least one `verified` event from a
  `human:` actor at or after `generated.at` (the OKF v0.3 current-verification
  rule, giving the `human-reviewed` trust tier),
- a parseable `stale_after` in the future and not before `generated.at`,
- non-empty `sources` with a `resource`,
- valid `x-space-*` extension keys with the right types and bounds.

The loader is stricter than OKF on purpose. OKF trust signals are advisory
and never make a concept non-conformant; a booking backend refuses to enforce
a policy it cannot trust. Rejections raise `KnowledgeError` (subclasses
`PolicyError`, `DestinationError`) with a stable code: `missing`, `invalid`,
`stale`, or `unverified`. The runtime catches these and returns
`status: policy_rejected` without confirming anything.

Destination lifecycle `status` stays `stable`; operational availability is
`x-space-destination-status` (`open` or `closed`). A closed destination loads
but cannot be booked.

## Booking checks (`book_trip`)

Checks run in this order and the first failure decides `reason_code`:

| # | Check | Failure `reason_code` |
| :--- | :--- | :--- |
| 1 | Authenticated customer is a known traveller | `unknown_customer` |
| 2 | Destination exists in the bundle | `unknown_destination` |
| 3 | Destination is open and stable | `destination_closed` |
| 4 | Party is a non-empty list of unique traveller ids, including the customer | `invalid_party`, `customer_not_in_party`, `unknown_traveller` |
| 5 | Party size is within the booking policy limit | `party_too_large` |
| 6 | Departure date is valid and scheduled for the destination | `invalid_departure_date`, `departure_unavailable` |
| 7 | Departure is at least the policy lead time from today | `outside_booking_lead_time` |
| 8 | Enough seats remain for the whole party | `insufficient_seats` |
| 9 | Every traveller meets the effective minimum age (max of safety floor and destination minimum) | `traveller_under_min_age` |
| 10 | Every traveller has medical clearance when the destination requires it and the safety policy enforces it | `medical_clearance_required` |
| 11 | Traveller confirmation is present when the safety policy requires it | `confirmation_required` |
| 12 | If total is above the supervisor threshold, a matching recorded approval exists | `pending_supervisor_approval` with `supervisor_approval_required` or `invalid_approval` |

On success the backend creates a `BK-*` booking, increments seats on the
departure, appends booking history, writes an audit entry, and returns
`status: confirmed` with the total and policy version. Total is the
destination's base price per traveller multiplied by the party size.

## Reschedule checks (`reschedule_trip`)

| # | Check | Failure `reason_code` |
| :--- | :--- | :--- |
| 1 | Booking exists and belongs to the authenticated customer | `booking_not_found` |
| 2 | Booking status is `confirmed` | `booking_not_confirmed` |
| 3 | Original departure is at least the change-window days away | `outside_change_window` |
| 4 | New date is valid and scheduled for the same destination | `invalid_departure_date`, `departure_unavailable` |
| 5 | New departure differs from the current one | `same_departure` |
| 6 | New departure meets the booking lead time | `outside_booking_lead_time` |
| 7 | Enough seats remain on the new departure | `insufficient_seats` |
| 8 | If the booking total is above the supervisor threshold, a matching recorded approval exists | `pending_supervisor_approval` with `supervisor_approval_required` or `invalid_approval` |

On success the backend moves the seats between departures, updates the
booking, appends history, writes an audit entry, and returns
`status: rescheduled`.

## Approval model

`ApprovalStore` has two sides:

- `request(...)` creates a pending request. The agent tool
  `request_supervisor_approval` re-runs eligibility checks, computes the
  total from current policy, and creates the pending request. It cannot
  approve anything.
- `decide(request_id, supervisor_id=..., decision=...)` is the
  supervisor-only operation. It is never on the agent allowlist. In the
  offline demo and tests a `supervisor_simulator` calls it to stand in for a
  human; in production it would be an external approval workflow.

An approval is valid only when it is approved, matches the action kind
(`booking` or `reschedule`), customer, amount, and details (destination,
departure date, and sorted traveller ids for a booking; booking id and new
departure date for a reschedule).

**Approvals are single-use.** `ApprovalStore.consume` marks an approval with
`consumed_by` (the booking id it confirmed) and `consumed_on` (the date) only
after a booking or reschedule actually succeeds. Failed validation, denied
requests, pending requests, and rejected decisions do not consume an
approval. `_check_approval` rejects an already-consumed approval with
`reason_code: approval_already_used`, so replaying the same approval with
identical parameters cannot create a second booking or reschedule; an
identical reschedule replay is also refused by the `same_departure` check.
A new high-value action needs a new supervisor approval request.

## Security and privacy notes

- The session's `customer_id` is injected by the runtime gateway; the agent
  cannot spoof it.
- `get_booking` and all mutations are ownership-scoped. Another traveller's
  booking returns `booking_not_found` without leaking details.
- Medical and age data are checked inside the backend; the scripted runtime
  traces only the outcome, not other travellers' details.
- Knowledge is read-only at runtime. The tool allowlist excludes policy and
  destination editing, and the loader rejects untrusted or stale concepts.

## Synthetic fixtures

`data.py` defines synthetic travellers (`TRV-001`..`TRV-006`), scheduled
departures (`LNG-*`, `TIT-*`, `EUR-*`), and seed bookings (`BK-1001`..
`BK-1007`) with a fixed simulated today of `2026-12-30` in the demo and
tests. All names and numbers are fictional.

## Offline simulation disclaimer

`runtime.py` is a deterministic scripted simulation, not an LLM. It calls no
model, no network, and no external service. It exists so the layer
separation, tool gateway, and backend enforcement can be run and inspected
offline. A real concierge would replace the scripted decision logic with a
model while keeping the same tool boundary and backend checks.
