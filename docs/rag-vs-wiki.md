# RAG versus an LLM Wiki

Both RAG and an LLM Wiki give agents knowledge beyond what fits in their
instructions. They differ in **what gets stored, how it is retrieved, and who
guarantees it is still true**. This sample uses an LLM Wiki
(`space-knowledge/`) and does **not** implement RAG; this page explains the
difference so you can choose deliberately. See also
[`layers.md`](layers.md) for where the wiki sits among the four layers and
[`okf.md`](okf.md) for the optional format used by the bundle.

## How RAG works

Retrieval-Augmented Generation (RAG) is a query-time pattern. Retrieval can
be **lexical** (BM25/keyword), **vector** (embeddings), or **hybrid**;
embeddings are common but not mandatory.

1. **Ingest** a large corpus — documents, web pages, tickets, transcripts,
   brochures, logs — and split it into chunks.
2. **Index** the chunks for retrieval. This can be lexical (for example BM25
   or keyword search), vector (embeddings in a vector index), or hybrid
   (combining both). Embeddings are common but not mandatory: a RAG system
   can retrieve lexically with no embedding model at all.
3. **Retrieve** the top-k chunks at query time — by similarity for vector
   retrieval, by term match and score for lexical retrieval, or by a
   combination for hybrid retrieval.
4. **Synthesize** an answer from those chunks, usually with citations back to
   the retrieved text.

Consequences of that design:

- Knowledge is **re-derived per query** from whatever chunks the retriever
  returns (by similarity, keyword match, or a hybrid of both). The model
  stitches fragments together each time instead of reading a maintained
  synthesis.
- **Relationships are inferred from similarity or term match**, not curated.
  Two chunks can be ranked near each other without one superseding the
  other, and contradictions are not resolved by structure.
- **Provenance and freshness are not standardized.** Citations point at
  chunks, but there is usually no built-in notion of who verified a claim,
  when it expires, whether it is deprecated, or what replaces it.
- It scales well to **large, messy, fast-changing corpora** where you cannot
  curate every fact and where "find relevant passages and summarize" is the
  job: support articles, long-tail documentation, discovery-style Q&A.

## How an LLM Wiki differs

An LLM Wiki is a curated, versioned, interlinked knowledge base maintained
in Markdown (Karpathy's LLM Wiki pattern; OKF is one optional set of
conventions for it):

- **One concept per file**, with a directory `index.md` for progressive
  disclosure and links between concepts instead of similarity alone.
- **Explicit ownership and lifecycle**: who owns a concept, who generated
  it, who verified it, whether it is `stable` or `deprecated`, when it goes
  stale, and what supersedes it.
- **Read or traversed directly** — an agent reads the index, opens the
  relevant concept, and follows links — or retrieved as whole concepts from
  an index rather than reassembled from arbitrary chunks.
- **Curated core facts** that are reused across many tasks and roles, where
  errors are costly and drift matters: policies, schemas, metric definitions,
  destinations, runbooks, decisions.
- Changes are reviewed in version control like code, and agents can propose
  edits while humans verify them.

The wiki is still text, not enforcement. A policy in the wiki says what
should happen; the application enforces it (see
[`layers.md`](layers.md#policy-is-not-enforcement)).

## When to use which

| Use **RAG** when... | Use an **LLM Wiki** when... |
| :--- | :--- |
| The corpus is large, messy, or fast-changing | The knowledge is a smaller set of high-value core facts |
| Questions are discovery-style ("what do our docs say about X?") | Facts are reused often and errors are costly (policies, prices, schemas, definitions) |
| Content is unstructured and cannot all be curated | Ownership, provenance, verification, and freshness matter |
| Re-deriving an answer per query is acceptable | You need review, versioning, lifecycle, and stable links |
| You want recall over long-tail material | You want a shared source of truth across agents and teams |

They are **complementary**, not competitors:

- Keep the **curated core in the wiki**: authoritative facts, rules, and
  definitions with owners and freshness.
- Use **RAG for the long tail**: large unstructured corpora and discovery
  questions around the core.
- An OKF-style bundle can feed a retrieval index; wiki concepts can cite
  raw sources and point to long-tail material.
- When the two disagree, the curated, verified concept wins for the core
  facts, and runtime enforcement should read from the authoritative system
  rather than from either retrieval result.

## In this sample

The sample deliberately implements **no RAG**: there are no retrieval indexes
of any kind (lexical, vector, or hybrid), no embeddings or vector database,
no retrieval service, and no external calls. Everything is offline Python
standard library.

In a real deployment of Teddy's Space Adventures, the concierge could use
RAG over unstructured material — destination brochures, FAQs, traveller
reviews, operations logs — to answer open-ended questions. Meanwhile,
destinations and the booking and safety policies live in `space-knowledge/`,
validated and enforced by the backend on every request. RAG would help the
concierge *talk* about the long tail; it would not decide who may book,
what a trip costs, or whether a supervisor approved it.

For the OKF side of the wiki, see [`okf.md`](okf.md). For the full layer
comparison, see [`layers.md`](layers.md).
