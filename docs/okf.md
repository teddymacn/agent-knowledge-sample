# OKF case study: one optional format for the wiki layer

[Open Knowledge Format (OKF)](https://github.com/open-knowledge-format/open-knowledge-format)
is an open, vendor-neutral convention for representing knowledge as Markdown
files with YAML frontmatter. This sample uses OKF v0.3 conventions for
`space-knowledge/`, but OKF is **optional** and is not an enforcement layer.
This page covers where OKF came from, what it standardizes, what it does not,
what independent tests found, and when it is worth adopting.

> OKF is pre-1.0 and evolving. Details below reflect the v0.3 spec and
> announcements available at the time of writing; check the
> [specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md)
> before relying on a field.

## Origin and timeline

- **April 2026 — Karpathy's LLM Wiki.** Andrej Karpathy published an "idea
  file" describing an LLM-maintained personal wiki: raw sources stay
  immutable, the LLM writes and maintains interlinked Markdown pages, and a
  schema document (such as `AGENTS.md`) tells the agent how to ingest, query,
  and lint it. Two conventions from the gist carry into OKF: an `index.md`
  catalog read first (progressive disclosure) and an append-only `log.md`.
  Source: [karpathy/llm-wiki gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).
- **12 June 2026 — Google Cloud OKF v0.1.** Google Cloud introduced OKF as a
  minimal format: Markdown plus YAML frontmatter, one concept per file, and
  only `type` required. See the
  [v0.1 introduction](https://cloud.google.com/blog/products/data-analytics/how-the-open-knowledge-format-can-improve-data-sharing).
- **25 July 2026 — OKF v0.2 adds trust signals.** v0.2 added provenance
  (`sources`), trust (`generated`, `verified`), freshness (`stale_after`),
  lifecycle (`status`), and attested computations, while keeping every new
  field optional. See the
  [v0.2 announcement](https://cloud.google.com/blog/products/data-analytics/okf-v0-2-adds-trust-signals).
- **October–November 2026 — OKF v0.3.** The spec text was finalized in
  October 2026 and v0.3 was announced on 19 November 2026. It adds formal
  conformance rules, current-verification-only trust tiers, bundle metadata
  (`okf_version`, `title`, `description`, `license`), `superseded_by`,
  first-class extension-key rules, and a pre-1.0 versioning policy. The
  project moved out of the Google Cloud GitHub org into the standalone,
  vendor-neutral
  [open-knowledge-format/open-knowledge-format](https://github.com/open-knowledge-format/open-knowledge-format)
  organization under Apache-2.0. See the
  [v0.3 announcement](https://cloud.google.com/blog/products/data-analytics/introducing-okf-v0-3)
  and the [v0.3 spec](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md).

## What OKF standardizes

OKF is a bundle of Markdown files with YAML frontmatter. A consumer treats a
`.md` file as a concept when it has frontmatter with a non-empty `type`;
files without `type` (such as `README.md` or `AGENTS.md`) are skipped.

- **Minimal required metadata.** `type` is the only always-required field.
  `title`, `description`, `resource`, and `tags` are optional, and there is
  no central registry of types: consumers accept unknown types.
- **Bundle navigation.** `index.md` files list directory contents for
  progressive disclosure; a bundle-root `index.md` may carry `okf_version`,
  `title`, `description`, and `license`. `log.md` records chronological
  changes under ISO dates and has no frontmatter. Both names are reserved and
  are never treated as concepts.
- **Provenance.** `sources` lists where a concept came from, each entry with
  a required `resource` and optional credibility signals (`author`,
  `usage_count`, `last_modified`). OKF records signals, not a credibility
  score. Footnotes keyed to `sources[].id` attribute individual claims.
- **Trust tiers.** `generated: { by, at }` records how and when the content
  was produced; `verified: [{ by, at }]` records confirmations. Consumers
  derive a trust tier: no current verification is **unverified**,
  non-human verification is **machine-confirmed**, and a current `human:<id>`
  verification is **human-reviewed**. In v0.3 only verification events at or
  after `generated.at` count, so an agent rewrite lowers the tier until a
  person re-confirms. `team:` and `process:` actors do not earn
  human-reviewed.
- **Freshness and lifecycle.** `status` is `draft`, `stable`, or
  `deprecated` (absent means `stable`; unknown values are not stable).
  `superseded_by` points from a deprecated concept to its replacement.
  `stale_after` is an absolute instant: the concept is stale when
  `now >= stale_after`, which makes staleness a plain date comparison rather
  than a relative TTL.
- **Attested computations.** A concept with `type: Attested Computation`
  carries a sanctioned computation (`runtime`, optional `parameters`,
  `computation`), an `executor` that produces a receipt, and a deterministic
  no-LLM `attester` that checks the receipt against the sanctioned
  computation. The spec fixes the interface; OKF itself runs nothing. A
  consumer must not show a value as attested without `runtime` and an
  `attester`.
- **Extension keys.** Producers may add keys at any level, including inside
  spec-defined mappings. Future OKF versions will not define keys starting
  with `x-`; the spec recommends `x-<producer>-<name>` and requires producers
  to preserve unknown keys when editing.
- **Links and conformance.** Links and path fields resolve by one rule:
  absolute URLs stay absolute, values starting with `/` resolve from the
  bundle root, and other values resolve from the containing file's directory
  (v0.3 breaking change, with a fallback for v0.2 and earlier). Consumers
  must accept broken links, unknown keys, unknown types, and missing optional
  families; a bundle is not invalid because an optional field is absent.

## What OKF is not

- **No runtime and no access control.** OKF prescribes no storage, serving,
  query, or ranking infrastructure. Trust tiers and status are **advisory
  signals, not permissions**; a consumer that filters on them is making a
  policy choice, not enforcing security.
- **No correctness guarantee.** A verified concept can still be wrong, and
  a stale concept is not necessarily false — stale means "check again".
- **Not a replacement for domain schemas or enforcement.** OKF refers to
  Avro, Protobuf, OpenAPI, and similar standards rather than absorbing them.
  Business rules that must hold are still enforced by application code.
- **Pre-1.0.** Before 1.0, minor versions may include breaking changes
  (v0.3 had two: relative path resolution and current-verification-only trust
  tiers). Each must be documented with a consumer fallback where possible,
  but tooling should expect churn.

## Independent evidence and caveats

Two independent evaluations are worth reading before adopting OKF:

- **Joe Karlsson, "Can Open Knowledge Format make Claude Code more accurate
  and cheaper? I tested it" (30 October 2026).** Karlsson converted roughly
  200 Markdown files from a homelab Claude Code setup into three variants
  (as-is, OKF metadata only, and fully restructured with one concept per file
  behind an index) and asked the same 44 questions three times each. Adding
  **metadata alone changed nothing**: startup context stayed at 16,237 tokens
  and accuracy and cost were unchanged. **Restructuring** — one concept per
  file with thin always-on stubs plus pointers — halved startup context
  (16,237 → 8,505 tokens) and cut cost per question by about 30% on Sonnet
  ($0.043 → $0.030; Opus $0.201 → $0.133). Accuracy went from 97% to 99%,
  which he calls a tie within the noise of 44 questions. His caveats: one
  homelab, 44 questions, a small Opus spot check, and accuracy "held" rather
  than improved. The lesson is that **structure and progressive disclosure**
  paid off, not the metadata.
  Source: [joekarlsson.com](https://www.joekarlsson.com/blog/claude-md-open-knowledge-format/).
- **Kumar Abhinav, "Does Google's Open Knowledge Format Improve RAG? A
  Controlled Evaluation" (SSRN preprint, August 2026).** On a 623-page public
  wildfire-mitigation filing with 93 questions and page-level answer keys,
  the tested OKF representations did not improve retrieval or answer
  correctness over strong baselines. An apparent OKF advantage over a weak,
  truncating dense baseline disappeared once plain BM25 or a hybrid
  BM25 + dense + reranking pipeline was used; a 1,011-concept topic bundle
  underperformed plain chunk retrieval at a matched context budget. The study
  did verify portability, version-control reviewability, stable identifiers,
  provenance that survives handoff, and a reproducible content digest — but
  found no correctness lift on that one document. Caveats: one document, 93
  questions, exploratory arms, and a preprint that has not been peer
  reviewed. Source: [SSRN 7227678](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7227678),
  [code and data](https://github.com/Abhinav0905/okf-vs-rag-evaluation).

Neither study says OKF is useless, and neither shows it improves answer
accuracy by itself. They separate **representation and progressive
disclosure** (which can help context cost and reviewability) from **metadata
and retrieval gains** (which did not show up on their own in these tests).

## When OKF is worth it — and when plain docs or skills are enough

OKF is worth adopting when:

- Several agents, teams, or organizations read and write the same knowledge
  corpus and need shared conventions for ownership, provenance, freshness,
  and retirement.
- You want to exchange bundles across tools or organizations and need a
  portable, diffable, vendor-neutral representation.
- The corpus is large enough that an index and progressive disclosure save
  meaningful context, and concepts are reused across tasks.
- You need reviewable signals for agent-maintained knowledge (who verified
  it, when it goes stale, what replaced it) and can tolerate pre-1.0 churn.

Plain docs, `AGENTS.md`, or skills are enough when:

- The knowledge is a handful of always-on instructions or a single short
  policy file.
- You mainly need procedural guidance ("how to do a task") — that is a skill,
  not a wiki concept.
- You need runtime guarantees. OKF gives no enforcement; keep rules in
  application code or a policy service and use the wiki to describe and
  version them.
- You need retrieval over a large unstructured corpus — that is a RAG
  problem; OKF can describe the curated core alongside it (see
  [`rag-vs-wiki.md`](rag-vs-wiki.md)).

## How this sample uses OKF

`space-knowledge/` follows OKF v0.3 conventions: a bundle-root `index.md`
with `okf_version: "0.3"`, title, description, and license; a `log.md` with
ISO-dated entries; concepts with `type`, `title`, `description`, `tags`,
`generated`, `verified` by synthetic `human:` actors, `status: stable`,
`stale_after`, and `sources`; and relative/root-relative links.

The `x-space-*` keys on policies and destinations (`x-space-booking-lead-days`,
`x-space-supervisor-threshold-credits`, and so on) are a **local extension
for deterministic backend enforcement, not part of OKF core**. OKF consumers
would ignore them. The backend loader is stricter than OKF: it rejects a
policy or destination that is missing, malformed, not explicitly `stable`,
not currently `human:`-verified, stale, or missing valid extension keys. OKF
is optional here — the same architecture works with plain Markdown and the
same schema, because the enforcement lives in the backend, not in the format.
