# Teddy's Space Adventures — Shared Knowledge Bundle

This directory is the **single source of truth** for the facts and rules the
Teddy's Space Adventures sample depends on: destinations, booking and safety
policies, and operations reference material. It is maintained separately from
the application repository (`space-adventures/`), with its own owners, review
cycle, and publishing cadence.

The bundle is written in [Open Knowledge Format (OKF) v0.3](https://github.com/open-knowledge-format/open-knowledge-format)
style. OKF is **optional** here: it is a set of conventions for Markdown with
YAML frontmatter, not a runtime and not an enforcement layer. The sample would
still work with plain Markdown plus the same extension-key schema. See
[`docs/okf.md`](../docs/okf.md) for what OKF does and does not give you.

> All names, destinations, travellers, prices, and sources in this bundle are
> **synthetic and fictional**. `example.invalid` URLs are placeholders and are
> never fetched.

## What lives here

| Path | Concept type | Owner | Who may change it |
| :--- | :--- | :--- | :--- |
| `destinations/*.md` | `Destination` | Destination curators | Curators propose, a synthetic human verifies |
| `policies/booking-policy.md` | `Policy` | Booking operations | Operations proposes, a synthetic human verifies |
| `policies/safety-policy.md` | `Policy` | Safety office | Safety office proposes, a synthetic human verifies |
| `metrics/occupancy-rate.md` | `Metric` | Flight operations analytics | Analytics proposes, a synthetic human verifies |
| `runbooks/launch-delay.md` | `Runbook` | Flight operations | Operations proposes, a synthetic human verifies |
| `index.md`, `log.md` | Reserved bundle files | Bundle maintainers | Maintainers update with every change |

Agents may propose edits to concepts, but a person verifies them. The
`verified` events use the `human:` actor scheme so the bundle's trust tier is
`human-reviewed` under OKF v0.3.

## Publishing lifecycle

1. **Propose** the change as a pull request against this directory only.
2. **Edit the concept** (for example a value in `policies/booking-policy.md`).
   Do not edit application code, agent instructions, or skills to compensate.
3. **Record the change**: bump `x-space-policy-version` (policies) or the
   concept's `description` if needed, and set `generated.at` to the time of the
   meaningful change. Keep `generated.by` accurate.
4. **Re-verify**: a human reviewer adds a `verified` event with `at` equal to
   or later than `generated.at`. OKF v0.3 only counts verification events at
   or after the last meaningful change, and the backend loader rejects a policy
   without a current `human:` verification.
5. **Refresh the review date**: set `stale_after` to a future instant. The
   backend rejects a policy once `now >= stale_after` until a human reviews it
   again.
6. **Append an entry to [`log.md`](log.md)** with the date and a one-line
   summary.
7. **Publish**: merge after owner approval. Consumers read the bundle on their
   next request; the demo and tests pick up the new value without any skill or
   code edit.

The backend validates the bundle on every request, so a missing, malformed,
unverified, non-`stable`, or stale policy is rejected rather than silently
ignored. The backend is intentionally stricter than OKF: OKF treats optional
trust fields as advisory and never rejects a concept for missing them, while
this sample refuses to enforce a policy it cannot trust.

## Local extension keys (`x-space-*`)

OKF v0.3 allows extension keys at any level and reserves the `x-` prefix for
them; future OKF versions will not define keys that start with `x-`. The keys
below are a **local extension for deterministic enforcement in this sample**.
They are not part of OKF core, and another OKF consumer would simply ignore
them (as the spec requires for unknown keys).

### `policies/booking-policy.md`

| Key | Type | Validation | Meaning |
| :--- | :--- | :--- | :--- |
| `x-space-policy-version` | string | non-empty, `[A-Za-z0-9][A-Za-z0-9._-]*` | Version recorded on bookings and in audit entries |
| `x-space-booking-lead-days` | integer | `1..3650` | Minimum days between booking date and departure |
| `x-space-change-window-days` | integer | `1..3650` | Days before original departure in which a reschedule is allowed |
| `x-space-supervisor-threshold-credits` | integer | `0..1000000` | Trip total above which recorded supervisor approval is required |
| `x-space-max-party-size` | integer | `1..20` | Maximum travellers in one booking, lead traveller included |

### `policies/safety-policy.md`

| Key | Type | Validation | Meaning |
| :--- | :--- | :--- | :--- |
| `x-space-policy-version` | string | same as above | Version recorded in policy summaries |
| `x-space-global-min-age` | integer | `0..120` | Floor that applies to every traveller at every destination |
| `x-space-medical-clearance-required-for-flagged` | boolean | `true`/`false` | Whether destinations flagged for medical clearance require it for every traveller |
| `x-space-confirmation-required` | boolean | `true`/`false` | Whether the traveller must confirm before a booking is submitted |

### `destinations/*.md`

| Key | Type | Validation | Meaning |
| :--- | :--- | :--- | :--- |
| `x-space-destination-id` | string | must equal the file stem | Stable identifier used by tools and bookings |
| `x-space-destination-status` | string | `open` or `closed` | Operational availability; closed destinations cannot be booked |
| `x-space-base-price-credits` | integer | `1..1000000` | Base price per traveller in credits |
| `x-space-min-age` | integer | `0..120` | Minimum age for this destination |
| `x-space-medical-clearance-required` | boolean | `true`/`false` | Whether every traveller needs medical clearance |

OKF's own `status` field stays in its lifecycle vocabulary (`draft`, `stable`,
`deprecated`); operational availability for a destination is the separate
`x-space-destination-status` key. The loader requires lifecycle `status` to
be `stable`, so a `draft` or `deprecated` destination is rejected until it is
retired from the bundle. To take a destination out of new bookings while
keeping the concept valid, set `x-space-destination-status: closed`; the
backend then refuses new bookings with `destination_closed`.

## Concept metadata conventions

Every concept in this bundle carries:

- `type` (required by OKF): `Destination`, `Policy`, `Metric`, or `Runbook`.
- `title`, `description`, `tags`.
- `generated: { by, at }` and `verified: [{ by, at }]` with at least one
  current `human:` verification.
- `status: stable` and a future `stale_after`.
- `sources` with at least one entry and a `resource`.

The booking backend loads `policies/booking-policy.md`,
`policies/safety-policy.md`, and every `destinations/*.md` concept. It does
not load metrics or runbooks at runtime; those are for humans and for agents
that retrieve them on demand.
