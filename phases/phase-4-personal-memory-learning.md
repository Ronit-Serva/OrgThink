# Phase 4 — Personal Memory Structures and Cross-Thought Learning

## Objective

Build a compact, evidence-linked understanding of the user's recurring ideas so
retrieval can connect memories across topics and draw useful implications. Keep
the raw thought and Markdown corpus canonical, the derived model inspectable and
rebuildable, and the runtime within the 2 vCPU / 2 GiB container budget.

## Ordered implementation plan

### 4.1 Establish the retrieval baseline

- Maintain versioned synthetic gold cases and a private eval set outside Git.
- Record thought evidence recall/precision, diversity, human inference rubric,
  latency, model calls/tokens, and fallback rate.
- Require direct, cross-note, contradiction, lexical-decoy, and no-match cases.
- Hold this baseline fixed while evaluating each structural change.

### 4.2 Add durable per-thought retrieval metadata

- Derive short summary, themes, and tags from SQLite entries into the local
  generated index. Keep capture IDs, entry IDs, and note IDs as stable provenance.
- Rank notes and thoughts with a pure-Python BM25 pass. No daemon, embeddings,
  vector service, or large in-memory corpus is needed.
- Inspect CPU time and index growth on 1k, 10k, and 50k synthetic entries. If
  index rebuild cost grows, switch to incremental SQLite FTS5 or a compact local
  term postings file while preserving the same retrieval interface.
- Provide a deterministic rebuild from SQLite and Markdown after corruption.

### 4.3 Extract cross-thought relationships in bounded batches

- Start with explicit relationship types: supports, qualifies, contrasts,
  applies-to, shared-mechanism, and possible-contradiction.
- Consolidate after a configurable small batch of new entries, not one remote
  call for every single thought. Set a strict prompt/candidate cap and send only
  evidence needed for consolidation.
- Return proposed links with source capture IDs, a short rationale, and
  confidence. Reject links to unknown evidence. Never modify raw captures.
- Store relationships as local SQLite rows plus a human-readable generated
  Markdown view; use a full graph database only if measured queries require one.

### 4.4 Build a reviewable personal principle model

- Extract recurring principles only when at least two distinct source thoughts
  support the pattern. Preserve exceptions and disagreements instead of forcing
  one consistent narrative.
- Record a principle statement, supporting and qualifying evidence IDs,
  counterexamples, confidence, and last-reviewed time.
- Allow the owner to inspect, correct, or reject a derived principle from
  Telegram commands or an internal localhost endpoint before it is treated as a
  stable retrieval hint.
- Rebuild derived records without loss from raw notes and SQLite source entries.

### 4.5 Integrate relationships into synthesis

- Retrieve direct lexical matches and a bounded number of linked candidates.
- Diversify across topics, preferring complementary evidence over repeated
  paraphrases of one note.
- Ask the model to explain the connection, then state the inference and cite all
  source thoughts. Distinguish a stored principle from a newly drawn inference.
- Return direct excerpts when links or evidence are weak. Surface conflicts
  rather than hiding them.

### 4.6 Validate usefulness and operating cost

- Compare baseline versus each step on identical eval cases.
- Require improved multi-note evidence recall and human-rated inference quality
  without degrading direct recall or adding unacceptable latency/cost.
- Test restart persistence, interrupted consolidation, malformed model output,
  rejected suggestions, rebuilds, and backup of derived metadata.
- Keep a phase record with measured corpus size, CPU/memory, local ranking time,
  hosted calls, tokens, quality scores, and accepted/rejected changes.

## Exit gates

- A real reviewed query receives a useful inference from multiple thoughts, with
  exact supporting sources and no unsupported claims.
- Derived principles and links show their provenance and can be corrected.
- Synthetic and private evals improve versus the fixed Phase 3 baseline.
- Full structures rebuild from canonical local data after a clean installation.
- Resource measurements fit the existing container; no dedicated inference or
  retrieval infrastructure is required.

## Deferred

A persistent graph database, vector store, automatic rewriting of source notes,
per-capture multi-call extraction, and unreviewable long-term personality claims
remain out of scope until measurements justify them.
