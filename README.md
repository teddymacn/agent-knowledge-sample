# agent-knowledge-sample

A small, **runnable**, synthetic sample that shows where each kind of agent
knowledge lives, who owns it, when it loads, and why **policy is not
enforcement**. It is built around **Teddy's Space Adventures**, a fictional
space-travel concierge that helps imaginary travellers choose a destination,
check availability, book a trip, and reschedule a booking under booking and
safety policies.

The sample has two agent roles (a build-time coding agent and a run-time
business agent) and one shared source of truth for destinations and
policies. Everything runs **offline** on Python 3.11+ with the standard
library only: no pip installs, no network calls, no external services, and no
LLM calls. The business-agent runtime is an explicit deterministic scripted
simulation. All names, travellers, destinations, prices, and sources are
synthetic.

![Where should an agent's knowledge live?](docs/agent-knowledge-map.png)

The diagram is also available as a self-contained
[HTML page](docs/agent-knowledge-map.html).

## The four layers

| Layer | Question it answers | Where it lives | Owner | Load model | Change cadence | Failure mode |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Agent instructions / system prompt** | Who am I, what is my mission, what are my boundaries and tools? | Coding agent: harness config (outside repo). Business agent: `space-adventures/agents/travel-concierge/instructions.md` + `config.yaml` | Engineering (coding harness); product/domain (business role) | Always on at session/process start | Rarely; reviewed like product config | Tone or boundaries drift, or the agent oversteps. Cannot enforce permissions. |
| **`AGENTS.md` (+ repo docs)** | How do we work in *this* repo? | `space-adventures/AGENTS.md`, `space-adventures/docs/architecture.md` | Repo maintainers / engineering | Always on project context for coding agents; not loaded by the runtime agent | With code/process changes, via PR | Stale commands, missed conventions, bloated always-on context. |
| **Agent Skills** | How do I perform this reusable task? | Coding: `space-adventures/.agents/skills/`. Business: `space-adventures/agents/travel-concierge/skills/` | Capability owners (engineering; customer experience) | On demand: metadata first, `SKILL.md` and `references/` only when triggered | As procedures change | Procedure goes stale or hard-codes a value that belongs in the wiki. Never enforcement. |
| **LLM Wiki / shared knowledge** | What is true, what are the rules, and how fresh/trusted is it? | `space-knowledge/` (destinations, booking and safety policies, metrics, runbooks, `index.md`, `log.md`) | Domain/data owners (curators, booking ops, safety office, analytics) | Not always on; read via index/links or loaded and validated by the backend per request | Separately from the app, with verification, `stale_after`, and `log.md` | Stale, unverified, or missing knowledge. The backend rejects it rather than applying old rules. |

**OKF (Open Knowledge Format) is one optional format for the wiki layer, not
a fifth layer.** `space-knowledge/` follows OKF v0.3 conventions, but the
same architecture works with plain Markdown and the same `x-space-*` schema.
See [`docs/okf.md`](docs/okf.md) and the detailed comparison in
[`docs/layers.md`](docs/layers.md).

### RAG versus an LLM Wiki

RAG splits a large corpus into chunks, indexes them for retrieval — lexical
(BM25/keyword), vector (embeddings), or hybrid; embeddings are common but not
mandatory — retrieves top-k chunks at query time, and lets the model
synthesize an answer; knowledge is re-derived per query and
provenance/freshness are not standardized. An LLM Wiki keeps curated,
versioned, interlinked concepts with explicit ownership, provenance, trust,
and freshness for high-value core facts. They are complementary: use RAG for
large, messy, fast-changing corpora and discovery Q&A, and a wiki for
authoritative shared knowledge. **This sample does not implement RAG** — no
lexical, vector, or hybrid retrieval index, no embeddings or vector database,
and no retrieval service. In a real deployment the concierge could use RAG
over brochures, FAQs, and logs while destinations and booking/safety policies
live in `space-knowledge/` and the backend enforces constraints. Read
[`docs/rag-vs-wiki.md`](docs/rag-vs-wiki.md).

## Coding agent vs business agent

- **Coding agent (build time).** Works in `space-adventures/`. Reads its
  harness instructions, `AGENTS.md`, and `docs/architecture.md`; loads coding
  skills from `.agents/skills/` on demand (`run-tests`,
  `add-destination-rule`); may read `space-knowledge/` to implement and test
  the backend.
- **Business agent (run time).** The travel concierge. Its role instructions
  and runtime config live in `space-adventures/agents/travel-concierge/`; its
  own skills (`choose-destination`, `book-trip`, `reschedule-trip`) load on
  demand; it reads the same shared knowledge **only through backend tools**,
  with different permissions. It cannot approve itself, edit knowledge, or
  bypass a check; the application enforces eligibility and approvals.

Neither role redefines policy, and the two roles do not share a skill
library.

## Policy ≠ enforcement

Prompts, docs, skills, and wiki pages **describe** what should happen.
Only code and permissions **hold** it.

- The backend (`space-adventures/src/space_adventures/service.py`) reloads
  and validates the booking policy, safety policy, and destination concepts
  on every request. It deterministically enforces destination status,
  departure availability, booking lead time, party size, minimum age,
  medical clearance, traveller confirmation, totals, and recorded supervisor
  approval.
- The runtime tool gateway allows only the listed tools and injects the
  authenticated customer id from the session. Supervisor decisions live in
  `ApprovalStore.decide`, which is not on the agent allowlist.
- No instruction, skill, or wiki entry grants permission. A system prompt can
  state a boundary; only the backend and approval store can enforce it.

## Quickstart

Run from the repository root:

```sh
python3 space-adventures/demo.py
python3 -m unittest discover -s space-adventures/tests -v
```

No installation step is required. The code targets Python 3.11+ and uses the
standard library only (it also runs on older standard-library Python).

The demo is a deterministic offline script. It shows, with traces naming the
layer and file involved at each step:

1. An eligible booking confirmed (Zara Vega → Lunar Lagoon, two travellers).
2. Backend denials for safety and lead time (Milo Orbit → Titan Ice Caves
   under minimum age; Ada Comet → Titan without medical clearance; a
   departure too close to launch).
3. A booking above the supervisor threshold that stays pending until a
   simulated supervisor records approval, then confirms (Nova Patel → Europa
   Thermal Spa, three travellers).
4. Stale and invalid policies rejected by the backend loader.
5. A reviewed policy publish in a temporary copy of the knowledge bundle
   (threshold, version, `generated`/`verified` metadata, prose, and `log.md`
   entry) changing backend behaviour with **no skill, instruction, or code
   edit**.
6. Reschedules: allowed, denied by the change window, and requiring approval
   above the threshold.

## Policy-change flow

Policy and destination values live only in `space-knowledge/`. To change one:

1. Edit the value in `space-knowledge/policies/booking-policy.md`,
   `policies/safety-policy.md`, or a `destinations/*.md` concept, plus the
   matching prose.
2. Bump `x-space-policy-version` for policies, update `generated.at`, add a
   current `human:` verification at or after `generated.at`, and keep
   `stale_after` in the future.
3. Append a dated entry to `space-knowledge/log.md`.
4. Run the demo and tests. The backend loads the new value on the next
   request; no skill, instruction, config, or backend code changes.

The publishing lifecycle and the local `x-space-*` extension-key schema are
documented in [`space-knowledge/README.md`](space-knowledge/README.md). Tests
copy the bundle to a temporary directory, change a value, and assert that
eligibility or approval behaviour changes; they also assert that missing,
stale, unverified, and invalid policies are rejected.

## Repository map

```text
.
├── README.md                              # this file
├── LICENSE                                # MIT
├── docs/
│   ├── agent-knowledge-map.png            # architecture diagram
│   ├── agent-knowledge-map.html           # self-contained interactive diagram
│   ├── layers.md                          # detailed layer comparison + decision guide
│   ├── rag-vs-wiki.md                     # RAG vs LLM Wiki, when to use which
│   └── okf.md                             # OKF v0.3 case study, evidence, caveats
├── space-adventures/                      # sample application repo
│   ├── AGENTS.md                          # coding-agent project instructions
│   ├── docs/architecture.md               # human reference: flow, checks, reason codes
│   ├── .agents/skills/                    # coding-agent skills (run-tests, add-destination-rule)
│   ├── agents/travel-concierge/           # business-agent runtime assets
│   │   ├── instructions.md                # role/system instructions (no policy numbers)
│   │   ├── config.yaml                    # synthetic runtime config: tools, knowledge, approvals
│   │   └── skills/                        # choose-destination, book-trip, reschedule-trip
│   ├── src/space_adventures/              # stdlib package: loader, data, service, runtime
│   ├── demo.py                            # offline scripted demo
│   └── tests/                             # stdlib unittest suite
└── space-knowledge/                       # separately maintained shared knowledge bundle
    ├── README.md                          # lifecycle, ownership, x-space-* schema
    ├── index.md                           # OKF bundle metadata + index
    ├── log.md                             # chronological change log
    ├── destinations/                      # lunar-lagoon, titan-ice-caves, europa-thermal-spa
    ├── policies/                          # booking-policy, safety-policy
    ├── metrics/occupancy-rate.md          # optional metric concept
    └── runbooks/launch-delay.md           # optional runbook concept
```

## OKF is optional

`space-knowledge/` is written in OKF v0.3 style: `type` is the only required
field in general, `index.md` and `log.md` are reserved bundle files,
`generated`/`verified` yield trust tiers, `status`/`superseded_by`/
`stale_after` cover lifecycle and freshness, and `x-` keys are extension
keys. The `x-space-*` keys here are a **local extension for deterministic
enforcement, not part of OKF core**, and OKF itself has no runtime or access
control; its trust signals are advisory. The backend loader is intentionally
stricter than OKF and rejects untrusted or stale policies. For the full story
— history, what the spec standardizes, caveats, independent evidence, and
when OKF is worth it — read [`docs/okf.md`](docs/okf.md).

## Inspiration and credit

The idea of mapping agent knowledge layers was inspired by the
[AWS Strands Agents hands-on workshop](https://github.com/aws-samples/sample-strands-agents-hands-on-workshop)
(see also the Google Cloud Open Knowledge Format links in
[`docs/okf.md`](docs/okf.md)). This sample is **unaffiliated** with AWS,
Google Cloud, or the workshop authors, and contains **original code**; no
code was copied from the workshop.

## License

MIT — see [`LICENSE`](LICENSE).
