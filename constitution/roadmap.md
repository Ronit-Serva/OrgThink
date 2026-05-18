# OrgThink Roadmap

## Purpose of the Roadmap

This roadmap defines how OrgThink should progress from a focused personal MVP into a reliable AI-native knowledge system.

The roadmap is intentionally phased. Each phase should validate a specific layer of value before additional complexity is introduced.

The central rule is:

Do not add sophistication faster than the system proves it can reliably capture, store, and retrieve real thoughts.

## Phase 0: Foundation and Knowledge Model

### Goal

Define the shape of the system before building moving parts.

### Outcomes

- Repository structure is established.
- Core project documents are written.
- The canonical note model is defined.
- Service boundaries are outlined.
- Deployment assumptions are explicit.

### Decisions to lock in this phase

- Topic notes are the canonical note organization pattern.
- Markdown files are the durable knowledge asset.
- Google Drive is the source of truth for note files.
- Telegram is the sole user interface for MVP.
- Hosted AI providers are used behind provider-agnostic interfaces.
- The deployment target is a 2 vCPU / 2 GB RAM container.
- The container is an orchestration runtime, not an inference host.

### Deliverables

- `mission.md`
- `tech-stack.md`
- `roadmap.md`
- initial repository layout plan
- note schema draft
- environment configuration plan

### Exit criteria

- The team can describe the full MVP loop end-to-end.
- There is no ambiguity about what the first version is trying to prove.

## Phase 1: Capture Pipeline

### Goal

Make thought capture reliable, fast, and traceable.

### What gets built

- Telegram bot setup
- Telegram update intake handling
- inbound message normalization
- provenance capture for each thought
- basic persistence of raw captured thought and processing state

### Required behavior

- The user sends a message to the bot.
- The system acknowledges receipt quickly.
- The raw message is stored before any AI-dependent step can fail.
- Every captured item receives a stable internal identity.
- Failures can be retried without losing the original thought.

### Why this phase matters

Without trustworthy capture, the rest of the system is irrelevant. A user will only rely on OrgThink if they believe no important thought disappears.

### Exit criteria

- A Telegram message can enter the system reliably.
- The system can show that a message was received and recorded.
- Capture remains lightweight enough for the target infrastructure.

## Phase 2: Note Filing and Markdown Storage

### Goal

Turn raw captures into structured knowledge assets.

### What gets built

- thought classification and tagging
- note-target selection logic
- new-topic-note creation
- append-to-existing-topic-note behavior
- Markdown rendering and update logic
- Drive synchronization

### Required behavior

- The system preserves the exact raw thought text.
- AI determines whether the thought should create a new note or extend an existing one.
- The resulting note remains readable as plain Markdown.
- Drive receives the canonical file version.
- Sync failures are visible and recoverable.

### Clarification behavior

If the system is genuinely unsure where a thought belongs, it may ask the user a short clarification question in Telegram. This should be the exception, not the norm.

### Quality bar

This phase should prefer safe storage and understandable note structure over aggressive automation. A slightly conservative filing decision is better than an opaque one.

### Exit criteria

- New thoughts reliably become topic-based notes.
- Related thoughts can be appended to existing notes.
- A human can inspect the Markdown files and understand what happened.
- Canonical files exist in Google Drive.

## Phase 3: Retrieval MVP

### Goal

Make stored thoughts usable in real problem-solving situations.

### What gets built

- retrieval query intake through Telegram
- metadata filtering
- deterministic text search
- semantic ranking using embeddings
- context assembly for answer generation
- final synthesis plus supporting-note response format

### Required behavior

- The user can ask about a situation, problem, or decision.
- The system narrows the corpus to likely relevant notes.
- The final reply includes a short synthesis grounded in retrieved notes.
- The user also sees supporting notes or snippets, not just the answer.

### Retrieval philosophy

The system should optimize for relevance to the user's current situation, not merely lexical overlap. It should help resurface principles, ideas, and learnings that matter now.

### Failure handling

If synthesis confidence is low, the system should still return the strongest relevant note excerpts rather than fabricate certainty.

### Exit criteria

- Retrieval answers feel meaningfully better than searching a Telegram chat manually.
- The system can point to the notes that informed its reply.
- Latency remains acceptable for a personal assistant workflow.

## Phase 4: Structural Improvement and Graph Readiness

### Goal

Increase knowledge quality without changing the core storage philosophy.

### What gets built

- stronger note linking
- duplicate detection
- merge and split heuristics for topic notes
- extracted themes, principles, and entities
- graph-friendly metadata

### Why this phase comes later

Graph features should be added after the basic note corpus has proven useful. Otherwise the project risks over-engineering structure before validating daily usage.

### Expected gains

- better retrieval narrowing,
- less note fragmentation,
- improved concept-level navigation,
- stronger long-term organization.

### Exit criteria

- The corpus becomes easier to navigate conceptually.
- Retrieval has access to richer relationships between notes.
- The added structure improves usefulness rather than just complexity.

## Phase 5: Graph-Assisted Retrieval

### Goal

Use extracted structure to improve search precision and contextual recall.

### What gets built

- relationship-aware candidate selection
- graph-assisted narrowing before semantic ranking
- better handling of indirect conceptual matches
- improved surfacing of principles across multiple notes

### Required behavior

- Retrieval can consider linked topics, related principles, and adjacent concepts.
- The graph assists note selection but does not replace Markdown as the source of truth.
- The system remains explainable to the user.

### Exit criteria

- Graph assistance measurably improves relevant retrieval on real queries.
- The architecture remains lightweight enough to preserve deployment simplicity.

## Phase 6: Reliability, Operations, and Corpus Maintenance

### Goal

Make the system dependable for long-term daily use.

### What gets built

- replay and repair tools
- sync reconciliation workflows
- monitoring and alert-friendly logs
- backup verification
- import/export tools
- note/index rebuild utilities

### Why this matters

A personal knowledge system becomes more valuable as it accumulates history. That also means operational mistakes become more costly over time.

### Exit criteria

- The user can recover from common operational failures.
- Sync drift and processing failures are visible.
- The corpus can be repaired or rebuilt without losing trust.

## Phase 7: Experience Upgrades

### Goal

Improve the usefulness of the system once the foundation is stable.

### Candidate additions

- optional lightweight admin or search UI
- daily or weekly resurfacing of relevant thoughts
- retrieval modes such as ideas-only, principles-only, or recent-only
- better summarization views for long topic notes
- proactive synthesis around recurring themes

### Constraint

Every UX upgrade should preserve the product's core advantage:

fast capture, durable Markdown notes, and grounded retrieval from personal knowledge.

## Cross-Phase Engineering Standards

These standards apply throughout the roadmap:

- Raw thought must always be preserved.
- AI outputs must be traceable to stored source material.
- Markdown remains the durable format.
- Infrastructure choices must respect the low-resource deployment target.
- New complexity must justify itself with real user value.
- Hosted AI use should remain swappable behind internal interfaces.

## MVP Definition

OrgThink should be considered a successful MVP when all of the following are true:

- The user can capture thoughts through Telegram.
- The system stores those thoughts in topic-based Markdown notes.
- Canonical notes are persisted in Google Drive.
- The user can query the corpus through Telegram.
- The system returns a useful synthesis plus supporting notes or excerpts.
- The system runs on the target container profile without needing heavyweight infrastructure.

## Longer-Term Vision

After MVP, OrgThink should move from simple storage and recall toward becoming a high-trust personal reasoning companion.

Its long-term value will not come from generating generic answers. It will come from helping the user reuse their own accumulated insights, principles, and learnings at the right moment.
