# Knowledge change checklist

Detailed checks for changing a value in `space-knowledge/`. Use with the
`add-destination-rule` skill.

## 1. Pick the right concept

| Rule or fact | File | Extension keys |
| :--- | :--- | :--- |
| Booking lead time, change window, approval threshold, party limit | `policies/booking-policy.md` | `x-space-booking-lead-days`, `x-space-change-window-days`, `x-space-supervisor-threshold-credits`, `x-space-max-party-size` |
| Global minimum age, medical clearance for flagged destinations, confirmation | `policies/safety-policy.md` | `x-space-global-min-age`, `x-space-medical-clearance-required-for-flagged`, `x-space-confirmation-required` |
| Destination price, age, medical flag, open/closed | `destinations/<id>.md` | `x-space-base-price-credits`, `x-space-min-age`, `x-space-medical-clearance-required`, `x-space-destination-status` |

If a value is not in this table, it is not machine-enforced. Do not invent a
key; update the schema in `space-knowledge/README.md` and the loader first.

## 2. Keep metadata valid

- `type` stays `Policy` or `Destination`.
- `status` stays `stable` while the concept is in force.
- `generated.by` is the actor that made the change; `generated.at` is the
  last meaningful change.
- At least one `verified` event uses `human:<id>` and has `at` at or after
  `generated.at`.
- `stale_after` is in the future and not earlier than `generated.at`.
- `sources` still lists at least one entry with a `resource`.
- Policy concepts bump `x-space-policy-version` so bookings and audit entries
  record which version applied.

## 3. Verify without editing skills

- [ ] `git diff --stat` shows changes only under `space-knowledge/` (plus any
      intentional test or demo wording updates).
- [ ] The loader rejects the old, stale, or malformed variant in tests.
- [ ] A temp-copy test changes the value and proves backend behaviour changes.
- [ ] `python3 space-adventures/demo.py` still runs offline and shows the
      layers.
- [ ] `python3 -m unittest discover -s space-adventures/tests -v` passes.

## 4. Publish

- [ ] `space-knowledge/log.md` has a new `## YYYY-MM-DD` section describing
      the change.
- [ ] If the change moves or retires a concept, set `status: deprecated` and
      add `superseded_by` pointing at the replacement.
- [ ] Commit only after a human reviewer has verified the change.
