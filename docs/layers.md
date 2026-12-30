# The four layers of agent knowledge

This is the long-form companion to the diagram in
[`agent-knowledge-map.png`](agent-knowledge-map.png) (also available as a
self-contained [`agent-knowledge-map.html`](agent-knowledge-map.html)). It
explains what each layer is for, where it lives in this sample, who owns it,
when it loads, how often it changes, and how it fails. It ends with a decision
guide, the `policy ≠ enforcement` boundary, and where retrieval-augmented
generation (RAG) fits — see also [`rag-vs-wiki.md`](rag-vs-wiki.md) and
[`okf.md`](okf.md).

## One shared source of truth, two agent roles

Teddy's Space Adventures has two agent roles that read the same knowledge for
different purposes:

- **Coding agent (build time).** Works in the development environment on the
  `space-adventures/` application. It follows its harness instructions,
  reads `AGENTS.md` and the repo docs, loads coding skills from
  `.agents/skills/` on demand, and may read `space-knowledge/` to implement
  and test the backend. It never treats the wiki as enforcement.
- **Business agent (run time).** The travel concierge that runs inside the
  product. Its role instructions live in runtime configuration
  (`agents/travel-concierge/instructions.md` and `config.yaml`), its skills
  live in its own library (`agents/travel-concierge/skills/`), and it reads
  the same shared knowledge **only through backend tools**, with different
  permissions: it can query destinations and policies, request approval, and
  call booking tools; it cannot approve itself, edit knowledge, or bypass a
  backend check. The application enforces eligibility and approvals.

The coding agent and the business agent never share a skill library, and
neither role redefines policy. The policy lives once in `space-knowledge/`.

## The four layers

| Layer | Question it answers | Where it lives in this repo | Owner | Load model | Change cadence | Failure mode if it goes wrong |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Agent instructions / system prompt** | "Who am I, what is my mission, what are my boundaries and tools?" | Coding agent: harness/IDE configuration (outside the repo). Business agent: `space-adventures/agents/travel-concierge/instructions.md` + `config.yaml` | Engineering for coding harness; product/domain owner for business role | Always on, loaded at session or process start | Rarely; reviewed like product configuration | Behaviour drifts, tone or boundaries change, or the agent oversteps. Cannot enforce permissions on its own. |
| **2. `AGENTS.md` (+ repo docs)** | "How do we work in *this* repo: commands, conventions, where to start?" | `space-adventures/AGENTS.md`, `space-adventures/docs/architecture.md` | Repo maintainers / engineering | Always on project context when a coding agent opens the repo; not loaded by the runtime business agent | With code and process changes, via pull request | Stale commands, missed conventions, bloated always-on context that crowds out the task. |
| **3. Agent Skills** | "How do I perform this reusable task, step by step?" | Coding: `space-adventures/.agents/skills/` (`run-tests`, `add-destination-rule`). Business: `space-adventures/agents/travel-concierge/skills/` (`choose-destination`, `book-trip`, `reschedule-trip`) | Capability owners: engineering for coding skills; customer experience for concierge skills | On demand: name/description metadata first, `SKILL.md` and `references/` only when the task triggers them | As procedures evolve; independently of policy values | Procedure gets stale or hard-codes a value that should have come from the wiki. Never an enforcement layer. |
| **4. LLM Wiki / shared knowledge bundle** | "What is true and what are the rules, and how fresh and trusted is this?" | `space-knowledge/` (destinations, booking and safety policies, metrics, runbooks, `index.md`, `log.md`) | Domain and data owners: destination curators, booking operations, safety office, flight operations analytics | Not always-on. Retrieved by index/links or, at runtime, loaded and validated by the backend on each request | Separately from the app, with verification, `stale_after`, and a change log | Stale, unverified, or missing knowledge. The backend rejects it rather than silently applying old rules. |

OKF (Open Knowledge Format) is **one optional format** for layer 4, not a
fifth layer. `space-knowledge/` follows OKF v0.3 conventions, but the layer
would still exist as plain Markdown with the same `x-space-*` schema. See
[`okf.md`](okf.md).

## Why each layer exists

### 1. Instructions and system prompt

Instructions are the always-on operating context: role, mission, tone,
privacy, tool list, and boundaries. They are part of the harness (for a
coding agent) or the product's runtime configuration (for the business
agent), not something the agent edits for itself.

They are good at shaping **behaviour**: how to speak, which skill to load,
what to check before answering. They are not a security boundary. A prompt
that says "never approve high-value bookings" is a request, not a control;
the control is that the approval tool is not on the allowlist and the backend
requires a recorded supervisor decision.

In this sample: `agents/travel-concierge/instructions.md` tells the
concierge to load the right skill, retrieve policy through tools, never quote
rules from memory, and treat the backend as authoritative. It contains no
policy numbers.

### 2. `AGENTS.md` and repository docs

`AGENTS.md` is the project router for coding agents. It holds the commands
that work, the layout, the ground rules, and pointers to deeper docs and the
skills index. It should be short and specific to the repo; details belong in
`docs/architecture.md` and in skills.

In this sample: `space-adventures/AGENTS.md` lists the demo and test
commands, states that policy values live only in `space-knowledge/`, and
forbids hard-coding them in code, tests, instructions, skills, or config.

### 3. Agent Skills

A skill packages a repeatable procedure: when to use it, the steps, the
tools to call, the pitfalls, and optional `references/` files loaded only
when needed. Skills are the right home for "how", while the wiki is the
right home for "what is currently true and allowed".

- The **coding agent's** skills (`run-tests`, `add-destination-rule`) teach
  how to verify the sample and how to change a knowledge value safely without
  editing code or procedures.
- The **business agent's** skills (`choose-destination`, `book-trip`,
  `reschedule-trip`) teach the concierge how to gather inputs, call backend
  tools in order, and explain outcomes. They point to the backend for every
  value and decision.

Skills are not enforcement. A skill that says "check the change window" is
useful guidance; the backend is what actually rejects a reschedule inside
the window.

### 4. LLM Wiki / shared knowledge bundle

The wiki is durable, evolving, shared knowledge that agents must not
independently redefine: policies, destination facts, metric definitions,
runbooks, schemas, and decisions. It is maintained separately from the
application, with explicit ownership, provenance, verification, freshness,
and a change log.

In this sample, `space-knowledge/` holds:

- `destinations/` — one concept per destination (`type: Destination`), with
  machine-readable extension keys for price, minimum age, medical flag, and
  operational status.
- `policies/booking-policy.md` and `policies/safety-policy.md` —
  (`type: Policy`) the rules the backend enforces.
- `metrics/occupancy-rate.md` and `runbooks/launch-delay.md` — reference
  concepts that humans and on-demand retrieval can use.
- `index.md` (bundle metadata and directory listing) and `log.md`
  (chronological history), following OKF conventions.

The bundle is read two ways: humans and agents browse it via `index.md` and
links; the backend loads and validates the policies and destinations on every
request. The wiki describes rules; it does not enforce them.

## Decision guide: where should a piece of knowledge go?

Ask these questions in order:

1. **Is it about how this agent should behave in every session?**
   → Agent instructions / system prompt.
2. **Is it about how to work in this specific repo (commands, layout,
   conventions)?**
   → `AGENTS.md` and repo docs.
3. **Is it a reusable procedure for a task that is loaded only when
   needed?**
   → An Agent Skill (with `references/` for detail).
4. **Is it a fact, rule, definition, or runbook that multiple roles rely on,
   that changes over time, and that someone owns and verifies?**
   → The shared knowledge bundle (LLM Wiki).
5. **Does an action need to be allowed, denied, approved, or audited?**
   → Backend code and permissions. Never the prompt, skill, or wiki.
6. **Is it a large, messy, fast-changing corpus to search rather than a
   curated fact?**
   → RAG over the corpus, with the curated core kept in the wiki. See
   [`rag-vs-wiki.md`](rag-vs-wiki.md).

## Policy is not enforcement

| Text can... | Only code and permissions can... |
| :--- | :--- |
| Describe a rule, boundary, or desired tone | Decide whether a request is allowed |
| Tell an agent to retrieve the current policy | Load, validate, and reject a stale or unverified policy |
| Teach a procedure for collecting inputs and calling tools | Enforce lead time, age, medical clearance, party size, availability, totals |
| Ask the agent not to approve high-value bookings | Require a recorded supervisor approval that matches action, customer, amount, and details |
| Explain a denial to a traveller | Scope reads and writes to the authenticated customer |
| Link to the source of truth | Audit what was attempted, which policy version applied, and what changed |

In this sample the backend (`space-adventures/src/space_adventures/service.py`)
reloads and validates the knowledge bundle on every request and enforces
every rule deterministically. The scripted runtime's tool gateway blocks
supervisor-only and editing tools, and injects the authenticated customer id.
No prompt, skill, or wiki page grants permission.

## Changing knowledge without changing procedures

Because policy values live in one place, a rule change does not touch code,
instructions, or skills:

1. Edit the value in `space-knowledge/policies/booking-policy.md` (or
   `safety-policy.md`, or a destination concept).
2. Bump `x-space-policy-version`, update `generated.at`, add a fresh
   `human:` verification at or after `generated.at`, and keep `stale_after`
   in the future.
3. Append an entry to `space-knowledge/log.md`.
4. Run the demo and tests. A temp-copy test proves the backend now behaves
   differently; the same instructions, skills, and config are used.

The demo shows this live: changing the supervisor threshold in a temporary
copy of the bundle makes the same high-value booking confirm directly with no
approval step, with no skill or code edit.

## RAG versus an LLM Wiki

RAG and an LLM Wiki solve different problems and are complementary:

- **RAG** chunks a large corpus, indexes it for retrieval — lexical
  (BM25/keyword), vector (embeddings), or hybrid; embeddings are common but
  not mandatory — retrieves the top-k chunks at query time, and lets the
  model synthesize an answer. It is good for long-tail, unstructured, rapidly
  changing content and discovery-style questions, where re-deriving knowledge
  per query is acceptable.
- **An LLM Wiki** curates a smaller set of versioned, interlinked concepts
  with explicit ownership, provenance, trust, and freshness. It is good for
  high-value core facts that are reused often and where errors are costly:
  policies, schemas, definitions, destinations, runbooks.

The sample implements no RAG (no lexical, vector, or hybrid retrieval index).
In a real deployment the concierge could use RAG over brochures, FAQs, and
logs while destinations and booking/safety policies stay in `space-knowledge/`
and the backend enforces constraints.
Read the full comparison in [`rag-vs-wiki.md`](rag-vs-wiki.md).

## OKF is optional

`space-knowledge/` uses OKF v0.3 conventions because they give a small,
portable vocabulary for provenance, trust tiers, freshness, lifecycle, and
extension keys. OKF is not required by the architecture: a plain Markdown
policy with the same frontmatter schema and backend validation would enforce
the same rules. OKF adds conventions for reviewability, not runtime or access
control. See [`okf.md`](okf.md) for the history, what the spec does and does
not standardize, caveats, and when it is worth adopting.
