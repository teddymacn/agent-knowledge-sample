---
name: add-destination-rule
description: Change a booking or safety rule, or a destination fact, in the shared space-knowledge bundle and verify that backend behaviour follows without editing code, instructions, or skills. Use for policy or destination updates.
license: MIT
compatibility: Python 3.11+ standard library only; works offline.
metadata:
  owner: engineering
  version: "1.0"
---

# Change a rule in shared knowledge

Use this skill when a policy value or destination fact changes. The point of
the architecture is that the change lands in **one place** — the shared
knowledge bundle — and the backend picks it up on the next request.

## Procedure

1. Read `../space-knowledge/README.md` for the extension-key schema and the
   publishing lifecycle, and read
   [the knowledge checklist](references/knowledge-checklist.md).
2. Open the relevant concept under `../space-knowledge/`:
   - booking rules: `policies/booking-policy.md`
   - safety rules: `policies/safety-policy.md`
   - destination facts: `destinations/<destination-id>.md`
3. Edit only the machine-readable `x-space-*` value and the matching prose in
   that concept. Do not edit application code, tests, agent instructions,
   skills, or runtime config to compensate.
4. Bump `x-space-policy-version` for policy concepts, set `generated.at` to
   the time of the meaningful change, and add a fresh `verified` event from a
   `human:` actor at or after `generated.at`. Confirm `stale_after` is still
   in the future.
5. Append a dated entry to `../space-knowledge/log.md`.
6. Run the demo and the full test suite, and confirm no code or skill file
   was touched in the diff. Existing tests that use the default bundle should
   still pass unless the rule change intentionally changes a scenario; update
   the demo's narrative or tests only where the new rule changes expected
   behaviour, never by hard-coding the new value. If the backend behaviour
   did not change, fix the loader or service — never add a hard-coded
   fallback.

## Checklist

- [ ] Only files under `space-knowledge/` changed.
- [ ] Concept still has `type`, `status: stable`, `generated`, current
      `human:` verification, future `stale_after`, and `sources`.
- [ ] `x-space-*` values are the right type and within validation bounds.
- [ ] `log.md` has a new dated entry.
- [ ] Demo and tests pass; policy-change tests copy the bundle to a temp dir
      rather than editing the real bundle.
