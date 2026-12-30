# AGENTS.md — space-adventures

Working agreement for coding agents in this sample application repository.
Read this first, then open `docs/architecture.md` when you need the detailed
request flow or check ordering.

## What this repo is

`space-adventures/` is the application side of the Teddy's Space Adventures
sample. It contains:

- `src/space_adventures/` — Python standard-library backend: knowledge loader,
  synthetic data, authoritative booking service, and a deterministic scripted
  runtime for the concierge.
- `agents/travel-concierge/` — business-agent runtime assets: role
  instructions, runtime config, and on-demand skills.
- `.agents/skills/` — coding-agent skills for working on this repo.
- `docs/architecture.md` — human reference for the request flow and checks.
- `demo.py` and `tests/` — offline scripted demo and stdlib `unittest` suite.

The shared knowledge bundle lives beside this repo in `../space-knowledge/`.
It is maintained separately and is the single source of truth for
destinations and policies.

## Commands

Run from the repository root:

```sh
python3 space-adventures/demo.py
python3 -m unittest discover -s space-adventures/tests -v
```

Requirements: Python 3.11+ (the code also avoids newer syntax so it runs on
older standard-library Python), no third-party packages, no pip installs, no
network calls, and no LLM calls. Keep it that way.

## Ground rules

1. **Policy values live only in the knowledge bundle.** Destination prices,
   ages, medical flags, lead times, change windows, approval thresholds, and
   party limits belong in `space-knowledge/` concepts, never in code,
   instructions, skills, config, or tests. Read them through the loader and
   backend tools. Tests that need a different value copy the bundle to a temp
   directory and edit the copy.
2. **The backend is the only enforcement layer.** `src/space_adventures/service.py`
   decides eligibility, totals, availability, and approvals. Instructions,
   skills, docs, and wiki pages describe intent; they never grant permission
   or replace a check.
3. **Never let the agent approve itself.** `ApprovalStore.decide` is a
   supervisor-only operation and must stay out of the runtime tool allowlist.
   A booking or reschedule above the threshold is confirmed only with a
   recorded approval id that matches the action, customer, amount, and
   details.
4. **Validate knowledge on every request.** The loader rejects missing,
   malformed, unverified, non-`stable`, or stale concepts. Do not add a
   fallback to defaults or cached values.
5. **Synthetic data only.** No real names, customers, credentials, secrets,
   API keys, machine paths, or private configuration. `example.invalid` is the
   only URL host in the sample. The runtime is an explicit deterministic
   simulation; do not describe it as an LLM.
6. **Keep the layers visible.** Runtime traces should show which
   instructions, skill, policy, destination, and backend tool were involved.
   The demo must stay readable and offline.

## Where to look

| Need | File |
| :--- | :--- |
| Request flow, check order, reason codes | `docs/architecture.md` |
| Knowledge schema and publishing flow | `../space-knowledge/README.md` |
| Current policies and destinations | `../space-knowledge/index.md` |
| Business-agent instructions and config | `agents/travel-concierge/instructions.md`, `config.yaml` |
| Business-agent skills | `agents/travel-concierge/skills/` |
| Knowledge loader and validation | `src/space_adventures/knowledge.py` |
| Backend enforcement | `src/space_adventures/service.py` |
| Scripted runtime and tool gateway | `src/space_adventures/runtime.py` |

## Skills (load on demand)

- `.agents/skills/run-tests/SKILL.md` — run and interpret the offline demo
  and test suite.
- `.agents/skills/add-destination-rule/SKILL.md` — change a policy or
  destination value in the shared knowledge bundle and verify that backend
  behaviour changes without editing code or skills. Read its
  `references/knowledge-checklist.md` before publishing a knowledge change.

## Workflow

1. Make the smallest change that keeps the layer boundaries intact.
2. If the change is a knowledge value, follow the `add-destination-rule`
   skill: edit only the concept, update its version and verification fields,
   append to `log.md`, then run tests and the demo.
3. If the change is code, update or add tests and keep reason codes stable.
4. Run the demo and full test suite before committing.
5. Update docs when behaviour or file layout changes, and keep this file free
   of policy values.
